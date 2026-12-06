/* WriteHub v7.0 Studio controller: Silence Knob, persistent scenes, local authorship, surgical diff & static-mode guard. */
(function () {
  "use strict";
  var STORAGE_KEY = "writehub_v7_scenes";
  var state = { live: false, scenes: [], activeId: "", humanChars: 0, pastedChars: 0, pendingDiff: null };

  var $ = function (id) { return document.getElementById(id); };
  var editor = $("editor");
  var titleInput = $("docTitle");
  var resultsHost = $("resultsHost");
  var cipherDrawer = $("cipherDrawer");
  var diffDrawer = $("diffDrawer");

  function loadScenes() {
    try {
      var saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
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
      li.addEventListener("click", function () {
        saveScenes();
        state.activeId = s.id;
        syncEditor();
      });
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
      resultsHost.appendChild(window.WHPanels.makeCard("warn", "Static Demo Mode (GitHub Pages)", "Local OSS engines (Harper, Vale, Typst, Marp, Wenyan, KB) require running `wh serve` on http://127.0.0.1:5292."));
      return null;
    }
    var opts = payload ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) } : { method: "GET" };
    var resp = await fetch(path, opts);
    var data = await resp.json();
    if (!resp.ok || (data && data.ok === false && data.error)) {
      window.WHPanels.clear(resultsHost);
      resultsHost.appendChild(window.WHPanels.makeCard("err", "Error (" + resp.status + ")", (data && data.error) || resp.statusText));
      return null;
    }
    return data;
  }

  async function probeBackend() {
    var badge = $("connBadge");
    try {
      var r = await fetch("/api/health", { cache: "no-store" });
      if (r.ok) {
        var j = await r.json();
        if (j && j.ok && j.service === "writehub") {
          state.live = true;
          badge.textContent = "Local :5292 Live";
          badge.className = "badge live";
          var pr = await fetch("/api/profiles", { cache: "no-store" });
          if (pr.ok) {
            var pd = await pr.json();
            var sel = $("profileSelect");
            if (pd && Array.isArray(pd.profiles) && pd.profiles.length) {
              window.WHPanels.clear(sel);
              pd.profiles.forEach(function (item) {
                var o = document.createElement("option");
                o.value = item.id;
                o.textContent = item.label;
                sel.appendChild(o);
              });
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

  function showDiff(start, end, before, after) {
    state.pendingDiff = { start: start, end: end, before: before, after: after };
    $("diffBefore").textContent = before;
    $("diffAfter").textContent = after;
    diffDrawer.classList.remove("hidden");
  }

  function closeDiff() {
    state.pendingDiff = null;
    diffDrawer.classList.add("hidden");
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
      if (lr) window.WHPanels.renderLint(resultsHost, lr);
    } else if (act === "polish") {
      var s = editor.selectionStart, e = editor.selectionEnd;
      var target = e > s ? text.slice(s, e) : text;
      var pr = await api("/api/polish", { text: target, domain_id: dom, mode: "balanced" });
      if (pr && pr.ok) {
        if (pr.changed) showDiff(e > s ? s : 0, e > s ? e : text.length, target, pr.polished_text);
        else { window.WHPanels.clear(resultsHost); resultsHost.appendChild(window.WHPanels.makeCard("ok", "Already Clean", "No polish edits needed (idempotent).")); }
      }
    } else if (act === "fact") {
      var fr = await api("/api/fact", { action: "verify", text: text, evidence_text: $("evidenceInput").value });
      if (fr) window.WHPanels.renderFact(resultsHost, fr);
    } else if (act === "playbook") {
      var pb = dom === "legal_patent" ? "legal_playbook" : (dom === "business_memo" ? "amazon_prfaq" : "controlled_explosion");
      var er = await api("/api/editorial", { action: "playbook", playbook: pb, text: text });
      if (er) {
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

  function downloadBase64(b64, filename, mime) {
    var bin = atob(b64);
    var bytes = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    var url = URL.createObjectURL(new Blob([bytes], { type: mime }));
    var a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  async function handlePublish(fmt) {
    var payload = { format: fmt, text: editor.value, title: titleInput.value || "Document" };
    if (fmt === "redline_docx") {
      var pol = await api("/api/polish", { text: editor.value, domain_id: $("profileSelect").value, mode: "balanced" });
      if (pol && pol.ok) payload.revised_text = pol.polished_text;
    }
    var res = await api("/api/publish", payload);
    if (!res) return;
    window.WHPanels.clear(resultsHost);
    var b64 = res.content_base64 || res.docx_base64 || res.epub_base64 || res.pdf_base64 || "";
    var extMap = { typst_pdf: [".pdf", "application/pdf"], marp_pptx: [".pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation"], afterwriting: [".pdf", "application/pdf"], redline_docx: ["-redline.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"], epub3: [".epub", "application/epub+zip"] };
    var actions = [];
    if (b64 && extMap[fmt]) {
      actions.push({ label: "Download File", onClick: function () { downloadBase64(b64, (titleInput.value || "draft") + extMap[fmt][0], extMap[fmt][1]); } });
    } else if (res.html) {
      actions.push({ label: "Copy HTML", onClick: function () { if (navigator.clipboard) navigator.clipboard.writeText(res.html); } });
    }
    var body = "Engine: " + (res.engine || fmt) + " | Bytes: " + (res.byte_length || 0);
    resultsHost.appendChild(window.WHPanels.makeCard("ok", "Publish Ready: " + fmt, body, actions));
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
  $("toggleRulesBtn").addEventListener("click", function () {
    cipherDrawer.classList.toggle("hidden");
    if (!cipherDrawer.classList.contains("hidden")) refreshCipherRules();
  });
  $("acceptDiffBtn").addEventListener("click", function () {
    if (!state.pendingDiff) return;
    var d = state.pendingDiff;
    editor.value = editor.value.slice(0, d.start) + d.after + editor.value.slice(d.end);
    saveScenes();
    closeDiff();
  });
  $("learnDiffBtn").addEventListener("click", async function () {
    if (!state.pendingDiff) return;
    var d = state.pendingDiff;
    editor.value = editor.value.slice(0, d.start) + d.after + editor.value.slice(d.end);
    saveScenes();
    await api("/api/diff-rules/learn", { before: d.before, after: d.after, domain_id: $("profileSelect").value });
    closeDiff();
    if (!cipherDrawer.classList.contains("hidden")) refreshCipherRules();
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
