(() => {
  "use strict";
  const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  window.whUndoStack = [];

  window.whApplySpanFix = async function whApplySpanFix(apiFn, sourceText, edit, onApplied) {
    const prev = String(sourceText || "");
    const res = await apiFn("/api/span-apply", { source_text: prev, edits: [edit] });
    if (res && res.ok && typeof res.text === "string") {
      window.whUndoStack.push(prev);
      if (typeof onApplied === "function") await onApplied(res.text, res);
    }
    return res;
  };

  window.whUndoSpanFix = async function whUndoSpanFix(onUndo) {
    if (!window.whUndoStack.length) return null;
    const prev = window.whUndoStack.pop();
    if (typeof onUndo === "function") await onUndo(prev);
    return prev;
  };

  window.whRenderGutter = function whRenderGutter(container, sourceText, rewrites = [], onApply) {
    if (!container) return;
    container.innerHTML = "";
    const cps = Array.from(String(sourceText || ""));
    const list = Array.isArray(rewrites) ? rewrites.slice(0, 12) : [];
    if (!list.length && !window.whUndoStack.length) return;
    list.forEach((rw, idx) => {
      const card = document.createElement("div");
      card.className = "finding-item";
      const start = Number(rw.start ?? rw.offset ?? 0);
      const orig = String(rw.expected_old ?? rw.before ?? rw.original ?? rw.match ?? cps.slice(start, start + 8).join(""));
      const origCps = Array.from(orig);
      const end = Number(rw.end ?? (start + origCps.length));
      const repl = String(rw.after ?? rw.replacement ?? rw.suggestion ?? "");
      const sliceTxt = orig || cps.slice(start, end).join("");
      card.innerHTML =
        '<div class="finding-head"><span>[span-fix] ' + esc(rw.rule_id || rw.category || "edit-" + idx) + "</span></div>" +
        '<div class="finding-msg">' + esc(sliceTxt) + " -&gt; " + esc(repl || "(trim)") + "</div>";
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "b bs cmt";
      btn.textContent = "Apply Span";
      btn.onclick = () => onApply({ edit_id: "g" + idx, start, end, expected_old: sliceTxt, replacement: repl, category: rw.category || "line_editor" });
      card.appendChild(btn);
      container.appendChild(card);
    });
    if (window.whUndoStack.length) {
      const u = document.createElement("button");
      u.type = "button";
      u.className = "b bs";
      u.textContent = "Undo (" + window.whUndoStack.length + ")";
      u.onclick = () => window.whUndoSpanFix((prev) => onApply(null, prev));
      container.appendChild(u);
    }
  };

  window.whRenderModules = function whRenderModules(container, receipt, onToggle) {
    if (!container) return;
    container.innerHTML = "";
    const mods = (receipt && receipt.modules) || [];
    mods.forEach((m) => {
      const card = document.createElement("div");
      const st = String(m.state || "READY");
      const slot = String(m.slot || m.layer || "module");
      card.className = "recipe-card mod-card " + (st === "READY" ? "mod-ok" : "mod-det");
      card.innerHTML =
        '<div class="rcm">' + esc(slot + " | " + st) + "</div>" +
        '<div class="rct">' + esc(m.id || m.module_id || "") + "</div>" +
        '<div class="rcd">' + esc(m.title || slot) + "</div>";
      if (m.detachable !== false && typeof onToggle === "function") {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "b bs cmt";
        b.textContent = st === "READY" ? "Disable" : "Enable";
        b.onclick = () => onToggle(m);
        card.appendChild(b);
      }
      container.appendChild(card);
    });
  };
})();
