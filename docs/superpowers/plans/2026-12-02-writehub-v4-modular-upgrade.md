# WriteHub v4.0 Modular Plug-and-Play & 10x Capability Upgrade Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Refactor WriteHub from v3.0's monolithic `plugins.pyz` into a `modules.json`-governed, physically detachable 6-layer plug-and-play v4.0 architecture (Spec vs. Status strictly separated, `<= 400` LOC per modular file, zero-break `enable | disable | swap`) with 5 built-in engineering governance gates (`arch-audit`, `eval`, `profile`, `review-pack`, `upgrade-check`) and 12 tenfold (10x) writing, verification, citation, rendering, and studio capabilities.

**Architecture:** Register all feature modules (`plugins/`, `renderers/`, `adapters/`, `surfaces/`) and 8 capability provider slots (`nli_verifier`, `citation_index`, `search_crawl`, `rewrite_llm`, `council_orchestrator`, `pdf_typesetter`, `docx_renderer`, `visual_card_renderer`) in one tracked declarative `modules.json`: modules declare `uses_slots` unidirectionally (loader auto-derives reverse `used_by` blast radius per slot), `required_paths`, `contracts: {inputs, outputs, owned_tables, read_grants}`, `verify_cmd`, `upgrade_policy: {verify_cmd, rollback_cmd}`, `upstream` SPDX license, `kill_switch` thresholds, plus `tombstones` preventing retired artifacts (`writehub/plugins.pyz`, `size_half_passed`) from returning. Runtime overrides write strictly to `$WRITEHUB_HOME/local/modules-override.json` (plus `WRITEHUB_DISABLE_MODULES` / `WRITEHUB_SLOT_<SLOT>` env vars), while the 4-state contract machine (`READY | DETACHED | SKIPPED | BROKEN`), K8s-style receipts (`generation == observed_generation`, SHA-256 fingerprints, conditions), and append-only hash-chained changelogs (`modules-changelog.jsonl`) emit out-of-tree to `$WRITEHUB_HOME/data/status/`.

**Architecture Diagram:**

```mermaid
flowchart TB
    MF["modules.json (Single Declarative Registry: Modules + 8 Capability Slots + Contracts + Kill-Switches)"] --> BUS["kernel/module_bus.py (enable | disable | swap + Out-of-Tree Status Receipts)"]
    SUR["surfaces/ (cli, mcp_server, http_server, pipeline, inspector, bootstrap, hooks, tui)"] --> BUS
    BUS --> PLG["plugins/ (<=400 LOC/file: claim_graph, dynamic_rubric, xray_engine/, manuscript_engine, preference_learner, canon_engine, ...)"]
    BUS --> RND["renderers/ (docx_native/, svg_cards, wechat_html, srt_captions, markdown_views)"]
    BUS --> ADP["adapters/ (cite_verifier/, wsc_bridge, collab_bridge, typst_compiler, rewrite_runner)"]
    PLG & RND & ADP --> KRN["kernel/ (contracts, tokenizer, fast_core, transcreate_ir, polisher_core, registry, rule_engine, store, migrations, telemetry, arch_linter, sanitize_audit)"]
    KRN --> PCK["packs/*.json (600+ 4-Layer Rules -> packs_compiled.pkl)"]
```

**Tech Stack:** Python >= 3.10 standard library (`dependencies = []`), SQLite WAL + FTS5 + `set_authorizer`, `zlib` / `hashlib.blake2s` / `ast` / `zipfile` / `xml.etree.ElementTree`, vanilla ES2022 + CSS Grid (`public/`), optional local bridges (`WebSearchCrawl` Vulkan `llama.cpp` + `crawl-kit`, `CollabHub :5290`, Apache-2.0 `typst`, Crossref/OpenAlex/Semantic Scholar/arXiv/DBLP REST APIs).

**Spec:** [2026-12-02-writehub-v4-modular-design.md](../specs/2026-12-02-writehub-v4-modular-design.md)

## Global Constraints

- `requires-python = ">=3.10"` and `dependencies = []` in [pyproject.toml](../../../pyproject.toml); code must compile cleanly on Python 3.10 and 3.12 (zero backslashes inside f-string `{...}` expressions).
- Single declarative `modules.json` at repo root (`spec_immutable_at_runtime: true`): never scatter hardcoded module paths/ports across scripts, declare `uses_slots` unidirectionally on modules so `module_bus` derives reverse `used_by` per slot automatically, enforce `tombstones` on retired artifacts, and never write live probe timestamps or toggle mutations back into `modules.json` (emit status receipts to `$WRITEHUB_HOME/data/status/module-status.json` and hash-chained changelogs to `$WRITEHUB_HOME/data/status/modules-changelog.jsonl`).
- Standard 4-space PEP 8 formatting, module docstrings, public type annotations, **`<= 400` lines per `.py` file** (split larger units into `<slot>/<id>/` subpackages with private `_*` submodules), and zero bare `except:` or silent `except Exception: pass`.
- Strict import DAG enforced by `wh arch-audit`: `kernel/*` imports only stdlib + `kernel.*`; `plugins/*`, `renderers/*`, and `adapters/*` never import each other directly (neither via `import` nor literal `importlib.import_module`), routing cross-slot calls exclusively through `module_bus.invoke_capability(..., fallback_fn=...)`.
- Zero-break detach & hot-swap: disabling, swapping, or physically deleting any `<id>.py` or `<id>/` under `plugins/`, `renderers/`, or `adapters/` (`wh module enable | disable | swap | verify`, `WRITEHUB_DISABLE_MODULES`, `WRITEHUB_SLOT_<SLOT>`) must report `DETACHED` cleanly with zero crashes and zero false-positive red alerts in health checks, linters, builds, or evals.
- Zero cloud API keys in WriteHub; `wh evolve` writes strictly to `$WRITEHUB_HOME/local/evolved/` and SQLite; zero personal paths, private proxy/Tailnet IPs, GPL/AGPL/LGPL/SSPL code, or Unicode middle dots (`U+00B7` / `U+30FB`) anywhere in the repository (`wh sanitize . --strict` passes with 0 findings).

## Review Focus

1. **Dynamic cross-slot stealth imports**: A plugin calling `importlib.import_module("writehub.adapters.wsc_bridge")` would bypass naive `ast.Import` checks and break delete-safety; `arch_linter.py` must reject cross-slot string literals in `import_module` / `__import__` (tested in Task 2).
2. **Equal-length mid-document numeric edits & pack cache staleness**: Editing `"Latency is 12ms"` to `"Latency is 99ms"` in the middle of a >200-char document leaves `(len, text[:32], text[-32:])` unchanged; `fast_core.py` must key caches by full-bytes `blake2s(digest_size=16)` and invalidate `packs_compiled.pkl` on file `(mtime_ns, size)` change (tested in Task 3).
3. **Thousands-grouped numbers, cross-scale SI units & swapped/negated claims**: `"1,200,000 users"`, `"1.5s"` vs `"1500ms"`, `"失败率 42%"` vs `"通过率 42%"`, and swapped `"CPU 98%, Cache 15%"` must normalize and verify accurately without comma-splitting false alarms or polarity false-greens (tested in Task 4).
4. **PUA token tampering during `--tier agent` commit**: If an external agent alters, drops, or corrupts any `\uE000WH_<nonce>_<idx>_<sha8>\uE001` placeholder or math invariant during `commit_rewrite_checkpoint`, `rewrite_runner.py` must roll back 100% to the original text with `invariants_verified=False` (tested in Task 6).
5. **XML/SVG entity injection & control characters in native renderers**: Drafts containing raw `&`, `<script>`, quotes, or ASCII control chars (`\x00-\x08`, `\x0b`, `\x0c`, `\x0e-\x1f`) must still emit valid XML-parseable `.docx` (`word/document.xml`) and `.svg` files without `ElementTree.ParseError` (tested in Task 8).

---

### Task 1: Declarative `modules.json`, Six-Layer Decomposition (`<= 400` LOC), `module_bus` (`enable|disable|swap|verify`) & Spec/Status Separation

**Files:**
- Create declarative registry: `modules.json` (declaring `schema_version: "writehub-modules/v1"`, `generation: 1`, `license_policy`, `constraints: {max_pack_file_loc: 400, forbid_cross_pack_imports: true, forbid_middle_dot: true, spec_immutable_at_runtime: true, status_output_rel: "status/module-status.json", changelog_output_rel: "status/modules-changelog.jsonl"}`, `tombstones` sealing `writehub/plugins.pyz` & `size_half_passed`, 8 `capability_slots`, and all module specs with `uses_slots`, `required_paths`, `contracts`, `verify_cmd`, `upgrade_policy`, `upstream`, `kill_switch`)
- Modify: [__init__.py](../../../writehub/__init__.py), [pyproject.toml](../../../pyproject.toml), [pack_pyz.py](../../../scripts/pack_pyz.py)
- Remove binary lock: `writehub/plugins.pyz`, `writehub/contracts.py`, `writehub/fast_core.py` (relocated into `writehub/kernel/` with shim re-exports)
- Create (`<= 400` LOC per file, splitting larger modules into subpackages): `writehub/kernel/{__init__.py,contracts.py,module_bus.py,fast_core.py,polisher_core.py,registry.py,rule_engine.py,store.py,sanitize_audit.py}`, `writehub/plugins/{__init__.py,claim_graph.py,evidence_lock.py,dynamic_rubric.py,stylometry_v2.py,voice_dna.py,preference_learner.py,manuscript_engine.py,canon_engine.py,editorial_council.py,copy_arena.py,compliance_guard.py,conversion_engine.py,degeneration_guard.py,translationese_guard.py,revision_guard.py,span_lock.py,script_bridge.py}`, `writehub/plugins/xray_engine/{__init__.py,_academic.py,_patent_gov.py}`, `writehub/renderers/{__init__.py,wechat_html.py,srt_captions.py,markdown_views.py}`, `writehub/adapters/{__init__.py,research_engine.py,collab_bridge.py}`, `writehub/surfaces/{__init__.py,auditor.py,blueprints.py,longform_planner.py,recipes.py,deriver.py,batch_runner.py,cli.py,mcp_server.py,http_server.py,hooks.py,hud.py,tui.py}`
- Modify existing tests for source-tree lookup: [test_compliance_conversion_span.py](../../../tests/test_compliance_conversion_span.py), [test_stylometry_voice_council.py](../../../tests/test_stylometry_voice_council.py), [test_v3_omni_deep_dogfood.py](../../../tests/test_v3_omni_deep_dogfood.py)
- Test: `tests/test_modular_detachment.py`

**Interfaces:**
- Produces in `writehub.kernel.module_bus`:
  - `load_modules_manifest(repo_dir: Optional[Path] = None) -> Dict[str, Any]` (reads tracked `modules.json` read-only and computes reverse `used_by` blast radius for every capability slot from module `uses_slots`)
  - `discover_slot_modules(slot: Optional[str] = None, *, include_disabled: bool = False) -> List[ModuleDescriptor]`
  - `set_module_override(module_id: str, *, enabled: bool, home_dir: Optional[Path] = None) -> Dict[str, Any]` & `swap_slot_provider(slot_name: str, provider_id: str, *, home_dir: Optional[Path] = None) -> Dict[str, Any]` (writes non-mutating overrides to `$WRITEHUB_HOME/local/modules-override.json` and append-only hash-chained entry to `$WRITEHUB_HOME/data/status/modules-changelog.jsonl`, leaving `modules.json` SHA-256 untouched)
  - `emit_status_receipt(*, home_dir: Optional[Path] = None) -> Dict[str, Any]` (evaluates 4-state contract machine `READY | DETACHED | SKIPPED | BROKEN` against `required_paths`, writes `generation == observed_generation`, `manifest_sha256`, `slot_used_by`, and K8s-style conditions to `$WRITEHUB_HOME/data/status/module-status.json`)
  - `verify_modules(module_id: Optional[str] = None) -> Dict[str, Any]` (runs fast zero-cost contract + tombstone checks; marks disabled modules `DETACHED`/`SKIPPED` with 0 false-positive red alerts and catches missing `required_paths` on enabled modules as `BROKEN`)
  - `invoke_capability(capability: str, payload: Mapping[str, Any], *, fallback_fn: Callable[[], Any], timeout_sec: float = 5.0) -> Dict[str, Any]`
- Produces in `writehub.__init__`: `__version__ = "4.0.0"` + `sys.meta_path` alias finder mapping all 40 legacy `writehub.<name>` imports to their v4 subpackages.
- Produces CLI `wh module [list|status|verify|enable|disable|swap]` (with alias `wh modules`) & MCP `writehub_modules` (in `full` profile).

- [ ] **Step 1: Write the failing detachment & legacy-shim test suite in `tests/test_modular_detachment.py`**

```python
import importlib, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

class ModularDetachmentTests(unittest.TestCase):
    def test_legacy_imports_and_manifest_discovery(self):
        import writehub
        self.assertEqual(writehub.__version__, "4.0.0")
        for legacy in ("contracts", "fast_core", "polisher", "auditor", "claim_graph", "xray_engine", "cli", "mcp_server"):
            mod = importlib.import_module(f"writehub.{legacy}")
            self.assertIsNotNone(mod)
        from writehub.kernel.module_bus import discover_slot_modules
        slots = {m.slot for m in discover_slot_modules()}
        self.assertEqual(slots, {"plugin", "renderer", "adapter", "surface"})

    def test_physical_deletion_of_plugins_adapters_renderers_never_crashes_core(self):
        repo = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "wh_stripped"
            shutil.copytree(repo / "writehub", dst / "writehub")
            shutil.copytree(repo / "packs", dst / "packs")
            shutil.rmtree(dst / "writehub" / "adapters")
            shutil.rmtree(dst / "writehub" / "plugins" / "xray_engine")
            (dst / "writehub" / "plugins" / "canon_engine.py").unlink()
            (dst / "writehub" / "renderers" / "srt_captions.py").unlink()
            code = (
                "import json; from writehub.auditor import run_unified_audit; "
                "from writehub.polisher import polish_text; from writehub.deriver import derive_multi_views; "
                "from writehub.mcp_server import handle_jsonrpc_request; "
                "rep = run_unified_audit('# Title\\n\\nClean factual sentence.', 'tech_security_report'); "
                "pol = polish_text('值得注意的是，测试通过。', domain_id='everyday_writing'); "
                "drv = derive_multi_views('# Title\\n\\nBody.', ['wechat']); "
                "det = handle_jsonrpc_request({'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'writehub_canon_check','arguments':{'canon_ir':{'characters':{}},'unit_texts':{}}}}); "
                "print(json.dumps({'passed': rep.passed, 'pol': pol['invariants_verified'], 'drv': len(drv), 'det_status': det['result']['structuredContent']['status']}))"
            )
            out = subprocess.check_output([sys.executable, "-c", code], cwd=str(dst), text=True)
            data = __import__("json").loads(out)
            self.assertTrue(data["passed"] and data["pol"])
            self.assertEqual(data["drv"], 1)
            self.assertEqual(data["det_status"], "module_detached")
```

- [ ] **Step 2: Run `python -m unittest tests/test_modular_detachment.py -v` to verify it fails**
  - Expected: FAIL (`AssertionError: '3.0.0' != '4.0.0'` and `ModuleNotFoundError: No module named 'writehub.kernel'`).

- [ ] **Step 3: Create `modules.json`, unpack `plugins.pyz` into 4-space PEP 8 (`<= 400` LOC/file) modules, implement `kernel/module_bus.py` (4-state contract machine + hash-chained changelog + reverse `used_by` derivation) + legacy `sys.meta_path` shim, and update `scripts/pack_pyz.py` to write optional archive to `dist/plugins.pyz` without mutating `writehub/`**
  - When an optional module backing a standalone MCP/CLI tool (`canon_engine`, `xray_engine`, `manuscript_engine`, `copy_arena`, `research_engine`) is missing or disabled via `set_module_override`, return `{"ok": False, "status": "module_detached", "module_id": ..., "fallback_hint": ...}` instead of raising `ModuleNotFoundError`.
  - Update `tests/test_compliance_conversion_span.py`, `tests/test_stylometry_voice_council.py`, and `tests/test_v3_omni_deep_dogfood.py` to scan the readable `writehub/**/*.py` source tree instead of requiring `writehub/plugins.pyz` in-place.

- [ ] **Step 4: Run `python -m unittest discover -s tests -p "test_*.py" -v` to verify all legacy + new detachment tests pass**
  - Expected: PASS (`0` errors, `0` failures).

- [ ] **Step 5: Commit Task 1**
  - `git add -A && git commit -m "refactor(kernel): decompose plugins.pyz into 6-layer detachable slot architecture"`

---

### Task 2: Governance Spine Part A — `arch_linter`, `migrations`, `telemetry` & `inspector`

**Files:**
- Create: `writehub/kernel/arch_linter.py`, `writehub/kernel/migrations.py`, `writehub/kernel/telemetry.py`, `writehub/surfaces/inspector.py`, `docs/provenance.json`
- Modify: `writehub/kernel/store.py`, `writehub/kernel/contracts.py`, `writehub/surfaces/cli.py`, `writehub/surfaces/http_server.py`
- Test: `tests/test_governance_spine.py`

**Interfaces:**
- Consumes: `discover_slot_modules` from `writehub.kernel.module_bus`.
- Produces:
  - `writehub.kernel.arch_linter.audit_architecture(repo_root: Optional[Path] = None, *, strict: bool = True) -> Dict[str, Any]` (`passed`, `files_checked`, `max_file_lines`, `violations`: checks layer DAG, cross-slot static & literal `importlib.import_module` bans, **`<= 400` LOC/file**, zero bare `except:` / silent `except Exception: pass`, Python 3.10 f-string backslash ban, `modules.json` completeness + `tombstones` enforcement + forbidden SPDX prefix ban `GPL/AGPL/LGPL/SSPL`, SQLite `set_authorizer` table-ownership verification against `owned_tables`/`read_grants`, and `SURFACE_EXPOSURE_MATRIX` alignment).
  - `writehub.kernel.migrations.migrate_database(db_path: Path, *, backup_dir: Optional[Path] = None, target_version: int = 4) -> Dict[str, Any]` & `rollback_database(db_path: Path, snapshot_path: Path) -> Dict[str, Any]`.
  - `writehub.kernel.telemetry.TelemetryLedger(db_path: Optional[Path] = None)` (`record_event`, `record_rule_override`, `summarize_hotspots` — auto-disabled when `unittest` is active unless `db_path` is passed explicitly).
  - `writehub.surfaces.inspector`: `profile_pipeline(text: str, domain_id: str = "tech_security_report", iterations: int = 10) -> Dict[str, Any]`, `build_review_pack(repo_root: Optional[Path] = None, git_range: str = "") -> Dict[str, Any]`, `check_upgrade_readiness(repo_root: Optional[Path] = None) -> Dict[str, Any]`.
  - CLI commands (`CLI + HTTP :5292`, excluded from MCP per spec): `wh arch-audit`, `wh profile`, `wh review-pack`, `wh upgrade-check`.

- [ ] **Step 1: Write failing tests in `tests/test_governance_spine.py` (including Review Focus #1 stealth `importlib.import_module` check, bare-except ban, `>400` LOC guard, `tombstones` guard, atomic SQLite backup+rollback, and SHA-256 `review-pack` receipt)**

```python
import tempfile, unittest
from pathlib import Path

class GovernanceSpineTests(unittest.TestCase):
    def test_arch_linter_passes_repo_and_catches_dynamic_cross_slot_import(self):
        from writehub.kernel.arch_linter import audit_architecture
        rep = audit_architecture(strict=True)
        self.assertTrue(rep["passed"], rep["violations"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "writehub" / "kernel").mkdir(parents=True)
            (root / "writehub" / "plugins").mkdir(parents=True)
            (root / "writehub" / "plugins" / "bad_plug.py").write_text(
                '"""Bad."""\nimport importlib\nMODULE_MANIFEST = {"id":"bad","slot":"plugin","version":"4.0.0","capabilities":[],"fallback":"none"}\n'
                'def f():\n    try:\n        return importlib.import_module("writehub.adapters.wsc_bridge")\n    except Exception:\n        pass\n',
                encoding="utf-8",
            )
            bad = audit_architecture(root, strict=True)
            codes = {v["code"] for v in bad["violations"]}
            self.assertIn("cross-slot-import", codes)
            self.assertIn("silent-bare-except", codes)

    def test_sqlite_atomic_backup_migration_and_rollback(self):
        import sqlite3
        from writehub.kernel.migrations import migrate_database, rollback_database
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "wh.sqlite"
            bak = Path(tmp) / "backups"
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE writing_memories (slug TEXT PRIMARY KEY);")
                c.execute("INSERT INTO writing_memories VALUES ('v2_item');")
                c.execute("PRAGMA user_version = 2;")
            res = migrate_database(db, backup_dir=bak, target_version=4)
            self.assertTrue(res["ok"] and Path(res["backup_path"]).is_file())
            with sqlite3.connect(db) as c:
                c.execute("DELETE FROM writing_memories;")
            rb = rollback_database(db, Path(res["backup_path"]))
            self.assertTrue(rb["ok"])
            with sqlite3.connect(db) as c:
                rows = c.execute("SELECT slug FROM writing_memories").fetchall()
                self.assertEqual(rows[0][0], "v2_item")
```

- [ ] **Step 2: Run `python -m unittest tests/test_governance_spine.py -v` to verify failure**
  - Expected: FAIL (`ModuleNotFoundError: No module named 'writehub.kernel.arch_linter'`).

- [ ] **Step 3: Implement `arch_linter.py`, `migrations.py` (adding `verified_citations`, `pua_checkpoints`, and `telemetry_events` tables at `user_version = 4`), `telemetry.py`, `inspector.py`, `docs/provenance.json`, and wire CLI/HTTP routes (`/api/arch-audit`, `/api/profile`, `/api/review-pack`, `/api/upgrade-check`)**
  - Fix any existing `.py` file in `writehub/` flagged by `audit_architecture(strict=True)` (such as >400 lines or missing docstrings) until `wh arch-audit --strict` reports `0` violations.

- [ ] **Step 4: Run `python -m unittest tests/test_governance_spine.py -v` and `python -m writehub.cli arch-audit --strict --json`**
  - Expected: PASS with `"passed": true, "violations": []`.

- [ ] **Step 5: Commit Task 2**
  - `git add -A && git commit -m "feat(governance): add AST arch-audit, atomic SQLite migrations, profiler, and review-pack"`

---

### Task 3: Unified Reading-Beat Tokenizer, DAG+PMI Term Extractor, 128-Bit Cache & 600+ Layered Rule Packs

**Files:**
- Create: `writehub/kernel/tokenizer.py`
- Modify: `writehub/kernel/fast_core.py`, `writehub/kernel/rule_engine.py`, `writehub/plugins/voice_dna.py`, `writehub/kernel/store.py`, `packs/*.json` (all 23 domain packs expanded across 4 linguistic layers)
- Test: `tests/test_tokenizer_and_packs_v4.py`

**Interfaces:**
- Produces in `writehub.kernel.tokenizer`:
  - `tokenize_reading_beats(text: str) -> List[str]` (treats each Hanzi, intact Latin/code word, and formatted number `1,200.5%`/`0.028ms` as 1 atomic beat without dropping non-CJK tokens in mixed sentences)
  - `segment_zh_compounds(text: str, *, top_k: int = 16) -> List[Tuple[str, int]]` (15KB core compound lexicon DAG + in-document bigram/trigram PMI & left/right accessor entropy so `"核心流程"` and `"关键指标"` stay whole instead of slicing into `"核心流"` / `"程并锁"`)
- Updates `writehub.kernel.fast_core`:
  - `_fast_key(text: str) -> bytes` using `hashlib.blake2s(text.encode("utf-8", errors="surrogatepass"), digest_size=16).digest()`
  - Disk-backed compiled pack snapshot `$WRITEHUB_HOME/data/packs_compiled.pkl` keyed by `(SCHEMA_VERSION, pack_files_signature)`
  - `run_benchmark(iterations: int = 60)` replacing `size_half_passed` with `modular_health_passed` (`zero_third_party_deps`, `kernel_bytes <= 160_000`, `cold_audit_ms <= 4.0`, `speed_100x_passed`).

- [ ] **Step 1: Write failing tests in `tests/test_tokenizer_and_packs_v4.py` (including Review Focus #2 equal-length mid-doc numeric edit cache invalidation, mixed CJK+EN sentence length accuracy, `voice_dna` intact compound terms, and `>= 600` compiled rules under `<3.5ms` cold audit)**

```python
import unittest
from writehub.auditor import run_unified_audit
from writehub.fast_core import compute_text_metrics, default_packs_dir
from writehub.voice_dna import extract_voice_dna

class TokenizerAndPacksV4Tests(unittest.TestCase):
    def test_bilingual_sentence_beats_and_intact_chinese_compounds(self):
        m = compute_text_metrics("WriteHub v4.0 在 Windows 11 Pro (Python 3.12) 上实现了 0.028ms 延迟。")
        self.assertGreaterEqual(m["sentence_mean"], 14.0)
        terms = extract_voice_dna("我今天拆解了核心流程并锁定了关键指标，随后复核了核心流程与关键指标。")["signature_terms"]
        self.assertIn("核心流程", terms)
        self.assertIn("关键指标", terms)
        self.assertNotIn("核心流", terms)

    def test_mid_doc_equal_len_edit_invalidates_cache(self):
        pad = "这是一段固定前后缀用于测试哈希缓存一致性的标准技术说明文本。" * 3
        ev = "Latency is 12ms."
        a1 = run_unified_audit(f"{pad} Latency is 12ms. {pad}", "tech_security_report", evidence_text=ev)
        a2 = run_unified_audit(f"{pad} Latency is 99ms. {pad}", "tech_security_report", evidence_text=ev)
        self.assertTrue(a1.passed)
        self.assertFalse(a2.passed)

    def test_packs_expanded_beyond_600_rules(self):
        import json
        total = sum(len(json.loads(p.read_text("utf-8"))["rules"]) for p in default_packs_dir().glob("*.json"))
        self.assertGreaterEqual(total, 600)
```

- [ ] **Step 2: Run `python -m unittest tests/test_tokenizer_and_packs_v4.py -v` to verify failure**
  - Expected: FAIL (`"核心流"` present, `total == 76 < 600`).

- [ ] **Step 3: Implement `kernel/tokenizer.py`, wire into `fast_core.py`, `voice_dna.py`, and `store._tok`, upgrade `_fast_key` to 128-bit `blake2s` + `packs_compiled.pkl` snapshot caching, and expand all 23 `packs/*.json` to 600+ curated rules (covering general EN/ZH AI-slop, register cadence, 32-domain vertical guardrails, and scholarly verb-to-evidence calibration while keeping formal-register exemptions clean)**

- [ ] **Step 4: Run `python -m unittest discover -s tests -p "test_*.py" -v` and `python -m writehub.cli bench --iterations 40 --json`**
  - Expected: PASS with `total_rules >= 600` and `speed_100x_passed == true`.

- [ ] **Step 5: Commit Task 3**
  - `git add -A && git commit -m "feat(kernel,packs): add unified beat tokenizer, PMI compound extractor, blake2s cache, and 600+ layered rules"`

---

### Task 4: Next-Gen Atomic Claim Graph (`FinGround` 5-Tuple + Arithmetic) & `zlib` Info-Gain + `PARL` Dynamic Rubric

**Files:**
- Modify: `writehub/plugins/evidence_lock.py`, `writehub/plugins/claim_graph.py`, `writehub/plugins/dynamic_rubric.py`
- Test: `tests/test_claim_graph_and_rubric_v4.py`

**Interfaces:**
- Updates `build_claim_evidence_graph(draft_text: str, evidence_text: str = "", *, evidence_ledger: Optional[EvidenceLedger] = None, strict_provenance: bool = True, doc_ir: Any = None, use_local_nli: bool = False) -> Dict[str, Any]`:
  - Extracts 5-tuples `(subject_tokens, metric_name, polarity_sign, canonical_float, base_unit)` with thousands-comma (`1,200` -> `1200.0`), `万`/`亿` (`1.2万` -> `12000.0`), and SI unit conversion (`s->ms *1000`, `min->ms *60000`, `gb->mb *1024`, `tb->mb *1048576`).
  - Blocks `polarity_inverted` (`失败/错误/上升/宕机/亏损` vs `通过/成功/下降/零宕机/盈利`), `entity_metric_swapped` (`CPU 98%, Cache 15%` vs `CPU 15%, Cache 98%`), and verifies derived ratios/deltas (`speedup = a/b`, `delta_pct = (b-a)/a` within `±2%` tolerance).
  - When `use_local_nli=True`, invokes `module_bus.invoke_capability("nli_entailment", ...)` with deterministic 5-tuple fallback.
- Updates `induce_dynamic_standard` & `evaluate_against_standard` in `writehub/plugins/dynamic_rubric.py`:
  - Computes `zlib` marginal paragraph compression gain `marginal_info_gain_min` & `ncd_to_exemplars`, `yules_k`, and `within_passage_iqr_spread`.
  - Runs `PARL` discriminative self-validation against 3 synthetic negatives (cliche-stuffed template, token-shuffled/nonsense gibberish, metric-stripped hollow prose) and marks `discriminative_margin` & blocks gibberish/boilerplate drafts (`calibration_score < 55`, `band_alignment = "divergent"`).

- [ ] **Step 1: Write failing tests in `tests/test_claim_graph_and_rubric_v4.py` (covering Review Focus #3 polarity inversion, swapped metrics, comma-grouped numbers, unit conversion, arithmetic speedup check, and gibberish rejection)**

```python
import unittest
from writehub.claim_graph import build_claim_evidence_graph
from writehub.dynamic_rubric import evaluate_against_standard, induce_dynamic_standard

class ClaimGraphAndRubricV4Tests(unittest.TestCase):
    def test_claim_graph_thousands_units_polarity_swap_and_arithmetic(self):
        self.assertTrue(build_claim_evidence_graph("Served 1,200 active users in 1.5s.", "Served 1200 active users in 1500ms.")["passed"])
        neg = build_claim_evidence_graph("测试通过率高达 42%，保障 3 个节点零宕机。", "测试失败率升至 42%，导致 3 个节点宕机。")
        self.assertFalse(neg["passed"])
        self.assertEqual(neg["nodes"][0]["status"], "contradicted")
        swp = build_claim_evidence_graph("CPU 占用率高达 98%，缓存命中率仅 15%。", "CPU 占用率仅 15%，缓存命中率高达 98%。")
        self.assertFalse(swp["passed"])
        arith_ok = build_claim_evidence_graph("Latency dropped from 120ms to 15ms, an 8x speedup.", "Baseline latency 120ms; v4 latency 15ms.")
        self.assertTrue(arith_ok["passed"])
        arith_bad = build_claim_evidence_graph("Latency dropped from 120ms to 15ms, a 50x speedup.", "Baseline latency 120ms; v4 latency 15ms.")
        self.assertFalse(arith_bad["passed"])

    def test_dynamic_rubric_rejects_gibberish_and_recap_bloat(self):
        ex = [
            "# 分布式缓存优化实录\n\n我们将热点键分片从单锁拆分为 64 桶无锁环形队列，P99 延迟由 48ms 降至 3.2ms [S1]。\n\n## 压测边界与反例\n\n当单值超过 2MB 时吞吐下降 18%，因此大对象走独立零拷贝通道 [S2]。"
        ]
        spec = induce_dynamic_standard(ex, domain_id="tech_security_report")
        self.assertTrue(spec["self_validation"]["passed"])
        gib = evaluate_against_standard("# Gibberish\n\nBlarg snorf 99% [S1]. Zyxwvut qwerty plugh 42ms.", spec, strict_calibration=True)
        self.assertLess(gib["calibration_score"], 55.0)
        self.assertEqual(gib["band_alignment"], "divergent")
```

- [ ] **Step 2: Run `python -m unittest tests/test_claim_graph_and_rubric_v4.py -v` to verify failure**
  - Expected: FAIL (`neg["passed"]` is `True`, `gib["calibration_score"] == 100.0`).

- [ ] **Step 3: Implement 5-tuple extraction, SI/comma normalization, polarity/swap detection, and `FinGround` ratio/delta arithmetic checker in `evidence_lock.py` + `claim_graph.py`; implement `zlib` marginal gain, NCD, Yule's K, IQR spread, and `PARL` synthetic-negative calibration gate in `dynamic_rubric.py`**

- [ ] **Step 4: Run `python -m unittest discover -s tests -p "test_*.py" -v`**
  - Expected: PASS across all unit and regression suites.

- [ ] **Step 5: Commit Task 4**
  - `git add -A && git commit -m "feat(plugins): upgrade claim_graph with 5-tuple polarity/arithmetic and dynamic_rubric with zlib NCD + PARL gate"`

---

### Task 5: Governance Spine Part B — 6-Suite Quantitative Golden Eval & Adversarial Harness (`wh eval`)

**Files:**
- Create: `evals/__init__.py`, `evals/run_evals.py`, `evals/fixtures/{slop_and_style_gold.json,claim_factuality_gold.json,citation_hallucination_gold.json,invariant_torture_gold.json}`
- Modify: `writehub/surfaces/cli.py`, `writehub/surfaces/http_server.py`, `writehub/surfaces/inspector.py`
- Test: `tests/test_eval_harness.py`

**Interfaces:**
- Produces `evals.run_evals.run_all_evals(*, compare_path: Optional[Path] = None, save_baseline_path: Optional[Path] = None, strict: bool = True) -> Dict[str, Any]` returning `{ok, suites: {slop_style, claim_factuality, citation_hallucination, invariant_torture, detachment_chaos, adversarial_redos_ssrf}, aggregate: {mean_f1, max_formal_fpr, invariant_pass_rate, redos_max_ms}, regression_diff}`.
- Exposes CLI `wh eval [--strict] [--save-baseline PATH] [--compare PATH] [--json]` & HTTP `GET /api/eval`.

- [ ] **Step 1: Write failing tests in `tests/test_eval_harness.py` verifying all 6 suites execute offline in `<3s`, meet gates (`mean_f1 >= 0.90`, `max_formal_fpr <= 0.05`, `invariant_pass_rate == 1.0`, `100KB` ReDoS bomb `< 50ms`), and detect artificial baseline regressions in `--compare`**

```python
import tempfile, unittest
from pathlib import Path

class EvalHarnessTests(unittest.TestCase):
    def test_eval_suites_and_baseline_regression_gate(self):
        from evals.run_evals import run_all_evals
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "baseline.json"
            rep = run_all_evals(save_baseline_path=base, strict=True)
            self.assertTrue(rep["ok"], rep)
            self.assertGreaterEqual(rep["aggregate"]["mean_f1"], 0.90)
            self.assertLessEqual(rep["aggregate"]["max_formal_fpr"], 0.05)
            self.assertEqual(rep["aggregate"]["invariant_pass_rate"], 1.0)
            self.assertLess(rep["aggregate"]["redos_max_ms"], 50.0)
            fake = __import__("json").loads(base.read_text("utf-8"))
            fake["aggregate"]["mean_f1"] = 0.999
            base.write_text(__import__("json").dumps(fake), "utf-8")
            cmp_rep = run_all_evals(compare_path=base, strict=True)
            self.assertFalse(cmp_rep["ok"])
            self.assertTrue(cmp_rep["regression_diff"]["regressed"])
```

- [ ] **Step 2: Run `python -m unittest tests/test_eval_harness.py -v` to verify failure**
  - Expected: FAIL (`ModuleNotFoundError: No module named 'evals'`).

- [ ] **Step 3: Create the 4 golden JSON fixtures in `evals/fixtures/`, implement `evals/run_evals.py` covering all 6 suites (note: citation fixture tests offline verifier logic via deterministic mock index records, wired to `cite_verifier` in Task 7 with structural pre-check now), and connect `wh eval` + `inspector.build_review_pack`**

- [ ] **Step 4: Run `python -m unittest tests/test_eval_harness.py -v` and `python -m writehub.cli eval --strict --json`**
  - Expected: PASS (`"ok": true`).

- [ ] **Step 5: Commit Task 5**
  - `git add -A && git commit -m "feat(evals): add 6-suite offline golden eval and ReDoS/SSRF adversarial harness"`

---

### Task 6: Expanded PUA Syntactic Polisher (`150+` Passes), `rewrite_runner` Checkpoint Engine & `ObjectionIsolator` Pipeline

**Files:**
- Modify: `writehub/kernel/polisher_core.py`, `writehub/kernel/store.py`
- Create: `writehub/adapters/rewrite_runner.py`, `writehub/surfaces/pipeline.py`
- Modify: `writehub/surfaces/cli.py`, `writehub/surfaces/mcp_server.py`, `writehub/surfaces/http_server.py`
- Test: `tests/test_polisher_and_pipeline_v4.py`

**Interfaces:**
- Expands `writehub.kernel.polisher_core.polish_text` deterministic surgery library from 8 to `>= 150` reversible passes across EN/ZH (grandiose macro openers, light-verb nominalizations `对 X 进行了深入的分析 -> 深入分析了 X`, hollow metaphors `构筑了坚实的护城河`, false antithesis, bloated prepositions `in order to -> to`, `has the ability to -> can`, academic over-strong verbs `proves beyond doubt -> demonstrates empirically`).
- Produces in `writehub.adapters.rewrite_runner`:
  - `prepare_rewrite_checkpoint(text: str, *, domain_id: str, operation: str = "refactor", surgical_brief: Sequence[Mapping[str, Any]] = (), store: Optional[WriteHubStore] = None) -> Dict[str, Any]` (persists `checkpoint_id`, `nonce`, `mask_registry`, `original_text`, and returns PUA-masked text + 3-pass `sepia` instructions)
  - `commit_rewrite_checkpoint(checkpoint_id: str, rewritten_masked_text: str, *, store: Optional[WriteHubStore] = None) -> Dict[str, Any]` (verifies every PUA token SHA-8 + `verify_invariants_preserved`; rolls back cleanly to `original_text` if tampered)
  - `run_local_sidecar_rewrite(text: str, *, domain_id: str) -> Dict[str, Any]` (invokes `wsc_bridge` local `llama.cpp` inside PUA mask-restore guard, falling back to deterministic `polish_text`).
- Produces in `writehub.surfaces.pipeline`:
  - `isolate_editorial_objections(audit_report: Mapping[str, Any], *, max_items: int = 5) -> List[Dict[str, Any]]` (strips reviewer jargon/scores/hedging triggers per `arXiv:2610.36717`, emitting pure span-anchored positive instructions)
  - `run_writing_pipeline(text_or_prompt: str, *, action: str = "refactor", domain_id: Optional[str] = None, evidence_text: str = "", tier: str = "deterministic", store: Optional[WriteHubStore] = None) -> Dict[str, Any]`
  - Exposes CLI `wh run` & MCP `writehub_pipeline` (in `core` profile).

- [ ] **Step 1: Write failing tests in `tests/test_polisher_and_pipeline_v4.py` (including the exact v3 flop input `"在这个瞬息万变的技术浪潮中...构筑了坚实的护城河"`, Review Focus #4 tampered PUA rollback, and `ObjectionIsolator` stripping raw reviewer telemetry)**

```python
import tempfile, unittest
from pathlib import Path
from writehub.polisher import polish_text
from writehub.store import WriteHubStore

class PolisherAndPipelineV4Tests(unittest.TestCase):
    def test_polisher_cleans_zh_and_en_slop_while_locking_math(self):
        raw = "在这个瞬息万变的技术浪潮中，WriteHub 以其卓越的架构设计，对核心链路进行了深入的剖析，不仅实现了性能的跨越式升级，更为创作者构筑了坚实的护城河。公式 $$E=mc^2$$ 保持不变。"
        res = polish_text(raw, domain_id="wechat_article", mode="full")
        self.assertTrue(res["invariants_verified"])
        self.assertIn("$$E=mc^2$$", res["polished_text"])
        self.assertLess(len(res["polished_text"]), len(raw) - 10)
        self.assertNotIn("瞬息万变的技术浪潮", res["polished_text"])
        self.assertIn("深入剖析了核心链路", res["polished_text"])

    def test_rewrite_checkpoint_tampered_pua_rolls_back(self):
        from writehub.adapters.rewrite_runner import commit_rewrite_checkpoint, prepare_rewrite_checkpoint
        with tempfile.TemporaryDirectory() as tmp:
            st = WriteHubStore(Path(tmp) / "cp.db")
            orig = "精度达 99.2%，满足 $$a^2+b^2=c^2$$ 约束，详见 \\cite{k26}。"
            prep = prepare_rewrite_checkpoint(orig, domain_id="academic_paper", store=st)
            ok_res = commit_rewrite_checkpoint(prep["checkpoint_id"], prep["masked_text"].replace("满足", "严格符合"), store=st)
            self.assertTrue(ok_res["invariants_verified"])
            self.assertIn("$$a^2+b^2=c^2$$", ok_res["final_text"])
            bad_res = commit_rewrite_checkpoint(prep["checkpoint_id"], "篡改掉所有占位符的坏输出", store=st)
            self.assertFalse(bad_res["invariants_verified"])
            self.assertEqual(bad_res["final_text"], orig)
```

- [ ] **Step 2: Run `python -m unittest tests/test_polisher_and_pipeline_v4.py -v` to verify failure**
  - Expected: FAIL (`"瞬息万变的技术浪潮"` still in `polished_text`, `rewrite_runner` missing).

- [ ] **Step 3: Implement the 150+ reversible syntactic rules in `polisher_core.py`, implement `adapters/rewrite_runner.py` + `surfaces/pipeline.py`, and wire `wh run` & MCP `writehub_pipeline`**

- [ ] **Step 4: Run `python -m unittest discover -s tests -p "test_*.py" -v` and `python -m writehub.cli eval --strict --json`**
  - Expected: PASS with `invariant_pass_rate == 1.0`.

- [ ] **Step 5: Commit Task 6**
  - `git add -A && git commit -m "feat(polisher,pipeline): expand deterministic surgery to 150+ passes and add PUA checkpoint pipeline"`

---

### Task 7: Detachable External Adapters — 5-Source `cite_verifier`, `wsc_bridge` & `collab_bridge` Blind Council

**Files:**
- Create: `writehub/adapters/cite_verifier/{__init__.py,_parsers.py,_providers.py}`, `writehub/adapters/wsc_bridge.py`
- Modify: `writehub/adapters/collab_bridge.py`, `writehub/adapters/research_engine.py`, `writehub/plugins/editorial_council.py`, `writehub/plugins/copy_arena.py`, `writehub/surfaces/cli.py`, `writehub/surfaces/mcp_server.py`, `writehub/surfaces/http_server.py`, `evals/run_evals.py`
- Test: `tests/test_adapters_cite_wsc_collab.py`

**Interfaces:**
- Produces `writehub.adapters.cite_verifier.verify_bibliography(bib_or_tex: str, *, prose_text: str = "", allow_online: bool = False, custom_index: Optional[Sequence[Mapping[str, Any]]] = None, store: Optional[WriteHubStore] = None) -> Dict[str, Any]`:
  - Classifies each reference into `verified | fabricated_not_found | attribute_mismatch | identifier_hijacked | retracted | citation_laundering | offline_syntax_only`.
  - Queries Crossref Polite Pool, OpenAlex (`is_retracted` + Retraction Watch updates), Semantic Scholar, arXiv, and DBLP concurrently when `allow_online=True` (cached in SQLite `verified_citations`), or evaluates against `custom_index` offline in tests/evals.
  - Emits corrected BibTeX and type-accurate GB/T 7714-2015 strings (`[J]`, `[C]`, `[M]`, `[P]`, `[EB/OL]`).
  - Exposed as CLI `wh cite-check` & MCP `writehub_cite_check` (`studio` profile).
- Produces `writehub.adapters.wsc_bridge`:
  - `probe_wsc_stack() -> Dict[str, Any]` (detects `agent-reach`, `crawl`, and local loopback `llama.cpp` sidecar)
  - `fetch_claim_packs(urls_or_queries: Sequence[str], *, max_docs: int = 4) -> List[Dict[str, Any]]` (calls `crawl` / `defuddle` / `pdf_oxide` when present to extract full-text & table Claim-Packs with `quote_sha256`)
  - `evaluate_nli_entailment(claim: str, evidence: str) -> Dict[str, Any]` (calls local Vulkan `llama.cpp` `/v1/chat/completions` with JSON schema constraint when live, else returns `{status: "unavailable"}` so `claim_graph` falls back cleanly).
- Upgrades `copy_arena.rank_copy_variants`: builds genuine multi-judge pairwise preference matrix across 5 orthogonal judge profiles (so cyclic/multi-dimensional trade-offs are solved via real Bradley-Terry MLE rather than single-score sigmoid degeneracy) and optionally dispatches async consensus rounds to `CollabHub :5290` `/api/consensus`.

- [ ] **Step 1: Write failing tests in `tests/test_adapters_cite_wsc_collab.py` covering all 5 `HALLMARK` / `arXiv:2602.05930` compound citation failure modes (Total Fabrication, Attribute Mismatch, DOI Hijacking, Retracted Paper, Citation Laundering), accurate GB/T 7714 type tags, `wsc_bridge` offline fallback, and multi-judge Bradley-Terry ranking**

```python
import unittest

class CiteWscCollabAdapterTests(unittest.TestCase):
    def test_cite_verifier_catches_compound_deception_and_retractions(self):
        from writehub.adapters.cite_verifier import verify_bibliography
        bib = """
        @article{real2024, title={Attention Is All You Need}, author={Vaswani, Ashish}, year={2017}, doi={10.5555/3295222.3295349}, journal={NeurIPS}}
        @article{hijack2025, title={Quantum Prompt Alchemy for Free}, author={Smith, John}, year={2025}, doi={10.5555/3295222.3295349}, journal={ICLR}}
        @article{retracted2023, title={Fraudulent Superconductor}, author={Dias, Ranga}, year={2023}, doi={10.1038/s41586-023-05742-0}, journal={Nature}}
        @article{ghost2026, title={Nonexistent Hyperbolic Slop Transformer}, author={Nobody, A.}, year={2026}, journal={ACL}}
        """
        idx = [
            {"doi": "10.5555/3295222.3295349", "title": "Attention Is All You Need", "authors": ["Vaswani"], "year": 2017, "venue": "NeurIPS", "retracted": False, "entry_type": "conference", "abstract": "Transformer sequence transduction architecture based solely on attention mechanisms."},
            {"doi": "10.1038/s41586-023-05742-0", "title": "Fraudulent Superconductor", "authors": ["Dias"], "year": 2023, "venue": "Nature", "retracted": True, "entry_type": "journal", "abstract": "Room-temperature superconductivity claim."},
        ]
        prose = "We use attention \\cite{real2024}, cite \\cite{hijack2025}, \\cite{retracted2023}, and \\cite{ghost2026}."
        rep = verify_bibliography(bib, prose_text=prose, custom_index=idx)
        by_key = {e["cite_key"]: e["verdict"] for e in rep["entries"]}
        self.assertEqual(by_key["real2024"], "verified")
        self.assertEqual(by_key["hijack2025"], "identifier_hijacked")
        self.assertEqual(by_key["retracted2023"], "retracted")
        self.assertEqual(by_key["ghost2026"], "fabricated_not_found")
        self.assertIn("[C]", rep["gbt7714"][0])
```

- [ ] **Step 2: Run `python -m unittest tests/test_adapters_cite_wsc_collab.py -v` to verify failure**
  - Expected: FAIL (`ModuleNotFoundError: No module named 'writehub.adapters.cite_verifier'`).

- [ ] **Step 3: Implement `adapters/cite_verifier/`, `adapters/wsc_bridge.py`, upgrade `research_engine.py`, `collab_bridge.py`, and `copy_arena.py`, and wire `wh cite-check` + MCP `writehub_cite_check` + `evals/run_evals.py` citation suite**

- [ ] **Step 4: Run `python -m unittest discover -s tests -p "test_*.py" -v` and `python -m writehub.cli eval --strict --json`**
  - Expected: PASS with `0` failures and `arch-audit --strict` green.

- [ ] **Step 5: Commit Task 7**
  - `git add -A && git commit -m "feat(adapters): add 5-source cite_verifier with retraction guard, wsc_bridge, and multi-judge BT arena"`

---

### Task 8: `transcreate_ir` & Detachable Renderers — Native `.docx` (GB/T 9704), 3:4 `svg_cards` & Optional `typst_compiler`

**Files:**
- Create: `writehub/kernel/transcreate_ir.py`, `writehub/renderers/docx_native/{__init__.py,_ooxml.py}`, `writehub/renderers/svg_cards.py`, `writehub/adapters/typst_compiler.py`
- Modify: `writehub/renderers/markdown_views.py`, `writehub/surfaces/deriver.py`, `writehub/surfaces/cli.py`, `writehub/surfaces/mcp_server.py`
- Test: `tests/test_renderers_docx_svg_typst.py`

**Interfaces:**
- Produces `writehub.kernel.transcreate_ir.build_transcreation_ir(master_text: str, *, title: str = "", ledger: Optional[EvidenceLedger] = None, domain_id: str = "general_prose_biz") -> Dict[str, Any]` (extracts thesis, structured sections, locked metric bullets, spoken breathing beats, and bilingual technical glossary/summary mapping so `academic_abstract` synthesizes complete 4-element IMRaD abstracts without mid-word `[:160]` chopping and `overseas_en` emits structured English copy/glossary framing).
- Adds detachable render targets to `derive_multi_views`: `"docx"` (`application/vnd.openxmlformats-officedocument.wordprocessingml.document`, base64-encoded in JSON + raw binary `.docx` written when `out_dir` is supplied; supports styles `"gbt9704"`, `"memo"`, `"academic"`), `"xhs_svg"` (`image/svg+xml` 1080x1440 3:4 multi-card visual deck), and `"typst_pdf"` (invokes `typst_compiler` when `typst` binary is installed, else emits `.typ` source with `degraded_reason="typst_binary_not_installed"`).

- [ ] **Step 1: Write failing tests in `tests/test_renderers_docx_svg_typst.py` (including Review Focus #5 XML entity/control-char safety in `.docx` and `.svg`, GB/T 9704 font/margin XML verification, and detachment of `docx_native` hiding only `"docx"` without breaking `"wechat"` or `"xhs_svg"`)**

```python
import base64, io, unittest, xml.etree.ElementTree as ET, zipfile
from writehub.deriver import derive_multi_views

class RenderersDocxSvgTypstTests(unittest.TestCase):
    def test_docx_and_svg_escape_control_and_xml_entities(self):
        dirty = "# 关于系统升级的通知 & <script>alert(1)</script>\x07\n\n一、总体要求\n\n实测延迟 < 1.2ms & 吞吐提升 98% \"稳定\"。"
        arts = {a.target: a for a in derive_multi_views(dirty, ["docx", "xhs_svg", "typst_pdf"])}
        raw_docx = base64.b64decode(arts["docx"].content)
        with zipfile.ZipFile(io.BytesIO(raw_docx), "r") as zf:
            self.assertIn("word/document.xml", zf.namelist())
            root = ET.fromstring(zf.read("word/document.xml"))
            self.assertIsNotNone(root)
        svg_root = ET.fromstring(arts["xhs_svg"].content)
        self.assertEqual(svg_root.attrib.get("viewBox"), "0 0 1080 1440")
```

- [ ] **Step 2: Run `python -m unittest tests/test_renderers_docx_svg_typst.py -v` to verify failure**
  - Expected: FAIL (`KeyError: Unsupported derive target 'docx'`).

- [ ] **Step 3: Implement `kernel/transcreate_ir.py`, `renderers/docx_native/`, `renderers/svg_cards.py`, `adapters/typst_compiler.py`, and dynamic renderer slot dispatch in `surfaces/deriver.py`**

- [ ] **Step 4: Run `python -m unittest discover -s tests -p "test_*.py" -v` and `python -m writehub.cli arch-audit --strict --json`**
  - Expected: PASS with 0 cross-renderer imports.

- [ ] **Step 5: Commit Task 8**
  - `git add -A && git commit -m "feat(renderers): add zero-dep OOXML docx compiler, 3:4 SVG card deck, transcreate_ir, and typst adapter"`

---

### Task 9: CIPHER Context $k$-NN, `wh bootstrap` + `wh evolve`, Auto-Canon Tracker & Live Hooks / MCP 40 Prompts

**Files:**
- Create: `writehub/surfaces/bootstrap.py`
- Modify: `writehub/plugins/preference_learner.py`, `writehub/plugins/canon_engine.py`, `writehub/plugins/manuscript_engine.py`, `writehub/surfaces/hooks.py`, `writehub/surfaces/http_server.py`, `writehub/surfaces/mcp_server.py`, `writehub/surfaces/cli.py`
- Test: `tests/test_cipher_bootstrap_hooks_prompts.py`

**Interfaces:**
- Upgrades `preference_learner.py`:
  - `ingest_anchor_wheel_edits` auto-routes each hunk's `target_file` + content via `route_task` instead of hardcoding `everyday_writing`; extracts 5 operator kinds (`lexical_replace`, `delete_slop`, `clause_split`, `rhythm_tighten`, `punct_trim`) without dropping `>28`-char rewrites; `retrieve_cipher_preferences(domain_id, context_text="", k=5)` ranks historical preferences by SimHash + BM25 context similarity.
- Produces `writehub.surfaces.bootstrap`:
  - `bootstrap_from_corpus(corpus_dir: Path, *, store: Optional[WriteHubStore] = None) -> Dict[str, Any]` (scans `.md/.tex/.typ/.txt`, populates `voice_profiles`, `writing_memories` glossary, and `calibration_specs`)
  - `evolve_local_blueprints(domain_id: str, *, home_dir: Optional[Path] = None, store: Optional[WriteHubStore] = None) -> Dict[str, Any]` (curates non-noisy high-score runs & verified user diffs per `GEPA-Curator`, writing strictly to `$WRITEHUB_HOME/local/evolved/<domain_id>.json`).
- Upgrades `canon_engine.extract_incremental_canon_delta(unit_index: int, text: str) -> Dict[str, Any]` & adds `.typ` / `.qmd` cross-ref support to `manuscript_engine.py`.
- Upgrades `mcp_server.py`: protocol `"2025-11-25"` (with backward-compatible handshake), `prompts/list` & `prompts/get` exposing all 40 recipes, and 32 total MCP tools (`core=13`, `studio=23`, `full=32`).
- Upgrades `http_server.py` (`POST /api/hook` `<2ms` server-side domain-routed audit) & `hooks.py` (zero-top-level-engine-import loopback client with in-process fallback).

- [ ] **Step 1: Write failing tests in `tests/test_cipher_bootstrap_hooks_prompts.py`**

```python
import tempfile, unittest
from pathlib import Path
from writehub.mcp_server import handle_jsonrpc_request
from writehub.store import WriteHubStore

class CipherBootstrapHooksPromptsTests(unittest.TestCase):
    def test_mcp_exposes_40_prompts_and_32_tools(self):
        plist = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 1, "method": "prompts/list"})
        self.assertEqual(len(plist["result"]["prompts"]), 40)
        pget = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 2, "method": "prompts/get", "params": {"name": "sci-latex-imrad-paper", "arguments": {"topic": "Modular NLI"}}})
        self.assertIn("Modular NLI", pget["result"]["messages"][0]["content"]["text"])
        tlist = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
        self.assertEqual(len(tlist["result"]["tools"]), 32)

    def test_bootstrap_and_evolve_stay_strictly_in_local_dir(self):
        from writehub.surfaces.bootstrap import bootstrap_from_corpus, evolve_local_blueprints
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            corp = root / "corpus"; corp.mkdir()
            (corp / "paper.tex").write_text("\\section{Intro}\nMeasured 12ms latency across 50 runs \\cite{a26}. $L$ denotes loss.\n", encoding="utf-8")
            st = WriteHubStore(root / "data" / "wh.db")
            b = bootstrap_from_corpus(corp, store=st)
            self.assertGreaterEqual(b["voices_created"], 1)
            ev = evolve_local_blueprints("academic_paper", home_dir=root, store=st)
            self.assertTrue((root / "local" / "evolved" / "academic_paper.json").is_file())
            self.assertTrue(ev["ok"])
```

- [ ] **Step 2: Run `python -m unittest tests/test_cipher_bootstrap_hooks_prompts.py -v` to verify failure**
  - Expected: FAIL (`Method not found: prompts/list`).

- [ ] **Step 3: Implement `bootstrap.py`, CIPHER $k$-NN in `preference_learner.py`, auto-canon extraction in `canon_engine.py`, `.typ/.qmd` support in `manuscript_engine.py`, `/api/hook` + lightweight `hooks.py`, and MCP `prompts/list` + `prompts/get`**

- [ ] **Step 4: Run `python -m unittest discover -s tests -p "test_*.py" -v` and `python -m writehub.cli arch-audit --strict --json`**
  - Expected: PASS across all tests and architecture rules.

- [ ] **Step 5: Commit Task 9**
  - `git add -A && git commit -m "feat(surfaces,plugins): add CIPHER k-NN, wh bootstrap/evolve, MCP 40 prompts, and live hook gate"`

---

### Task 10: Modular ES2022 Web Studio Canvas (`:5292`), CI/Docs Sync & Live Runtime Verification

**Files:**
- Create: `public/canvas.js`, `public/gutter.js`
- Modify: [index.html](../../../public/index.html), [styles.css](../../../public/styles.css), [app.js](../../../public/app.js), [llms.txt](../../../public/llms.txt), `writehub/surfaces/http_server.py`, `writehub/surfaces/mcp_server.py`, `scripts/sync_clients.py`, [.github/workflows/ci.yml](../../../.github/workflows/ci.yml), [README.md](../../../README.md), [README.zh-CN.md](../../../README.zh-CN.md), [ARCHITECTURE.md](../../../ARCHITECTURE.md), [SPEC.md](../../../SPEC.md), [DESIGN.md](../../../DESIGN.md)
- Test: `tests/test_studio_canvas_and_v4_e2e.py`

**Interfaces:**
- Upgrades `public/`:
  - `canvas.js`: synchronized backdrop highlight layer rendering rhythm overload bands, AI-slop underlines, unverified-number markers, and PUA-locked math/code shields inside `#ws-studio`.
  - `gutter.js`: interactive Surgical Diff Gutter cards where clicking a finding highlights `[start, end]` in `#draftInput` and clicking `[Apply Fix]` calls `POST /api/span-apply` (backed by `span_lock.reconcile_span_edits`) + Undo stack; also renders SVG card previews for `xhs_svg` and Module Switchboard toggles (`/api/modules`).
  - `mcp_server._render_ui("ui://write-hub/studio.html")` inlines `styles.css`, `canvas.js`, `gutter.js`, and `app.js` cleanly for standalone SEP-1865 side-pane rendering.
- Updates `.github/workflows/ci.yml` to run `arch-audit --strict`, `unittest`, `eval --strict`, `sanitize . --strict`, `bench`, and optional `pack_pyz.py --pack dist/plugins.pyz --verify`.

- [ ] **Step 1: Write failing E2E tests in `tests/test_studio_canvas_and_v4_e2e.py` verifying `/canvas.js`, `/gutter.js`, `/api/span-apply`, `/api/modules`, SEP-1865 full script inlining, `wh manuscript .`, `wh sanitize . --strict`, `wh arch-audit --strict`, `wh eval --strict`, and `wh review-pack`**

```python
import unittest
from writehub.mcp_server import _render_ui

class StudioCanvasAndV4E2ETests(unittest.TestCase):
    def test_sep1865_inlines_all_modular_studio_scripts_with_zero_external_refs(self):
        html = _render_ui("ui://write-hub/studio.html") or ""
        self.assertNotIn('src="canvas.js"', html)
        self.assertNotIn('src="gutter.js"', html)
        self.assertNotIn('src="app.js"', html)
        self.assertIn("whRenderBackdrop", html)
        self.assertIn("whApplySpanFix", html)
```

- [ ] **Step 2: Run `python -m unittest tests/test_studio_canvas_and_v4_e2e.py -v` to verify failure**
  - Expected: FAIL (`"whRenderBackdrop"` not found).

- [ ] **Step 3: Implement `public/canvas.js`, `public/gutter.js`, updated `index.html` / `styles.css` / `app.js` / `llms.txt`, `/api/span-apply` & `/api/modules` in `http_server.py`, multi-script inlining in `mcp_server.py`, and update `README.md`, `README.zh-CN.md`, `ARCHITECTURE.md`, `SPEC.md`, `DESIGN.md`, `scripts/sync_clients.py`, and `.github/workflows/ci.yml`**

- [ ] **Step 4: Run full verification matrix (Windows Python + WSL Ubuntu-24.04 Python + live `:5292` restart & client sync check + `wh review-pack`)**
  - Run:
    - `python -m unittest discover -s tests -p "test_*.py" -v`
    - `python -m writehub.cli arch-audit --strict --json`
    - `python -m writehub.cli eval --strict --json`
    - `python -m writehub.cli manuscript . --domain tech_security_report --json`
    - `python -m writehub.cli sanitize . --strict --json`
    - `python -m writehub.cli bench --iterations 60 --json`
    - `python -m writehub.cli review-pack --json`
  - Expected: 100% PASS across every gate with `0` violations, `0` broken links, `0` middle dots.

- [ ] **Step 5: Commit Task 10**
  - `git add -A && git commit -m "feat(studio,docs): upgrade Web Studio with inline heatmap canvas, surgical diff gutter, and v4.0 docs/CI"`
