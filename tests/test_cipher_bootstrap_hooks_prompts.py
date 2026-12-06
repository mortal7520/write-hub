"""Tests for Task 9 + Novel (02/09) Binge-Tension Liberation: CIPHER k-NN, bootstrap/evolve, MCP 40 prompts, hooks & anti-checklist fiction."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from writehub.auditor import run_unified_audit
from writehub.blueprints import compile_writing_brief
from writehub.mcp_server import handle_jsonrpc_request
from writehub.store import WriteHubStore


class CipherBootstrapHooksPromptsTests(unittest.TestCase):
    def test_mcp_exposes_40_prompts_and_32_tools_with_2025_protocol(self) -> None:
        init = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}})
        self.assertEqual(init["result"]["protocolVersion"], "2025-11-25")
        self.assertIn("prompts", init["result"]["capabilities"])

        plist = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 1, "method": "prompts/list"})
        self.assertEqual(len(plist["result"]["prompts"]), 40)

        pget = handle_jsonrpc_request(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "prompts/get",
                "params": {"name": "sci-latex-imrad-paper", "arguments": {"topic": "Modular NLI"}},
            }
        )
        self.assertIn("Modular NLI", pget["result"]["messages"][0]["content"]["text"])

        tlist = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
        self.assertEqual(len(tlist["result"]["tools"]), 43)

    def test_bootstrap_evolve_cipher_knn_and_typst_manuscript(self) -> None:
        from writehub.plugins.manuscript_engine import audit_manuscript_project
        from writehub.plugins.preference_learner import learn_from_edit_diff, retrieve_cipher_preferences
        from writehub.surfaces.bootstrap import bootstrap_from_corpus, evolve_local_blueprints

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            corp = root / "corpus"
            corp.mkdir()
            (corp / "paper.tex").write_text(
                "\\section{Intro}\nMeasured 12ms latency across 50 runs \\cite{a26}. $L$ denotes loss.\n",
                encoding="utf-8",
            )
            st = WriteHubStore(root / "data" / "wh.db")
            b = bootstrap_from_corpus(corp, store=st)
            self.assertGreaterEqual(b["voices_created"], 1)

            ev = evolve_local_blueprints("academic_paper", home_dir=root, store=st)
            self.assertTrue((root / "local" / "evolved" / "academic_paper.json").is_file())
            self.assertTrue(ev["ok"])

            learn_from_edit_diff(
                "在这个瞬息万变的时代背景下，系统对请求队列进行了深入的探讨与全方位的重构处理。",
                "请求队列改为无锁环形缓冲，吞吐翻倍。",
                domain_id="tech_security_report",
                store=st,
            )
            knn = retrieve_cipher_preferences("tech_security_report", context_text="请求队列与缓冲吞吐优化", store=st, k=5)
            self.assertGreaterEqual(knn["learned_rules_count"], 1)

        ms = audit_manuscript_project(
            files={
                "main.typ": "= Intro <sec-intro>\nSee @sec-intro and @smith2025.\n",
                "refs.bib": "@article{smith2025, title={Fast Typst}, author={Smith, J.}, year={2025}}",
                "notes.qmd": "## Overview {#sec-ov}\nSee [Overview](#sec-ov).\n",
            },
            domain_id="academic_paper",
        )
        self.assertTrue(ms["passed"], ms["findings"])

    def test_novel_02_09_anti_checklist_binge_liberation(self) -> None:
        from writehub.plugins.canon_engine import extract_incremental_canon_delta, validate_canon_consistency

        vivid_male = (
            "“外头风这么大，这会儿咋办？账本还在姓周的手里！”老马压低嗓子，指节叩了两下铁皮柜。\n\n"
            "陈野没抬头，拇指弹开打火机盖。\n\n"
            "啪。\n\n"
            "火苗映亮半张欠条——上面签的根本不是周家的私章，而是漕帮三堂的暗押。\n\n"
            "“甭管他带几个人来。”陈野把欠条折成两指宽，塞进袖口，“今晚谁先开口要账，谁就是替死鬼。”\n\n"
            "门栓外忽然传来三声极轻的铁尺刮擦声。"
        )
        rep_vivid = run_unified_audit(vivid_male, "novel_male")
        self.assertTrue(rep_vivid.passed, rep_vivid.blocking_reasons)

        vivid_female = (
            "“茶凉了，我让人换一杯。”沈枝把那份签好字的股权转让书推过红木桌面，腕上的旧银镯磕在玻璃板上，清脆一声。\n\n"
            "“你就这么急着撇清？”谢凛盯着签名末尾干透的墨迹，指腹悬在纸边，没落下去。\n\n"
            "“谢总贵人事忙，我总不好占着位置。”\n\n"
            "“占了七年，现在嫌挤了？”\n\n"
            "她没接话，起身去拿椅背上的风衣。\n\n"
            "口袋里的手机屏幕恰好亮起——来电显示只有两个字：二叔。"
        )
        rep_fem = run_unified_audit(vivid_female, "novel_female")
        self.assertTrue(rep_fem.passed, rep_fem.blocking_reasons)

        flat_checklist_essay = (
            "推开沉重的木门之后，林宇走进了宽敞明亮的大厅，开始思考接下来应该如何应对眼前的复杂局势。与此同时，周围的众人也都在默默观察着他的每一个举动，空气中弥漫着一种紧张的气息。\n\n"
            "不仅如此，站在台阶上方的赵家管事也展现出了十分谨慎的态度，双方围绕着矿脉归属问题展开了激烈的交锋。经过一番有来有往的试探之后，局势发生了微妙的变化，林宇逐渐掌握了谈判的主动权。\n\n"
            "在这个关键的节点上，林宇深刻地意识到实力才是解决一切矛盾的根本保障，情绪得到了释放的同时也更加明确了目标。他按照既定的计划稳步推进着各项筹备工作，没有露出丝毫破绽。\n\n"
            "随着谈判暂时告一段落，所有的风波终于尘埃落定，大厅里重新恢复了往日的平静。夜色渐深，林宇深吸一口气，在心中暗暗下定决心，准备迎接明天的全新挑战。"
        )
        rep_flat = run_unified_audit(flat_checklist_essay, "novel_male")
        pf_ids = {f["rule_id"] for f in rep_flat.lint.get("plugin_findings", [])}
        self.assertIn("novel-bureaucratic-outline-prose", pf_ids)
        self.assertIn("novel-dead-chapter-ending", pf_ids)

        brief = compile_writing_brief("写一章雨夜当铺反杀", domain_id="novel_male")
        self.assertEqual(brief["binge_craft_mode"], "tension_and_voice_first")
        self.assertFalse(any("EvidenceLedger" in x for x in brief["prewrite_checklist"]))

        delta = extract_incremental_canon_delta(2, vivid_male, known_characters=["陈野", "老马"])
        self.assertEqual(delta["unit"], 2)
        self.assertIn("陈野", delta["active_characters"])

        canon_ok = validate_canon_consistency(
            {"characters": {"c1": {"name": "陈野"}}},
            {2: vivid_male},
            commits=[{"unit": 2, "strands": ["quest", "fire"]}],
        )
        self.assertTrue(canon_ok["passed"], canon_ok["findings"])

    def test_all_7_families_empirical_anti_checklist_and_safety_locks(self) -> None:
        from writehub.plugins.revision_guard import evaluate_revision_pair

        # Media/Everyday A3 (idle lead-in + colon + list) & A2 (zero-anaphora comment) & A9 (说白了)
        claude_list_slop = (
            "今天和大家聊一下缓存击穿的排查过程，关于它的成因，主要有以下几种情况：\n"
            "- 第一是热点键过期\n"
            "- 第二是下游慢查询\n\n"
            "关键在于提前做好限流预案。说白了，缓存设计不能靠运气；说白了，监控指标必须前置。"
        )
        rep_media = run_unified_audit(claude_list_slop, "wechat_article")
        m_ids = {f["rule_id"] for f in rep_media.lint.get("plugin_findings", [])}
        self.assertIn("zh-idle-leadin-colon-list", m_ids)
        self.assertIn("zh-zero-anaphora-comment", m_ids)
        self.assertIn("zh-fake-colloquial-crutch", m_ids)

        # Spoken / Vertical Drama news-anchor written essay monotone
        stiff_spoken = (
            "欢迎收看本期测评栏目。与此同时，这款芯片在功耗控制方面展现出了良好的架构特性。"
            "不仅如此，散热模组的面积也得到了扩展。综上所述，整体表现在同价位产品中具备一定竞争力。"
        )
        rep_spk = run_unified_audit(stiff_spoken, "short_video_script")
        s_ids = {f["rule_id"] for f in rep_spk.lint.get("plugin_findings", [])}
        self.assertIn("spoken-news-anchor-monotone", s_ids)

        # Medical / Safety conservation: stripping ❌ without verbal negation MUST block!
        med_before = "## 高热惊厥家庭处理\n让孩子侧卧保持呼吸道通畅。\n❌ 掐人中\n❌ 强行喂水喂药\n若持续超过5分钟请立即就医。"
        med_bad_after = "## 高热惊厥家庭处理\n让孩子侧卧保持呼吸道通畅。\n**掐人中**\n**强行喂水喂药**"
        rev_bad = evaluate_revision_pair(med_before, med_bad_after, domain_id="medical_clinical")
        self.assertFalse(rev_bad["passed"])
        r_ids = {f["rule_id"] for f in rev_bad["findings"]}
        self.assertIn("revision-safety-negation-stripped", r_ids)
        self.assertIn("revision-clinical-escalation-dropped", r_ids)

        med_good_after = "## 高热惊厥家庭处理\n让孩子侧卧保持呼吸道通畅。\n别掐人中，也千万别强行喂水喂药。\n若持续超过5分钟请立即就医。"
        rev_good = evaluate_revision_pair(med_before, med_good_after, domain_id="medical_clinical")
        self.assertTrue(rev_good["passed"], rev_good["findings"])

        # Technical / Academic: technical '闭环控制' and passive methods are respected without false positive
        tech_ok = "该飞控子系统采用双通道反馈闭环控制，实测姿态收敛耗时从 45ms 降至 8.2ms。"
        rep_tech = run_unified_audit(tech_ok, "academic_thesis_zh", evidence_text=tech_ok)
        self.assertTrue(rep_tech.passed, rep_tech.blocking_reasons)


if __name__ == "__main__":
    unittest.main()
