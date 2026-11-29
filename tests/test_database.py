from __future__ import annotations

import tempfile
import unittest
from contextlib import closing
from importlib.resources import files
from pathlib import Path

from knowledge_orchestrator.repositories.database import Database


class DatabaseTests(unittest.TestCase):
    def test_graph_migration_preserves_existing_note_and_fts_from_version_31(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Database(Path(temporary) / "orchestrator.db")
            root = files("knowledge_orchestrator").joinpath("migrations")
            with closing(database.connect()) as connection:
                connection.execute("CREATE TABLE schema_migrations(version INTEGER PRIMARY KEY, applied_at TEXT)")
                for name in sorted(p.name for p in root.iterdir() if p.name.endswith(".sql")):
                    version = int(name.split("_", 1)[0])
                    if version > 31:
                        break
                    connection.executescript(root.joinpath(name).read_text(encoding="utf-8"))
                    connection.execute("INSERT INTO schema_migrations(version) VALUES (?)", (version,))
                connection.execute(
                    "INSERT INTO captures(capture_id,contract_version,source_type,title,status,sha256,"
                    "original_filename,metadata_json,transcript_content) "
                    "VALUES ('before_graph','1.0','youtube','Conservar','COMPLETED','hash','original.md','{}','fuente')"
                )
                connection.execute(
                    "INSERT INTO notes(note_id,capture_id,vault_path,status,content_hash) "
                    "VALUES (1,'before_graph','vault/nota.md','PUBLISHED','hash-nota')"
                )
                connection.commit()
                before = dict(connection.execute("SELECT * FROM notes WHERE note_id=1").fetchone())
                fts = connection.execute(
                    "SELECT sql FROM sqlite_master WHERE name='note_fragments_fts'"
                ).fetchone()[0]
            database.initialize()
            database.initialize()
            with closing(database.connect()) as connection:
                self.assertEqual(dict(connection.execute("SELECT * FROM notes WHERE note_id=1").fetchone()), before)
                self.assertEqual(connection.execute(
                    "SELECT sql FROM sqlite_master WHERE name='note_fragments_fts'"
                ).fetchone()[0], fts)
                self.assertEqual(connection.execute("SELECT count(*) FROM graph_notes").fetchone()[0], 0)
                self.assertEqual(connection.execute("SELECT max(version) FROM schema_migrations").fetchone()[0], 32)
                self.assertEqual(connection.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_initializes_wal_and_all_phase_one_tables_idempotently(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Database(Path(temporary) / "state" / "orchestrator.db")
            database.initialize()
            database.initialize()
            self.assertEqual(database.journal_mode(), "wal")
            with closing(database.connect()) as connection:
                tables = {
                    row[0]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"
                    )
                }
                self.assertTrue(
                    {
                        "captures", "tasks", "events", "notes", "topics", "profiles", "schema_migrations",
                        "knowledge_claims", "evidence_links", "claim_embeddings", "update_candidates",
                        "note_revisions", "knowledge_claims_fts",
                        "ingestion_incidents",
                        # Memoria de los modelos que rompieron una extracción: sin
                        # ella, la elección automática volvería a proponerlos.
                        "analysis_model_failures",
                        "graph_notes", "graph_concepts", "graph_note_concepts", "graph_relations",
                        "graph_job_context", "graph_writes", "graph_requests", "graph_vector_buckets",
                    }
                    <= tables
                )
                self.assertEqual(
                    connection.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0],
                    32,
                )
                self.assertEqual(connection.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_migrates_existing_phase_one_database_without_losing_capture(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Database(Path(temporary) / "orchestrator.db")
            with closing(database.connect()) as connection:
                connection.execute(
                    "CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT)"
                )
                migration = files("knowledge_orchestrator").joinpath("migrations/001_initial.sql").read_text("utf-8")
                connection.executescript(migration)
                connection.execute("INSERT INTO schema_migrations VALUES (1, '2026-06-22T00:00:00Z')")
                connection.execute(
                    "INSERT INTO captures (capture_id, contract_version, source_type, title, status, "
                    "sha256, original_filename, metadata_json, transcript_content) "
                    "VALUES ('legacy_capture', '1.0', 'youtube', 'Legacy', 'PENDING', 'abc', "
                    "'legacy.md', '{\"plugin_version\":\"0.1.0\"}', 'texto')"
                )
                connection.commit()
            database.initialize()
            with closing(database.connect()) as connection:
                row = connection.execute(
                    "SELECT source_origin, topic_id FROM captures WHERE capture_id = 'legacy_capture'"
                ).fetchone()
                self.assertEqual(row["source_origin"], "PLUGIN_CAPTURE")
                self.assertIsNone(row["topic_id"])
                self.assertEqual(
                    connection.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0],
                    32,
                )


if __name__ == "__main__":
    unittest.main()
