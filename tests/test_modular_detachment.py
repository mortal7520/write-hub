from __future__ import annotations

import ast
import hashlib
import importlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

ALL_40_LEGACY = (
    "contracts",
    "fast_core",
    "polisher",
    "registry",
    "rule_engine",
    "store",
    "sanitize_audit",
    "claim_graph",
    "evidence_lock",
    "dynamic_rubric",
    "stylometry_v2",
    "voice_dna",
    "preference_learner",
    "manuscript_engine",
    "canon_engine",
    "editorial_council",
    "copy_arena",
    "compliance_guard",
    "conversion_engine",
    "degeneration_guard",
    "translationese_guard",
    "revision_guard",
    "span_lock",
    "script_bridge",
    "xray_engine",
    "research_engine",
    "collab_bridge",
    "auditor",
    "blueprints",
    "longform_planner",
    "recipes",
    "deriver",
    "batch_runner",
    "cli",
    "mcp_server",
    "http_server",
    "hooks",
    "hud",
    "tui",
)


class ModularDetachmentTests(unittest.TestCase):
    def test_legacy_imports_and_manifest_discovery(self) -> None:
        import writehub

        self.assertEqual(writehub.__version__, "5.0.0")
        self.assertFalse((_REPO / "writehub" / "plugins.pyz").exists())
        for legacy in ALL_40_LEGACY:
            mod = importlib.import_module(f"writehub.{legacy}")
            self.assertIsNotNone(mod, legacy)
        from writehub.kernel.module_bus import discover_slot_modules, load_modules_manifest

        mods = discover_slot_modules()
        slots = {m.slot for m in mods}
        self.assertEqual(slots, {"plugin", "renderer", "adapter", "surface"})
        manifest = load_modules_manifest(_REPO)
        self.assertEqual(manifest["schema_version"], "writehub-modules/v1")
        self.assertEqual(manifest["generation"], 1)
        expected_cap_slots = {
            "nli_verifier",
            "citation_index",
            "search_crawl",
            "rewrite_llm",
            "council_orchestrator",
            "pdf_typesetter",
            "docx_renderer",
            "visual_card_renderer",
            "wechat_publisher",
            "local_llm_probe",
            "notebooklm_bridge",
            "media_pipeline",
            "draftbox_publisher",
        }
        self.assertEqual(set(manifest["capability_slots"].keys()), expected_cap_slots)
        self.assertTrue(any("used_by" in v for v in manifest["capability_slots"].values()))

    def test_physical_deletion_of_plugins_adapters_renderers_never_crashes_core(self) -> None:
        repo = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "wh_stripped"
            shutil.copytree(repo / "writehub", dst / "writehub")
            shutil.copytree(repo / "packs", dst / "packs")
            shutil.rmtree(dst / "writehub" / "adapters")
            shutil.rmtree(dst / "writehub" / "plugins" / "xray_engine")
            (dst / "writehub" / "plugins" / "canon_engine.py").unlink()
            (dst / "writehub" / "renderers" / "srt_captions.py").unlink()
            code = (
                "import json; from writehub.auditor import run_unified_audit; "
                "from writehub.polisher import polish_text; from writehub.deriver import derive_multi_views; "
                "from writehub.mcp_server import handle_jsonrpc_request; "
                "rep = run_unified_audit('# Title\\n\\nClean factual sentence.', 'tech_security_report'); "
                "pol = polish_text('值得注意的是，测试通过。', domain_id='everyday_writing'); "
                "drv = derive_multi_views('# Title\\n\\nBody.', ['wechat', 'srt']); "
                "det = handle_jsonrpc_request({'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'writehub_canon_check','arguments':{'canon_ir':{'characters':{}},'unit_texts':{}}}}); "
                "det_xray = handle_jsonrpc_request({'jsonrpc':'2.0','id':2,'method':'tools/call','params':{'name':'writehub_xray','arguments':{'text':'Hi','domain_id':'academic_paper'}}}); "
                "det_res = handle_jsonrpc_request({'jsonrpc':'2.0','id':3,'method':'tools/call','params':{'name':'writehub_recon','arguments':{'topic':'test'}}}); "
                "print(json.dumps({'passed': rep.passed, 'pol': pol['invariants_verified'], 'drv': [a.target for a in drv], "
                "'det_status': det['result']['structuredContent']['status'], "
                "'xray_status': det_xray['result']['structuredContent']['status'], "
                "'res_status': det_res['result']['structuredContent']['status']}))"
            )
            out = subprocess.check_output([sys.executable, "-c", code], cwd=str(dst), text=True)
            data = json.loads(out)
            self.assertTrue(data["passed"] and data["pol"])
            self.assertEqual(data["drv"], ["wechat"])
            self.assertEqual(data["det_status"], "module_detached")
            self.assertEqual(data["xray_status"], "module_detached")
            self.assertEqual(data["res_status"], "module_detached")

    def test_spec_vs_status_separation_and_4state_machine(self) -> None:
        from writehub.kernel.module_bus import (
            emit_status_receipt,
            invoke_capability,
            set_module_override,
            swap_slot_provider,
            verify_modules,
        )

        manifest_path = _REPO / "modules.json"
        before_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "wh_home"
            r1 = set_module_override("canon_engine", enabled=False, home_dir=home)
            self.assertTrue(r1["ok"])
            r2 = swap_slot_provider("search_crawl", "noop", home_dir=home)
            self.assertTrue(r2["ok"])
            after_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
            self.assertEqual(before_sha, after_sha)

            override_file = home / "local" / "modules-override.json"
            changelog_file = home / "data" / "status" / "modules-changelog.jsonl"
            self.assertTrue(override_file.is_file())
            self.assertTrue(changelog_file.is_file())
            lines = [json.loads(ln) for ln in changelog_file.read_text("utf-8").splitlines() if ln.strip()]
            self.assertEqual(len(lines), 2)
            self.assertEqual(lines[1]["prev_sha256"], lines[0]["entry_sha256"])

            status = emit_status_receipt(home_dir=home)
            self.assertEqual(status["generation"], status["observed_generation"])
            self.assertTrue((home / "data" / "status" / "module-status.json").is_file())
            states = {m["id"]: m["state"] for m in status["modules"]}
            self.assertIn(states["canon_engine"], ("DETACHED", "SKIPPED"))
            self.assertEqual(states["claim_graph"], "READY")

            ver = verify_modules(home_dir=home)
            self.assertTrue(ver["passed"], ver)

            fb = invoke_capability("nonexistent:cap", {"x": 1}, fallback_fn=lambda: {"fallback": True})
            self.assertTrue(fb["used_fallback"])
            self.assertEqual(fb["result"], {"fallback": True})

        with tempfile.TemporaryDirectory() as tmp2:
            fake_repo = Path(tmp2) / "repo"
            shutil.copytree(_REPO / "writehub", fake_repo / "writehub")
            shutil.copy2(_REPO / "modules.json", fake_repo / "modules.json")
            (fake_repo / "writehub" / "plugins" / "canon_engine.py").unlink()
            broken = verify_modules("canon_engine", repo_dir=fake_repo, home_dir=Path(tmp2) / "h")
            self.assertFalse(broken["passed"])
            self.assertEqual(broken["modules"][0]["state"], "BROKEN")

            (fake_repo / "writehub" / "plugins.pyz").write_bytes(b"zombie")
            tomb = verify_modules(repo_dir=fake_repo, home_dir=Path(tmp2) / "h")
            self.assertFalse(tomb["passed"])
            self.assertTrue(tomb["tombstone_violations"])

    def test_cli_and_mcp_module_commands_and_env_overrides(self) -> None:
        from writehub.cli import main as cli_main
        from writehub.mcp_server import handle_jsonrpc_request

        with tempfile.TemporaryDirectory() as tmp:
            old_home = os.environ.get("WRITEHUB_HOME")
            old_dis = os.environ.get("WRITEHUB_DISABLE_MODULES")
            os.environ["WRITEHUB_HOME"] = tmp
            try:
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = cli_main(["module", "verify", "--json"])
                self.assertEqual(rc, 0)
                self.assertTrue(json.loads(buf.getvalue())["passed"])

                os.environ["WRITEHUB_DISABLE_MODULES"] = "copy_arena"
                det = handle_jsonrpc_request(
                    {
                        "jsonrpc": "2.0",
                        "id": 10,
                        "method": "tools/call",
                        "params": {"name": "writehub_arena", "arguments": {"variants": ["a", "b"]}},
                    }
                )
                self.assertEqual(det["result"]["structuredContent"]["status"], "module_detached")

                os.environ.pop("WRITEHUB_DISABLE_MODULES", None)
                mod_call = handle_jsonrpc_request(
                    {
                        "jsonrpc": "2.0",
                        "id": 11,
                        "method": "tools/call",
                        "params": {"name": "writehub_modules", "arguments": {"action": "status"}},
                    },
                    profile="full",
                )
                self.assertEqual(
                    mod_call["result"]["structuredContent"]["observed_generation"],
                    1,
                )
            finally:
                if old_home is None:
                    os.environ.pop("WRITEHUB_HOME", None)
                else:
                    os.environ["WRITEHUB_HOME"] = old_home
                if old_dis is None:
                    os.environ.pop("WRITEHUB_DISABLE_MODULES", None)
                else:
                    os.environ["WRITEHUB_DISABLE_MODULES"] = old_dis

    def test_4space_pep8_max_400_loc_and_ast_hygiene(self) -> None:
        py_files = sorted((_REPO / "writehub").rglob("*.py"))
        self.assertGreaterEqual(len(py_files), 45)
        for fp in py_files:
            src = fp.read_text(encoding="utf-8")
            lines = src.splitlines()
            self.assertLessEqual(len(lines), 400, f"{fp} has {len(lines)} lines (>400)")
            self.assertNotIn("\u00b7", src, str(fp))
            self.assertNotIn("\u30fb", src, str(fp))
            tree = ast.parse(src, filename=str(fp))
            self.assertIsNotNone(ast.get_docstring(tree), f"{fp} missing module docstring")
            for node in ast.walk(tree):
                if isinstance(node, ast.ExceptHandler):
                    self.assertIsNotNone(node.type, f"{fp}:{node.lineno} bare except:")
                    if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                        self.fail(f"{fp}:{node.lineno} silent except: pass")


if __name__ == "__main__":
    unittest.main()
