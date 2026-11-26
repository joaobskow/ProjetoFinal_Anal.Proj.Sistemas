import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from app.database import (
    COLLECTION_KEYS,
    SEED_DIRECTORY,
    SEED_FILES,
    initialize_database,
    read_database,
)


class DatabaseMigrationTests(unittest.TestCase):
    def test_empty_database_stays_empty_without_importing_json(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            database_path = Path(temporary_directory) / "empty.db"

            initialize_database(database_path)
            data = read_database(database_path)

            self.assertEqual(data["pedidos"], [])
            self.assertEqual(data["produtos"], [])
            self.assertEqual(data["ordens"], [])
            self.assertEqual(data["estoque"], [])
            self.assertEqual(data["materiais"], [])
            self.assertEqual(data["estrutura"], [])
            self.assertEqual(data["recursos"], [])
            self.assertEqual(data["configuracao"], {})

            initialize_database(database_path)
            self.assertEqual(read_database(database_path)["produtos"], [])

    def test_legacy_records_are_normalized_and_archived(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            database_path = Path(temporary_directory) / "legacy.db"
            with closing(sqlite3.connect(database_path)) as connection, connection:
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
                    for record in records:
                        connection.execute(
                            """
                            INSERT INTO records (collection, record_key, payload)
                            VALUES (?, ?, ?)
                            """,
                            (
                                collection,
                                str(record[COLLECTION_KEYS[collection]]),
                                json.dumps(record, ensure_ascii=False),
                            ),
                        )

            initialize_database(database_path)
            migrated = read_database(database_path)

            self.assertEqual(len(migrated["pedidos"]), 12)
            self.assertEqual(len(migrated["produtos"]), 12)
            self.assertEqual(len(migrated["ordens"]), 7)
            self.assertEqual(len(migrated["estoque"]), 17)
            self.assertEqual(migrated["configuracao"]["data_referencia"], "2026-11-03")
            with closing(sqlite3.connect(database_path)) as connection, connection:
                tables = {
                    row[0]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"
                    )
                }
                self.assertIn("production_orders", tables)
                self.assertIn("product_components", tables)
                self.assertIn("records_legacy", tables)
                self.assertNotIn("records", tables)
                self.assertEqual(
                    connection.execute("PRAGMA foreign_key_check").fetchall(),
                    [],
                )
                self.assertEqual(
                    connection.execute(
                        "SELECT COUNT(*) FROM schema_migrations WHERE version = 1"
                    ).fetchone()[0],
                    1,
                )

            initialize_database(database_path)
            self.assertEqual(len(read_database(database_path)["ordens"]), 7)


if __name__ == "__main__":
    unittest.main()
