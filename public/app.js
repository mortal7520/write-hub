/* WriteHub v8.0 Studio: Silence Knob, clickable jump-to-line, sandboxed live preview, stylometric drift & static-mode guard. */
(function () {
  "use strict";
  var STORAGE_KEY = "writehub_v8_scenes";
  var state = { live: false, scenes: [], activeId: "", humanChars: 0, pastedChars: 0, pendingDiff: null };

  var $ = function (id) { return document.getElementById(id); };
  var editor = $("editor");
  var titleInput = $("docTitle");
  var resultsHost = $("resultsHost");
  var previewHost = $("previewHost");
  var cipherDrawer = $("cipherDrawer");
  var diffDrawer = $("diffDrawer");

  function loadScenes() {
    try {
      var saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || localStorage.getItem("writehub_v7_scenes") || "[]");
      if (Array.isArray(saved) && saved.length) {
        state.scenes = saved;
        state.activeId = saved[0].id;
        return;
      }
    } catch (_e) { /* ignore storage errors */ }
    state.scenes = [{ id: "sc-1", title: "Chapter 1 / Draft", text: "" }];
    state.activeId = "sc-1";
  }

  function saveScenes() {
    var cur = state.scenes.find(function (s) { return s.id === state.activeId; });
    if (cur) { cur.title = titleInput.value; cur.text = editor.value; }
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(state.scenes)); } catch (_e) { /* noop */ }
  }

  function jumpToLine(lineNum) {
    var ln = Math.max(1, Number(lineNum) || 1);
    var lines = editor.value.split("\n");
    var start = 0;
    for (var i = 0; i < Math.min(ln - 1, lines.length); i++) start += lines[i].length + 1;
    var end = start + (lines[ln - 1] ? lines[ln - 1].length : 0);
    editor.focus();
    editor.setSelectionRange(start, end);
    editor.scrollTop = Math.max(0, (ln - 3) * 29.6);
  }

  function renderScenes() {
    var ul = $("sceneList");
    window.WHPanels.clear(ul);
    state.scenes.forEach(function (s) {
      var li = document.createElement("li");
      li.className = "scene-item" + (s.id === state.activeId ? " active" : "");
      var sp = document.createElement("span");
      sp.textContent = s.title || "Untitled";
      var cnt = document.createElement("span");
      cnt.className = "muted";
      cnt.textContent = String((s.text || "").length);
      li.appendChild(sp);
      li.appendChild(cnt);
      li.addEventListener("click", function () { saveScenes(); state.activeId = s.id; syncEditor(); });
      ul.appendChild(li);
    });
  }

  function syncEditor() {
    var cur = state.scenes.find(function (s) { return s.id === state.activeId; }) || state.scenes[0];
    if (!cur) return;
    titleInput.value = cur.title;
    editor.value = cur.text;
    $("wordStats").textContent = cur.text.length + " chars";
    renderScenes();
  }

  function updateAuthorship() {
    var tot = Math.max(1, state.humanChars + state.pastedChars);
    var pct = Math.round((state.humanChars / tot) * 100);
    $("authorshipMeter").textContent = "Human " + (state.humanChars + state.pastedChars === 0 ? 100 : pct) + "%";
  }

  async function api(path, payload) {
    if (!state.live) {
      window.WHPanels.clear(resultsHost);
      resultsHost.appendChild(window.WHPanels.makeCard("warn", "Static Demo Mode (GitHub Pages)", "25 local OSS engines (Weavon, Harper, Vale, Lychee, Typst, Marp, Wenyan, resvg, zhconv) require running `wh serve` on http://127.0.0.1:5292."));
      return null;
    }
    try {
      var opts = payload ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) } : { method: "GET" };
      var resp = await fetch(path, opts);
      var data = await resp.json();
      if (!resp.ok || (data && (data.ok === false || data.error))) {
        window.WHPanels.clear(resultsHost);
        var hdr = "Error" + (resp.ok ? "" : " (" + resp.status + ")");
        resultsHost.appendChild(window.WHPanels.makeCard("err", hdr, (data && (data.error || data.status)) || resp.statusText));
        return null;
      }
      return data;
    } catch (err) {
      window.WHPanels.clear(resultsHost);
      resultsHost.appendChild(window.WHPanels.makeCard("err", "Request Failed", String(err && err.message ? err.message : err)));
      return null;
    }
  }

  async function probeBackend() {
    var badge = $("connBadge");
    try {
      var r = await fetch("/api/health", { cache: "no-store" });
      if (r.ok) {
        var j = await r.json();
        if (j && j.ok && j.service === "writehub") {
          state.live = true;
          badge.textContent = "Local :5292 Live (v" + (j.version || "8.0.0") + ")";
          badge.className = "badge live";
          var pr = await fetch("/api/profiles", { cache: "no-store" });
          if (pr.ok) {
            var pd = await pr.json();
            var sel = $("profileSelect");
            if (pd && Array.isArray(pd.profiles) && pd.profiles.length) {
              var prevVal = sel.value || "everyday_bilingual";
              window.WHPanels.clear(sel);
              pd.profiles.forEach(function (item) {
                var o = document.createElement("option");
                o.value = item.id;
                o.textContent = item.label;
                sel.appendChild(o);
              });
              sel.value = pd.profiles.some(function (p) { return p.id === prevVal; }) ? prevVal : "everyday_bilingual";
            }
          }
          return;
        }
      }
    } catch (_e) { /* static Pages mode */ }
    state.live = false;
    badge.textContent = "Static Demo Mode";
    badge.className = "badge static";
  }

  function safeFileName(name) {
    return String(name || "draft").replace(/[\\/:*?"<>|\r\n]+/g, "_").trim() || "draft";
  }

  function activePolishMode() {
    var m = document.body.getAttribute("data-mode") || "spar";
    return m === "draft" ? "subtle" : (m === "polish" ? "full" : "balanced");
  }

  function showDiff(start, end, before, after, drift, allowLearn, snapshot) {
    state.pendingDiff = { start: start, end: end, before: before, after: after, snapshot: snapshot !== undefined ? snapshot : editor.value };
    $("diffBefore").textContent = before;
    $("diffAfter").textContent = after;
    $("learnDiffBtn").disabled = allowLearn === false;
    var tel = "";
    if (drift && drift.delta) {
      tel = "  [Entropy " + drift.delta.entropy + ", Density " + drift.delta.density + (drift.flags && drift.flags.length ? " | " + drift.flags[0].code : "") + "]";
    }
    $("driftTelemetry").textContent = tel;
    diffDrawer.classList.remove("hidden");
  }

  function closeDiff() { state.pendingDiff = null; diffDrawer.classList.add("hidden"); }

  function downloadText(text, filename, mime) {
    var url = URL.createObjectURL(new Blob([text], { type: mime }));
    var a = document.createElement("a");
    a.href = url; a.download = safeFileName(filename); a.click();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  function downloadBase64(b64, filename, mime) {
    try {
      var bin = atob(b64);
      var bytes = new Uint8Array(bin.length);
      for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      var url = URL.createObjectURL(new Blob([bytes], { type: mime }));
      var a = document.createElement("a");
      a.href = url; a.download = safeFileName(filename); a.click();
      setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    } catch (_e) {
      window.WHPanels.clear(resultsHost);
      resultsHost.appendChild(window.WHPanels.makeCard("err", "Download Failed", "Invalid base64 payload."));
    }
  }

  async function refreshCipherRules() {
    var d = await api("/api/diff-rules");
    if (!d) return;
    window.WHPanels.renderCipherRules(
      cipherDrawer,
      d.rules || [],
      async function (key, enabled) { await api("/api/diff-rules/toggle", { rule_key: key, enabled: enabled }); refreshCipherRules(); },
      async function (key) { await api("/api/diff-rules/delete", { rule_key: key }); refreshCipherRules(); }
    );
  }

  async function handleAction(act) {
    var dom = $("profileSelect").value;
    var text = editor.value;
    if (act === "lint") {
      var lr = await api("/api/lint", { text: text, domain_id: dom, use_oss: true });
      if (lr) window.WHPanels.renderLint(resultsHost, lr, jumpToLine);
    } else if (act === "links") {
      var lkr = await api("/api/lint", { text: text, domain_id: dom, use_oss: false, check_links: true });
      if (lkr) window.WHPanels.renderLint(resultsHost, lkr, jumpToLine);
    } else if (act === "sarif") {
      var sr = await api("/api/lint", { text: text, domain_id: dom, use_oss: true, check_links: true, sarif: true });
      if (sr && sr.sarif) {
        downloadText(JSON.stringify(sr.sarif, null, 2), (titleInput.value || "draft") + ".sarif.json", "application/json");
        window.WHPanels.renderLint(resultsHost, sr, jumpToLine);
      }
    } else if (act === "polish") {
      var s = editor.selectionStart, e = editor.selectionEnd;
      var snap = text;
      var target = e > s ? text.slice(s, e) : text;
      var pr = await api("/api/polish", { text: target, domain_id: dom, mode: activePolishMode() });
      if (pr && pr.ok) {
        if (editor.value !== snap) {
          window.WHPanels.clear(resultsHost);
          resultsHost.appendChild(window.WHPanels.makeCard("warn", "Editor Changed", "Draft changed during polish; run Polish again."));
        } else if (pr.changed) showDiff(e > s ? s : 0, e > s ? e : text.length, target, pr.polished_text, pr.stylometric_drift, true, snap);
        else { window.WHPanels.clear(resultsHost); resultsHost.appendChild(window.WHPanels.makeCard("ok", "Already Clean", "No polish edits needed (idempotent).")); }
      }
    } else if (act === "fact") {
      var fr = await api("/api/fact", { action: "verify", text: text, evidence_text: $("evidenceInput").value });
      if (fr && fr.status === "module_detached") {
        window.WHPanels.clear(resultsHost);
        resultsHost.appendChild(window.WHPanels.makeCard("warn", "Module Detached", "craft.fact_verify is currently disabled."));
      } else if (fr) window.WHPanels.renderFact(resultsHost, fr, jumpToLine);
    } else if (act === "cite") {
      var srcBib = $("evidenceInput").value.trim() || text;
      var cr = await api("/api/fact", { action: "cite", bib_text: srcBib, verify_live: true });
      if (cr) window.WHPanels.renderCite(resultsHost, cr);
    } else if (act === "eq_slop") {
      var eq = await api("/api/editorial", { action: "eq_slop", text: text });
      if (eq && eq.status === "module_detached") {
        window.WHPanels.clear(resultsHost);
        resultsHost.appendChild(window.WHPanels.makeCard("warn", "Module Detached", "craft.editorial is currently disabled."));
      } else if (eq) {
        window.WHPanels.clear(resultsHost);
        resultsHost.appendChild(window.WHPanels.makeCard(eq.passed ? "ok" : "warn", "EQ-Bench v3 Anti-Slop", eq.passed ? "No AI-slop closer/purple-prose tells found." : (eq.findings || []).map(function (f) { return "- [" + f.code + "] " + f.message; }).join("\n")));
      }
    } else if (act === "read_aloud") {
      var ra = await api("/api/gpu", { action: "read_aloud", text: text });
      if (ra && ra.status === "module_detached") {
        window.WHPanels.clear(resultsHost);
        resultsHost.appendChild(window.WHPanels.makeCard("warn", "Module Detached", "engines.media_gpu is currently disabled."));
      } else if (ra) {
        window.WHPanels.clear(resultsHost);
        resultsHost.appendChild(window.WHPanels.makeCard(ra.passed ? "ok" : "warn", "Read-Aloud Cadence Proof", ra.passed ? "Breath cadence is crisp across all sentences." : ((ra.breath_flags_count || 0) + " run-on sentence(s) detected (click to jump).")));
        (ra.breath_flags || []).forEach(function (bf) {
          resultsHost.appendChild(window.WHPanels.makeCard("warn", "Line " + bf.line, bf.message + "\n" + bf.excerpt, null, function () { jumpToLine(bf.line); }));
        });
      }
    } else if (act === "playbook") {
      var pbMap = { legal_patent: "legal_playbook", business_memo: "amazon_prfaq", technical_doc: "pm_scope_lock", launch_marketing: "mckinsey_ghost_deck" };
      var pb = pbMap[dom] || "controlled_explosion";
      var er = await api("/api/editorial", { action: "playbook", playbook: pb, text: text });
      if (er && er.status === "module_detached") {
        window.WHPanels.clear(resultsHost);
        resultsHost.appendChild(window.WHPanels.makeCard("warn", "Module Detached", "craft.editorial is currently disabled."));
      } else if (er) {
        window.WHPanels.clear(resultsHost);
        resultsHost.appendChild(window.WHPanels.makeCard(er.passed ? "ok" : "warn", "Playbook: " + pb, er.passed ? "Passed all checks." : (er.findings || []).map(function (f) { return "- " + f.message; }).join("\n")));
      }
    } else if (act === "despin") {
      var dr = await api("/api/editorial", { action: "de_spin", text: text });
      if (dr) {
        window.WHPanels.clear(resultsHost);
        resultsHost.appendChild(window.WHPanels.makeCard("warn", "Reverse De-Spin Pushback", (dr.pushback_questions || []).join("\n") || "Concrete commitments found."));
      }
    } else if (act === "doctor") {
      var doc = await api("/api/doctor");
      if (doc) window.WHPanels.renderDoctor(resultsHost, doc);
    }
  }

  async function handlePublish(fmt) {
    var payload = { format: fmt, text: editor.value, title: titleInput.value || "Document" };
    if (fmt === "redline_docx") {
      var pol = await api("/api/polish", { text: editor.value, domain_id: $("profileSelect").value, mode: activePolishMode() });
      if (pol && pol.ok) payload.revised_text = pol.polished_text;
    }
    var res = await api("/api/publish", payload);
    if (!res) return;
    window.WHPanels.clear(resultsHost);
    if (fmt === "zhconv") {
      if (res.changed && res.text) showDiff(0, editor.value.length, editor.value, res.text, null, false, editor.value);
      else resultsHost.appendChild(window.WHPanels.makeCard("ok", "zhconv", "No Simplified/Traditional conversion changes needed."));
      return;
    }
    if ((fmt === "wenyan" || fmt === "marp_html") && res.html) {
      window.WHPanels.renderPreview(previewHost, "Live Preview: " + fmt, "html", res.html);
    } else if (fmt === "typst_svg" && res.pages_base64 && res.pages_base64.length) {
      window.WHPanels.renderPreview(previewHost, "Typst Live SVG (" + res.pages_count + "p)", "img_list", res.pages_base64.map(function (p) { return "data:image/svg+xml;base64," + p; }));
    } else if (fmt === "svg_png" && res.png_base64) {
      window.WHPanels.renderPreview(previewHost, "resvg PNG Social Card", "img_list", ["data:image/png;base64," + res.png_base64]);
    }
    var b64 = res.content_base64 || res.docx_base64 || res.epub_base64 || res.pdf_base64 || res.png_base64 || "";
    var extMap = {
      typst_pdf: [".pdf", "application/pdf"], typst_svg: [".svg", "image/svg+xml"], weavon_pdf: [".pdf", "application/pdf"],
      weavon_docx: [".docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"],
      marp_pptx: [".pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation"],
      redline_docx: ["-redline.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"],
      epub3: [".epub", "application/epub+zip"], svg_png: ["-card.png", "image/png"]
    };
    var actions = [];
    if (b64 && extMap[fmt]) actions.push({ label: "Download File", onClick: function () { downloadBase64(b64, (titleInput.value || "draft") + extMap[fmt][0], extMap[fmt][1]); } });
    if (res.html) actions.push({ label: "Copy HTML", onClick: function () { if (navigator.clipboard) navigator.clipboard.writeText(res.html); } });
    var tone = (res.status === "source_only" || res.compiled === false) ? "warn" : "ok";
    var detail = "Engine: " + (res.engine || fmt) + " | Status: " + (res.status || "ok") + " | Bytes: " + (res.byte_length || 0);
    resultsHost.appendChild(window.WHPanels.makeCard(tone, (tone === "ok" ? "Publish Ready: " : "Source Only: ") + fmt, detail, actions));
  }

  document.querySelectorAll("[data-set-mode]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      document.body.setAttribute("data-mode", btn.getAttribute("data-set-mode"));
      document.querySelectorAll("[data-set-mode]").forEach(function (b) { b.classList.toggle("active", b === btn); });
    });
  });
  document.querySelectorAll("[data-action]").forEach(function (btn) {
    btn.addEventListener("click", function () { handleAction(btn.getAttribute("data-action")); });
  });
  document.querySelectorAll("[data-pub]").forEach(function (btn) {
    btn.addEventListener("click", function () { handlePublish(btn.getAttribute("data-pub")); });
  });

  $("addSceneBtn").addEventListener("click", function () {
    saveScenes();
    var id = "sc-" + Date.now();
    state.scenes.push({ id: id, title: "Scene " + (state.scenes.length + 1), text: "" });
    state.activeId = id;
    syncEditor();
  });
  $("kbSearchBtn").addEventListener("click", async function () {
    var q = $("kbQueryInput").value.trim();
    var res = await api("/api/kb", { action: "query", query: q, limit: 5 });
    if (res) {
      window.WHPanels.renderKB($("kbResults"), res.hits || [], function (h) {
        editor.value += "\n> " + (h.excerpt || "") + " (" + h.rel_path + ")\n";
        saveScenes();
      });
    }
  });
  $("kbGraphBtn").addEventListener("click", async function () {
    var g = await api("/api/kb", { action: "graph" });
    if (g) {
      window.WHPanels.clear(resultsHost);
      var msg = "Notes: " + g.notes_count + " | Hubs: " + (g.hubs || []).length + " | Orphans: " + (g.orphans || []).length + " | Stale: " + (g.stale_notes || []).length;
      resultsHost.appendChild(window.WHPanels.makeCard("ok", "Karpathy LLM-Wiki Graph", msg));
    }
  });
  $("toggleRulesBtn").addEventListener("click", function () {
    cipherDrawer.classList.toggle("hidden");
    if (!cipherDrawer.classList.contains("hidden")) refreshCipherRules();
  });
  $("acceptDiffBtn").addEventListener("click", function () {
    if (!state.pendingDiff) return;
    var d = state.pendingDiff;
    if (editor.value !== d.snapshot) { closeDiff(); return; }
    editor.value = editor.value.slice(0, d.start) + d.after + editor.value.slice(d.end);
    saveScenes();
    closeDiff();
  });
  $("learnDiffBtn").addEventListener("click", async function () {
    if (!state.pendingDiff) return;
    var d = state.pendingDiff;
    if (editor.value !== d.snapshot) { closeDiff(); return; }
    var lr = await api("/api/diff-rules/learn", { before: d.before, after: d.after, domain_id: $("profileSelect").value });
    if (!lr) return;
    if (editor.value !== d.snapshot) { closeDiff(); return; }
    editor.value = editor.value.slice(0, d.start) + d.after + editor.value.slice(d.end);
    saveScenes();
    closeDiff();
    if (!cipherDrawer.classList.contains("hidden")) refreshCipherRules();
  });
  $("criticDiffBtn").addEventListener("click", async function () {
    if (!state.pendingDiff) return;
    var d = state.pendingDiff;
    var r = await api("/api/publish", { format: "critic_diff", text: d.before, revised_text: d.after });
    if (r && r.criticmarkup) downloadText(r.criticmarkup, (titleInput.value || "draft") + ".critic.md", "text/markdown");
  });
  $("rejectDiffBtn").addEventListener("click", closeDiff);

  editor.addEventListener("input", function (ev) {
    if (state.pendingDiff) closeDiff();
    if (ev.inputType === "insertFromPaste") state.pastedChars += (ev.data || "").length || 20;
    else state.humanChars += 1;
    updateAuthorship();
    $("wordStats").textContent = editor.value.length + " chars";
    saveScenes();
  });
  titleInput.addEventListener("input", saveScenes);

  loadScenes();
  syncEditor();
  probeBackend();
})();
