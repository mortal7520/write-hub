"""Tests for Task 2 Governance Spine: arch_linter, migrations, telemetry, and inspector."""

from __future__ import annotations

import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path


class GovernanceSpineTests(unittest.TestCase):
    def test_arch_linter_passes_repo_and_catches_violations(self) -> None:
        from writehub.kernel.arch_linter import audit_architecture, verify_table_ownership

        rep = audit_architecture(strict=True)
        self.assertTrue(rep["passed"], rep["violations"])
        self.assertLessEqual(rep["max_file_lines"], 400)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "writehub" / "kernel").mkdir(parents=True)
            (root / "writehub" / "plugins").mkdir(parents=True)
            (root / "modules.json").write_text(
                json.dumps(
                    {
                        "schema_version": "writehub-modules/v1",
                        "generation": 1,
                        "tombstones": [{"id": "tb1", "kind": "forbidden_path", "path": "writehub/plugins.pyz"}],
                        "capability_slots": {},
                        "modules": [
                            {
                                "id": "bad_plug",
                                "slot": "plugin",
                                "entrypoint": "writehub/plugins/bad_plug.py",
                                "import_path": "writehub.plugins.bad_plug",
                                "required_paths": ["writehub/plugins/bad_plug.py"],
                                "upstream": {"name": "bad", "version": "1.0", "license": "GPL-3.0-only"},
                                "contracts": {"owned_tables": [], "read_grants": []},
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (root / "writehub" / "plugins.pyz").write_bytes(b"zombie")
            big_pad = "\n" * 405
            (root / "writehub" / "plugins" / "bad_plug.py").write_text(
                '"""Bad."""\nimport importlib\nMODULE_MANIFEST = {"id":"bad_plug","slot":"plugin","version":"4.0.0","capabilities":[],"fallback":"none"}\n'
                'def f():\n    try:\n        return importlib.import_module("writehub.adapters.wsc_bridge")\n    except Exception:\n        pass\n'
                + big_pad,
                encoding="utf-8",
            )
            bad = audit_architecture(root, strict=True)
            self.assertFalse(bad["passed"])
            codes = {v["code"] for v in bad["violations"]}
            self.assertIn("cross-slot-import", codes)
            self.assertIn("silent-bare-except", codes)
            self.assertIn("file-exceeds-loc-cap", codes)
            self.assertIn("tombstone-violation", codes)
            self.assertIn("forbidden-license", codes)

        auth_res = verify_table_ownership(
            owned_tables=(),
            read_grants=("writing_memories",),
            sql_statements=("INSERT INTO writing_memories VALUES ('unauthorized');",),
        )
        self.assertFalse(auth_res["passed"])

    def test_sqlite_atomic_backup_migration_and_rollback(self) -> None:
        from contextlib import closing
        from writehub.kernel.migrations import migrate_database, rollback_database

        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "wh.sqlite"
            bak = Path(tmp) / "backups"
            with closing(sqlite3.connect(db)) as c:
                c.execute("CREATE TABLE writing_memories (slug TEXT PRIMARY KEY);")
                c.execute("INSERT INTO writing_memories VALUES ('v2_item');")
                c.execute("PRAGMA user_version = 2;")
                c.commit()
            res = migrate_database(db, backup_dir=bak, target_version=4)
            self.assertTrue(res["ok"] and Path(res["backup_path"]).is_file())
            with closing(sqlite3.connect(db)) as c:
                ver = c.execute("PRAGMA user_version;").fetchone()[0]
                self.assertEqual(ver, 4)
                tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()}
                self.assertTrue({"verified_citations", "pua_checkpoints", "telemetry_events"}.issubset(tables))
                c.execute("DELETE FROM writing_memories;")
                c.commit()
            rb = rollback_database(db, Path(res["backup_path"]))
            self.assertTrue(rb["ok"])
            with closing(sqlite3.connect(db)) as c:
                rows = c.execute("SELECT slug FROM writing_memories").fetchall()
                self.assertEqual(rows[0][0], "v2_item")

    def test_telemetry_and_inspector_cli_surfaces(self) -> None:
        from writehub.cli import main as cli_main
        from writehub.kernel.telemetry import TelemetryLedger
        from writehub.surfaces.inspector import build_review_pack, check_upgrade_readiness, profile_pipeline

        with tempfile.TemporaryDirectory() as tmp:
            tdb = Path(tmp) / "tel.sqlite"
            led = TelemetryLedger(db_path=tdb)
            led.record_event("audit", "tech_security_report", latency_ms=1.25, findings_count=2)
            led.record_rule_override("ai-slop-seamless", domain_id="tech_security_report", reason="intentional_quote")
            hot = led.summarize_hotspots()
            self.assertEqual(hot["events_count"], 1)
            self.assertIn("ai-slop-seamless", hot["override_counts"])

        prof = profile_pipeline("# Title\n\nMeasured 12ms latency across 10 runs.", iterations=5)
        self.assertTrue(prof["ok"])
        self.assertIn("stages_ms", prof)

        rpack = build_review_pack()
        self.assertTrue(rpack["ok"])
        self.assertEqual(len(rpack["receipt_sha256"]), 64)

        upg = check_upgrade_readiness()
        self.assertTrue(upg["ok"])

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(["arch-audit", "--strict", "--json"])
        self.assertEqual(rc, 0)
        self.assertTrue(json.loads(buf.getvalue())["passed"])


if __name__ == "__main__":
    unittest.main()
