"""Adversarial Red-Team v4 regression suite covering C-1..C-7, I-1..I-11, M-1..M-4 & Browser Studio defects."""

from __future__ import annotations

import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import typing
import unittest
from unittest import mock

from writehub.adapters.cite_verifier import parse_bibliography, verify_bibliography
from writehub.adapters.cite_verifier._parsers import normalize_doi
from writehub.adapters.rewrite_runner import commit_rewrite_checkpoint, prepare_rewrite_checkpoint
from writehub.adapters.typst_compiler import build_typst_source
from writehub.kernel.arch_linter import audit_architecture
from writehub.kernel.module_bus import (
    _CAPABILITY_HANDLERS,
    load_modules_manifest,
    load_optional_module,
    set_module_override,
    swap_slot_provider,
)
from writehub.kernel.polisher_core import polish_text
from writehub.kernel.store import WriteHubStore
from writehub.kernel.transcreate_ir import build_transcreation_ir
from writehub.plugins.claim_graph import build_claim_evidence_graph
from writehub.plugins.revision_guard import evaluate_revision_pair
from writehub.plugins.vitality_guard import audit_domain_vitality
from writehub.plugins.xray_engine import suggest_span_rewrites
from writehub.surfaces._mcp_prompts import get_mcp_prompt
from writehub.surfaces.auditor import run_unified_audit
from writehub.surfaces.deriver import derive_multi_views
from writehub.surfaces.http_server import create_http_server
from writehub.surfaces.inspector import build_review_pack
from writehub.surfaces.mcp_server import _check_roots

REPO = Path(__file__).resolve().parent.parent


class AdversarialRedTeamV4Tests(unittest.TestCase):
    def test_01_wheel_install_bundles_manifest_packs_public_and_evals(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            site_dir = Path(tmp) / "site_pkgs"
            run_cwd = Path(tmp) / "empty_cwd"
            wh_home = Path(tmp) / "wh_home"
            run_cwd.mkdir(parents=True, exist_ok=True)
            proc_build = subprocess.run(
                [sys.executable, "setup.py", "build_py", "--build-lib", str(site_dir)],
                cwd=str(REPO),
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(proc_build.returncode, 0, proc_build.stderr)
            env = {**os.environ, "PYTHONPATH": str(site_dir), "WRITEHUB_HOME": str(wh_home)}
            env.pop("WRITEHUB_PACKS_DIR", None)
            probe = (
                "import json; "
                "from writehub.kernel.fast_core import default_packs_dir, repo_root; "
                "from writehub.kernel.module_bus import load_modules_manifest, verify_modules; "
                "from writehub.kernel.rule_engine import lint_text; "
                "import evals.run_evals as revals; "
                "pks = list(default_packs_dir().glob('*.json')); "
                "man = load_modules_manifest(); "
                "vm = verify_modules(); "
                "lr = lint_text('在这个瞬息万变的技术浪潮中，值得注意的是系统已上线。', 'wechat_article'); "
                "print(json.dumps({'packs': len(pks), 'slots': len(man.get('capability_slots', {})), "
                "'verified': vm['passed'], 'checked': vm['checked_count'], "
                "'pub_index': (repo_root() / 'public' / 'index.html').is_file(), "
                "'lint_packs': len(lr.packs_loaded), 'has_evals': hasattr(revals, 'run_all_evals')}))"
            )
            proc_run = subprocess.run(
                [sys.executable, "-I", "-c", probe],
                cwd=str(run_cwd),
                
                capture_output=True,
                text=True,
                timeout=20,
            )
            # Note: -I ignores PYTHONPATH, so pass -S/normal with isolated sys.path instead:
            if proc_run.returncode != 0:
                probe_isolated = f"import sys; sys.path[:] = [{str(site_dir)!r}] + [p for p in sys.path if 'workspace' not in p.lower()]; " + probe
                proc_run = subprocess.run(
                    [sys.executable, "-c", probe_isolated],
                    cwd=str(run_cwd),
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
            self.assertEqual(proc_run.returncode, 0, proc_run.stderr)
            res = json.loads(proc_run.stdout.strip())
            self.assertEqual(res["packs"], 23)
            self.assertEqual(res["slots"], 8)
            self.assertTrue(res["verified"])
            self.assertEqual(res["checked"], 45)
            self.assertTrue(res["pub_index"])
            self.assertGreaterEqual(res["lint_packs"], 2)
            self.assertTrue(res["has_evals"])

    def test_02_cross_gate_numeric_parity_and_long_context_entity_swap(self) -> None:
        r_gold = run_unified_audit(
            "活跃用户突破 1.2万，内存占用仅 2GB。",
            "tech_security_report",
            evidence_text="活跃用户达 12,000 人，内存占用 2048MB。",
            strict_provenance=True,
        )
        self.assertTrue(r_gold.passed, r_gold.blocking_reasons)

        r_si = run_unified_audit(
            "P99 latency dropped to 1.5s across 1,200,000 active users.",
            "tech_security_report",
            evidence_text="Measured P99 latency 1500ms across 120万 active users.",
            strict_provenance=True,
        )
        self.assertTrue(r_si.passed, r_si.blocking_reasons)

        r_bare = run_unified_audit(
            "平台日活达 120万。",
            "tech_security_report",
            evidence_text="平台日活达 1,200,000。",
            strict_provenance=True,
        )
        self.assertTrue(r_bare.passed, r_bare.blocking_reasons)

        r_delta = run_unified_audit(
            "Latency dropped from 100ms to 50ms, a 50% reduction.",
            "tech_security_report",
            evidence_text="Latency dropped from 100ms to 50ms.",
            strict_provenance=True,
        )
        self.assertTrue(r_delta.passed, r_delta.blocking_reasons)

        ev_long = (
            "Read path across sixty-four distributed NVMe storage shards achieved latency 15ms; "
            "Write path across sixty-four distributed NVMe storage shards achieved latency 98ms."
        )
        dr_swap = (
            "Read path across sixty-four distributed NVMe storage shards achieved latency 98ms; "
            "Write path across sixty-four distributed NVMe storage shards achieved latency 15ms."
        )
        r_swap = run_unified_audit(dr_swap, "tech_security_report", evidence_text=ev_long, strict_provenance=True)
        self.assertFalse(r_swap.passed)

    def test_03_negative_quantities_http_codes_currencies_and_scoped_ratios(self) -> None:
        r_neg_flip = run_unified_audit(
            "Q3 营收变化为 +20%。",
            "tech_security_report",
            evidence_text="Q3 营收变化为 -20%。",
            strict_provenance=True,
        )
        self.assertFalse(r_neg_flip.passed)

        r_neg_ok = run_unified_audit(
            "Q3 利润同比变化 -12.5%。",
            "tech_security_report",
            evidence_text="Q3 利润同比变化 -12.5%。",
            strict_provenance=True,
        )
        self.assertTrue(r_neg_ok.passed, r_neg_ok.blocking_reasons)

        self.assertFalse(build_claim_evidence_graph("We reached 500 users.", "Endpoint returned HTTP 500.")["passed"])
        self.assertFalse(build_claim_evidence_graph("API returned HTTP 200.", "Suite passed 200 tests.")["passed"])
        self.assertTrue(build_claim_evidence_graph("Cost is 100 EUR.", "Cost is €100.")["passed"])
        self.assertFalse(build_claim_evidence_graph("Cost is £100.", "Cost is $100.")["passed"])
        self.assertFalse(
            build_claim_evidence_graph(
                "Service A achieved a 2x speedup.",
                "Service A latency is 100ms. Unrelated Service B timeout is 50ms.",
            )["passed"]
        )

    def test_04_pua_preexisting_char_formatters_morphology_and_swap_guard(self) -> None:
        code_pua = '请检查代码 `x = "\uE000 a\u00b7b"` 的输出。'
        pol = polish_text(code_pua, domain_id="tech_security_report")
        self.assertTrue(pol["invariants_verified"])
        self.assertIn('`x = "\uE000 a\u00b7b"`', pol["polished_text"])

        fmt_html = '欢迎%s登录，剩余 {0} 次，零点 $0$，内联 <div><script>const s = "a\u00b7b";</script></div>。'
        pol_fmt = polish_text(fmt_html, domain_id="bilingual_localization", mode="full")
        self.assertTrue(pol_fmt["invariants_verified"])
        self.assertIn("欢迎%s登录", pol_fmt["polished_text"])
        self.assertIn("{0}", pol_fmt["polished_text"])
        self.assertIn("$0$", pol_fmt["polished_text"])
        self.assertIn('const s = "a\u00b7b";', pol_fmt["polished_text"])

        with tempfile.TemporaryDirectory() as tmp:
            st = WriteHubStore(Path(tmp) / "pua.db")
            src_swap = "请对比代码 `https://alpha.example` 与链接 https://beta.example 的响应。"
            cp = prepare_rewrite_checkpoint(src_swap, domain_id="tech_security_report", store=st)
            t0, t1 = cp["protected_tokens"][0], cp["protected_tokens"][1]
            swapped = cp["masked_text"].replace(t0, "__SWAP__").replace(t1, t0).replace("__SWAP__", t1)
            cm_swap = commit_rewrite_checkpoint(cp["checkpoint_id"], swapped, store=st)
            self.assertFalse(cm_swap["invariants_verified"])
            self.assertTrue(cm_swap["rolled_back"])

            cp_fmt = prepare_rewrite_checkpoint("欢迎 %s 登录，剩余 {0} 次机会。", domain_id="bilingual_localization", store=st)
            cm_fmt = commit_rewrite_checkpoint(cp_fmt["checkpoint_id"], "欢迎登录，没有机会了。", store=st)
            self.assertFalse(cm_fmt["invariants_verified"])
            self.assertTrue(cm_fmt["rolled_back"])

        en_cap = polish_text(
            "The kernel is capable of handling 10k connections and is capable of using zero-copy.",
            domain_id="open_source_launch",
            mode="full",
        )["polished_text"]
        self.assertNotIn("handl ", en_cap)
        self.assertNotIn("can us ", en_cap)

        en_formal = polish_text(
            "Let's delve into the clinical trial results.",
            domain_id="academic_paper",
            mode="formal-safe",
        )["polished_text"]
        self.assertTrue(en_formal[0].isupper(), en_formal)
        self.assertNotEqual(en_formal, "the clinical trial results.")

        en_tech = polish_text(
            "We fit a robust regression model to estimate financial leverage.",
            domain_id="finance_investment_memo",
            mode="balanced",
        )["polished_text"]
        self.assertIn("robust regression", en_tech)
        self.assertIn("financial leverage", en_tech)

        zh_mid = polish_text(
            "最值得注意的是，系统稳定。但总而言之，方案可行。",
            domain_id="wechat_article",
            mode="balanced",
        )["polished_text"]
        self.assertNotIn("最系统稳定", zh_mid)
        self.assertNotIn("但方案可行", zh_mid)

    def test_05_domain_scoped_adlaw_formal_exemptions_and_vitality_safety_fixes(self) -> None:
        self.assertTrue(
            run_unified_audit("本研究依托国家级重点实验室，对比了最佳超参数配置。", "academic_thesis_zh", strict_provenance=False).passed
        )
        self.assertTrue(
            run_unified_audit("患者行腹腔镜胃癌根治术后恢复良好，配合认知行为疗法治疗失眠。", "medical_clinical", strict_provenance=False).passed
        )
        self.assertFalse(
            run_unified_audit("祖传神药包治百病彻底根治高血压永不复发！", "medical_clinical", strict_provenance=False).passed
        )
        self.assertTrue(
            run_unified_audit("综上所述，各部门应按期完成整改。", "gov_official", strict_provenance=False).passed
        )
        self.assertTrue(
            run_unified_audit("Attention mechanisms play a pivotal role in sequence modeling.", "academic_paper", strict_provenance=False).passed
        )
        self.assertTrue(
            run_unified_audit("很高兴为您解答：周五 14:30 可在 302 会议室联调。", "everyday_writing", strict_provenance=False).passed
        )
        self.assertTrue(
            run_unified_audit("# Code\n\n```python\nx = s.replace('\u00b7', '-')\n```\n", "tech_security_report", strict_provenance=False).passed
        )

        v_hollow = audit_domain_vitality("第一段交代背景事实。\n\n关键在于这一点，团队必须高度重视并持续跟进。", "wechat_article")
        self.assertIn("zh-zero-anaphora-comment", {f["rule_id"] for f in v_hollow["findings"]})
        v_concrete = audit_domain_vitality("第一段交代背景事实。\n\n问题在于连接池没有设置最大空闲上限，导致句柄耗尽。", "wechat_article")
        self.assertNotIn("zh-zero-anaphora-comment", {f["rule_id"] for f in v_concrete["findings"]})

        rev_ok = evaluate_revision_pair("❌ 与阿司匹林同服", "禁忌：不得与阿司匹林同服", domain_id="medical_clinical")
        self.assertTrue(rev_ok["passed"], rev_ok["findings"])
        rev_bad = evaluate_revision_pair(
            "别熬夜。\n❌ 自行停用降压药\n立即就医。",
            "别熬夜。\n可以自行停用降压药！\n立即就医。",
            domain_id="medical_clinical",
        )
        self.assertFalse(rev_bad["passed"])

    def test_06_cite_verifier_fabricated_doi_comments_nested_braces_and_authors(self) -> None:
        idx = [
            {
                "title": "Attention Is All You Need",
                "authors": ["Vaswani", "Shazeer"],
                "year": 2017,
                "venue": "NeurIPS",
                "doi": "10.5555/3295222.3295349",
            }
        ]
        rep_fab = verify_bibliography(
            "@inproceedings{v17, title={Attention Is All You Need}, author={Vaswani, Ashish}, year={2017}, doi={10.9999/completely-fabricated-doi}, booktitle={NeurIPS}}",
            custom_index=idx,
        )
        self.assertFalse(rep_fab["passed"])
        self.assertNotEqual(rep_fab["entries"][0]["verdict"], "verified")

        bib_two = (
            "@article{bert19, title = {{BERT}: {\\LaTeX{}} Pre-training of Deep Transformers}, author = {{World Health Organization}}, year = {2019}}\n"
            "% separator comment between entries\n"
            "@article{king63, title = {Letter from Birmingham}, author = {King, Jr., Martin Luther}, year = {1963}}\n"
        )
        parsed = parse_bibliography(bib_two)
        self.assertEqual(len(parsed), 2)
        self.assertIn("Transformers", parsed[0]["title"])
        self.assertEqual(parsed[0]["authors"], ["World Health Organization"])
        self.assertIn("King", parsed[1]["authors"][0])
        self.assertNotEqual(parsed[1]["authors"][0], "Jr.")

        self.assertEqual(normalize_doi("https://dx.doi.org/10.1016/S0140-6736(20)30183-5"), "10.1016/s0140-6736(20)30183-5")
        self.assertEqual(normalize_doi("(https://doi.org/10.1000/xyz123)"), "10.1000/xyz123")

    def test_07_http_security_git_range_injection_threadsafe_eval_and_confinement(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            canary = Path(tmp) / "pwned.txt"
            with self.assertRaises(ValueError):
                build_review_pack(REPO, git_range=f"--output={canary}")
            self.assertFalse(canary.exists())

        hints = typing.get_type_hints(get_mcp_prompt)
        self.assertIn("arguments", hints)

        fake_home = Path(tempfile.gettempdir()).resolve() / "fake_wh_home_root"
        ssh_dir = fake_home / ".ssh"
        with mock.patch.object(Path, "home", return_value=fake_home), mock.patch.object(Path, "cwd", return_value=fake_home):
            with self.assertRaises(ValueError):
                _check_roots(str(ssh_dir), {}, "Outside roots")

        srv = create_http_server("127.0.0.1", 0, with_store=False)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                conn.request("GET", "/api/profile?iterations=not_an_int")
                resp = conn.getresponse()
                resp.read()
                self.assertEqual(resp.status, 400)
            finally:
                conn.close()
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=2.0)

        import evals.run_evals as revals

        sentinel = os.environ.get("WRITEHUB_DISABLE_MODULES")
        observed_during: list[Optional[str]] = []
        orig_audit = revals.run_unified_audit

        def _spy_audit(*args: typing.Any, **kwargs: typing.Any) -> typing.Any:
            observed_during.append(os.environ.get("WRITEHUB_DISABLE_MODULES"))
            return orig_audit(*args, **kwargs)

        with mock.patch.object(revals, "run_unified_audit", side_effect=_spy_audit):
            det_res = revals._eval_detachment_chaos()
        self.assertTrue(det_res["passed"])
        self.assertEqual(observed_during, [sentinel])

    def test_08_all_manifest_capabilities_registered_and_pack_pyz_verified(self) -> None:
        manifest = load_modules_manifest(REPO)
        missing_caps = []
        missing_fns = []
        for m in manifest["modules"]:
            for cap in m.get("capabilities", ()):
                if cap not in _CAPABILITY_HANDLERS:
                    missing_caps.append(cap)
                else:
                    mod_id, fn_name = _CAPABILITY_HANDLERS[cap]
                    mod = load_optional_module(mod_id)
                    if mod is None or not callable(getattr(mod, fn_name, None)):
                        missing_fns.append((cap, mod_id, fn_name))
        self.assertEqual(missing_caps, [])
        self.assertEqual(missing_fns, [])

        with tempfile.TemporaryDirectory() as tmp:
            fake_root = Path(tmp) / "repo"
            (fake_root / "writehub").mkdir(parents=True)
            (fake_root / "writehub" / "__init__.py").write_text('"""Pkg."""\n', encoding="utf-8")
            bad_manifest = {
                "schema_version": "writehub-modules/v1",
                "generation": 1,
                "modules": [
                    {
                        "id": "ghost_mod",
                        "slot": "plugin",
                        "entrypoint": "writehub/__init__.py",
                        "capabilities": ["ghost:nonexistent_capability"],
                        "upstream": {"license": "MIT"},
                    }
                ],
            }
            (fake_root / "modules.json").write_text(json.dumps(bad_manifest), encoding="utf-8")
            arch_bad = audit_architecture(fake_root, strict=True)
            self.assertIn("unregistered-capability", {v["code"] for v in arch_bad["violations"]})

            wh_home = Path(tmp) / "wh_home"
            set_module_override("copy_arena", enabled=False, home_dir=wh_home, repo_dir=REPO)
            out_pyz = Path(tmp) / "plugins.pyz"
            env = {**os.environ, "WRITEHUB_HOME": str(wh_home)}
            p_pyz = subprocess.run(
                [sys.executable, str(REPO / "scripts" / "pack_pyz.py"), "--out", str(out_pyz), "--verify"],
                cwd=str(REPO),
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(p_pyz.returncode, 0, p_pyz.stderr or p_pyz.stdout)
            self.assertTrue(out_pyz.is_file())

    def test_09_deriver_fenced_comments_svg_wrap_typst_math_and_studio_ui(self) -> None:
        fenced_md = "```python\n# Internal helper comment\nx = 1\n```\n\n# Real Document Title\n\nBody with $E=mc^2$ and https://example.org/benchmark/results."
        arts = {a.target: a for a in derive_multi_views(fenced_md, ["wechat", "xhs_svg", "typst_pdf"])}
        self.assertIn("Real Document Title", arts["wechat"].content)
        self.assertNotIn("Internal helper comment</h1>", arts["wechat"].content)
        self.assertEqual(build_transcreation_ir(fenced_md)["title"], "Real Document Title")

        self.assertIn("$E=mc^2$", arts["xhs_svg"].content)
        self.assertIn("https://example.org/benchmark/results", arts["xhs_svg"].content)

        typ_src = build_typst_source("Title $x+1$", [{"heading": "Overview", "paragraphs": ["Formula $E=mc^2$ costs $100."]}], [])
        self.assertIn("$E=mc^2$", typ_src)
        self.assertIn("\\$100", typ_src)

        url_lead = derive_multi_views("详见 https://example.org/docs/very-long-benchmark-path-v4 获取完整报告。\n\n第二段内容。", ["wechat"])[0]
        self.assertNotIn("https://example.org/docs/ve</h1>", url_lead.content)

        with tempfile.TemporaryDirectory() as tmp:
            wh_home = Path(tmp) / "wh_home"
            old_home = os.environ.get("WRITEHUB_HOME")
            os.environ["WRITEHUB_HOME"] = str(wh_home)
            try:
                swap_slot_provider("visual_card_renderer", "markdown_views", home_dir=wh_home, repo_dir=REPO)
                fb_svg = derive_multi_views("# Card\n\nPoint one.", ["xhs_svg"])[0]
                self.assertNotEqual(fb_svg.mime_type, "image/svg+xml")
            finally:
                if old_home is None:
                    os.environ.pop("WRITEHUB_HOME", None)
                else:
                    os.environ["WRITEHUB_HOME"] = old_home

        css = (REPO / "public" / "styles.css").read_text(encoding="utf-8")
        self.assertNotIn("font:.89rem inherit", css)
        self.assertIn(".preview-box svg", css)

        rws = suggest_span_rewrites("综上所述，我们对方案进行了深入探讨。")
        self.assertTrue(rws)
        self.assertIn("expected_old", rws[0])
        gutter_js = (REPO / "public" / "gutter.js").read_text(encoding="utf-8")
        self.assertIn("expected_old", gutter_js)
        app_js = (REPO / "public" / "app.js").read_text(encoding="utf-8")
        self.assertIn("demoMods", app_js)


if __name__ == "__main__":
    unittest.main()
