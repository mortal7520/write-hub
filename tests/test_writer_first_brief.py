import io
import json
from pathlib import Path
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from writehub.cli import main
from writehub.blueprints import compile_writing_brief
from writehub.polisher import compose_everyday_blueprint


class WriterFirstBriefTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env = patch.dict(os.environ, {"WRITEHUB_HOME": home.name, "WRITEHUB_DATA_DIR": home.name})
        env.start()
        self.addCleanup(env.stop)

    def test_family_message_keeps_the_authors_request(self):
        request = "给妈妈发条消息，说我今晚晚点回去，别等我吃饭。"
        brief = compile_writing_brief(request, audience="妈妈")
        self.assertEqual((brief["domain_id"], brief["author_request"], brief["audience"]),
                         ("everyday_writing", request, "妈妈"))
        advice = "".join(brief["structural_beats"] + brief["prewrite_checklist"])
        self.assertNotIn("断章", advice)
        self.assertIn("收件人", advice)
        everyday = compose_everyday_blueprint(request)
        self.assertEqual(everyday["intent"], "reply")
        self.assertEqual(everyday["natural_openers"], [])
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["brief", "--prompt", request, "--audience", "妈妈"]), 0)
        self.assertIn(request, output.getvalue())
        self.assertIn("当面见到", output.getvalue())

    def test_assignment_is_not_an_evidence_source(self):
        request = "希望节省 80% 时间，暂时没有测试。"
        for materials in ({}, {"evidence_text": "The pack costs $12."},
                          {"research_dossier": {"evidence_text": "The pack costs $12."}}):
            brief = compile_writing_brief(request, domain_id="ecommerce_listing", **materials)
            self.assertEqual([f["raw_value"] for f in brief["prompt_claims"]], ["80%"])
            self.assertNotIn("80%", [f["raw_value"] for f in brief["locked_evidence"]])
            if materials:
                self.assertIn("$12", [f["raw_value"] for f in brief["locked_evidence"]])
            else:
                self.assertEqual(brief["locked_evidence_count"], 0)

    def test_project_brief_does_not_source_its_own_title_or_assignment(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder, "brief")
            root.mkdir()
            (root / "brief.md").write_text("Hope to save 80%.", encoding="utf-8")
            (root / "evidence.json").write_text(json.dumps({"title": "80% goal", "facts": [
                {"kind": "currency", "value": "$12", "context": "Pending 50% target."}
            ]}), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(main(["brief", "--project", folder, "--json"]), 0)
            result = json.loads(output.getvalue())
            self.assertEqual(result["author_request"], "Hope to save 80%.")
            self.assertEqual([f["raw_value"] for f in result["evidence_ledger"]["facts"]], ["$12"])

    def test_fiction_and_spoken_words_keep_distinct_advice(self):
        novel = compile_writing_brief("写两个人和好的一幕，希望平静收尾。", domain_id="novel_female")
        self.assertEqual(novel["ledger_mode"], "post_draft_silent")
        self.assertNotIn("断章", "".join(novel["prewrite_checklist"]))
        speech = compile_writing_brief("Give a short talk about making a radio.", domain_id="keynote_speech")
        self.assertIn("念一遍", "".join(speech["prewrite_checklist"]))
