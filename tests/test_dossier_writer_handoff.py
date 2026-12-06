"""A research dossier informs original composition without turning sample prose into evidence."""

import contextlib
import http.client
import io
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from writehub.blueprints import compile_writing_brief
from writehub.cli import main
from writehub.http_server import create_http_server
from writehub.mcp_server import handle_jsonrpc_request
from writehub.pipeline import run_writing_pipeline


class StudiedDraftTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, {"WRITEHUB_HOME": tmp.name, "WRITEHUB_DATA_DIR": tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.sample = "The orchard's gate squeaked exactly 97 times."
        self.request = "写雨后的修车铺。"
        self.note = "借用先写声音的办法，改用自己的扳手声。"
        self.study = {
            "works": [{"source_id": "S1", "title": "果园门口", "url": "https://example.org/gate",
                       "reading_scope": "excerpt", "selection_evidence": [],
                       "observations": [{"move": "先听到声音", "basis": "第一段起笔", "transfer": self.note,
                                         "origin": "supplied_reading_note"}]}],
            "craft_questions": ["店里最先听见的是什么？"],
            "original_assignment": {"topic": "修车铺", "author_material_prompt": "说说你在修车铺听到的声音。",
                                    "composition_prompt": "选择适合自己见闻的做法。",
                                    "readback_prompt": "找出属于你自己的观察。"},
            "selection_gaps": ["popular"],
        }
        self.dossier = {
            "work_study": self.study, "sources": [{"source_role": "exemplar", "text": self.sample}],
            "evidence_text": self.sample, "calibration_spec": {"exemplar_texts_preview": [self.sample], "criteria": []},
        }
        self.path = self.root / "dossier.json"
        self.path.write_text(json.dumps(self.dossier), encoding="utf-8-sig")

    def test_notes_survive_without_republishing_the_text_or_verify_its_numbers(self):
        study = {**self.study, "works": [{**self.study["works"][0], "text": self.sample}]}
        for sources in (self.dossier["sources"], [], [{"source_role": "anti_exemplar"}]):
            dossier = {**self.dossier, "sources": sources, "work_study": study}
            res = run_writing_pipeline(self.request, action="draft", research_dossier=dossier)
            self.assertEqual(res["brief"]["work_study"], self.study)
            self.assertEqual(res["brief"]["locked_evidence"], [])
            self.assertEqual(res["writer_handoff"]["review_call"]["arguments"]["evidence_text"], "")
            self.assertNotIn(self.sample, json.dumps(res, ensure_ascii=False))
        self.assertNotIn("work_study", compile_writing_brief(self.request))

    def test_explicit_material_and_factual_dossier_sources_can_ground_the_review(self):
        evidence = "My workshop ticket lists $12."
        for role in ("evidence", "evidence_only"):
            dossier = {**self.dossier, "sources": [*self.dossier["sources"], {"source_role": role}],
                       "evidence_text": evidence}
            out = run_writing_pipeline(self.request, action="draft", research_dossier=dossier)
            self.assertEqual(out["writer_handoff"]["review_call"]["arguments"]["evidence_text"], evidence)
            self.assertEqual([f["raw_value"] for f in out["brief"]["locked_evidence"]], ["$12"])
        own = compile_writing_brief(self.request, research_dossier=self.dossier, evidence_text=evidence)
        self.assertEqual([f["raw_value"] for f in own["locked_evidence"]], ["$12"])
        old = compile_writing_brief(self.request, research_dossier={"evidence_text": evidence})
        self.assertEqual([f["raw_value"] for f in old["locked_evidence"]], ["$12"])

    def test_brief_and_draft_cli_accept_dossier(self):
        for args in (["brief", "--prompt", self.request], ["brief", "--project", str(self.root)]):
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                self.assertEqual(main([*args, "--dossier", str(self.path)]), 0)
            self.assertIn(self.note, stdout.getvalue())
            self.assertIn(self.study["original_assignment"]["readback_prompt"], stdout.getvalue())
            self.assertNotIn(self.sample, stdout.getvalue())
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            self.assertEqual(main(["pipeline", "--action", "draft", "--text", self.request,
                                   "--dossier", str(self.path), "--json"]), 0)
        res = json.loads(stdout.getvalue())
        self.assertEqual(res["status"], "awaiting_draft")
        self.assertEqual(res["brief"]["work_study"], self.study)
        self.assertIn("brief.work_study", res["writer_handoff"]["instruction"])

    def test_writer_genre_precedes_dossier_and_explicit_choice_precedes_inference(self):
        request = "为读者行动理解实验设计方法段"
        business = {**self.dossier, "domain_id": "general_prose_biz"}
        method = compile_writing_brief(request, research_dossier=business)
        self.assertEqual(method["domain_id"], "academic_paper")
        self.assertIn("对照", method["structural_beats"][0])
        self.assertIn("复现", method["cold_read_questions"][0])
        self.assertIsNone(method["calibration_spec"])
        self.assertEqual(method["work_study"]["original_assignment"]["topic"], request)
        explicit = compile_writing_brief(request, domain_id="keynote_speech", research_dossier=business)
        self.assertEqual(explicit["domain_id"], "keynote_speech")
        paper = {**self.dossier, "domain_id": "academic_paper"}
        self.assertEqual(compile_writing_brief("给董事会写决策备忘录", research_dossier=paper)["domain_id"], "general_prose_biz")
        vague = compile_writing_brief("展开写一下", research_dossier=paper)
        self.assertEqual((vague["domain_id"], vague["routing"]["matched_by"]), ("academic_paper", "dossier_context"))
        invalid = compile_writing_brief("展开写一下", research_dossier={"domain_id": "unknown"})
        self.assertEqual(invalid["domain_id"], "general_prose_biz")

    def test_cross_genre_handoff_retains_two_observed_moves_and_reviews_the_requested_method(self):
        works = [
            {"source_id": "S17", "observations": [{"move": "先交代基线", "transfer": "列举竞品价格"}]},
            {"source_id": "S42", "observations": [{"move": "给出边界条件", "transfer": "推动审批决定"}]},
            {"source_id": "S99", "source_role": "anti_exemplar", "observations": [{"move": "夸张承诺"}]},
        ]
        business_check = "请收件人复述需要作的决定。"
        dossier = {"domain_id": "general_prose_biz", "work_study": {"works": works,
                   "craft_questions": [business_check], "original_assignment": {
                       "author_material_prompt": "列出预算。", "readback_prompt": business_check,
                       "composition_prompt": "逐条推动审批决定。"}}}
        request = "为我写一个说明实验设计的方法段"
        handoff = run_writing_pipeline(request, action="draft", research_dossier=dossier)
        brief = handoff["brief"]
        study = brief["work_study"]
        assignment = study["original_assignment"]
        self.assertIn(brief["cold_read_questions"][0], study["craft_questions"])
        self.assertIn(brief["cold_read_questions"][0], assignment["readback_prompt"])
        self.assertIn("复现实验", assignment["readback_prompt"])
        self.assertIn("测量", assignment["author_material_prompt"])
        self.assertNotIn(business_check, study["craft_questions"])
        self.assertNotIn(business_check, assignment["readback_prompt"])
        composition = assignment["composition_prompt"]
        self.assertIn("S17「先交代基线」", composition)
        self.assertIn("S42「给出边界条件」", composition)
        self.assertNotIn("S99", composition)
        self.assertIn("参考作品的做法", composition)
        self.assertIn("转用设想「列举竞品价格」", composition)
        self.assertIn("转用设想「推动审批决定」", composition)
        self.assertIn("判断", composition)

    def test_research_and_brief_show_selection_basis_for_every_work_and_composition(self):
        request = "为读者行动理解实验设计方法段"
        source_rows = [{"source_id": f"S{i}", "title": f"方法观察{i}", "url": f"https://example.org/{i}",
                        "text": f"该方法的对照组只改变第{i}个操作条件。", "source_role": "exemplar",
                        "reading_scope": "excerpt", "selection_evidence": [
                            {"axis": "representative", "basis": f"课程读书单第{i}项",
                             "url": f"https://example.org/list/{i}"}]} for i in (1, 2, 3)]
        source_path = self.root / "works.json"
        source_path.write_text(json.dumps(source_rows), encoding="utf-8")
        research_args = ["research", "--topic", request, "--source", str(source_path)]
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main([*research_args, "--json"]), 0)
        dossier = json.loads(output.getvalue())
        self.assertEqual(dossier["domain_id"], "academic_paper")
        self.path.write_text(json.dumps(dossier), encoding="utf-8")
        compose = dossier["work_study"]["original_assignment"]["composition_prompt"]
        for args in (research_args, ["brief", "--prompt", request, "--dossier", str(self.path)]):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main(args), 0)
            for i in (1, 2, 3):
                self.assertIn(f"课程读书单第{i}项", output.getvalue())
                self.assertIn(f"方法观察{i}", output.getvalue())
            self.assertIn(compose, output.getvalue())
            self.assertNotIn("BLUF", output.getvalue())

    def test_repository_examples_keep_concrete_techniques_and_target_genres(self):
        from writehub.research_engine import compile_deep_research_dossier

        def example(kind, domain):
            path = Path(__file__).resolve().parents[1] / "examples" / f"work-study-{kind}.json"
            sources = json.loads(path.read_text(encoding="utf-8-sig"))
            dossier = compile_deep_research_dossier("研读写法", domain_id=domain, sources=sources, allow_live_web=False)
            return dossier, sources

        academic, papers = example("academic", "academic_paper")
        memo = compile_writing_brief("写一份决策备忘录", research_dossier=academic)
        self.assertEqual(memo["domain_id"], "general_prose_biz")
        self.assertIn("决定的事项", memo["structural_beats"][0])
        self.assertIn("依据", memo["cold_read_questions"][0])
        composition = memo["work_study"]["original_assignment"]["composition_prompt"]
        self.assertEqual(papers[0]["craft_notes"][0]["move"], papers[1]["craft_notes"][0]["move"])
        for source in papers:
            self.assertIn(source["craft_notes"][0]["transfer"], composition)
        self.assertIn("参考作品的做法", composition)

        commerce, _ = example("commerce", "ecommerce_listing")
        listing = compile_writing_brief("写一个商品页", research_dossier=commerce)
        self.assertEqual(listing["domain_id"], "ecommerce_listing")
        self.assertIn("实际交付", listing["structural_beats"][0])
        self.assertIn("判断", listing["cold_read_questions"][0])
        self.assertIn("适配", listing["cold_read_questions"][0])

        fiction, _ = example("fiction", "novel_female")
        for request, expected in (("写小说开场", "novel_female"), ("写男频小说开场", "novel_male"),
                                  ("写女频小说开场", "novel_female"), ("写实验设计方法段", "academic_paper")):
            with self.subTest(request=request):
                self.assertEqual(compile_writing_brief(request, research_dossier=fiction)["domain_id"], expected)
        explicit = compile_writing_brief("写小说开场", domain_id="novel_male", research_dossier=fiction)
        self.assertEqual(explicit["domain_id"], "novel_male")

    def test_http_and_mcp_deliver_the_same_study(self):
        args = {"action": "draft", "text": self.request, "research_dossier": self.dossier}
        rpc = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 0, "method": "tools/call",
                                      "params": {"name": "writehub_pipeline", "arguments": args}})
        self.assertEqual(rpc["result"]["structuredContent"]["brief"]["work_study"], self.study)
        with create_http_server("127.0.0.1", 0, with_store=False) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            conn = http.client.HTTPConnection(*server.server_address, timeout=3)
            try:
                conn.request("POST", "/api/pipeline", json.dumps(args))
                response = conn.getresponse()
                self.assertEqual(response.status, 200)
                payload = json.loads(response.read())
                self.assertEqual(payload["brief"]["work_study"], self.study)
                self.assertEqual(payload["brief"]["locked_evidence_count"], 0)
            finally:
                conn.close()
                server.shutdown()
                worker.join()


if __name__ == "__main__":
    unittest.main()
