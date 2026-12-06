"""Trace the evidence used to select, read and cite writing exemplars."""
import hashlib
import json
import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from writehub.adapters import research_engine as research
from writehub.adapters import wsc_bridge


class ExemplarSourceTests(unittest.TestCase):
    def test_scope_dates_authors_and_distinct_urls(self):
        rows = research._norm_sources([
            {"title": "A", "url": "https://example.org/A", "text": "A", "stars": 500},
            {"title": "b", "url": "https://EXAMPLE.org/a", "abstract": "Published abstract", "authors": "Li"},
            {"title": "c", "snippet": "catalog excerpt", "reading_scope": "full_text"},
        ])
        self.assertEqual(len(rows), 3)
        self.assertEqual([r["reading_scope"] for r in rows], ["metadata", "abstract", "snippet"])
        self.assertEqual((rows[0]["text"], rows[0]["year"], rows[0]["citations_count"]), ("", None, None))
        self.assertEqual(rows[0]["platform_metrics"]["github_stars"], 500)
        self.assertFalse(rows[0]["selection_evidence"])
        self.assertEqual(rows[1]["authors"], ["Li"])

    def test_richer_duplicate_preserves_evidence_and_craft_notes(self):
        url = "https://example.org/p"
        selection = {"axis": "popular", "basis": "No. 3 on the reader poll at this venue.", "url": url, "as_of": "2024-03"}
        note = {"move": "start at the outcome", "basis": "opening sentence", "transfer": "open on my own result"}
        supplied = [{"url": url, "snippet": "catalog", "selection_evidence": [selection]},
                    {"url": url, "title": "P", "text": "A specific reading passage.", "craft_notes": [note]}]
        for ordering in (supplied, list(reversed(supplied))):
            result = research._norm_sources(ordering)
            self.assertEqual(len(result), 1)
            self.assertEqual((result[0]["reading_scope"], result[0]["text"]), ("excerpt", "A specific reading passage."))
            self.assertEqual((result[0]["selection_evidence"], result[0]["craft_notes"]), ([selection], [note]))

    def test_existing_fact_sources_and_style_have_separate_provenance(self):
        url = "https://example.org/reading"
        style = {"url": url, "text": "The product sold 991 units.", "source_role": "exemplar"}
        source = {"url": url, "snippet": "Our own log shows 7 customers."}
        meta = {"title": "Fake sales are 1000", "url": "https://example.org/title"}
        d = research.compile_deep_research_dossier("customers", sources=[style, source, meta])
        self.assertIn("7 customers", d["evidence_text"])
        self.assertNotIn("991", d["evidence_text"])
        self.assertNotIn("Fake sales", d["evidence_text"])
        self.assertEqual(d["work_study"]["works"][0]["reading_scope"], "excerpt")
        self.assertIn("n.d.", d["gbt7714"][0])
        self.assertTrue(all(s["year"] is None for s in d["sources"]))

    def test_identity_changes_with_source_goal_notes_and_role(self):
        base = {"title": "Editorial note", "text": "Open with a promise."}
        def identity(source, goal="inform"):
            return research.compile_deep_research_dossier("editor", sources=[source], goal=goal)["dossier_id"]
        original = identity(base)
        self.assertEqual(original, identity(dict(reversed(list(base.items())))))
        self.assertEqual(len({original, identity({**base, "text": "Open with an image."}),
                              identity({**base, "craft_notes": [{"move": "contrast"}]}),
                              identity({**base, "source_role": "exemplar"}), identity(base, "persuade")}), 5)

    def test_live_executes_all_discovery_angles_without_certifying_ranking(self):
        queries = research.build_recon_queries("study", domain_id="academic_paper")
        by_query = {q["query"]: q["angle"] for q in queries}
        def search(query, **_):
            angle = by_query[query]
            return [{"url": f"https://example.org/{angle}", "title": angle, "snippet": "Preview."}], ["local_search"]
        with patch.object(research, "_live_search", side_effect=search) as lookup, patch.object(research, "_read_exemplars"):
            d = research.compile_deep_research_dossier("study", domain_id="academic_paper", allow_live_web=True, max_hops=1)
            self.assertEqual({c.args[0] for c in lookup.call_args_list}, set(by_query))
        indexed = {s["title"]: s for s in d["sources"]}
        for angle in ("recent", "frontier", "popular", "baseline_exemplar"):
            self.assertEqual(indexed[angle]["source_role"], "exemplar")
            self.assertEqual(indexed[angle]["selection_evidence"], [])
        self.assertEqual(indexed["counter_exemplar"]["source_role"], "anti_exemplar")
        self.assertEqual(indexed["counter_evidence"]["source_role"], "evidence")
        self.assertIn("popular", d["work_study"]["selection_gaps"])

    def test_public_indices_separate_repository_metrics_and_publication_dates(self):
        work = {"id": "https://openalex.org/W1", "title": "Published work", "publication_date": date.today().isoformat()}
        repo = {"html_url": "https://github.com/x/y", "full_name": "x/y", "stargazers_count": 12345}
        with patch.object(research, "_fetch_json", side_effect=[{"results": [work]}, {"items": [repo]}]):
            rows, _ = research._search_public_apis("writing", 2, "tech_dev")
        paper, code = research._norm_sources(rows)
        self.assertEqual(paper["reading_scope"], "metadata")
        self.assertEqual(paper["selection_evidence"][0]["axis"], "recent")
        self.assertEqual(code["platform_metrics"]["github_stars"], 12345)
        self.assertIsNone(code["citations_count"])
        self.assertFalse(code["selection_evidence"])

    def test_reader_caps_hosts_and_tracks_real_passage(self):
        urls = ["https://a.example/one", "https://a.example/two", "https://b.example/", "https://c.example/", "https://d.example/"]
        rows = research._norm_sources([{"url": url, "title": "Source", "snippet": "Listing"} for url in urls])
        text = "Actual passage."
        result = {"result": [{"url": urls[0], "excerpt": text, "extractor": "test-reader",
                              "quote_sha256": hashlib.sha256(text.encode()).hexdigest()}]}
        with patch.object(research, "invoke_capability", return_value=result) as read:
            research._read_exemplars(rows)
        self.assertEqual(read.call_args.args[1]["urls_or_queries"], [urls[0], urls[2], urls[3]])
        self.assertEqual((rows[0]["reading_scope"], rows[0]["text"]), ("excerpt", text))
        self.assertEqual((rows[1]["reading_scope"], rows[1]["reading_status"]), ("snippet", "needs_source_passage"))

    def test_reader_honors_fetch_status_and_content_permissions(self):
        for status, signals, expected in ((200, {}, 1), (403, {}, 0), (200, {"ai_input_allowed": False}, 0),
                                          (200, {"allow_persistent_storage": False}, 0)):
            data = {"result": {"status": status, "title": "Title", "markdown": "Public text", "engine": "http",
                               "meta": {"content_signals": signals}}}
            completed = SimpleNamespace(returncode=0, stdout=json.dumps(data))
            with (self.subTest(status=status, signals=signals), patch.object(wsc_bridge, "_find_cli", return_value="wsc"),
                  patch.object(wsc_bridge.subprocess, "run", return_value=completed)):
                self.assertEqual(len(wsc_bridge.fetch_claim_packs(["https://example.org/work"])), expected)

    def test_fiction_studies_only_passages_identified_on_the_page(self):
        works = [
            ("A Reader’s Guide to Rain", "https://guide.example/book"),
            ("Rain Reading Guide", "https://school.example/book"),
            ("Rain", "https://www.nationalbook.org/books/rain/"),
            ("Rain book review", "https://review.example/book"),
            ("Rain bestseller list", "https://chart.example/book"),
            ("Rain", "https://catalog.example/book"),
            ("Read an excerpt: Rain", "https://publisher.example/book"),
        ]
        material = "She lifted the latch. The red umbrella caught on the hinge and the letters spilled into the street."
        rows = [{"title": t, "url": u, "text": "Catalog copy promises 991 sales. " * 4} for t, u in works]
        supplied = [{"title": "My example", "source_role": "exemplar", "text": "The note from my own manuscript. " * 3}]
        def read(capability, args, **kw):
            if capability != "wsc:claim_packs":
                return {"result": kw["fallback_fn"]()}
            self.assertEqual(set(args["urls_or_queries"]), {works[-1][1], works[-2][1]})
            return {"result": [{"url": url, "extractor": "fixture", "quote_sha256": "fixture",
                                "excerpt": "# Chapter One\n\n" + material if url == works[-1][1] else "Welcome to the catalogue."}
                               for url in args["urls_or_queries"]]}
        kwargs = dict(domain_id="novel_female", sources=supplied, allow_live_web=True)
        with patch.object(research, "_live_search", return_value=(rows, ["test"])), patch.object(research, "invoke_capability", side_effect=read):
            recon = research.recon_similar_content("Rain", **kwargs)
            dossier = research.compile_deep_research_dossier("Rain", max_hops=1, **kwargs)
        self.assertEqual(recon["queries_planned"][0]["angle"], "primary_passage")
        self.assertEqual({r["text"] for r in recon["exemplars"]}, {supplied[0]["text"].strip(), material})
        excerpt = next(r for r in recon["exemplars"] if r.get("reading_status") == "labelled_original_passage")
        self.assertEqual(excerpt["reading_receipt"]["quote_sha256"], hashlib.sha256(material.encode()).hexdigest())
        self.assertEqual({s["source_role"] for s in recon["discovery_sources"]}, {"discovery_context", "passage_candidate"})
        self.assertEqual({r["title"] for r in dossier["work_study"]["works"]}, {supplied[0]["title"], works[-1][0]})
        self.assertEqual(dossier["evidence_text"], "")
        unknown = next(s for s in dossier["sources"] if s["url"] == works[-2][1])
        self.assertEqual(unknown["reading_status"], "original_passage_unconfirmed")
