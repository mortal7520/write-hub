"""Marketing copy gets a concrete source request for asserted numerical outcomes."""

import contextlib
import io
import json
import unittest

from writehub.auditor import run_unified_audit
from writehub.batch_runner import run_batch
from writehub.cli import main
from writehub.mcp_server import dispatch_tool


class ProductOutcomeAuditTests(unittest.TestCase):
    def test_cli_and_mcp_explain_which_promise_needs_a_measurement(self):
        copy = "省下 80% 的整理时间，赶紧下单吧。"
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["audit", "--domain", "ecommerce_listing", "--text", copy, "--fail-on-block", "--json"])
        self.assertEqual(code, 1)
        results = [json.loads(buffer.getvalue()), dispatch_tool("writehub_audit", {"text": copy, "domain_id": "ecommerce_listing"})]
        for report in results:
            self.assertFalse(report["passed"])
            self.assertFalse(report["evidence"]["skipped"])
            finding = next(x for x in report["evidence"]["findings"] if x["code"] == "unsupported-product-outcome")
            self.assertEqual(finding["observed"], "省下 80% 的整理时间")
            self.assertIn("基线", finding["need_action"])
            self.assertIn("删去", finding["need_action"])
            self.assertIn(finding["need_action"], report["need_unlocks"])

    def test_pipeline_routes_and_checks_sales_copy_without_manual_genre(self):
        for prefix in ("", "这款收纳盒能帮你", "我们的工具可以"):
            with self.subTest(prefix=prefix):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    main(["run", "--text", prefix + "省下 80% 的整理时间，赶紧下单吧。", "--action", "audit", "--json"])
                result = json.loads(output.getvalue())
                self.assertEqual(result["domain_id"], "ecommerce_listing")
                self.assertFalse(result["audit_passed"])
                self.assertIn("80%", result["audit"]["need_unlocks"][0])

    def test_bilingual_outcomes_lines_and_batch_verdict(self):
        for domain, claim in (
            ("ecommerce_listing", "这套工具能帮你节省 80% 的处理时间。"),
            ("overseas_en_copy", "This tool cuts processing time by 80%."),
            ("email_newsletter_crm", "Cut processing time by 80.5% this week."),
        ):
            with self.subTest(claim=claim):
                draft = "Intro\n\n" + claim
                report = run_unified_audit(draft, domain)
                self.assertFalse(report.passed)
                self.assertEqual(report.evidence["findings"][0]["line"], 3)
                self.assertIn("80", report.need_unlocks[0])
                batch = run_batch(".", domain_id=domain, documents=[("one", draft)])
                self.assertEqual(batch["files_passed"], 0)

    def test_price_spec_target_question_and_other_domains_remain_unblocked(self):
        for domain, text in (
            ("ecommerce_listing", "商品售价80元，面料含80%棉。"),
            ("overseas_en_copy", "Save processing time with our 80% recycled packaging."),
            ("ecommerce_listing", "如果能节省 80% 的处理时间，我们再考虑购买。"),
            ("ecommerce_listing", "我们的目标是将处理时间缩短 80%。"),
            ("overseas_en_copy", "Does the tool cut processing time by 80%?"),
            ("overseas_en_copy", "Our goal is to cut processing time by 80%."),
            ("novel_female", "她说：“这能节省80%的处理时间。”"),
            ("everyday_writing", "昨天我省下了80%的整理时间。"),
            ("ecommerce_listing", "`cuts processing time by 80%`"),
        ):
            with self.subTest(text=text):
                self.assertFalse(run_unified_audit(text, domain).need_unlocks)

    def test_supplied_measurement_uses_existing_evidence_verifier(self):
        text = "The tool cuts processing time by 80%."
        report = run_unified_audit(text, "overseas_en_copy", evidence_text="In matched trials, the tool cut processing time by 80%.")
        self.assertTrue(report.passed, report.blocking_reasons)
        self.assertFalse(report.need_unlocks)
        self.assertGreater(report.claim_graph["supported_count"], 0)
        mismatch = run_unified_audit(text, "overseas_en_copy", evidence_text="In matched trials, the tool cut processing time by 20%.")
        self.assertFalse(mismatch.passed)


if __name__ == "__main__":
    unittest.main()
