"""Human-gated draftbox packager: AST WeChat CF_HTML clipboard, real Gmail draft CLI, Feishu TSV, CF Pages, NotebookLM & Ghost/Substack."""

from __future__ import annotations

import ctypes
import datetime as _dt
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..kernel._cap_handlers import module_manifest
from ..kernel.module_bus import invoke_capability, resolve_home_dir

MODULE_MANIFEST = module_manifest(
    "draftbox_hub", "adapter", fallback="local_bundle_only",
    uses_slots=["draftbox_publisher", "notebooklm_bridge", "wechat_publisher"],
)

_TARGETS = ("wechat_clipboard", "gmail_draft", "feishu_tsv", "cf_pages_bundle", "notebooklm_pack", "substack_ghost_md")


def _slug(s: str) -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff_-]+", "-", (s or "draft").strip()).strip("-").lower()[:64] or "draft"


def _split_sections(md: str) -> List[Dict[str, Any]]:
    sections: List[Dict[str, Any]] = []
    cur_h, cur_p = "", []
    in_code = False
    code_buf: List[str] = []
    for ln in (md or "").replace("\r\n", "\n").splitlines():
        st = ln.strip()
        if st.startswith(("```", "~~~")):
            if not in_code:
                in_code, code_buf = True, [ln]
            else:
                code_buf.append(ln)
                cur_p.append("\n".join(code_buf))
                in_code, code_buf = False, []
            continue
        if in_code:
            code_buf.append(ln)
            continue
        if st.startswith(("## ", "### ")):
            if cur_h or cur_p:
                sections.append({"heading": cur_h, "paragraphs": cur_p})
            cur_h, cur_p = st.lstrip("#").strip(), []
        elif st.startswith("# ") and not cur_h and not cur_p:
            continue
        elif st:
            cur_p.append(ln)
    if code_buf:
        cur_p.append("\n".join(code_buf))
    if cur_h or cur_p:
        sections.append({"heading": cur_h, "paragraphs": cur_p})
    return sections or [{"heading": "", "paragraphs": [md.strip()]}]


def _render_wechat_ast(title: str, md: str, theme: str = "classic") -> str:
    sections = _split_sections(md)
    call = invoke_capability(
        "renderer:wechat",
        {"title": title, "sections": sections, "theme": theme},
        fallback_fn=lambda: None,
    )
    art = call.get("result")
    if art is not None and hasattr(art, "content"):
        return str(art.content)
    return f"<section><h1>{html.escape(title)}</h1><p>{html.escape(md)}</p></section>"


def _build_cf_html(fragment: str) -> str:
    prefix = "<html><body><!--StartFragment-->"
    suffix = "<!--EndFragment--></body></html>"
    body = prefix + fragment + suffix
    hdr_tpl = (
        "Version:0.9\r\n"
        "StartHTML:{sh:08d}\r\nEndHTML:{eh:08d}\r\n"
        "StartFragment:{sf:08d}\r\nEndFragment:{ef:08d}\r\n"
    )
    sh = len(hdr_tpl.format(sh=0, eh=0, sf=0, ef=0).encode("utf-8"))
    b_pre, b_frag, b_body = prefix.encode("utf-8"), fragment.encode("utf-8"), body.encode("utf-8")
    hdr = hdr_tpl.format(sh=sh, eh=sh + len(b_body), sf=sh + len(b_pre), ef=sh + len(b_pre) + len(b_frag))
    return hdr + body


def _copy_cf_html_win32(cf_html_payload: str) -> Tuple[bool, str]:
    if os.name != "nt":
        return False, "CF_HTML native clipboard is Windows-only."
    try:
        u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
        fmt = u32.RegisterClipboardFormatW("HTML Format")
        raw = cf_html_payload.encode("utf-8") + b"\x00"
        if not u32.OpenClipboard(None):
            return False, "OpenClipboard busy."
        try:
            u32.EmptyClipboard()
            hmem = k32.GlobalAlloc(0x0042, len(raw))
            ptr = k32.GlobalLock(hmem)
            ctypes.memmove(ptr, raw, len(raw))
            k32.GlobalUnlock(hmem)
            u32.SetClipboardData(fmt, hmem)
        finally:
            u32.CloseClipboard()
        return True, "Copied native Win32 CF_HTML (HTML Format) into clipboard; paste directly into WeChat MP editor."
    except Exception as exc:
        return False, f"Win32 CF_HTML copy failed: {exc}"


def _md_tables_to_tsv(md: str) -> str:
    rows: List[str] = []
    for ln in (md or "").splitlines():
        st = ln.strip()
        if st.startswith("|") and st.endswith("|"):
            cells = [c.strip() for c in st.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c or "-") for c in cells):
                continue
            rows.append("\t".join(cells))
    if rows:
        return "\n".join(rows)
    return "\n".join(f"{i}\t{p.strip()}" for i, p in enumerate(re.split(r"\n{2,}", (md or "").strip()), 1) if p.strip())


def _find_cli(name: str) -> Optional[str]:
    if (h := shutil.which(name)):
        return h
    hint_file = resolve_home_dir() / "local" / "resources.json"
    if hint_file.is_file():
        try:
            dirs = json.loads(hint_file.read_text(encoding="utf-8-sig")).get("extra_bin_dirs") or ()
            exts = (".exe", ".cmd", ".bat", "") if os.name == "nt" else ("",)
            for d in dirs:
                for ext in exts:
                    cand = Path(str(d)) / f"{name}{ext}"
                    if cand.is_file():
                        return str(cand)
        except (OSError, ValueError) as exc:
            _ = exc
    return None


def prepare_draftbox_package(
    title: str,
    markdown_text: str,
    *,
    target: str = "wechat_clipboard",
    out_dir: Optional[Path] = None,
    recipient: str = "",
    subject: str = "",
    wechat_theme: str = "classic",
    tags: Sequence[str] = (),
    execute_local: bool = False,
) -> Dict[str, Any]:
    """Compile a publish-ready draftbox artifact with strict human-in-the-loop gate (never auto-publishes)."""
    tgt = (target or "wechat_clipboard").strip().lower()
    if tgt not in _TARGETS:
        raise ValueError(f"Unsupported draftbox target '{target}'. Choose: {', '.join(_TARGETS)}")
    now_iso = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    md = (markdown_text or "").replace("\r\n", "\n").strip()
    sha = hashlib.sha256(md.encode("utf-8")).hexdigest()[:16]
    slug = _slug(title)
    files: Dict[str, str] = {}
    command_hint: List[str] = []
    executed = False
    exec_note = "Draftbox bundle compiled; human review required before public publishing."
    cli_stdout = ""

    if tgt == "wechat_clipboard":
        frag = _render_wechat_ast(title, md, theme=wechat_theme)
        cf_html = _build_cf_html(frag)
        files[f"{slug}.wechat.html"] = frag
        files[f"{slug}.cf_html.txt"] = cf_html
        if execute_local:
            executed, exec_note = _copy_cf_html_win32(cf_html)
    elif tgt == "gmail_draft":
        subj = subject.strip() or title
        draft_obj = {"to": recipient.strip(), "subject": subj, "body_markdown": md, "created_at": now_iso, "human_gate": "draft_only_never_auto_send"}
        files[f"{slug}.gmail-draft.json"] = json.dumps(draft_obj, ensure_ascii=False, indent=2) + "\n"
        gmail_bin = _find_cli("gmail")
        command_hint = [gmail_bin or "gmail", "drafts", "create", "--subject", subj, *(["--to", recipient.strip()] if recipient.strip() else []), "--body", md[:4000]]
        if execute_local and gmail_bin:
            proc = subprocess.run(command_hint, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=25, check=False)
            executed = proc.returncode == 0
            cli_stdout = (proc.stdout or proc.stderr).strip()[:400]
            exec_note = "Created Gmail Draft (NOT sent; review in Gmail Drafts)." if executed else f"Gmail draft CLI returned {proc.returncode}: {cli_stdout}"
    elif tgt == "feishu_tsv":
        files[f"{slug}.tsv"] = _md_tables_to_tsv(md) + "\n"
    elif tgt == "cf_pages_bundle":
        frag = _render_wechat_ast(title, md, theme=wechat_theme)
        files["index.html"] = f"<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>{html.escape(title)}</title></head><body style='max-width:780px;margin:32px auto;padding:0 18px;'>{frag}</body></html>\n"
        files["llms.txt"] = f"# {title}\n\n> Generated by WriteHub Draftbox ({now_iso})\n\n- [{title}](index.html)\n"
        files["llms-full.txt"] = f"# {title}\n\n{md}\n"
        files["skill.md"] = f"---\nname: {slug}\ndescription: Published reference for {title}\n---\n\n{md[:2000]}\n"
        command_hint = [_find_cli("cf") or "cf", "pages", "deploy", str(out_dir or f"./dist-{slug}")]
    elif tgt == "notebooklm_pack":
        files[f"{slug}.source.md"] = f"# {title}\n\nSource SHA-256: {sha}\nPrepared: {now_iso}\n\n{md}\n"
        files["manifest.json"] = json.dumps({"title": title, "sha256": sha, "files": [f"{slug}.source.md"]}, ensure_ascii=False, indent=2) + "\n"
        command_hint = [_find_cli("notebooklm") or "notebooklm", "source", "add", f"{slug}.source.md"]
    else:
        tlist = ", ".join(str(t).strip() for t in tags if str(t).strip())
        files[f"{slug}.portable.md"] = f"---\ntitle: \"{title.replace(chr(34), chr(39))}\"\ndate: {now_iso}\ntags: [{tlist}]\nstatus: draft\n---\n\n{md}\n"

    written: List[str] = []
    if out_dir is not None:
        od = Path(out_dir)
        od.mkdir(parents=True, exist_ok=True)
        for name, content in files.items():
            fp = od / name
            fp.write_text(content, encoding="utf-8", newline="\n")
            written.append(str(fp))

    return {
        "ok": True,
        "target": tgt,
        "title": title,
        "sha256": sha,
        "human_review_required": True,
        "auto_publish_forbidden": True,
        "executed_local": executed,
        "note": exec_note,
        "cli_output": cli_stdout,
        "command_hint": command_hint,
        "files": list(files.keys()),
        "written_paths": written,
        "preview": next(iter(files.values()), "")[:800],
    }


__all__ = ["MODULE_MANIFEST", "prepare_draftbox_package"]
