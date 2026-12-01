import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator
from uuid import NAMESPACE_URL, uuid4, uuid5

import psycopg
from psycopg.rows import dict_row

COLLECTION_KEYS = {
    "pedidos": "numero",
    "produtos": "codigo",
    "ordens": "numero",
    "estoque": "material",
    "materiais": "codigo",
    "estrutura": "produto",
    "recursos": "codigo",
    "configuracao": "id",
}

ROOT = Path(__file__).resolve().parents[2]
SEED_DIRECTORY = ROOT / "front-end" / "src" / "data" / "json"
SEED_FILES = {
    "pedidos": "pedidos.json",
    "produtos": "produtos.json",
    "ordens": "ordens_producao.json",
    "estoque": "estoque.json",
    "materiais": "materiais.json",
    "estrutura": "estrutura_produtos.json",
    "recursos": "recursos.json",
    "configuracao": "configuracao.json",
}

SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS schema_migrations (
        version INTEGER PRIMARY KEY,
        applied_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS customers (
        customer_id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS resources (
        code TEXT PRIMARY KEY,
        description TEXT NOT NULL,
        resource_type TEXT NOT NULL,
        daily_capacity_hours NUMERIC NOT NULL,
        status TEXT NOT NULL,
        production_line TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS materials (
        code TEXT PRIMARY KEY,
        description TEXT NOT NULL,
        material_type TEXT NOT NULL,
        unit TEXT NOT NULL,
        lead_time_days INTEGER
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS products (
        code TEXT PRIMARY KEY,
        description TEXT NOT NULL,
        unit TEXT NOT NULL,
        minimum_lot NUMERIC NOT NULL,
        active BOOLEAN NOT NULL,
        production_line TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS product_route_steps (
        product_code TEXT NOT NULL REFERENCES products(code),
        sequence_number INTEGER NOT NULL,
        resource_code TEXT NOT NULL REFERENCES resources(code),
        unit_minutes NUMERIC NOT NULL,
        PRIMARY KEY (product_code, sequence_number)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS product_components (
        product_code TEXT NOT NULL REFERENCES products(code),
        material_code TEXT NOT NULL REFERENCES materials(code),
        quantity NUMERIC NOT NULL,
        loss_percentage NUMERIC,
        PRIMARY KEY (product_code, material_code)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS customer_orders (
        number TEXT PRIMARY KEY,
        customer_id TEXT NOT NULL REFERENCES customers(customer_id),
        product_code TEXT NOT NULL REFERENCES products(code),
        quantity NUMERIC NOT NULL,
        ordered_at TEXT NOT NULL,
        delivery_date TEXT NOT NULL,
        priority TEXT NOT NULL,
        status TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS inventory (
        material_code TEXT PRIMARY KEY REFERENCES materials(code),
        quantity_available NUMERIC NOT NULL,
        quantity_reserved NUMERIC NOT NULL,
        minimum_quantity NUMERIC NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS production_orders (
        number TEXT PRIMARY KEY,
        product_code TEXT NOT NULL REFERENCES products(code),
        customer_order_number TEXT REFERENCES customer_orders(number),
        priority TEXT NOT NULL,
        schedule_sequence INTEGER NOT NULL,
        planned_quantity NUMERIC NOT NULL,
        produced_quantity NUMERIC NOT NULL,
        issued_at TEXT NOT NULL,
        planned_start_date TEXT NOT NULL,
        planned_end_date TEXT NOT NULL,
        completed_at TEXT,
        status TEXT NOT NULL,
        note TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS production_entries (
        entry_id TEXT PRIMARY KEY,
        production_order_number TEXT NOT NULL REFERENCES production_orders(number),
        produced_quantity NUMERIC NOT NULL,
        scrap_quantity NUMERIC NOT NULL,
        entry_date TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS system_configuration (
        setting_key TEXT PRIMARY KEY,
        setting_value TEXT NOT NULL
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_customer_orders_product
    ON customer_orders(product_code)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_production_orders_customer_order
    ON production_orders(customer_order_number)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_production_orders_status_sequence
    ON production_orders(status, schedule_sequence)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_production_entries_order_date
    ON production_entries(production_order_number, entry_date)
    """,
)


def connect(path: Path | None = None) -> sqlite3.Connection | psycopg.Connection:
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError(
            "DATABASE_URL não configurada. Defina a URL de conexão do PostgreSQL Neon."
        )
    return psycopg.connect(database_url, row_factory=dict_row)


def _query(
    connection: sqlite3.Connection | psycopg.Connection,
    statement: str,
) -> str:
    return statement.replace("?", "%s") if isinstance(connection, psycopg.Connection) else statement


@contextmanager
def transaction(path: Path | None = None) -> Iterator[sqlite3.Connection | psycopg.Connection]:
    connection = connect(path)
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def _execute(
    connection: sqlite3.Connection | psycopg.Connection,
    statement: str,
    parameters: tuple[Any, ...] = (),
) -> Any:
    return connection.execute(_query(connection, statement), parameters)


def _rows(
    connection: sqlite3.Connection | psycopg.Connection,
    statement: str,
    parameters: tuple[Any, ...] = (),
) -> list[Any]:
    return _execute(connection, statement, parameters).fetchall()


def _upsert(
    connection: sqlite3.Connection | psycopg.Connection,
    table: str,
    values: dict[str, Any],
    conflict_key: str,
) -> None:
    columns = list(values)
    placeholders = ", ".join("?" for _ in columns)
    updates = ", ".join(
        f"{column} = excluded.{column}" for column in columns if column != conflict_key
    )
    _execute(
        connection,
        f"""
        INSERT INTO {table} ({", ".join(columns)})
        VALUES ({placeholders})
        ON CONFLICT({conflict_key}) DO UPDATE SET {updates}
        """,
        tuple(values[column] for column in columns),
    )


def _number(value: Any) -> Any:
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    return value


def _customer_id(name: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"agropcp:customer:{name.strip()}"))


def _table_exists(
    connection: sqlite3.Connection | psycopg.Connection,
    table: str,
) -> bool:
    if isinstance(connection, sqlite3.Connection):
        row = _execute(
            connection,
            "SELECT 1 AS found FROM sqlite_master WHERE type = 'table' AND name = ?",
            (table,),
        ).fetchone()
        return row is not None
    row = _execute(connection, "SELECT to_regclass(?) AS table_name", (table,)).fetchone()
    return row["table_name"] is not None


def _read_legacy_data(
    connection: sqlite3.Connection | psycopg.Connection,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        collection: []
        for collection in COLLECTION_KEYS
        if collection != "configuracao"
    }
    data["configuracao"] = {}
    for row in _rows(connection, "SELECT collection, payload FROM records"):
        collection = row["collection"]
        record = json.loads(row["payload"])
        if collection == "configuracao":
            data["configuracao"] = record
        elif collection in data:
            data[collection].append(record)
    return data


def _write_product(
    product: dict[str, Any],
    connection: sqlite3.Connection | psycopg.Connection,
) -> None:
    _upsert(
        connection,
        "products",
        {
            "code": product["codigo"],
            "description": product["descricao"],
            "unit": product["unidade_medida"],
            "minimum_lot": product["lote_minimo"],
            "active": bool(product["ativo"]),
            "production_line": product.get("linha_producao"),
        },
        "code",
    )
    _execute(connection, "DELETE FROM product_route_steps WHERE product_code = ?", (product["codigo"],))
    for stage in product.get("roteiro", []):
        _execute(
            connection,
            """
            INSERT INTO product_route_steps
                (product_code, sequence_number, resource_code, unit_minutes)
            VALUES (?, ?, ?, ?)
            """,
            (
                product["codigo"],
                stage["sequencia"],
                stage["recurso"],
                stage["tempo_unitario_min"],
            ),
        )


def _write_initial_data(
    data: dict[str, Any],
    connection: sqlite3.Connection | psycopg.Connection,
) -> None:
    for resource in data["recursos"]:
        write_record("recursos", resource, connection)
    for material in data["materiais"]:
        write_record("materiais", material, connection)
    for product in data["produtos"]:
        _write_product(product, connection)
    for request in data["pedidos"]:
        write_record("pedidos", request, connection)
    for structure in data["estrutura"]:
        write_record("estrutura", structure, connection)
    for stock in data["estoque"]:
        write_record("estoque", stock, connection)
    for order in data["ordens"]:
        write_record("ordens", order, connection)
    write_record(
        "configuracao",
        {**data["configuracao"], "id": "configuracao"},
        connection,
    )


def _validate_initial_data(
    data: dict[str, Any],
    connection: sqlite3.Connection | psycopg.Connection,
) -> None:
    expected_counts = {
        "customers": len({request["cliente"].strip() for request in data["pedidos"]}),
        "customer_orders": len(data["pedidos"]),
        "products": len(data["produtos"]),
        "product_route_steps": sum(
            len(product.get("roteiro", [])) for product in data["produtos"]
        ),
        "product_components": sum(
            len(product["componentes"]) for product in data["estrutura"]
        ),
        "materials": len(data["materiais"]),
        "inventory": len(data["estoque"]),
        "resources": len(data["recursos"]),
        "production_orders": len(data["ordens"]),
        "system_configuration": 1,
    }
    for table, expected in expected_counts.items():
        actual = _execute(
            connection,
            f"SELECT COUNT(*) AS count FROM {table}",
        ).fetchone()["count"]
        if actual != expected:
            raise RuntimeError(
                f"Validação da migração falhou em {table}: "
                f"esperado {expected}, encontrado {actual}."
            )


def initialize_database(
    path: Path | None = None,
) -> None:
    with transaction(path) as connection:
        for statement in SCHEMA:
            connection.execute(statement)

        migration = _execute(
            connection,
            "SELECT 1 AS applied FROM schema_migrations WHERE version = ?",
            (1,),
        ).fetchone()
        if migration:
            return

        has_legacy_records = _table_exists(connection, "records")
        if has_legacy_records:
            count = _execute(connection, "SELECT COUNT(*) AS count FROM records").fetchone()["count"]
            if count:
                data = _read_legacy_data(connection)
                _write_initial_data(data, connection)
                _validate_initial_data(data, connection)

        if has_legacy_records and not _table_exists(connection, "records_legacy"):
            connection.execute("ALTER TABLE records RENAME TO records_legacy")

        _execute(
            connection,
            "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
            (1, datetime.now(timezone.utc).isoformat()),
        )


def write_record(
    collection: str,
    record: dict[str, Any],
    connection: sqlite3.Connection | psycopg.Connection,
) -> None:
    if collection == "recursos":
        _upsert(
            connection,
            "resources",
            {
                "code": record["codigo"],
                "description": record["descricao"],
                "resource_type": record["tipo"],
                "daily_capacity_hours": record["capacidade_horas_dia"],
                "status": record["status"],
                "production_line": record.get("linha_producao"),
            },
            "code",
        )
    elif collection == "materiais":
        _upsert(
            connection,
            "materials",
            {
                "code": record["codigo"],
                "description": record["descricao"],
                "material_type": record["tipo"],
                "unit": record["unidade_medida"],
                "lead_time_days": record.get("prazo_reposicao_dias"),
            },
            "code",
        )
    elif collection == "produtos":
        _write_product(record, connection)
    elif collection == "pedidos":
        customer_name = record["cliente"].strip()
        existing_customer = _execute(
            connection,
            "SELECT customer_id FROM customers WHERE name = ?",
            (customer_name,),
        ).fetchone()
        customer_id = (
            existing_customer["customer_id"]
            if existing_customer
            else _customer_id(customer_name)
        )
        _upsert(
            connection,
            "customers",
            {"customer_id": customer_id, "name": customer_name},
            "customer_id",
        )
        _upsert(
            connection,
            "customer_orders",
            {
                "number": record["numero"],
                "customer_id": customer_id,
                "product_code": record["produto"],
                "quantity": record["quantidade"],
                "ordered_at": record["data_pedido"],
                "delivery_date": record["data_entrega"],
                "priority": record["prioridade"],
                "status": record["status"],
            },
            "number",
        )
    elif collection == "estrutura":
        product_code = record["produto"]
        _execute(
            connection,
            "DELETE FROM product_components WHERE product_code = ?",
            (product_code,),
        )
        for component in record["componentes"]:
            _execute(
                connection,
                """
                INSERT INTO product_components
                    (product_code, material_code, quantity, loss_percentage)
                VALUES (?, ?, ?, ?)
                """,
                (
                    product_code,
                    component["material"],
                    component["quantidade"],
                    component.get("perda_percentual"),
                ),
            )
    elif collection == "estoque":
        _upsert(
            connection,
            "inventory",
            {
                "material_code": record["material"],
                "quantity_available": record["quantidade_disponivel"],
                "quantity_reserved": record["quantidade_reservada"],
                "minimum_quantity": record["estoque_minimo"],
                "updated_at": record["data_atualizacao"],
            },
            "material_code",
        )
    elif collection == "ordens":
        _upsert(
            connection,
            "production_orders",
            {
                "number": record["numero"],
                "product_code": record["produto"],
                "customer_order_number": record.get("pedido"),
                "priority": record["prioridade"],
                "schedule_sequence": record["sequencia_programacao"],
                "planned_quantity": record["quantidade_planejada"],
                "produced_quantity": record["quantidade_produzida"],
                "issued_at": record["data_emissao"],
                "planned_start_date": record["data_inicio_prevista"],
                "planned_end_date": record["data_fim_prevista"],
                "completed_at": record.get("data_conclusao"),
                "status": record["status"],
                "note": record.get("observacao"),
            },
            "number",
        )
    elif collection == "configuracao":
        _upsert(
            connection,
            "system_configuration",
            {
                "setting_key": "data_referencia",
                "setting_value": record["data_referencia"],
            },
            "setting_key",
        )
    else:
        raise ValueError(f"Coleção não suportada: {collection}")


def write_production_entry(
    order_number: str,
    produced_quantity: int,
    scrap_quantity: int,
    entry_date: str,
    connection: sqlite3.Connection | psycopg.Connection,
) -> None:
    _execute(
        connection,
        """
        INSERT INTO production_entries
            (entry_id, production_order_number, produced_quantity, scrap_quantity, entry_date, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            str(uuid4()),
            order_number,
            produced_quantity,
            scrap_quantity,
            entry_date,
            datetime.now(timezone.utc).isoformat(),
        ),
    )


def read_database(path: Path | None = None) -> dict[str, Any]:
    with transaction(path) as connection:
        materials = [
            {
                "codigo": row["code"],
                "descricao": row["description"],
                "tipo": row["material_type"],
                "unidade_medida": row["unit"],
                "prazo_reposicao_dias": row["lead_time_days"],
            }
            for row in _rows(connection, "SELECT * FROM materials ORDER BY code")
        ]
        resources = [
            {
                "codigo": row["code"],
                "descricao": row["description"],
                "tipo": row["resource_type"],
                "capacidade_horas_dia": _number(row["daily_capacity_hours"]),
                "status": row["status"],
                "linha_producao": row["production_line"],
            }
            for row in _rows(connection, "SELECT * FROM resources ORDER BY code")
        ]
        route_steps: dict[str, list[dict[str, Any]]] = {}
        for row in _rows(
            connection,
            "SELECT * FROM product_route_steps ORDER BY product_code, sequence_number",
        ):
            route_steps.setdefault(row["product_code"], []).append(
                {
                    "sequencia": row["sequence_number"],
                    "recurso": row["resource_code"],
                    "tempo_unitario_min": _number(row["unit_minutes"]),
                }
            )
        products = [
            {
                "codigo": row["code"],
                "descricao": row["description"],
                "unidade_medida": row["unit"],
                "lote_minimo": _number(row["minimum_lot"]),
                "ativo": bool(row["active"]),
                "roteiro": route_steps.get(row["code"], []),
                "linha_producao": row["production_line"],
            }
            for row in _rows(connection, "SELECT * FROM products ORDER BY code")
        ]
        requests = [
            {
                "numero": row["number"],
                "cliente": row["customer_name"],
                "produto": row["product_code"],
                "quantidade": _number(row["quantity"]),
                "data_pedido": row["ordered_at"],
                "data_entrega": row["delivery_date"],
                "prioridade": row["priority"],
                "status": row["status"],
            }
            for row in _rows(
                connection,
                """
                SELECT co.*, c.name AS customer_name
                FROM customer_orders co
                JOIN customers c ON c.customer_id = co.customer_id
                ORDER BY co.number
                """,
            )
        ]
        components: dict[str, list[dict[str, Any]]] = {}
        for row in _rows(
            connection,
            "SELECT * FROM product_components ORDER BY product_code, material_code",
        ):
            components.setdefault(row["product_code"], []).append(
                {
                    "material": row["material_code"],
                    "quantidade": _number(row["quantity"]),
                    "perda_percentual": _number(row["loss_percentage"]),
                }
            )
        structure = [
            {"produto": product["codigo"], "componentes": components.get(product["codigo"], [])}
            for product in products
            if product["codigo"] in components
        ]
        inventory = [
            {
                "material": row["material_code"],
                "quantidade_disponivel": _number(row["quantity_available"]),
                "quantidade_reservada": _number(row["quantity_reserved"]),
                "estoque_minimo": _number(row["minimum_quantity"]),
                "data_atualizacao": row["updated_at"],
            }
            for row in _rows(connection, "SELECT * FROM inventory ORDER BY material_code")
        ]
        orders = [
            {
                "numero": row["number"],
                "produto": row["product_code"],
                "pedido": row["customer_order_number"],
                "prioridade": row["priority"],
                "sequencia_programacao": row["schedule_sequence"],
                "quantidade_planejada": _number(row["planned_quantity"]),
                "quantidade_produzida": _number(row["produced_quantity"]),
                "data_emissao": row["issued_at"],
                "data_inicio_prevista": row["planned_start_date"],
                "data_fim_prevista": row["planned_end_date"],
                "data_conclusao": row["completed_at"],
                "status": row["status"],
                "observacao": row["note"],
            }
            for row in _rows(connection, "SELECT * FROM production_orders ORDER BY number")
        ]
        config = _execute(
            connection,
            "SELECT setting_value FROM system_configuration WHERE setting_key = ?",
            ("data_referencia",),
        ).fetchone()

    return {
        "pedidos": requests,
        "produtos": products,
        "ordens": orders,
        "estoque": inventory,
        "materiais": materials,
        "estrutura": structure,
        "recursos": resources,
        "configuracao": (
            {"data_referencia": config["setting_value"]} if config else {}
        ),
    }
