"""Tests for Task 7: 5-source cite_verifier, wsc_bridge offline fallback & multi-judge BT copy_arena."""

from __future__ import annotations

import unittest


class CiteWscCollabAdapterTests(unittest.TestCase):
    def test_cite_verifier_catches_compound_deception_and_retractions(self) -> None:
        from writehub.adapters.cite_verifier import verify_bibliography

        bib = """
        @inproceedings{real2017, title={Attention Is All You Need}, author={Vaswani, Ashish and Shazeer, Noam}, year={2017}, doi={10.5555/3295222.3295349}, booktitle={NeurIPS}}
        @article{hijack2025, title={Quantum Prompt Alchemy for Free}, author={Smith, John}, year={2025}, doi={10.5555/3295222.3295349}, journal={ICLR}}
        @article{retracted2023, title={Fraudulent Superconductor}, author={Dias, Ranga}, year={2023}, doi={10.1038/s41586-023-05742-0}, journal={Nature}}
        @article{mismatch2021, title={Attention Is All You Need}, author={WrongAuthor, K.}, year={2021}, journal={FakeJournal}}
        @article{launder2019, title={BERT Pre-training of Deep Bidirectional Transformers}, author={Devlin, Jacob}, year={2019}, doi={10.18653/v1/N19-1423}, journal={NAACL}}
        @article{ghost2026, title={Nonexistent Hyperbolic Slop Transformer}, author={Nobody, A.}, year={2026}, journal={ACL}}
        """
        idx = [
            {
                "doi": "10.5555/3295222.3295349",
                "title": "Attention Is All You Need",
                "authors": ["Vaswani", "Shazeer"],
                "year": 2017,
                "venue": "NeurIPS",
                "retracted": False,
                "entry_type": "conference",
                "abstract": "Transformer sequence transduction architecture based solely on self-attention mechanisms.",
            },
            {
                "doi": "10.1038/s41586-023-05742-0",
                "title": "Fraudulent Superconductor",
                "authors": ["Dias"],
                "year": 2023,
                "venue": "Nature",
                "retracted": True,
                "entry_type": "journal",
                "abstract": "Room-temperature superconductivity claim.",
            },
            {
                "doi": "10.18653/v1/N19-1423",
                "title": "BERT Pre-training of Deep Bidirectional Transformers",
                "authors": ["Devlin"],
                "year": 2019,
                "venue": "NAACL",
                "retracted": False,
                "entry_type": "conference",
                "abstract": "Bidirectional masked language model pre-training for natural language understanding.",
            },
        ]
        prose = (
            "We adopt self-attention sequence transduction \\cite{real2017}, "
            "cite \\cite{hijack2025}, \\cite{retracted2023}, \\cite{mismatch2021}, \\cite{ghost2026}, "
            "and claim myocardial surgical stent survival reaches 99.8% in cardiac patients \\cite{launder2019}."
        )
        rep = verify_bibliography(bib, prose_text=prose, custom_index=idx)
        by_key = {e["cite_key"]: e["verdict"] for e in rep["entries"]}
        self.assertEqual(by_key["real2017"], "verified")
        self.assertEqual(by_key["hijack2025"], "identifier_hijacked")
        self.assertEqual(by_key["retracted2023"], "retracted")
        self.assertEqual(by_key["mismatch2021"], "attribute_mismatch")
        self.assertEqual(by_key["launder2019"], "citation_laundering")
        self.assertEqual(by_key["ghost2026"], "fabricated_not_found")
        self.assertFalse(rep["passed"])
        self.assertIn("[C]", rep["gbt7714"][0])
        self.assertIn("[J]", rep["gbt7714"][2])

    def test_wsc_bridge_offline_fallback_and_bt_multi_judge_arena(self) -> None:
        from writehub.adapters.wsc_bridge import evaluate_nli_entailment, fetch_claim_packs, probe_wsc_stack
        from writehub.mcp_server import handle_jsonrpc_request
        from writehub.plugins.copy_arena import rank_copy_variants

        st = probe_wsc_stack(sidecar_url="http://127.0.0.1:9")
        self.assertIn("sidecar_live", st)
        self.assertFalse(st["sidecar_live"])

        nli = evaluate_nli_entailment("Latency is 2ms.", "Latency is 2ms.", sidecar_url="http://127.0.0.1:9")
        self.assertEqual(nli["status"], "unavailable")

        packs = fetch_claim_packs([], max_docs=2)
        self.assertEqual(packs, [])

        arena = rank_copy_variants(
            [
                "实测 P99 延迟从 48ms 降至 1.2ms，包含 3 个 CLI 脚本与完整回滚步骤，仅限 Windows 11 环境使用。",
                "赋能千行百业的一站式终极神器，带你实现算力质的飞跃，错过再等一年！",
                "支持离线 SQLite WAL 模式，内存占用稳定在 34MB，提供一键切换开关。",
            ],
            domain_id="open_source_launch",
        )
        self.assertGreaterEqual(len(arena["judge_profiles"]), 5)
        self.assertEqual(arena["winner_index"], 0)
        self.assertTrue(all("judge_votes" in m for m in arena["pairwise_matches"]))

        mcp_res = handle_jsonrpc_request(
            {
                "jsonrpc": "2.0",
                "id": 77,
                "method": "tools/call",
                "params": {"name": "writehub_cite_check", "arguments": {"bib_or_tex": "@book{knuth84, title={The TeXbook}, author={Knuth, Donald}, year={1984}, publisher={Addison-Wesley}}"}},
            },
            profile="studio",
        )
        sc = mcp_res["result"]["structuredContent"]
        self.assertIn("[M]", sc["gbt7714"][0])


if __name__ == "__main__":
    unittest.main()
