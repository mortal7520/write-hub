(() => {
  "use strict";
  const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const SHIELD_RE = /(\$\$[\s\S]*?\$\$|\$[^\n$]+\$|`[^`\n]+`|\\(?:cite|ref|eqref|label)\{[^}]*\}|\{[a-zA-Z0-9_.-]+\}|https?:\/\/[^\s)<>"'\u3000-\u303f\u4e00-\u9fff\uff00-\uffef“”‘’「」『』（）【】《》]+)/g;

  function shieldLine(line) {
    let out = "", last = 0, m;
    SHIELD_RE.lastIndex = 0;
    while ((m = SHIELD_RE.exec(line)) !== null) {
      out += esc(line.slice(last, m.index)) + '<mark class="wh-shield">' + esc(m[0]) + "</mark>";
      last = m.index + m[0].length;
    }
    return out + esc(line.slice(last));
  }

  window.whRenderBackdrop = function whRenderBackdrop(text, findings = []) {
    const el = document.getElementById("draftBackdrop");
    if (!el) return;
    const src = String(text || "");
    const lineSev = new Map();
    (findings || []).forEach((f) => {
      const ln = Number(f.line || 0);
      if (ln > 0) {
        const cur = lineSev.get(ln);
        if (f.severity === "blocking" || !cur) lineSev.set(ln, f.severity || "advisory");
      }
    });
    const html = src.split("\n").map((ln, idx) => {
      const sev = lineSev.get(idx + 1);
      const body = shieldLine(ln) || " ";
      if (sev === "blocking") return '<mark class="wh-blk">' + body + "</mark>";
      if (sev) return '<mark class="wh-slop">' + body + "</mark>";
      return body;
    }).join("\n");
    el.innerHTML = html + (src.endsWith("\n") ? " " : "");
  };

  window.whBindCanvasSync = function whBindCanvasSync(textarea, backdrop) {
    if (!textarea || !backdrop) return;
    const syncScroll = () => {
      backdrop.scrollTop = textarea.scrollTop;
      backdrop.scrollLeft = textarea.scrollLeft;
    };
    textarea.addEventListener("scroll", syncScroll, { passive: true });
    textarea.addEventListener("input", () => {
      window.whRenderBackdrop(textarea.value, window.__whLastFindings || []);
      syncScroll();
    });
  };
})();
