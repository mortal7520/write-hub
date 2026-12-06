import json
import unittest
from datetime import date
from pathlib import Path

from writehub.adapters.research_engine import compile_deep_research_dossier
from writehub.adapters.research_engine._work_study import build_work_study
from writehub.kernel.registry import list_domains


class WorkStudyCraftTests(unittest.TestCase):
    def test_published_sample_transfers_methods_without_transferring_facts(self):
        corpus = Path(__file__).resolve().parents[1] / "examples/work-study-academic.json"
        raw = json.loads(corpus.read_text(encoding="utf-8"))
        dossier = compile_deep_research_dossier("理解下一步行动", domain_id="academic_paper", sources=raw)
        study = dossier["work_study"]
        self.assertEqual(study["selection_gaps"], ["popular"])
        self.assertEqual(study["shared_moves"][0]["source_ids"], ["S1", "S2"])
        self.assertIn("S1、S2", study["original_assignment"]["composition_prompt"])
        self.assertEqual(dossier["evidence_text"], "")
        self.assertEqual([w["reading_scope"] for w in study["works"]], ["excerpt", "abstract"])

    def test_title_and_click_count_do_not_establish_reading_or_popularity(self):
        item = {"title": "Top novel with dialogue", "source_id": "S1", "reading_scope": "metadata",
                "published_at": date.today().isoformat(), "url": "https://example.org/work",
                "platform_metrics": {"views": 10000}, "craft_notes": [{"move":"x","basis":"x","transfer":"x"}]}
        work = build_work_study("novel_female", "故事", [item])
        self.assertEqual(work["works"][0]["observations"], [])
        self.assertNotIn("recent", work["selection_gaps"])
        self.assertIn("popular", work["selection_gaps"])
        self.assertEqual(work["comparison"], [])

    def test_cross_genre_samples_bring_each_specific_move_into_the_assignment(self):
        for name, domain, reader in (("commerce", "ecommerce_listing", "目标读者"),
                                     ("fiction", "novel_female", "细节")):
            with self.subTest(name=name):
                corpus = Path(__file__).resolve().parents[1] / f"examples/work-study-{name}.json"
                sources = json.loads(corpus.read_text(encoding="utf-8"))
                dossier = compile_deep_research_dossier("自己的稿件", domain_id=domain, sources=sources)
                study = dossier["work_study"]
                assignment = study["original_assignment"]
                for work in study["works"]:
                    self.assertIn(work["observations"][0]["transfer"], assignment["composition_prompt"])
                self.assertIn(reader, assignment["readback_prompt"])
                self.assertFalse(dossier["evidence_text"])

    def test_counterexample_and_author_evidence_do_not_become_models(self):
        note = {"move":"重复口号","basis":"每一段都一样","transfer":"写作时删去多余重复"}
        study = build_work_study("ecommerce_listing", "自己的产品", [
            {"source_id":"S1","source_role":"anti_exemplar","reading_scope":"excerpt","text":"例文","craft_notes":[note]},
            {"source_id":"S2","source_role":"evidence_only","text":"交付清单"}])
        self.assertEqual(study["comparison"], [])
        self.assertEqual([w["source_id"] for w in study["works"]], ["S1"])

    def test_every_genre_receives_a_reader_and_original_material_question(self):
        for profile in list_domains():
            with self.subTest(domain=profile.domain_id):
                study = build_work_study(profile.domain_id, "my piece", [])
                self.assertTrue(study["craft_questions"])
                self.assertTrue(study["original_assignment"]["author_material_prompt"])
                self.assertEqual(study["works"], [])
