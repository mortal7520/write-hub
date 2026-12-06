"""Studio integration checks. Requires Playwright Chromium or WRITEHUB_TEST_CHROME."""
import importlib.util
import json
import os
import tempfile
import threading
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from writehub.surfaces.http_server import create_http_server


@unittest.skipUnless(importlib.util.find_spec("playwright"), "Playwright not installed")
class StudioWriterBriefTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright

        resources = ExitStack()
        cls.addClassCleanup(resources.close)
        home = resources.enter_context(tempfile.TemporaryDirectory())
        resources.enter_context(patch.dict(os.environ, {"WRITEHUB_HOME": home, "WRITEHUB_DATA_DIR": home}))
        chromium = resources.enter_context(sync_playwright()).chromium
        executable = os.environ.get("WRITEHUB_TEST_CHROME") or chromium.executable_path
        if not Path(executable).is_file():
            raise unittest.SkipTest("Chromium not installed")
        cls.browser = chromium.launch(executable_path=executable, headless=True)
        resources.callback(cls.browser.close)
        server = create_http_server("127.0.0.1", 0, with_store=False)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        resources.callback(server.server_close)
        resources.callback(worker.join)
        resources.callback(server.shutdown)
        cls.origin = f"http://127.0.0.1:{server.server_port}"

    def open_page(self, suffix="", width=1440):
        page = self.browser.new_page(viewport={"width": width, "height": 900})
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        self.addCleanup(self.assertEqual, errors, [])
        brief_requests = []
        page.on("request", lambda r: brief_requests.append(r) if r.url.endswith("/api/brief") else None)
        page.goto(self.origin + "/" + suffix)
        page.wait_for_function("document.querySelector('#statusText').textContent !== 'Boot'")
        self.assertEqual(brief_requests, [])
        for field in ("#promptInput", "#draftInput", "#evidenceInput"):
            self.assertEqual(page.locator(field).input_value(), "")
        return page

    def test_live_brief_and_other_writing_paths(self):
        page = self.open_page()
        author = '把 <img src=x onerror="bad()"> 这句话留给读者，目标是 42%。'
        page.locator("#promptInput").fill(author)
        page.locator("#mediumSelect").select_option("mobile_feed")
        page.locator("#audienceSelect").select_option("layperson")
        page.locator("#evidenceInput").fill("现场记录为 15ms。")
        with page.expect_response(lambda r: r.url.endswith("/api/brief")) as response:
            page.locator("#btnCompileBrief").click()
        sent = response.value.request.post_data_json
        self.assertEqual((sent["audience"], sent["channel"], sent["evidence_text"]), ("layperson", "mobile_feed", "现场记录为 15ms。"))
        brief = response.value.json()
        panel = page.locator("#briefPanel")
        panel.get_by_text(author, exact=True).wait_for()
        self.assertEqual(panel.locator("img").count(), 0)
        self.assertTrue(panel.get_by_text(brief["cold_read_questions"][0], exact=True).is_visible())
        self.assertTrue(panel.get_by_text("42%", exact=True).is_visible())
        self.assertTrue(panel.get_by_text("15ms", exact=True).is_visible())
        self.assertFalse(panel.locator("details").evaluate("(el) => el.open"))
        page.locator("#btnLangToggle").click()
        self.assertTrue(panel.get_by_text("Facts from your sources", exact=True).is_visible())
        page.locator("#btnEveryday").click()
        panel.get_by_text("Key points", exact=True).wait_for()
        self.assertTrue(panel.get_by_text(author, exact=True).is_visible())
        with page.expect_response(lambda r: r.url.endswith("/api/plan-longform")) as plan:
            page.locator("#btnPlanLongform").click()
        title = plan.value.json()["sections"][0]["title"]
        panel.locator("li").filter(has_text=title).first.wait_for()
        self.assertTrue(panel.get_by_text(author, exact=True).is_visible())

    def test_demo_never_claims_supplied_numbers_are_verified(self):
        page = self.open_page("?demo", width=390)
        page.locator("#promptInput").fill("写给 12 人")
        page.locator("#evidenceInput").fill("$1200")
        page.locator("#btnCompileBrief").click()
        panel = page.locator("#briefPanel")
        panel.get_by_text("写给 12 人", exact=True).wait_for()
        self.assertNotIn("材料中的事实", panel.inner_text())
        self.assertNotIn("$1200", panel.inner_text())
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 390)
        page.locator("#presetWechat").click()
        panel.get_by_text("写公众号复盘", exact=True).wait_for()
        self.assertNotIn("材料中的事实", panel.inner_text())

    def test_missing_fields_and_legacy_prompt_facts(self):
        page = self.open_page()
        page.locator("#evidenceInput").fill("")
        page.route("**/api/brief", lambda route: route.fulfill(json={
            "domain_id": "everyday_writing", "locked_evidence": [{"raw_value": "42%", "source_label": "brief_input"}],
            "structural_beats": ["Keep the greeting."],
        }))
        page.locator("#promptInput").fill("Keep 42% as a hypothesis.")
        page.locator("#btnCompileBrief").click()
        panel = page.locator("#briefPanel")
        panel.get_by_text("Keep the greeting.", exact=True).wait_for()
        self.assertNotIn("材料中的事实", panel.inner_text())
        self.assertNotIn("undefined", panel.inner_text())

    def test_research_facts_and_long_lists_stay_readable(self):
        page = self.open_page(width=390)
        page.locator("#evidenceInput").fill("")
        facts = [{"source_label": "research_dossier", "raw_value": f"{n}ms"} for n in range(1, 7)]
        facts[-1]["raw_value"] = "<b>6ms</b>"
        page.locator("#promptInput").fill("参考调研写一段话。")
        page.route("**/api/brief", lambda route: route.fulfill(json={"locked_evidence": facts}))
        page.locator("#btnCompileBrief").click()
        panel = page.locator("#briefPanel")
        panel.get_by_text("另有 2 项", exact=True).click()
        self.assertTrue(panel.get_by_text("<b>6ms</b>", exact=True).is_visible())
        self.assertEqual(panel.locator("b").count(), 0)

    def test_imported_study_carries_reading_basis_into_real_brief(self):
        page = self.open_page(width=390)
        study = {
            "works": [{"source_id": "S1", "title": "窗口边的人", "url": "https://example.org/window",
                       "reading_scope": "abstract", "selection_evidence": [
                           {"axis": "representative", "basis": "本次课程列为范文", "url": "javascript:alert(1)", "as_of": "2026-11-01"}],
                       "observations": [{"move": "用对话开场", "basis": "摘要第一句引述了访客的话。",
                                         "transfer": "记下自己访谈中的第一句话。", "origin": "supplied_reading_note"}]}],
            "craft_questions": ["你的受访者如何开口？"], "selection_gaps": ["popular"],
            "original_assignment": {"topic": "我的采访", "composition_prompt": "写自己的采访现场。"},
        }
        page.locator("#studyTools > summary").click()
        page.locator("#studyFile").set_input_files({"name": "reading.json", "mimeType": "application/json",
                                                    "buffer": json.dumps(study).encode()})
        work = page.locator("#studyResult details").first
        work.locator("summary").click()
        self.assertIn("摘要", work.locator("summary").inner_text())
        for text in ("本次课程列为范文", "2026-11-01", "摘要第一句引述了访客的话。", "记下自己访谈中的第一句话。"):
            self.assertIn(text, work.inner_text())
        self.assertEqual(work.locator("a").evaluate_all("(items)=>items.map(a=>a.href)"), ["https://example.org/window"])
        page.locator("#promptInput").fill("用我自己的采访写通讯。")
        with page.expect_response(lambda r: r.url.endswith("/api/brief")) as brief:
            page.locator("#btnCompileBrief").click()
        self.assertEqual(brief.value.request.post_data_json["research_dossier"]["work_study"], study)
        panel = page.locator("#briefPanel")
        panel.get_by_text("写自己的采访现场。", exact=True).wait_for()
        self.assertTrue(panel.get_by_text("你的受访者如何开口？", exact=True).is_visible())
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 390)
        page.locator("#studyClear").click()
        with page.expect_response(lambda r: r.url.endswith("/api/brief")) as cleared:
            page.locator("#btnCompileBrief").click()
        self.assertNotIn("research_dossier", cleared.value.request.post_data_json)

    def test_live_search_requires_explicit_action_and_sends_only_public_topic(self):
        page = self.open_page()
        calls = []
        def capture(route):
            calls.append(route.request.post_data_json)
            route.fulfill(json={"sources": [], "work_study": {"works": [], "selection_gaps": ["popular"]}})
        page.route("**/api/research", capture)
        author = "private study design for a LaTeX paper"
        page.locator("#promptInput").fill(author)
        page.locator("#draftInput").fill("private novel chapter")
        page.locator("#evidenceInput").fill("private measurement")
        page.locator('.nav-tab[data-tab="audit"]').click()
        page.locator("#btnDeepRes").click()
        page.locator("#studyWeb").click()
        self.assertEqual(calls, [])
        page.locator("#studyTopic").fill("public translation essays")
        page.locator("#studyText").fill("private reference passage")
        with page.expect_response(lambda r: r.url.endswith("/api/route")) as routed:
            page.locator("#studyWeb").click()
        self.assertEqual(routed.value.request.post_data_json["prompt"], author)
        page.locator("#studyResult").get_by_text("档案中没有可供研读的作品。").wait_for()
        self.assertEqual(calls[0], {"topic": "public translation essays", "domain_id": "academic_paper",
                                   "allow_live_web": True, "sources": []})
        self.assertNotIn("private", json.dumps(calls[0]))
        self.assertIn("热度", page.locator("#studyResult").inner_text())
        with page.expect_response(lambda r: r.url.endswith("/api/research")):
            page.locator("#studyLocal").click()
        self.assertFalse(calls[1]["allow_live_web"])
        self.assertEqual(calls[1]["sources"][0]["text"], "private reference passage")
        self.assertEqual(calls[1]["sources"][0]["source_role"], "exemplar")

    def test_explicit_genre_survives_edit_and_automatic_uses_current_context(self):
        page = self.open_page()
        genre = page.locator("#domainSelect")
        self.assertEqual(genre.input_value(), "")
        genre.select_option("wechat_article")
        page.locator("#promptInput").fill("为我的学术论文写实验方法。")
        page.locator("#studyTools > summary").click()
        page.locator("#studyTopic").fill("悬疑小说连载")
        page.locator("#studyText").fill("读到一半，她把书放了下来。")

        def invoke(button, endpoint):
            with page.expect_response(lambda r: r.url.endswith(endpoint)) as result:
                page.locator(button).click()
            return result.value

        chosen = invoke("#studyLocal", "/api/research")
        self.assertEqual(chosen.json()["domain_id"], "wechat_article")
        self.assertEqual(invoke("#btnCompileBrief", "/api/brief").json()["domain_id"], "wechat_article")
        genre.select_option("")
        scholarly = invoke("#btnCompileBrief", "/api/brief")
        self.assertIsNone(scholarly.request.post_data_json["domain_id"])
        self.assertEqual(scholarly.json()["domain_id"], "academic_paper")
        page.locator("#promptInput").fill("")
        page.locator("#draftInput").fill("一篇小说的连载章纲")
        self.assertEqual(invoke("#studyLocal", "/api/research").json()["domain_id"], "novel_male")
        page.locator("#draftInput").fill("")
        topic_only = invoke("#studyLocal", "/api/research")
        self.assertIsNone(topic_only.request.post_data_json["domain_id"])
        self.assertEqual(topic_only.json()["domain_id"], "novel_male")
        self.assertEqual(invoke("#btnCompileBrief", "/api/brief").json()["domain_id"], "novel_male")

    def test_local_passage_is_a_work_not_evidence_for_new_draft(self):
        page = self.open_page()
        page.locator("#studyTools > summary").click()
        page.locator("#studyTopic").fill("雨夜窗口")
        page.locator("#studyText").fill("她说：“别开灯。”窗外的雨打在玻璃上，我看见远处的指示灯亮了三次。")
        with page.expect_response(lambda r: r.url.endswith("/api/research")) as research:
            page.locator("#studyLocal").click()
        result = research.value.json()
        self.assertEqual(result["work_study"]["works"][0]["reading_scope"], "excerpt")
        page.locator("#studyResult details summary").first.wait_for()
        self.assertIn("雨夜窗口", page.locator("#studyResult").inner_text())
        page.locator("#promptInput").fill("写我在车站的一次观察。")
        with page.expect_response(lambda r: r.url.endswith("/api/brief")) as brief:
            page.locator("#btnCompileBrief").click()
        response = brief.value.json()
        self.assertEqual(response["work_study"]["works"][0]["title"], "雨夜窗口")
        self.assertEqual(response["locked_evidence"], [])

    def test_studio_audit_enforces_prompt_boundary_and_shows_reader_check(self):
        page = self.open_page(width=390)
        page.locator("#domainSelect").select_option("ecommerce_listing")
        page.locator("#promptInput").fill("写闲鱼介绍，希望节省 80% 时间，目前还没做对照测试。")
        page.locator("#evidenceInput").fill("包里有 5 个 Python 脚本，Win11 实测跑通，19.9 元。")
        page.locator("#draftInput").fill("包里有 5 个 Python 脚本，Win11 实测跑通，19.9 元，直接帮你节省 80% 时间。")
        with page.expect_response(lambda r: r.url.endswith("/api/audit")) as audit_resp:
            page.locator("#btnRunAudit").click()
        sent = audit_resp.value.request.post_data_json
        self.assertIn("80%", sent["assignment_prompt"])
        self.assertFalse(audit_resp.value.json()["passed"])
        self.assertIn("需先核实或修改", page.locator("#auditVerdict").inner_text())
        rc_text = page.locator("#auditReaderCheck").inner_text()
        self.assertIn("读完再问", rc_text)
        self.assertIn("不能替代目标读者", rc_text)
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 390)

    def test_studio_quiet_dial_authorship_snapshots_and_word_diff(self):
        page = self.open_page(width=390)
        page.locator("#draftInput").fill("值得注意的是，我们先测一遍。")
        page.locator("#snapshotTools > summary").click()
        page.locator("#btnSaveSnapshot").click()
        self.assertIn("快照 #1", page.locator("#snapshotList").inner_text())
        page.locator("#draftInput").fill("我们先测一遍。")
        page.locator("#snapshotList button").first.click()
        self.assertGreater(page.locator("#snapshotDiff del.wh-del").count(), 0)
        # Quiet dial Draft mode hides Audit KPI cards & raw telemetry
        page.locator("#quietModeSelect").select_option("draft")
        page.locator('.nav-tab[data-tab="audit"]').click()
        self.assertFalse(page.locator("#auditKpis").is_visible())
        self.assertFalse(page.locator("#telemetryBox").is_visible())
        page.locator("#quietModeSelect").select_option("polish")
        self.assertTrue(page.locator("#telemetryBox").is_visible())
        # Word-level diff in Polish tab + Edit & Learn bridge
        page.locator('.nav-tab[data-tab="studio"]').click()
        page.locator("#draftInput").fill("值得注意的是，这是一次测试。")
        with page.expect_response(lambda r: r.url.endswith("/api/polish")):
            page.locator("#btnQuickPolish").click()
        self.assertGreater(page.locator("#polishDiffBox del.wh-del").count(), 0)
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 390)
