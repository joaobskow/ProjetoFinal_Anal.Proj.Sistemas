from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .database import (
    initialize_database,
    read_database,
    transaction,
    write_production_entry,
    write_record,
)
from .domain import build_model, is_open_order


Priority = Literal["alta", "normal", "baixa"]


class RequestCreate(BaseModel):
    cliente: str
    produto: str
    quantidade: int = Field(gt=0)
    prioridade: Priority = "normal"
    data_pedido: date | None = None
    data_entrega: date


class OrderCreate(BaseModel):
    pedido: str | None = None
    produto: str
    quantidade: int = Field(gt=0)
    prioridade: Priority = "normal"
    inicio: date
    fim: date
    observacao: str | None = None


class OrderReschedule(BaseModel):
    inicio: date
    fim: date
    prioridade: Priority
    posicao: int = Field(ge=1)
    motivo: str | None = None


class ProductionRegistration(BaseModel):
    quantidade: int = Field(ge=0)
    refugo: int = Field(ge=0)
    data: date


class SequenceUpdate(BaseModel):
    ids: list[str]


class ReferenceDateUpdate(BaseModel):
    data: date


class CancelOrder(BaseModel):
    motivo: str | None = None


def create_app(
    db_path: Path | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if db_path is not None:
            initialize_database(db_path)
        yield

    app = FastAPI(
        title="AgroPCP API",
        description="API local para planejamento e controle da produção.",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "null",
        ],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def database() -> dict:
        return read_database(db_path)

    def find_record(collection: str, key: str) -> dict:
        data = database()
        key_field = {
            "pedidos": "numero",
            "produtos": "codigo",
            "ordens": "numero",
            "estoque": "material",
            "materiais": "codigo",
            "estrutura": "produto",
            "recursos": "codigo",
        }[collection]
        for record in data[collection]:
            if record[key_field] == key:
                return record
        raise HTTPException(status_code=404, detail=f"Registro '{key}' não encontrado.")

    def model() -> dict:
        return build_model(database())

    def model_record(collection: str, identifier: str) -> dict:
        key = {"pedidos": "id", "produtos": "id", "ordens": "id"}[collection]
        model_collection = {"pedidos": "requests", "produtos": "products", "ordens": "orders"}[collection]
        for record in model()[model_collection]:
            if record[key] == identifier:
                return record
        raise HTTPException(status_code=404, detail=f"Registro '{identifier}' não encontrado.")

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/pcp/dados")
    def get_data() -> dict:
        return database()

    @app.get("/api/pcp/dashboard")
    def get_dashboard() -> dict:
        return model()

    @app.get("/api/pcp/pedidos")
    def get_requests() -> list[dict]:
        return model()["requests"]

    @app.get("/api/pcp/pedidos/{request_id}")
    def get_request(request_id: str) -> dict:
        return model_record("pedidos", request_id)

    @app.post("/api/pcp/pedidos", status_code=201)
    def create_request(body: RequestCreate) -> dict:
        data = database()
        client = body.cliente.strip()
        if not client:
            raise HTTPException(status_code=422, detail="Informe o nome do cliente.")
        product = next(
            (item for item in data["produtos"] if item["codigo"] == body.produto),
            None,
        )
        if product is None or not product["ativo"]:
            raise HTTPException(status_code=422, detail="Produto inexistente ou inativo.")

        reference_date = data["configuracao"].get("data_referencia")
        if body.data_pedido is not None:
            ordered_at = body.data_pedido
        elif reference_date is not None:
            ordered_at = date.fromisoformat(reference_date)
        else:
            raise HTTPException(
                status_code=409,
                detail="Configure a data de referência antes de cadastrar pedidos.",
            )
        if body.data_entrega < ordered_at:
            raise HTTPException(
                status_code=422,
                detail="A data de entrega deve ser igual ou posterior à data do pedido.",
            )

        max_number = max(
            (
                int(request["numero"].removeprefix("PED-"))
                for request in data["pedidos"]
                if request["numero"].startswith("PED-")
                and request["numero"][4:].isdigit()
            ),
            default=0,
        )
        request_record = {
            "numero": f"PED-{max_number + 1:04d}",
            "cliente": client,
            "produto": body.produto,
            "quantidade": body.quantidade,
            "data_pedido": ordered_at.isoformat(),
            "data_entrega": body.data_entrega.isoformat(),
            "prioridade": body.prioridade,
            "status": "pendente",
        }
        with transaction(db_path) as connection:
            write_record("pedidos", request_record, connection)
        return model_record("pedidos", request_record["numero"])

    @app.get("/api/pcp/produtos")
    def get_products() -> list[dict]:
        return model()["products"]

    @app.get("/api/pcp/estoque")
    def get_inventory() -> list[dict]:
        return model()["inventory"]

    @app.get("/api/pcp/recursos")
    def get_resources() -> list[dict]:
        return model()["resources"]

    @app.get("/api/pcp/ordens")
    def get_orders() -> list[dict]:
        return model()["orders"]

    @app.get("/api/pcp/ordens/{order_id}")
    def get_order(order_id: str) -> dict:
        return model_record("ordens", order_id)

    @app.get("/api/pcp/programacao")
    def get_schedule() -> dict:
        data = model()
        return {
            "referenceDate": data["referenceDate"],
            "openOrders": data["openOrders"],
            "finishedOrders": [
                order for order in data["orders"] if order["status"] == "concluida"
            ],
        }

    @app.put("/api/pcp/configuracao/data-referencia")
    def update_reference_date(body: ReferenceDateUpdate) -> dict[str, str]:
        data = {"data_referencia": body.data.isoformat()}
        with transaction(db_path) as connection:
            write_record("configuracao", {**data, "id": "configuracao"}, connection)
        return {"data_referencia": data["data_referencia"]}

    @app.post("/api/pcp/ordens", status_code=201)
    def create_order(body: OrderCreate) -> dict:
        data = database()
        product = next(
            (item for item in data["produtos"] if item["codigo"] == body.produto),
            None,
        )
        if product is None or not product["ativo"]:
            raise HTTPException(status_code=422, detail="Produto inexistente ou inativo.")
        if body.quantidade < product["lote_minimo"]:
            raise HTTPException(
                status_code=422,
                detail=f"A quantidade mínima para este produto é {product['lote_minimo']}.",
            )
        reference_date = data["configuracao"].get("data_referencia")
        if reference_date is None:
            raise HTTPException(
                status_code=409,
                detail="Configure a data de referência antes de criar ordens.",
            )
        issued_at = date.fromisoformat(reference_date)
        if body.inicio < issued_at:
            raise HTTPException(status_code=422, detail="O início não pode ser antes da emissão.")
        if body.fim < body.inicio:
            raise HTTPException(status_code=422, detail="O fim deve ser igual ou posterior ao início.")

        request = None
        if body.pedido:
            request = next(
                (item for item in data["pedidos"] if item["numero"] == body.pedido),
                None,
            )
            if request is None:
                raise HTTPException(status_code=404, detail="Pedido não encontrado.")
            if request["status"] != "pendente" or request["produto"] != body.produto:
                raise HTTPException(
                    status_code=409,
                    detail="O pedido não está pendente ou não corresponde ao produto.",
                )
            if any(
                order.get("pedido") == body.pedido and is_open_order(order)
                for order in data["ordens"]
            ):
                raise HTTPException(status_code=409, detail="O pedido já possui uma ordem aberta.")

        max_number = max(
            (
                int(order["numero"].removeprefix("OP-"))
                for order in data["ordens"]
                if order["numero"].startswith("OP-")
                and order["numero"][3:].isdigit()
            ),
            default=0,
        )
        order = {
            "numero": f"OP-{max_number + 1:04d}",
            "produto": body.produto,
            "pedido": body.pedido,
            "prioridade": body.prioridade,
            "sequencia_programacao": max(
                (item["sequencia_programacao"] for item in data["ordens"]),
                default=0,
            )
            + 1,
            "quantidade_planejada": body.quantidade,
            "quantidade_produzida": 0,
            "data_emissao": issued_at.isoformat(),
            "data_inicio_prevista": body.inicio.isoformat(),
            "data_fim_prevista": body.fim.isoformat(),
            "data_conclusao": None,
            "status": "planejada",
            "observacao": body.observacao or None,
        }
        with transaction(db_path) as connection:
            write_record("ordens", order, connection)
            if request:
                request["status"] = "em_producao"
                write_record("pedidos", request, connection)
        return next(item for item in model()["orders"] if item["id"] == order["numero"])

    @app.patch("/api/pcp/ordens/{order_id}/liberar")
    def release_order(order_id: str) -> dict:
        order = find_record("ordens", order_id)
        if order["status"] != "planejada":
            raise HTTPException(status_code=409, detail="Somente ordens planejadas podem ser liberadas.")
        order["status"] = "liberada"
        with transaction(db_path) as connection:
            write_record("ordens", order, connection)
        return model_record("ordens", order_id)

    @app.patch("/api/pcp/ordens/{order_id}/reprogramar")
    def reschedule_order(order_id: str, body: OrderReschedule) -> dict:
        data = database()
        order = next((item for item in data["ordens"] if item["numero"] == order_id), None)
        if order is None:
            raise HTTPException(status_code=404, detail="Ordem não encontrada.")
        if not is_open_order(order):
            raise HTTPException(status_code=409, detail="Somente ordens abertas podem ser reprogramadas.")
        if body.inicio < date.fromisoformat(order["data_emissao"]):
            raise HTTPException(status_code=422, detail="O início não pode ser antes da emissão.")
        if body.fim < body.inicio:
            raise HTTPException(status_code=422, detail="O fim deve ser igual ou posterior ao início.")

        open_orders = sorted(
            (item for item in data["ordens"] if is_open_order(item)),
            key=lambda item: item["sequencia_programacao"],
        )
        if body.posicao > len(open_orders):
            raise HTTPException(status_code=422, detail="Posição fora do intervalo da programação.")
        open_orders = [item for item in open_orders if item["numero"] != order_id]
        open_orders.insert(body.posicao - 1, order)
        sequence_values = sorted(item["sequencia_programacao"] for item in open_orders)
        order["data_inicio_prevista"] = body.inicio.isoformat()
        order["data_fim_prevista"] = body.fim.isoformat()
        order["prioridade"] = body.prioridade
        if body.motivo and body.motivo.strip():
            note = body.motivo.strip()
            order["observacao"] = (
                f'{order["observacao"]} · {note}' if order.get("observacao") else note
            )
        with transaction(db_path) as connection:
            for item, sequence in zip(open_orders, sequence_values):
                item["sequencia_programacao"] = sequence
                write_record("ordens", item, connection)
        return model_record("ordens", order_id)

    @app.put("/api/pcp/programacao/sequencia")
    def update_sequence(body: SequenceUpdate) -> dict[str, list[str]]:
        data = database()
        open_orders = sorted(
            (item for item in data["ordens"] if is_open_order(item)),
            key=lambda item: item["sequencia_programacao"],
        )
        current_ids = [item["numero"] for item in open_orders]
        if len(body.ids) != len(set(body.ids)) or set(body.ids) != set(current_ids):
            raise HTTPException(
                status_code=422,
                detail="A sequência deve conter cada ordem aberta exatamente uma vez.",
            )
        sequence_values = sorted(item["sequencia_programacao"] for item in open_orders)
        by_id = {item["numero"]: item for item in open_orders}
        with transaction(db_path) as connection:
            for order_id, sequence in zip(body.ids, sequence_values):
                order = by_id[order_id]
                order["sequencia_programacao"] = sequence
                write_record("ordens", order, connection)
        return {"ids": body.ids}

    @app.patch("/api/pcp/ordens/{order_id}/producao")
    def register_production(order_id: str, body: ProductionRegistration) -> dict:
        data = database()
        order = next((item for item in data["ordens"] if item["numero"] == order_id), None)
        if order is None:
            raise HTTPException(status_code=404, detail="Ordem não encontrada.")
        if order["status"] not in {"liberada", "em_producao"}:
            raise HTTPException(
                status_code=409,
                detail="A produção só pode ser registrada em ordens liberadas ou em produção.",
            )
        remaining = order["quantidade_planejada"] - order["quantidade_produzida"]
        if body.quantidade + body.refugo <= 0:
            raise HTTPException(status_code=422, detail="Informe produção ou refugo.")
        if body.quantidade + body.refugo > remaining:
            raise HTTPException(status_code=422, detail="Quantidade maior que o saldo da ordem.")
        if body.data < date.fromisoformat(order["data_emissao"]):
            raise HTTPException(status_code=422, detail="Data anterior à emissão da ordem.")

        order["quantidade_produzida"] += body.quantidade
        done = order["quantidade_produzida"] + body.refugo >= order["quantidade_planejada"]
        order["status"] = "concluida" if done else "em_producao"
        order["data_conclusao"] = body.data.isoformat() if done else None
        if body.refugo:
            note = f'{body.refugo} un refugada(s) em {body.data.strftime("%d/%m/%Y")}'
            order["observacao"] = (
                f'{order["observacao"]} · {note}' if order.get("observacao") else note
            )

        request = next(
            (
                item
                for item in data["pedidos"]
                if item["numero"] == order.get("pedido")
            ),
            None,
        )
        other_open = any(
            item.get("pedido") == order.get("pedido")
            and item["numero"] != order_id
            and is_open_order(item)
            for item in data["ordens"]
        )
        with transaction(db_path) as connection:
            write_record("ordens", order, connection)
            write_production_entry(
                order_id,
                body.quantidade,
                body.refugo,
                body.data.isoformat(),
                connection,
            )
            if done and request and not other_open:
                request["status"] = "atendido"
                write_record("pedidos", request, connection)
        return model_record("ordens", order_id)

    @app.patch("/api/pcp/ordens/{order_id}/cancelar")
    def cancel_order(order_id: str, body: CancelOrder) -> dict:
        data = database()
        order = next((item for item in data["ordens"] if item["numero"] == order_id), None)
        if order is None:
            raise HTTPException(status_code=404, detail="Ordem não encontrada.")
        if not is_open_order(order):
            raise HTTPException(status_code=409, detail="Somente ordens abertas podem ser canceladas.")
        order["status"] = "cancelada"
        note = body.motivo.strip() if body.motivo and body.motivo.strip() else "Ordem cancelada"
        order["observacao"] = (
            f'{order["observacao"]} · {note}' if order.get("observacao") else note
        )
        request = next(
            (
                item
                for item in data["pedidos"]
                if item["numero"] == order.get("pedido")
            ),
            None,
        )
        still_linked = any(
            item.get("pedido") == order.get("pedido")
            and item["numero"] != order_id
            and is_open_order(item)
            for item in data["ordens"]
        )
        with transaction(db_path) as connection:
            write_record("ordens", order, connection)
            if request and request["status"] == "em_producao" and not still_linked:
                request["status"] = "pendente"
                write_record("pedidos", request, connection)
        return model_record("ordens", order_id)

    return app


app = create_app()
