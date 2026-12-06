"""Regression cases for Unicode diagnostics, pack invalidation and term frequencies."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from writehub.kernel._pack_compiler import compile_pack_bytes, compile_trie_regex, load_packs_snapshot
from writehub.kernel.fast_core import get_ir
from writehub.kernel.rule_engine import _resolve_packs, _run_pack, builtin_packs_gen
from writehub.kernel.tokenizer import segment_zh_compounds


def findings(text, rules):
    pack = compile_pack_bytes(Path("custom.json"), json.dumps({"rules": rules}).encode())
    return _run_pack(pack, ir=get_ir(text), reg="")


class RulePackEdges(unittest.TestCase):
    def test_overlaps_and_unicode_offsets(self):
        rules = [{"id": word, "literals": [word]} for word in ("ab", "bc", "i", "test")]
        self.assertEqual([x.rule_id for x in findings("abc", rules)], ["ab", "bc"])
        result = findings("abc\n\u0130\nTEST", rules)
        self.assertEqual([(x.rule_id, x.excerpt, x.line) for x in result],
                         [("ab", "ab", 1), ("bc", "bc", 1), ("i", "\u0130", 2), ("test", "TEST", 3)])

    def test_occurrences_and_zero_limit(self):
        result = findings("Cat dog CAT", [
            {"id": "all", "literals": ["cat", "dog"], "kind": "occurrence", "max_count": 2},
            {"id": "none", "patterns": ["cat"], "max_hits_reported": 0}])
        self.assertEqual(len(result), 1)
        self.assertIn("count=3", result[0].message)

    def test_invalid_rule_isolated_and_code_mask_respected(self):
        result = findings("First\n`raw`", [
            {"id": "bad", "patterns": ["first"], "message": "{typo}"},
            {"id": "masked", "literals": ["raw"]},
            {"id": "raw", "literals": ["raw"], "mask_code": False}])
        self.assertEqual([x.rule_id for x in result], ["invalid-rule-pack", "raw"])
        self.assertEqual(result[1].line, 2)

    def test_pack_ids_stay_in_configured_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            packs = root / "packs"
            packs.mkdir()
            (root / "outside.json").write_text("{}")
            (packs / "inside.json").write_text("{}")
            self.assertEqual(_resolve_packs(["../outside", str(root / "outside"), "inside"], packs, {}),
                             [packs / "inside.json"])

    def test_long_literal(self):
        word = "a" * 2000
        self.assertEqual(compile_trie_regex([word, "a"]).match(word).group(), word)

    def test_snapshot_matches_source_directory_and_recovers_invalid_content(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"WRITEHUB_HOME": tmp, "WRITEHUB_NO_CACHE": ""}):
            root = Path(tmp)
            for name in ("a", "b"):
                folder = root / name
                folder.mkdir()
                source = folder / "custom.json"
                source.write_text(json.dumps({"pack_id": name, "rules": []}))
                os.utime(source, ns=(1000000000, 1000000000))
                self.assertEqual(load_packs_snapshot(folder)["custom"]["pack_id"], name)
            snap = root / "data" / "packs_compiled.pkl"
            data = json.loads(snap.read_text())
            data["raw_packs"] = {"custom": "!"}
            snap.write_text(json.dumps(data))
            self.assertEqual(load_packs_snapshot(folder)["custom"]["pack_id"], "b")

    def test_default_pack_directory_restored_after_explicit_lookup(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            with patch.dict(os.environ, {"WRITEHUB_PACKS_DIR": a}):
                first = builtin_packs_gen()
                second = builtin_packs_gen(Path(b))
                third = builtin_packs_gen()
                self.assertLess(first, second)
                self.assertLess(second, third)
            builtin_packs_gen()  # Release the temporary watcher before directory removal.

    def test_weighted_compounds_preserve_counts_and_order(self):
        sentence = "\u4eca\u5929\u590d\u6838\u6838\u5fc3\u6d41\u7a0b\u4e0e\u5173\u952e\u6307\u6807\uff0c\u76d1\u63a7\u6570\u636e\u5e93\u3002"
        result = segment_zh_compounds(sentence * 300)
        self.assertEqual(result, [(token, count * 150) for token, count in segment_zh_compounds(sentence * 2)])
