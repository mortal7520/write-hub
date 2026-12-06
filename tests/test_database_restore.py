import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from writehub.kernel.migrations import migrate_database, rollback_database
from writehub.kernel.store import WriteHubStore


class DatabaseRestoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "writing.sqlite"
        self.snap = Path(tmp.name) / "backup.sqlite"

    def test_v2_memory_column_order_survives_upsert(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.executescript("""
                CREATE TABLE writing_memories (
                    mem_id TEXT PRIMARY KEY, slug TEXT UNIQUE NOT NULL, kind TEXT NOT NULL,
                    domain_id TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL, tags_json TEXT NOT NULL,
                    created_at REAL NOT NULL, updated_at REAL NOT NULL
                );
                INSERT INTO writing_memories VALUES ('m1','old','note','global','original','body','[]',12.5,15);
                PRAGMA user_version = 2;
            """)
        store = WriteHubStore(self.db)
        args = dict(kind="note", domain_id="global", title="revised", body="body", trust_tier="verified")
        store.upsert_memory(slug="old", **args)
        store.upsert_memory(slug="new", supersedes_slug="old", **args)
        with closing(sqlite3.connect(self.db)) as db:
            fields = "slug,mem_id,trust_tier,supersedes_slug,superseded_by,created_at,updated_at"
            rows = db.execute(f"SELECT {fields} FROM writing_memories ORDER BY created_at").fetchall()
            self.assertEqual(rows[0][:6], ("old", "m1", "verified", "", "new", 12.5))
            self.assertEqual(rows[1][2:5], ("verified", "old", ""))
            self.assertIsInstance(rows[1][5], float)
            self.assertIsInstance(rows[1][6], float)

    def test_online_restore_with_wal_reader(self):
        with closing(sqlite3.connect(self.snap)) as db:
            db.executescript("CREATE TABLE notes (value); INSERT INTO notes VALUES ('backup'); PRAGMA user_version=2;")
        with closing(sqlite3.connect(self.db)) as writer, closing(sqlite3.connect(self.db)) as reader:
            self.assertEqual(writer.execute("PRAGMA journal_mode=WAL").fetchone()[0], "wal")
            writer.executescript("CREATE TABLE notes (value); INSERT INTO notes VALUES ('current');")
            reader.execute("BEGIN")
            sql = "SELECT value FROM notes ORDER BY rowid"
            self.assertEqual(reader.execute(sql).fetchall(), [("current",)])
            self.assertTrue(Path(str(self.db) + "-wal").exists())
            self.assertEqual(rollback_database(self.db, self.snap)["user_version"], 2)
            self.assertEqual(reader.execute(sql).fetchall(), [("current",)])
            reader.commit()
            self.assertEqual(reader.execute(sql).fetchall(), [("backup",)])
            writer.execute("INSERT INTO notes VALUES ('after restore')")
            writer.commit()
            self.assertEqual(reader.execute(sql).fetchall(), [("backup",), ("after restore",)])
            self.assertEqual(writer.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_same_file_and_hardlink_rejected_before_open(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("CREATE TABLE kept(value)")
        os.link(self.db, self.snap)
        for source in (self.db, self.snap):
            with self.subTest(source=source), self.assertRaises(ValueError):
                rollback_database(self.db, source)
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM kept").fetchone()[0], 0)

    def test_failed_ddl_rolls_back_all_schema_changes(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.executescript("CREATE VIEW writing_memories AS SELECT 1 AS slug, 2 AS mem_id; PRAGMA user_version=2;")
        with self.assertRaises(sqlite3.OperationalError):
            migrate_database(self.db)
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(db.execute("SELECT name FROM sqlite_master").fetchall(), [("writing_memories",)])

    def test_concurrent_migrators_publish_one_pre_upgrade_snapshot(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.executescript("PRAGMA journal_mode=WAL; CREATE TABLE kept(x); INSERT INTO kept VALUES (7); PRAGMA user_version=2;")
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(migrate_database, (self.db, self.db)))
        snapshots = [item["backup_path"] for item in results if item["migrated"]]
        self.assertEqual(len(snapshots), 1)
        with closing(sqlite3.connect(snapshots[0])) as backup:
            self.assertEqual(backup.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(backup.execute("SELECT * FROM kept").fetchall(), [(7,)])
