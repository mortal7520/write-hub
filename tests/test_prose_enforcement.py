"""Executable enforcement tests replacing prose rules from AGENTS.md, SPEC.md, DESIGN.md, SECURITY.md, and CONTRIBUTING.md."""

from __future__ import annotations

import json
import re
import socket
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from writehub.kernel._cap_handlers import CAPABILITY_HANDLERS
from writehub.kernel.arch_linter import audit_architecture
from writehub.kernel.contracts import DEFAULT_HOST, DEFAULT_PORT
from writehub.kernel.module_bus import load_modules_manifest, verify_modules
from writehub.kernel.polisher_core import polish_text
from writehub.kernel.registry import list_domains
from writehub.kernel.rule_engine import lint_text
from writehub.surfaces._mcp_prompts import list_mcp_prompts
from writehub.surfaces._mcp_schemas import list_mcp_tools
from writehub.surfaces.auditor import run_unified_audit
from writehub.surfaces.deriver import derive_multi_views
from writehub.surfaces.recipes import list_recipes

REPO = Path(__file__).resolve().parent.parent


class ProseEnforcementTests(unittest.TestCase):
    def test_repo_passes_expanded_arch_linter(self) -> None:
        res = audit_architecture(REPO, strict=True)
        self.assertTrue(res["passed"], f"arch_linter violations: {res['violations']}")

    def test_surface_budgets_and_security_defaults(self) -> None:
        domains = list_domains()
        self.assertEqual(len(domains), 32)
        self.assertEqual(len({d.family for d in domains}), 7)
        self.assertEqual(len(list_recipes()), 40)
        self.assertEqual(len(list_mcp_tools("core")), 13)
        self.assertEqual(len(list_mcp_tools("studio")), 23)
        self.assertEqual(len(list_mcp_tools("full")), 37)
        self.assertEqual(len(list_mcp_prompts()), 40)
        mf = load_modules_manifest(REPO)
        self.assertGreaterEqual(len(mf["capability_slots"]), 9)
        self.assertIn("wechat_publisher", mf["capability_slots"])
        self.assertEqual(DEFAULT_HOST, "127.0.0.1")
        self.assertEqual(DEFAULT_PORT, 5292)
        all_targets = [
            "wechat", "xhs", "xhs_svg", "docx", "typst_pdf", "short_video", "srt",
            "slides", "academic_abstract", "rebuttal_matrix", "ecommerce", "overseas_en",
            "tech_security", "general_prose",
        ]
        arts = derive_multi_views("# Title\n\nBody paragraph with concrete metric 42ms.", all_targets)
        self.assertEqual(len(arts), 14)

    def test_core_lint_audit_polish_make_zero_network_calls(self) -> None:
        def _forbid(*_args, **_kwargs):
            raise AssertionError("Core offline operations must never open sockets")

        with mock.patch.object(socket, "create_connection", side_effect=_forbid):
            lint_text("测试吞吐提升至 1200 req/s。", "tech_security_report")
            polish_text("值得注意的是，测试通过。", domain_id="everyday_writing")
            run_unified_audit("测试吞吐提升至 1200 req/s。", "tech_security_report")

    def test_arch_linter_catches_prose_converted_violations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "writehub" / "kernel").mkdir(parents=True)
            (root / "writehub" / "plugins").mkdir(parents=True)
            (root / "public").mkdir(parents=True)
            bad_lic = "G" + "PL-3.0"
            (root / "pyproject.toml").write_text(f'dependencies = ["requests>=2"]\nlicense = "{bad_lic}"\n', encoding="utf-8")
            (root / "modules.json").write_text(
                json.dumps({
                    "capability_slots": {"nli_verifier": {}},
                    "modules": [{
                        "id": "bad_plug",
                        "entrypoint": "writehub/plugins/bad_plug.py",
                        "uses_slots": ["nonexistent_slot"],
                        "upstream": {"license": "MIT"},
                    }],
                }),
                encoding="utf-8",
            )
            (root / "writehub" / "kernel" / "a.py").write_text('"""A."""\nimport requests\nfrom writehub.kernel import b\n', encoding="utf-8")
            (root / "writehub" / "kernel" / "b.py").write_text('"""B."""\nfrom writehub.kernel import a\n', encoding="utf-8")
            (root / "writehub" / "plugins" / "bad_plug.py").write_text(
                '"""No manifest."""\nfrom writehub.kernel.polisher_core import _backtick_pairs\nX = _backtick_pairs\n',
                encoding="utf-8",
            )
            (root / "public" / "index.html").write_text(
                '<html style="color:red"><script src="https://cdn.example.com/x.js"></script><p>a\u00b7b</p></html>',
                encoding="utf-8",
            )
            (root / "public" / "styles.css").write_text(
                "body { background: linear-gradient(90deg, purple, #8000ff); }",
                encoding="utf-8",
            )
            res = audit_architecture(root, strict=True)
            codes = {v["code"] for v in res["violations"]}
            for expected in (
                "third-party-import",
                "non-empty-runtime-deps",
                "forbidden-license",
                "circular-import",
                "invalid-slot-reference",
                "missing-module-manifest",
                "private-cross-layer-import",
                "forbidden-middle-dot",
                "public-external-cdn",
                "public-inline-style",
                "public-purple-gradient",
                "public-missing-landmark",
                "public-missing-focus-visible",
                "public-missing-dark-theme",
                "public-missing-broadsheet-token",
            ):
                self.assertIn(expected, codes, f"Expected violation '{expected}' in {codes}")

    def test_sync_clients_and_llms_txt_have_no_stale_counts(self) -> None:
        sync_src = (REPO / "scripts" / "sync_clients.py").read_text(encoding="utf-8")
        for stale in ("33 detachable", "17 plugins", "writehub/plugins.pyz", "size_half_passed"):
            self.assertNotIn(stale, sync_src, f"Stale prose '{stale}' in scripts/sync_clients.py")
        llms_src = (REPO / "public" / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("WriteHub", llms_src)
        self.assertNotIn("33 detachable", llms_src)
        self.assertNotIn("plugins.pyz", llms_src)

    def test_readme_local_markdown_links_resolve(self) -> None:
        link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
        for fname in ("README.md", "README.zh-CN.md"):
            fp = REPO / fname
            if not fp.is_file():
                continue
            for m in link_re.finditer(fp.read_text(encoding="utf-8")):
                href = m.group(1).strip()
                if href.startswith(("http://", "https://", "#", "mailto:")):
                    continue
                target = (fp.parent / href.split("#", 1)[0]).resolve()
                self.assertTrue(target.exists(), f"Broken local link in {fname}: {href}")

    def test_ablation_failure_modes_and_agent_prose_budget(self) -> None:
        # Enforce minimal root AGENTS.md budget (empirically validated Condition C)
        agents_bytes = (REPO / "AGENTS.md").stat().st_size
        self.assertLessEqual(agents_bytes, 512, f"AGENTS.md grew to {agents_bytes} B > 512 B budget")
        for pruned in ("ARCHITECTURE.md", "DESIGN.md", "SPEC.md", "CONTRIBUTING.md", "docs/superpowers"):
            self.assertFalse((REPO / pruned).exists(), f"Pruned agent doc returned: {pruned}")
        # Capability-to-manifest symmetry (eliminates contract drift caught in 7/9 ablation runs)
        mf = load_modules_manifest(REPO)
        declared_caps = {cap for m in mf["modules"] for cap in (m.get("capabilities") or ())}
        self.assertTrue(declared_caps.issubset(set(CAPABILITY_HANDLERS.keys())))
        # Dynamic verify_modules passes under detachment without hardcoded counts (5/9 ablation runs)
        with mock.patch.dict("os.environ", {"WRITEHUB_DISABLE_MODULES": "vitality_guard"}):
            vm = verify_modules()
            self.assertTrue(vm["passed"], vm)
            self.assertEqual(vm["checked_count"], len(mf["modules"]))


if __name__ == "__main__":
    unittest.main()
