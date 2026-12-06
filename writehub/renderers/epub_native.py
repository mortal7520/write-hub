"""Zero-dependency spec-valid EPUB 3 book compiler (uncompressed mimetype first entry)."""

from __future__ import annotations

import base64
import datetime as _dt
import hashlib
import io
import re
import xml.sax.saxutils as _sax
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..kernel._cap_handlers import module_manifest
from ..kernel.contracts import DerivedArtifact
from ..kernel.fast_core import strip_frontmatter

MODULE_MANIFEST = module_manifest("epub_native", "renderer", fallback="skip_target")
EPUB_MIME = "application/epub+zip"
_DEFAULT_CSS = (
    "body{font-family:Georgia,'Songti SC','Noto Serif CJK SC',serif;line-height:1.75;margin:1.2em;color:#1c1b18;}"
    "h1,h2,h3{line-height:1.3;margin:1.4em 0 .6em;}p{margin:0 0 .95em;text-indent:0;}"
    "blockquote{margin:1em 0;padding:.4em 1em;border-left:3px solid #888;color:#444;}"
    "pre,code{font-family:monospace;font-size:.9em;}"
)


def _esc(s: str) -> str:
    return _sax.escape(s or "", {'"': "&quot;"})


def _inline_xhtml(text: str) -> str:
    out = _esc(text)
    out = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", out)
    out = re.sub(r"\*\*([^*\n]+)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"\*([^*\n]+)\*", r"<em>\1</em>", out)
    return out


def _md_to_xhtml_body(md: str) -> str:
    blocks = [b.strip() for b in re.split(r"\n\s*\n+", (md or "").replace("\r\n", "\n").strip()) if b.strip()]
    html: List[str] = []
    for blk in blocks:
        if blk.startswith("```"):
            lines = blk.splitlines()
            code = "\n".join(lines[1:-1] if len(lines) >= 2 and lines[-1].strip().startswith("```") else lines[1:])
            html.append(f"<pre><code>{_esc(code)}</code></pre>")
        elif blk.startswith("### "):
            html.append(f"<h3>{_inline_xhtml(blk[4:].strip())}</h3>")
        elif blk.startswith("## "):
            html.append(f"<h2>{_inline_xhtml(blk[3:].strip())}</h2>")
        elif blk.startswith("# "):
            html.append(f"<h1>{_inline_xhtml(blk[2:].strip())}</h1>")
        elif blk.startswith(">"):
            q = " ".join(ln.lstrip("> ").strip() for ln in blk.splitlines())
            html.append(f"<blockquote><p>{_inline_xhtml(q)}</p></blockquote>")
        else:
            html.append(f"<p>{_inline_xhtml(' '.join(ln.strip() for ln in blk.splitlines()))}</p>")
    return "\n".join(html) or "<p></p>"


def _split_chapters(markdown_text: str, title: str) -> List[Tuple[str, str]]:
    clean = strip_frontmatter(markdown_text or "").replace("\r\n", "\n").strip()
    chaps: List[Tuple[str, List[str]]] = []
    cur_t, cur_buf = title or "Chapter 1", []
    for ln in clean.splitlines():
        m = re.match(r"^(#{1,2})\s+(.+)$", ln.strip())
        if m:
            if cur_buf:
                chaps.append((cur_t, cur_buf))
                cur_buf = []
            cur_t = m.group(2).strip()
        else:
            cur_buf.append(ln)
    if cur_buf or not chaps:
        chaps.append((cur_t, cur_buf))
    return [(ct, "\n".join(buf).strip()) for ct, buf in chaps]


def compile_epub3(
    markdown_text: str,
    *,
    title: str = "Untitled Book",
    author: str = "Author",
    language: str = "zh-CN",
    chapters: Optional[Sequence[Mapping[str, Any]]] = None,
    out_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Compile Markdown or explicit chapter dicts into a spec-valid EPUB 3 archive."""
    norm_title = (title or "Untitled Book").strip()
    if chapters:
        ch_list = [(str(c.get("title") or f"Chapter {i}"), str(c.get("content") or "")) for i, c in enumerate(chapters, 1)]
    else:
        ch_list = _split_chapters(markdown_text, norm_title)
    h = hashlib.sha256(f"{norm_title}|{author}|{len(ch_list)}".encode("utf-8")).hexdigest()
    book_uuid = f"urn:uuid:{h[:8]}-{h[8:12]}-4{h[13:16]}-8{h[17:20]}-{h[20:32]}"
    modified = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    manifest_items = ['<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>', '<item id="css" href="style.css" media-type="text/css"/>']
    spine_items: List[str] = []
    nav_li: List[str] = []
    chapter_files: List[Tuple[str, str]] = []
    for idx, (ct, body) in enumerate(ch_list, start=1):
        fname = f"ch{idx:03d}.xhtml"
        cid = f"ch{idx:03d}"
        manifest_items.append(f'<item id="{cid}" href="{fname}" media-type="application/xhtml+xml"/>')
        spine_items.append(f'<itemref idref="{cid}"/>')
        nav_li.append(f'<li><a href="{fname}">{_esc(ct)}</a></li>')
        xhtml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<!DOCTYPE html>\n'
            f'<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="{_esc(language)}">\n'
            f'<head><title>{_esc(ct)}</title><link rel="stylesheet" type="text/css" href="style.css"/></head>\n'
            f'<body><h1>{_esc(ct)}</h1>\n{_md_to_xhtml_body(body)}\n</body></html>\n'
        )
        chapter_files.append((f"OEBPS/{fname}", xhtml))

    nav_xhtml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE html>\n'
        f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="{_esc(language)}">\n'
        f'<head><title>{_esc(norm_title)}</title><link rel="stylesheet" type="text/css" href="style.css"/></head>\n'
        f'<body><nav epub:type="toc" id="toc"><h1>{_esc(norm_title)}</h1><ol>{"".join(nav_li)}</ol></nav></body></html>\n'
    )
    opf = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="pub-id">\n'
        '  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
        f'    <dc:identifier id="pub-id">{book_uuid}</dc:identifier>\n'
        f'    <dc:title>{_esc(norm_title)}</dc:title>\n'
        f'    <dc:creator>{_esc(author)}</dc:creator>\n'
        f'    <dc:language>{_esc(language)}</dc:language>\n'
        f'    <meta property="dcterms:modified">{modified}</meta>\n'
        '  </metadata>\n'
        f'  <manifest>{"".join(manifest_items)}</manifest>\n'
        f'  <spine>{"".join(spine_items)}</spine>\n'
        '</package>\n'
    )
    container = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
        '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>'
        '</container>\n'
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        # EPUB 3 spec: mimetype MUST be the first entry and stored uncompressed (ZIP_STORED).
        zi = zipfile.ZipInfo("mimetype")
        zi.compress_type = zipfile.ZIP_STORED
        zf.writestr(zi, EPUB_MIME.encode("ascii"))
        zf.writestr("META-INF/container.xml", container.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/content.opf", opf.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/nav.xhtml", nav_xhtml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/style.css", _DEFAULT_CSS.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        for path_in_zip, content in chapter_files:
            zf.writestr(path_in_zip, content.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
    raw = buf.getvalue()
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(raw)
    return {
        "ok": True,
        "title": norm_title,
        "author": author,
        "chapters_count": len(ch_list),
        "byte_length": len(raw),
        "out_path": str(out_path) if out_path else "",
        "epub_base64": base64.b64encode(raw).decode("ascii"),
    }


def render_epub3_artifact(title: str, markdown_text: str, *, author: str = "Author", language: str = "zh-CN") -> DerivedArtifact:
    res = compile_epub3(markdown_text, title=title, author=author, language=language)
    return DerivedArtifact(
        target="epub3",
        filename="book.epub",
        mime_type=EPUB_MIME,
        content=res["epub_base64"],
        metadata={"encoding": "base64", "chapters_count": res["chapters_count"], "byte_length": res["byte_length"]},
    )


__all__ = ["EPUB_MIME", "MODULE_MANIFEST", "compile_epub3", "render_epub3_artifact"]
