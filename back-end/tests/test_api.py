import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.database import COLLECTION_KEYS, SEED_DIRECTORY, SEED_FILES
from app.main import create_app


def create_legacy_database(database_path: Path) -> None:
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE records (
                collection TEXT NOT NULL,
                record_key TEXT NOT NULL,
                payload TEXT NOT NULL,
                PRIMARY KEY (collection, record_key)
            )
            """
        )
        for collection, filename in SEED_FILES.items():
            records = json.loads(
                (SEED_DIRECTORY / filename).read_text(encoding="utf-8")
            )
            if collection == "configuracao":
                records = [{**records, "id": "configuracao"}]
            connection.executemany(
                """
                INSERT INTO records (collection, record_key, payload)
                VALUES (?, ?, ?)
                """,
                [
                    (
                        collection,
                        str(record[COLLECTION_KEYS[collection]]),
                        json.dumps(record, ensure_ascii=False),
                    )
                    for record in records
                ],
            )


class PcpApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "test.db"
        create_legacy_database(self.database_path)
        self.client = TestClient(create_app(self.database_path))
        self.client.__enter__()

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)
        self.temporary_directory.cleanup()

    def test_request_details_include_lot_and_material_availability(self) -> None:
        response = self.client.get("/api/pcp/pedidos/PED-0002")

        self.assertEqual(response.status_code, 200)
        request = response.json()
        self.assertEqual(request["plannedQuantity"], 6)
        self.assertIn("shortages", request)
        self.assertIsInstance(request["fulfillable"], bool)

    def test_raw_data_endpoint_returns_persisted_collections(self) -> None:
        response = self.client.get("/api/pcp/dados")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data["produtos"]), 12)
        self.assertEqual(len(data["estoque"]), 17)
        self.assertEqual(data["configuracao"]["data_referencia"], "2026-11-03")

    def test_order_lifecycle_persists_and_updates_its_request(self) -> None:
        created = self.client.post(
            "/api/pcp/ordens",
            json={
                "pedido": "PED-0001",
                "produto": "P001",
                "quantidade": 3,
                "prioridade": "normal",
                "inicio": "2026-11-03",
                "fim": "2026-12-01",
            },
        )

        self.assertEqual(created.status_code, 201)
        order_id = created.json()["id"]
        self.assertEqual(
            self.client.get("/api/pcp/pedidos/PED-0001").json()["status"],
            "em_producao",
        )
        self.assertEqual(
            self.client.patch(f"/api/pcp/ordens/{order_id}/liberar").status_code,
            200,
        )
        registered = self.client.patch(
            f"/api/pcp/ordens/{order_id}/producao",
            json={"quantidade": 3, "refugo": 0, "data": "2026-11-20"},
        )

        self.assertEqual(registered.status_code, 200)
        self.assertEqual(registered.json()["status"], "concluida")
        self.assertEqual(
            self.client.get("/api/pcp/pedidos/PED-0001").json()["status"],
            "atendido",
        )
        self.assertEqual(
            self.client.get(f"/api/pcp/ordens/{order_id}").json()["produced"],
            3,
        )
        connection = sqlite3.connect(self.database_path)
        try:
            entries = connection.execute(
                """
                SELECT produced_quantity, scrap_quantity, entry_date
                FROM production_entries
                WHERE production_order_number = ?
                """,
                (order_id,),
            ).fetchall()
        finally:
            connection.close()
        self.assertEqual(entries, [(3, 0, "2026-11-20")])

    def test_create_order_rejects_quantity_below_minimum_lot(self) -> None:
        response = self.client.post(
            "/api/pcp/ordens",
            json={
                "pedido": "PED-0002",
                "produto": "P003",
                "quantidade": 1,
                "inicio": "2026-11-03",
                "fim": "2026-11-10",
            },
        )

        self.assertEqual(response.status_code, 422)

    def test_empty_database_stays_empty_and_can_be_configured(self) -> None:
        database_path = Path(self.temporary_directory.name) / "empty.db"
        with TestClient(create_app(database_path)) as client:
            self.assertEqual(client.get("/api/pcp/produtos").json(), [])
            self.assertEqual(client.get("/api/pcp/estoque").json(), [])
            dashboard = client.get("/api/pcp/dashboard")
            self.assertEqual(dashboard.status_code, 200)
            self.assertIsNone(dashboard.json()["referenceDate"])

            configured = client.put(
                "/api/pcp/configuracao/data-referencia",
                json={"data": "2026-11-26"},
            )
            self.assertEqual(configured.status_code, 200)
            self.assertEqual(
                client.get("/api/pcp/dashboard").json()["referenceDate"],
                "2026-11-26",
            )

    def test_schedule_can_be_reordered_reprogrammed_and_cancelled(self) -> None:
        schedule = self.client.get("/api/pcp/programacao").json()
        ids = [order["id"] for order in schedule["openOrders"]]
        reordered = list(reversed(ids))

        response = self.client.put(
            "/api/pcp/programacao/sequencia",
            json={"ids": reordered},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [order["id"] for order in self.client.get("/api/pcp/programacao").json()["openOrders"]],
            reordered,
        )
        reprogrammed = self.client.patch(
            "/api/pcp/ordens/OP-0006/reprogramar",
            json={
                "inicio": "2026-11-03",
                "fim": "2026-11-20",
                "prioridade": "alta",
                "posicao": 1,
                "motivo": "Ajuste de capacidade",
            },
        )

        self.assertEqual(reprogrammed.status_code, 200)
        self.assertEqual(reprogrammed.json()["position"], 1)
        cancelled = self.client.patch(
            "/api/pcp/ordens/OP-0006/cancelar",
            json={"motivo": "Pedido cancelado pelo cliente"},
        )

        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.json()["status"], "cancelada")

    def test_create_request_persists_new_customer_and_uses_reference_date(self) -> None:
        response = self.client.post(
            "/api/pcp/pedidos",
            json={
                "cliente": "Cooperativa Nova Fronteira",
                "produto": "P003",
                "quantidade": 5,
                "prioridade": "alta",
                "data_entrega": "2026-12-20",
            },
        )

        self.assertEqual(response.status_code, 201)
        created = response.json()
        self.assertEqual(created["id"], "PED-0013")
        self.assertEqual(created["client"], "Cooperativa Nova Fronteira")
        self.assertEqual(created["orderedAt"], "2026-11-03")
        self.assertEqual(created["plannedQuantity"], 6)
        self.assertEqual(created["status"], "pendente")

        fetched = self.client.get("/api/pcp/pedidos/PED-0013")
        self.assertEqual(fetched.status_code, 200)
        self.assertEqual(fetched.json()["client"], "Cooperativa Nova Fronteira")

    def test_create_request_reuses_existing_customer_and_validates_dates(self) -> None:
        invalid = self.client.post(
            "/api/pcp/pedidos",
            json={
                "cliente": "Cooperativa Vale Verde",
                "produto": "P001",
                "quantidade": 2,
                "data_pedido": "2026-11-10",
                "data_entrega": "2026-11-05",
            },
        )
        self.assertEqual(invalid.status_code, 422)

        valid = self.client.post(
            "/api/pcp/pedidos",
            json={
                "cliente": "Cooperativa Vale Verde",
                "produto": "P001",
                "quantidade": 2,
                "data_pedido": "2026-11-10",
                "data_entrega": "2026-11-25",
            },
        )
        self.assertEqual(valid.status_code, 201)
        self.assertEqual(valid.json()["client"], "Cooperativa Vale Verde")
        self.assertEqual(valid.json()["orderedAt"], "2026-11-10")


if __name__ == "__main__":
    unittest.main()
