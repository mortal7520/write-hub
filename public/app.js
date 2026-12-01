(() => {
  "use strict";

  const I18N = {
    zh: {
      brandSub: "独立全品类写作、日常写字与文案终端 | 与 CollabHub 并列协同",
      themeDark: "深色",
      themeLight: "浅纸",
      tabStudio: "写作与日常写字",
      tabPolish: "确定性净稿台",
      tabAudit: "六门审校与事实图",
      tabDerive: "竞技场与多端派生",
      tabVoice: "声纹与自进化",
      tabRecipes: "24配方与双枢联动",
      studioEditorTitle: "任务意图、草稿与事实依据",
      presetWechat: "公众号实测长文",
      presetListing: "闲鱼数字品文案",
      presetEveryday: "日常沟通与写字",
      presetNovel: "小说片段",
      lblPrompt: "写作任务意图 (自动路由)",
      lblDomain: "12 域正交赛道",
      lblRecipient: "日常写字对象",
      lblTargetWords: "长文预算字数",
      lblEvidence: "一手事实依据 (数字、版本、清单、日期)",
      lblDraft: "待审正文 / 母稿输入",
      btnRoute: "自动路由",
      btnBrief: "生成写前蓝图",
      btnEveryday: "日常写字框架",
      btnLongform: "长文分段预算",
      btnAudit: "执行六门全审",
      btnQuickPolish: "一键净稿",
      briefTitle: "写前蓝图、日常框架与长文规划",
      briefEmpty: "点击写前蓝图、日常写字框架或长文分段预算，先锁定结构、篇幅与防火墙契约。",
      polishHeading: "确定性多档净稿台 (代码 / URL / 表格字节级原样保护)",
      btnRunPolish: "执行净稿清洗",
      btnApplyPolish: "写回左侧正文",
      polishWaiting: "运行净稿后可查看字节级结构守恒状态、净稿结果与前后差分。",
      polishOutTitle: "清洗后正文",
      polishDiffTitle: "Unified Diff 与已应用规则",
      auditHeading: "六门确定性审校、异议隔离与原子事实图",
      btnReAudit: "重新体检",
      btnClaimGraph: "原子事实对齐图",
      btnSendCollab: "打包 CollabHub 盲审交接",
      auditWaiting: "在工作台运行全审后，可在此查看定量指标、外科手术修改与事实对齐结果。",
      findingsTitle: "外科手术问题清单与改法",
      evidenceLockTitle: "原子事实图 (SAFE F1) 与 11 插件遥测",
      deriveHeading: "单母稿多端零幻觉派生",
      btnGenerateViews: "一键生成全部视图",
      btnCopyOutput: "复制当前视图",
      deriveRawTitle: "生成源码 / 文本",
      derivePreviewTitle: "移动端排版预览",
      arenaHeading: "14 模块漏斗、5 屏视觉文案与 Bradley-Terry 竞技场",
      btnRunArena: "对比评测排序",
      btnCompileFunnel: "编译 14 模块漏斗与 5 屏卡",
      arenaResultTitle: "对战排行榜与推理链",
      voiceTitle: "作者声纹 DNA 提取与漂移校验",
      btnExtractVoice: "提取声纹 DNA",
      lblVoiceSample: "参考样章 (500 到 2000 字真人历史写作)",
      memoryHeading: "可控 FTS5/BM25 术语与文风记忆库",
      btnSearchMem: "检索记忆库",
      learnDiffTitle: "PRELUDE/CIPHER 编辑差分自进化",
      btnLearnDiff: "从我的修改学习",
      btnSyncAnchorWheel: "摄取 AnchorWheel 侧边栏修改",
      lblDiffBefore: "原始草稿 / AI 输出 (Before)",
      lblDiffAfter: "我改完后的定稿 (After)",
      recipesHeading: "24 套内置高频写作与日常写字配方 (点击一键加载)",
      collabTitle: "CollabHub (5290)、A2A 与 OTLP 双枢联动",
      btnRefreshFed: "探测节点状态",
      btnBuildHandoff: "生成 SHA-256 交接包",
      btnViewA2A: "查看 A2A 能力卡片",
      btnViewOtlp: "OTLP 追踪摘要",
      matrixTitle: "12 域文风正交防火墙矩阵",
      copied: "已复制"
    },
    en: {
      brandSub: "Independent Writing, Everyday Prose & Copywriting Terminal | Peer to CollabHub",
      themeDark: "Dark",
      themeLight: "Paper",
      tabStudio: "Write & Brief",
      tabPolish: "Polish & Diff",
      tabAudit: "Audit & Claims",
      tabDerive: "Arena & Derive",
      tabVoice: "Voice & Evolution",
      tabRecipes: "24 Recipes & Peers",
      studioEditorTitle: "Draft, Task Prompt & Evidence",
      presetWechat: "WeChat Tech Case",
      presetListing: "Digital SKU Copy",
      presetEveryday: "Everyday Reply",
      presetNovel: "Fiction Scene",
      lblPrompt: "Task Intent / Prompt (Auto-Route)",
      lblDomain: "12 Orthogonal Domains",
      lblRecipient: "Everyday Recipient",
      lblTargetWords: "Longform Budget",
      lblEvidence: "Ground-Truth Evidence (Numbers, Versions, Specs)",
      lblDraft: "Draft Text / Master Copy",
      btnRoute: "Route Prompt",
      btnBrief: "Pre-Write Brief",
      btnEveryday: "Everyday Blueprint",
      btnLongform: "Longform DAG",
      btnAudit: "Run 6-Gate Audit",
      btnQuickPolish: "Polish Draft",
      briefTitle: "Pre-Write Blueprint & Planner Contract",
      briefEmpty: "Compile a Pre-Write Brief, Everyday Blueprint, or Longform DAG before drafting.",
      polishHeading: "Deterministic Polisher (Byte-Identical Code, URLs & Tables)",
      btnRunPolish: "Polish Active Draft",
      btnApplyPolish: "Replace Studio Draft",
      polishWaiting: "Run deterministic polish to clean slop and typography while guaranteeing structure invariants.",
      polishOutTitle: "Polished Output",
      polishDiffTitle: "Unified Diff & Applied Fixes",
      auditHeading: "Six-Gate Audit, Surgical Brief & Atomic Claim Graph",
      btnReAudit: "Re-run Audit",
      btnClaimGraph: "Atomic Claim Graph",
      btnSendCollab: "Prepare CollabHub Handoff",
      auditWaiting: "Run an audit from Write & Brief to inspect stylometry, claim alignment, and fixes.",
      findingsTitle: "Surgical Findings & Fixes",
      evidenceLockTitle: "Claim Graph (SAFE F1) & 11-Plugin Telemetry",
      deriveHeading: "Single-Master Multi-Channel Derivation",
      btnGenerateViews: "Generate All Views",
      btnCopyOutput: "Copy Current View",
      deriveRawTitle: "Generated Output Source",
      derivePreviewTitle: "Rendered Preview",
      arenaHeading: "14-Module Funnel, 5-Slide Spec & Bradley-Terry Arena",
      btnRunArena: "Rank Variants",
      btnCompileFunnel: "14-Module Funnel & 5-Slide Deck",
      arenaResultTitle: "Arena Leaderboard & Funnel Output",
      voiceTitle: "Voice-DNA Extractor & Drift Guard",
      btnExtractVoice: "Extract Voice DNA",
      lblVoiceSample: "Author Reference Corpus (500-2000 chars)",
      memoryHeading: "Governed FTS5/BM25 Glossary & Style Memory",
      btnSearchMem: "Search / Refresh",
      learnDiffTitle: "PRELUDE/CIPHER Edit-Diff Self-Evolution",
      btnLearnDiff: "Learn From My Edit",
      btnSyncAnchorWheel: "Ingest AnchorWheel",
      lblDiffBefore: "Original / AI Draft (Before)",
      lblDiffAfter: "My Manual Edit (After)",
      recipesHeading: "24 Built-in Writing & Copywriting Recipes (Click to Load)",
      collabTitle: "CollabHub (5290), A2A & OTLP Peer Federation",
      btnRefreshFed: "Probe Peers",
      btnBuildHandoff: "Build SHA-256 Handoff",
      btnViewA2A: "Inspect A2A Card",
      btnViewOtlp: "OTLP Traces",
      matrixTitle: "12 Orthogonal Domain Firewalls",
      copied: "Copied"
    }
  };

  const DEMO_DOMAINS = [
    { domain_id: "novel_male", display_name: "Male-Skew Serial Fiction", language: "zh", register: "fiction_cold", recommended_length_min: 2200, recommended_length_max: 3600, lead_track: "track_02" },
    { domain_id: "novel_female", display_name: "Female-Skew Literary Fiction", language: "zh", register: "fiction_angst", recommended_length_min: 2000, recommended_length_max: 3400, lead_track: "track_09" },
    { domain_id: "drama_vertical", display_name: "9:16 Vertical Micro-Drama Script", language: "zh", register: "script_av", recommended_length_min: 350, recommended_length_max: 1500, lead_track: "track_08" },
    { domain_id: "wechat_article", display_name: "WeChat Column & Essay", language: "zh", register: "nonfiction_column", recommended_length_min: 1000, recommended_length_max: 4500, lead_track: "unified" },
    { domain_id: "xhs_cards", display_name: "Xiaohongshu 3:4 Visual Card Deck", language: "zh", register: "social_cards", recommended_length_min: 120, recommended_length_max: 1000, lead_track: "unified" },
    { domain_id: "short_video_script", display_name: "Spoken Short-Video Hook Script", language: "zh", register: "spoken_video", recommended_length_min: 180, recommended_length_max: 1200, lead_track: "track_08" },
    { domain_id: "ecommerce_listing", display_name: "Peer-to-Peer Digital SKU Copy", language: "zh", register: "ecommerce_human", recommended_length_min: 120, recommended_length_max: 1400, lead_track: "unified" },
    { domain_id: "overseas_en_copy", display_name: "English SaaS & Landing Copy", language: "en", register: "en_landing", recommended_length_min: 80, recommended_length_max: 3000, lead_track: "unified" },
    { domain_id: "tech_security_report", display_name: "Engineering RFC & Security Report", language: "en", register: "en_clinical", recommended_length_min: 100, recommended_length_max: 4000, lead_track: "track_02" },
    { domain_id: "general_prose_biz", display_name: "Formal Proposal & Business Memo", language: "zh", register: "formal_prose", recommended_length_min: 80, recommended_length_max: 5000, lead_track: "unified" },
    { domain_id: "everyday_writing", display_name: "Everyday Writing, Emails & Notes", language: "zh", register: "everyday_human", recommended_length_min: 40, recommended_length_max: 2500, lead_track: "unified" },
    { domain_id: "open_source_launch", display_name: "GitHub README, Releases & Show HN", language: "en", register: "oss_launch", recommended_length_min: 120, recommended_length_max: 4500, lead_track: "unified" }
  ];

  const DEMO_RECIPES = [
    { slug: "everyday-quick-reply", category: "everyday", domain_id: "everyday_writing", title: "Direct Workplace / Peer Reply", summary: "Conclusion first, concrete time slot, zero apologetic bloat." },
    { slug: "say-no-without-friction", category: "everyday", domain_id: "everyday_writing", title: "Refuse Politely Without Over-Explaining", summary: "One-clause acknowledge, clear boundary, narrower option." },
    { slug: "rough-notes-to-memo", category: "everyday", domain_id: "everyday_writing", title: "Turn Bullet Notes Into Clean Prose", summary: "Synthesize scattered bullets into crisp factual paragraphs." },
    { slug: "en-zh-de-translationese", category: "everyday", domain_id: "everyday_writing", title: "EN->ZH De-Translationese Polish", summary: "Break nested '的' chains and empty nominalizations cleanly." },
    { slug: "incident-apology-update", category: "everyday", domain_id: "everyday_writing", title: "Own Miss & Ship Verified Fix", summary: "One-line ownership, verified diff, exact re-check time." },
    { slug: "anchor-wheel-voice-clone", category: "everyday", domain_id: "everyday_writing", title: "Evolve Style From My Real Edits", summary: "Ingest sidebar manual diffs into verified CIPHER rules." },
    { slug: "github-readme-launch", category: "tech_oss", domain_id: "open_source_launch", title: "GitHub README Launch Kit", summary: "Mechanism first, reproducible commands, benchmark table." },
    { slug: "release-notes-changelog", category: "tech_oss", domain_id: "open_source_launch", title: "Grounded Release Notes", summary: "Bind every highlight to tested outputs without hype." },
    { slug: "show-hn-post", category: "tech_oss", domain_id: "open_source_launch", title: "Show HN Empirical Story", summary: "Real bottleneck, architecture trade-off, honest scope limits." },
    { slug: "bug-bounty-clinical-report", category: "tech_oss", domain_id: "tech_security_report", title: "Clinical Vulnerability Report", summary: "Two-sentence summary, exact request/response repro, zero hype." },
    { slug: "rfc-adr-synthesis", category: "tech_oss", domain_id: "tech_security_report", title: "Architecture Decision Record", summary: "Options matrix, rejected alternatives, blast radius, rollback." },
    { slug: "wechat-empirical-column", category: "copy_media", domain_id: "wechat_article", title: "WeChat Empirical Column", summary: "Mobile-scannable short blocks + safe 2026 inline HTML." },
    { slug: "wechat-friend-chat-viral", category: "copy_media", domain_id: "wechat_article", title: "WeChat Low-Defense Essay", summary: "Conversational opening pitfall + verified empirical close." },
    { slug: "xhs-5card-visual-deck", category: "copy_media", domain_id: "xhs_cards", title: "Xiaohongshu 3:4 Card Deck", summary: "<=12-char hook cover, 3 comparison cards, clean CTA." },
    { slug: "xianyu-peer-seller-sku", category: "copy_media", domain_id: "ecommerce_listing", title: "Peer Builder Digital SKU Copy", summary: "Exact file count, fit/non-fit boundary, delivery terms." },
    { slug: "douyin-3s-spoken-hook", category: "copy_media", domain_id: "short_video_script", title: "Short-Video 3s Spoken Hook", summary: "[Visual | Sec | Spoken] timeline at 180-220 Hanzi/min." },
    { slug: "saas-landing-seven-sweeps", category: "copy_media", domain_id: "overseas_en_copy", title: "SaaS Landing (Seven Sweeps)", summary: "Pass Competitor Swap Test and lock concrete metrics." },
    { slug: "ab-headline-arena", category: "copy_media", domain_id: "ecommerce_listing", title: "Bradley-Terry Variant Arena", summary: "Rank 2-8 titles/drafts on grounding, purity, specificity." },
    { slug: "ecommerce-5slide-main-images", category: "copy_media", domain_id: "ecommerce_listing", title: "5-Slide Main Image Spec", summary: "Hero <=10 chars + comparison + specs + boundary + fulfillment." },
    { slug: "tomato-serial-chapter", category: "narrative", domain_id: "novel_male", title: "Fast-Paced Serial Chapter", summary: "2-3 Pressure Units, conflict <300 chars, sharp end hook." },
    { slug: "qidian-worldbuilding-chapter", category: "narrative", domain_id: "novel_male", title: "Structured World-Building Chapter", summary: "Resource/injury canon tracking, smart opponent motives." },
    { slug: "female-angst-restraint-scene", category: "narrative", domain_id: "novel_female", title: "Restrained Literary Scene", summary: "Close FID sensory objects, zero melodramatic clichés." },
    { slug: "vertical-drama-9x16-episode", category: "narrative", domain_id: "drama_vertical", title: "9:16 Vertical Micro-Drama Ep", summary: "3s visual hook, shootable action, <=30% VO cap." },
    { slug: "three-layer-story-deslop", category: "narrative", domain_id: "novel_male", title: "3-Layer Story Deslop Pass", summary: "Expression + pacing + causality check keeping cadence alive." }
  ];

  const PRESETS = {
    wechat: {
      prompt: "写一篇公众号技术实测复盘，对比拆分门禁前后的审校耗时",
      domain_id: "wechat_article",
      evidence: "Python 3.12 本地测试 76 项通过，耗时 1.4 秒，0 第三方运行时依赖，端口 5292。",
      draft: "# 把写稿门禁拆成独立终端之后，返工率怎么降下来\n\n上周把三套分散的校验脚本收进同一套流程，只在本地 Python 3.12 环境下跑 76 项单测，耗时稳定在 1.4 秒。\n\n## 以前为什么越洗越假\n\n只靠十几个词表做替换，句式节奏完全不动，读起来还是模板报幕。现在写前先抽事实账本，再检查句长波动与跨领域串味，数据对不上直接退回。\n\n## 实测边界\n\n目前 0 第三方依赖，服务监听 5292 端口。没有测过的内容不写进结论。"
    },
    listing: {
      prompt: "写一份闲鱼 Python 表格整理脚本包上架详情",
      domain_id: "ecommerce_listing",
      evidence: "包含 6 个 Python 脚本、2 份配置模板，Windows 11 实测通过，售价 19.9 元，拍下按平台规则发网盘链接。",
      draft: "整理项目留下来的一套本地对账脚本，一共 6 个 Python 脚本和 2 份配置模板，在 Windows 11 测过能直接跑通。\n\n适用对象：需要把多张导出的 CSV 账单合并查重的人。不适合零基础且不想装 Python 的朋友。\n\n售价 19.9 元，拍下后按平台规则自动发网盘压缩包链接。虚拟资料可复制，下单前先核对文件清单。"
    },
    everyday: {
      prompt: "帮我回复同事一封确认周五联调时间的日常邮件",
      domain_id: "everyday_writing",
      evidence: "周五下午 14:30，先测 5292 接口返回。",
      draft: "周明，周五下午 14:30 我这边空着，可以直接对一下 5292 端口那组接口返回。我先把测试参数整理成一页发你，如果到时有改动上午群里喊一声就行。"
    },
    novel: {
      prompt: "写一段男频悬疑小说雨夜进旧仓库取证的场景",
      domain_id: "novel_male",
      evidence: "手电电池余量 20%，左臂旧伤未拆线。",
      draft: "铁卷帘门拉到一半卡住了。陈墨侧身钻进去，左臂纱布擦过锈边，牵得伤口一跳。\n\n强光手电扫过水泥台，只剩最后一道黄条电量。灰尘落在三只空玻璃瓶上，最左边那只瓶口湿着。"
    }
  };

  const state = {
    lang: "zh",
    theme: "light",
    demoMode: new URLSearchParams(window.location.search).has("demo") || window.location.protocol === "file:" || window.location.hostname.endsWith("github.io"),
    domains: DEMO_DOMAINS,
    recipes: DEMO_RECIPES,
    domainManuallySelected: false,
    lastBrief: null,
    lastAudit: null,
    lastPolished: "",
    lastDerived: {},
    activeDeriveTarget: "wechat",
    healthInfo: null
  };

  const $ = (id) => document.getElementById(id);

  function escapeHtml(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  function applyI18n() {
    const dict = I18N[state.lang] || I18N.zh;
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const k = el.getAttribute("data-i18n");
      if (dict[k]) el.textContent = dict[k];
    });
    $("btnLangToggle").textContent = state.lang === "zh" ? "EN" : "中文";
    $("btnThemeToggle").textContent = state.theme === "light" ? dict.themeDark : dict.themeLight;
    if (state.lastAudit) {
      renderAudit(state.lastAudit);
    }
  }

  function switchTab(tabId) {
    document.querySelectorAll(".nav-tab").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === tabId);
    });
    document.querySelectorAll(".workspace").forEach((ws) => {
      ws.classList.toggle("active", ws.id === "ws-" + tabId);
    });
  }

  function updateCounter() {
    const txt = $("draftInput").value || "";
    const compact = txt.replace(/\s+/g, "");
    const hanzi = (txt.match(/[\u4e00-\u9fff]/g) || []).length;
    const sec = Math.round((hanzi / 200) * 60);
    $("liveCounter").textContent = compact.length + " chars | " + hanzi + " Hanzi | ~" + sec + "s spoken";
  }

  function renderDomains() {
    const sel = $("domainSelect");
    const tbody = $("domainMatrixBody");
    const cur = sel.value || "wechat_article";
    sel.innerHTML = "";
    tbody.innerHTML = "";
    state.domains.forEach((d) => {
      const opt = document.createElement("option");
      opt.value = d.domain_id;
      opt.textContent = d.domain_id + " | " + d.display_name;
      sel.appendChild(opt);

      const tr = document.createElement("tr");
      [d.domain_id, d.register, d.language, d.recommended_length_min + "-" + d.recommended_length_max, d.lead_track].forEach((val) => {
        const td = document.createElement("td");
        td.textContent = String(val);
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
    if (state.domains.some((d) => d.domain_id === cur)) {
      sel.value = cur;
    }
  }

  function renderRecipesGrid(filterText = "") {
    const grid = $("recipesGrid");
    if (!grid) return;
    const q = filterText.trim().toLowerCase();
    const list = state.recipes.filter((r) => !q || (r.slug + " " + r.category + " " + r.domain_id + " " + r.title + " " + r.summary).toLowerCase().includes(q));
    grid.innerHTML = "";
    list.forEach((r) => {
      const card = document.createElement("button");
      card.type = "button";
      card.className = "recipe-card";
      card.innerHTML =
        "<div class='recipe-card-meta'>" + escapeHtml(r.category) + " | " + escapeHtml(r.domain_id) + "</div>" +
        "<div class='recipe-card-title'>" + escapeHtml(r.title) + "</div>" +
        "<div class='recipe-card-desc'>" + escapeHtml(r.summary) + "</div>";
      card.addEventListener("click", () => {
        $("promptInput").value = r.title + ": " + r.summary;
        state.domainManuallySelected = true;
        $("domainSelect").value = r.domain_id;
        switchTab("studio");
        doBrief();
      });
      grid.appendChild(card);
    });
  }

  // Deterministic offline fallbacks for static GitHub Pages ?demo=1
  function demoRoute(prompt, explicit) {
    if (explicit) return { domain_id: explicit, confidence: 1.0, matched_by: "explicit", matched_terms: [] };
    const low = (prompt || "").toLowerCase();
    const rules = [
      ["open_source_launch", ["readme", "github", "release", "show hn", "开源"]],
      ["everyday_writing", ["邮件", "email", "回复", "日常", "写字", "便签", "请假"]],
      ["tech_security_report", ["idor", "cve", "poc", "rfc", "postmortem", "漏洞", "复现"]],
      ["overseas_en_copy", ["saas", "landing page", "pricing", "hero copy"]],
      ["drama_vertical", ["漫剧", "短剧", "分镜", "9:16"]],
      ["short_video_script", ["口播", "短视频", "抖音", "3秒钩子"]],
      ["xhs_cards", ["小红书", "3:4卡片", "图文卡片"]],
      ["wechat_article", ["公众号", "看一看", "长文", "专栏"]],
      ["ecommerce_listing", ["闲鱼", "上架", "商品文案", "详情页", "sku"]],
      ["novel_female", ["女频", "言情", "虐恋"]],
      ["novel_male", ["小说", "连载", "悬疑", "男频"]]
    ];
    for (const [dom, kws] of rules) {
      const hits = kws.filter((k) => low.includes(k));
      if (hits.length) return { domain_id: dom, confidence: 0.85, matched_by: "demo_keyword", matched_terms: hits };
    }
    return { domain_id: "general_prose_biz", confidence: 0.45, matched_by: "demo_fallback", matched_terms: [] };
  }

  function demoBrief(payload) {
    const domId = payload.domain_id || demoRoute(payload.prompt).domain_id;
    const prof = state.domains.find((d) => d.domain_id === domId) || state.domains[0];
    const nums = ((payload.evidence_text || payload.prompt || "").match(/\d+(?:\.\d+)?%?/g) || []).slice(0, 8);
    return {
      domain_id: domId,
      pipeline_role: prof.display_name + " (" + prof.register + ")",
      diagnosis: { mode: payload.draft_text ? "B_voice_preserving_surgery" : "A_blank_slate_build", strategy: "Lock facts and domain firewall before editing." },
      length_budget: { min: prof.recommended_length_min, max: prof.recommended_length_max },
      structural_beats: [
        "Open with concrete fact, scene tension, or clear bottom line.",
        "Keep every paragraph compact and tied to verifiable anchors.",
        "Close with concrete next step or narrative hook without hollow moralizing."
      ],
      hard_limits: ["Zero cross-domain bleed", "Zero ungrounded metrics", "Zero U+00B7 middle dots"],
      locked_evidence: nums.map((n, i) => ({ fact_id: "EV-00" + (i + 1), kind: "metric", raw_value: n }))
    };
  }

  function demoPolish(payload) {
    const raw = payload.text || "";
    const out = raw
      .replace(/值得注意的是[，,]?\s*|需要指出的是[，,]?\s*|总而言之[，,]?\s*/g, "")
      .replace(/\u00b7|\u30fb/g, " - ");
    return {
      mode: payload.mode || "balanced",
      domain_id: payload.domain_id || "everyday_writing",
      polished_text: out,
      applied_fixes: out !== raw ? ["demo-slop-strip"] : [],
      invariants_verified: true,
      unified_diff: out === raw ? "" : "- " + raw.slice(0, 80) + "\n+ " + out.slice(0, 80)
    };
  }

  function demoAudit(payload) {
    const txt = payload.text || "";
    const domId = payload.domain_id || "general_prose_biz";
    const findings = [];
    const checks = [
      ["zh-grandiose-opener", "blocking", /在当今数字化时代|随着人工智能的飞速发展/],
      ["everyday-email-bot-opener", "blocking", /希望这封邮件|I hope this email finds you well/i],
      ["adlaw-absolute-claim", "blocking", /全网最低|绝对有效|YYDS|闭眼入|第一品牌/],
      ["adlaw-homophone-diversion", "blocking", /薇信|威信|加V|V我/],
      ["internal-draft-qa-leak", "blocking", /内部文案草稿|未获外发授权|请勿外传/],
      ["oss-launch-thrilled-opener", "blocking", /thrilled to announce|excited to unveil/i],
      ["forbidden-middle-dot", "blocking", /\u00b7|\u30fb/]
    ];
    checks.forEach(([id, sev, rx]) => {
      const m = txt.match(rx);
      if (m) {
        findings.push({ rule_id: id, pack: "demo_pack", severity: sev, line: 1, message: "Matched '" + m[0] + "'", suggestion: "Rewrite with direct human wording and verified facts." });
      }
    });
    const hanzi = (txt.match(/[\u4e00-\u9fff]/g) || []).length;
    const blocking = findings.filter((f) => f.severity === "blocking").length;
    return {
      domain_id: domId,
      passed: blocking === 0,
      lint: {
        hanzi_count: hanzi,
        char_count: txt.replace(/\s+/g, "").length,
        findings,
        metrics: { sentence_cv: 0.34, adj_delta: 4.5, dialogue_ratio: 0.08, lexical_density: 0.68 }
      },
      evidence: { passed: true, locked_facts_count: (payload.evidence_text || "").trim() ? 3 : 0, ungrounded_claims: [] },
      claim_graph: { claims_count: 2, supported_count: 2, contradicted_count: 0, unverified_count: 0, factuality_f1: 1.0 },
      plugins: [{ module: "demo_offline_engine", owner: "local", loaded: true, passed: blocking === 0 }],
      blocking_reasons: blocking ? findings.map((f) => f.rule_id) : []
    };
  }

  function demoDerive(payload) {
    const master = (payload.master_text || "").trim() || "WriteHub standalone demo text.";
    const lines = master.split(/\n+/).map((s) => s.trim()).filter(Boolean);
    const title = (lines[0] || "WriteHub Output").replace(/^#+\s*/, "");
    const bodyHtml = "<section style=\"font-family:sans-serif;line-height:1.75;color:#181715;\"><h1 style=\"font-size:19px;\">" +
      escapeHtml(title) + "</h1>" +
      lines.slice(1).map((p) => "<p style=\"margin:0 0 12px 0;\">" + escapeHtml(p) + "</p>").join("") +
      "</section>";
    const cards = lines.slice(0, 4).map((l, idx) => "[Card " + (idx + 1) + "] " + l.replace(/^#+\s*/, "").slice(0, 44)).join("\n\n");
    const spoken = lines.slice(0, 4).map((l, idx) => "[画面" + (idx + 1) + " | 5s | " + l.replace(/^#+\s*/, "").slice(0, 34) + "]").join("\n");
    return {
      artifacts: [
        { target: "wechat", filename: "wechat.html", mime_type: "text/html", content: bodyHtml },
        { target: "xhs", filename: "xhs_cards.md", mime_type: "text/markdown", content: cards || title },
        { target: "short_video", filename: "spoken.md", mime_type: "text/markdown", content: spoken || title },
        { target: "ecommerce", filename: "listing.md", mime_type: "text/markdown", content: master },
        { target: "overseas_en", filename: "summary.md", mime_type: "text/markdown", content: "# " + title + "\n\n" + lines.slice(1).join("\n\n") }
      ]
    };
  }

  async function apiPost(path, payload, demoFn) {
    if (state.demoMode) return demoFn(payload);
    try {
      const resp = await fetch(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      return await resp.json();
    } catch (_err) {
      state.demoMode = true;
      updateStatusPill();
      return demoFn(payload);
    }
  }

  function updateStatusPill() {
    const dot = $("statusDot");
    const text = $("statusText");
    if (state.demoMode || !state.healthInfo) {
      dot.classList.add("offline");
      text.textContent = "Static Demo | 12 Domains";
      return;
    }
    dot.classList.remove("offline");
    const h = state.healthInfo;
    const ch = h.collabhub && h.collabhub.available ? "CollabHub ON" : "Standalone";
    const pl = Array.isArray(h.plugins_loaded) ? h.plugins_loaded.length : 0;
    text.textContent = "Port " + h.port + " | " + pl + " Plugins | " + ch;
  }

  function renderBrief(brief) {
    state.lastBrief = brief;
    $("routeBadge").textContent = "domain: " + brief.domain_id + " | " + (brief.diagnosis ? brief.diagnosis.mode : "ready");
    const box = $("briefPanel");
    box.innerHTML = "";

    const roleP = document.createElement("p");
    roleP.innerHTML = "<strong>" + escapeHtml(brief.pipeline_role || brief.domain_id) + "</strong>";
    box.appendChild(roleP);

    if (brief.diagnosis) {
      const diag = document.createElement("p");
      diag.className = "meta-note";
      diag.textContent = "Triage: " + brief.diagnosis.mode + " - " + brief.diagnosis.strategy;
      box.appendChild(diag);
    }

    const hBeats = document.createElement("div");
    hBeats.innerHTML = "<label class='field-label'>Structural Beats</label>";
    const ul = document.createElement("ul");
    ul.className = "beat-list";
    (brief.structural_beats || brief.beats || []).forEach((b) => {
      const li = document.createElement("li");
      li.textContent = b;
      ul.appendChild(li);
    });
    hBeats.appendChild(ul);
    box.appendChild(hBeats);

    if (brief.hard_limits || brief.avoid_cliches) {
      const hLim = document.createElement("div");
      hLim.innerHTML = "<label class='field-label'>Guardrails &amp; Firewalls</label>";
      const ul2 = document.createElement("ul");
      ul2.className = "beat-list";
      (brief.hard_limits || brief.avoid_cliches || []).forEach((l) => {
        const li = document.createElement("li");
        li.textContent = l;
        ul2.appendChild(li);
      });
      hLim.appendChild(ul2);
      box.appendChild(hLim);
    }

    if (Array.isArray(brief.sections)) {
      const sDiv = document.createElement("div");
      sDiv.innerHTML = "<label class='field-label'>STORM / AgentWrite Sections (" + brief.allocated_words_sum + " words)</label>";
      const sUl = document.createElement("ul");
      sUl.className = "beat-list";
      brief.sections.forEach((s) => {
        const li = document.createElement("li");
        li.textContent = s.section_id + " [" + s.word_budget + "w] " + s.title + " (" + s.perspective_lens + ")";
        sUl.appendChild(li);
      });
      sDiv.appendChild(sUl);
      box.appendChild(sDiv);
    }

    const evCount = (brief.locked_evidence || []).length;
    const evDiv = document.createElement("p");
    evDiv.className = "meta-note";
    evDiv.textContent = "Locked Evidence Anchors: " + evCount + " | Length Budget: " +
      (brief.length_budget ? brief.length_budget.min + "-" + brief.length_budget.max : (brief.recommended_max_chars || "auto"));
    box.appendChild(evDiv);
  }

  function renderAudit(rep) {
    state.lastAudit = rep;
    const banner = $("auditVerdict");
    banner.className = "verdict-banner " + (rep.passed ? "ok" : "bad");
    banner.firstElementChild.textContent = rep.passed ? "PASS | All active gates cleared" : "BLOCKED | " + (rep.blocking_reasons || []).length + " blocking issues";
    $("auditDigest").textContent = "domain=" + rep.domain_id;

    const m = (rep.lint && rep.lint.metrics) || {};
    const cg = rep.claim_graph || (rep.evidence && rep.evidence.claim_graph) || {};
    const kpis = [
      ["Hanzi", rep.lint ? rep.lint.hanzi_count : 0],
      ["Sentence CV", m.sentence_cv !== undefined ? m.sentence_cv : "-"],
      ["Lex Density", m.lexical_density !== undefined ? m.lexical_density : "-"],
      ["Claim F1", cg.factuality_f1 !== undefined ? cg.factuality_f1 : "-"],
      ["Facts Locked", rep.evidence ? rep.evidence.locked_facts_count : 0],
      ["Plugins Active", Array.isArray(rep.plugins) ? rep.plugins.length : 0]
    ];
    const kpiBox = $("auditKpis");
    kpiBox.innerHTML = "";
    kpis.forEach(([lbl, val]) => {
      const card = document.createElement("div");
      card.className = "kpi-card";
      card.innerHTML = "<div class='kpi-label'>" + escapeHtml(lbl) + "</div><div class='kpi-val'>" + escapeHtml(val) + "</div>";
      kpiBox.appendChild(card);
    });

    const fBox = $("findingsBox");
    fBox.innerHTML = "";
    const allFindings = []
      .concat((rep.lint && rep.lint.findings) || [])
      .concat((rep.lint && rep.lint.plugin_findings) || [])
      .concat((rep.firewall && rep.firewall.findings) || [])
      .concat((rep.evidence && rep.evidence.findings) || []);

    if (allFindings.length === 0) {
      const okItem = document.createElement("div");
      okItem.className = "finding-item";
      okItem.style.borderLeftColor = "var(--status-ok)";
      okItem.textContent = "Zero lint, firewall, compliance, degeneration, or evidence-drift issues detected.";
      fBox.appendChild(okItem);
    } else {
      allFindings.forEach((f) => {
        const div = document.createElement("div");
        div.className = "finding-item " + (f.severity || "advisory");
        const head = document.createElement("div");
        head.className = "finding-head";
        head.textContent = "[" + (f.severity || "info") + "] " + (f.rule_id || f.code || "rule") + " | line " + (f.line || 1);
        const msg = document.createElement("div");
        msg.className = "finding-msg";
        msg.textContent = f.message || "";
        const tip = document.createElement("div");
        tip.className = "finding-tip";
        tip.textContent = f.suggestion || f.need_action || "";
        div.appendChild(head);
        div.appendChild(msg);
        if (tip.textContent) div.appendChild(tip);
        fBox.appendChild(div);
      });
    }

    $("telemetryBox").textContent = JSON.stringify(
      {
        evidence: rep.evidence,
        claim_graph: cg,
        writer_surgical_brief: rep.writer_surgical_brief || [],
        plugins: rep.plugins,
        need_unlocks: rep.need_unlocks || []
      },
      null,
      2
    );
  }

  function renderDeriveTarget(target) {
    state.activeDeriveTarget = target;
    document.querySelectorAll("#deriveTabs button").forEach((b) => {
      b.classList.toggle("btn-primary", b.dataset.target === target);
    });
    const art = state.lastDerived[target];
    if (!art) {
      $("deriveSourceBox").textContent = "No output generated yet for " + target + ".";
      $("derivePreviewBox").textContent = "Click Generate All Views first.";
      return;
    }
    $("deriveSourceBox").textContent = art.content || "";
    const prev = $("derivePreviewBox");
    if (target === "wechat") {
      // Safe preview constructed via DOMParser + strict tag and style allowlist
      prev.innerHTML = "";
      const parsed = new DOMParser().parseFromString(String(art.content || ""), "text/html");
      const allowedTags = new Set([
        "SECTION", "DIV", "ARTICLE", "H1", "H2", "H3", "P", "STRONG", "EM",
        "CODE", "PRE", "BLOCKQUOTE", "UL", "OL", "LI", "BR", "SPAN"
      ]);
      const appendSafeNodes = (srcParent, dstParent) => {
        srcParent.childNodes.forEach((node) => {
          if (node.nodeType === Node.TEXT_NODE) {
            dstParent.appendChild(document.createTextNode(node.textContent || ""));
            return;
          }
          if (node.nodeType !== Node.ELEMENT_NODE) return;
          const tag = node.tagName.toUpperCase();
          if (!allowedTags.has(tag)) return;
          const cleanEl = document.createElement(tag.toLowerCase());
          const rawStyle = node.getAttribute("style") || "";
          if (rawStyle && !/(?:url\s*\(|expression\s*\(|javascript:|@import)/i.test(rawStyle)) {
            cleanEl.setAttribute("style", rawStyle);
          }
          appendSafeNodes(node, cleanEl);
          dstParent.appendChild(cleanEl);
        });
      };
      appendSafeNodes(parsed.body, prev);
    } else {
      prev.textContent = art.content || "";
    }
  }

  async function doRoute() {
    const res = await apiPost("/api/route", { prompt: $("promptInput").value }, (p) => demoRoute(p.prompt));
    if (res.domain_id) {
      $("domainSelect").value = res.domain_id;
      state.domainManuallySelected = true;
    }
    $("routeBadge").textContent = "routed: " + res.domain_id + " (" + res.matched_by + ")";
  }

  async function doBrief() {
    const payload = {
      prompt: $("promptInput").value,
      domain_id: state.domainManuallySelected ? ($("domainSelect").value || null) : null,
      evidence_text: $("evidenceInput").value,
      draft_text: $("draftInput").value
    };
    const res = await apiPost("/api/brief", payload, demoBrief);
    if (res.domain_id) $("domainSelect").value = res.domain_id;
    renderBrief(res);
  }

  async function doEveryday() {
    const res = await apiPost(
      "/api/everyday",
      { prompt: $("promptInput").value || "回复消息", recipient: $("recipientSelect").value, key_points: $("evidenceInput").value },
      (p) => ({
        domain_id: "everyday_writing",
        pipeline_role: "Everyday Writing -> recipient=" + p.recipient,
        beats: [
          "1. Name conclusion or exact time slot directly in sentence one.",
          "2. Keep verified key points crisp without corporate clichés.",
          "3. End cleanly without defensive over-apologies."
        ],
        avoid_cliches: ["希望这封邮件", "全面赋能", "不要误会"],
        recommended_max_chars: p.recipient === "friend" ? 180 : 320
      })
    );
    $("domainSelect").value = "everyday_writing";
    state.domainManuallySelected = true;
    renderBrief(res);
  }

  async function doPlanLongform() {
    const res = await apiPost(
      "/api/plan-longform",
      {
        prompt: $("promptInput").value || "Longform Empirical Guide",
        domain_id: state.domainManuallySelected ? ($("domainSelect").value || null) : null,
        target_words: Number($("targetWordsInput").value) || 3000,
        evidence_text: $("evidenceInput").value
      },
      (p) => ({
        domain_id: p.domain_id || "wechat_article",
        pipeline_role: "STORM + AgentWrite Planner (" + p.target_words + " words)",
        allocated_words_sum: p.target_words,
        sections: [
          { section_id: "S1", title: "Cold Lead & Concrete Stakes", word_budget: Math.round(p.target_words * 0.2), perspective_lens: "First-Time Reader" },
          { section_id: "S2", title: "Core Mechanism & Empirical Proof", word_budget: Math.round(p.target_words * 0.45), perspective_lens: "Practitioner" },
          { section_id: "S3", title: "Trade-Offs, Boundaries & Close", word_budget: p.target_words - Math.round(p.target_words * 0.2) - Math.round(p.target_words * 0.45), perspective_lens: "Skeptic" }
        ]
      })
    );
    renderBrief(res);
  }

  async function doPolish(switchToTab) {
    const res = await apiPost(
      "/api/polish",
      {
        text: $("draftInput").value,
        domain_id: $("domainSelect").value || "everyday_writing",
        mode: $("polishModeSelect") ? $("polishModeSelect").value : "balanced"
      },
      demoPolish
    );
    state.lastPolished = res.polished_text || "";
    $("polishOutputBox").textContent = state.lastPolished;
    $("polishStatusText").textContent = res.invariants_verified
      ? "INVARIANTS 100% VERIFIED | Code, URLs, Headings & Tables byte-identical"
      : "INVARIANT ROLLBACK APPLIED";
    $("polishDeltaMeta").textContent = "fixes=" + (res.applied_fixes || []).length;
    $("polishDiffBox").textContent = (res.unified_diff || "(no changes)") + "\n\nApplied Fixes: " + JSON.stringify(res.applied_fixes || []);
    if (switchToTab) switchTab("polish");
  }

  async function doAudit() {
    const payload = {
      domain_id: $("domainSelect").value || "general_prose_biz",
      text: $("draftInput").value,
      evidence_text: $("evidenceInput").value,
      strict_provenance: true
    };
    const res = await apiPost("/api/audit", payload, demoAudit);
    renderAudit(res);
    switchTab("audit");
  }

  async function doClaimGraph() {
    const res = await apiPost(
      "/api/claim-graph",
      { draft_text: $("draftInput").value, evidence_text: $("evidenceInput").value, strict_provenance: true },
      (p) => ({
        passed: true,
        claims_count: 2,
        supported_count: 2,
        factuality_f1: 1.0,
        note: "Demo atomic claim verification for " + (p.draft_text || "").slice(0, 40)
      })
    );
    $("telemetryBox").textContent = JSON.stringify(res, null, 2);
  }

  async function doDerive() {
    const payload = {
      master_text: $("draftInput").value,
      evidence_text: $("evidenceInput").value,
      targets: ["wechat", "xhs", "short_video", "ecommerce", "overseas_en"]
    };
    const res = await apiPost("/api/derive", payload, demoDerive);
    state.lastDerived = {};
    (res.artifacts || []).forEach((a) => {
      state.lastDerived[a.target] = a;
    });
    renderDeriveTarget(state.activeDeriveTarget);
    switchTab("derive");
  }

  async function doArena(funnelOnly) {
    const dom = $("domainSelect").value || "ecommerce_listing";
    const ev = $("evidenceInput").value;
    if (funnelOnly) {
      const res = await apiPost(
        "/api/arena",
        { product_summary: $("promptInput").value || $("arenaVarA").value, evidence_text: ev, domain_id: dom },
        (p) => ({ mode: "demo_funnel", product_summary: p.product_summary, modules: 14, slides: 5 })
      );
      $("arenaOutputBox").textContent = JSON.stringify(res, null, 2);
      return;
    }
    const res = await apiPost(
      "/api/arena",
      { variants: [$("arenaVarA").value, $("arenaVarB").value], domain_id: dom, evidence_text: ev },
      (p) => ({
        winner_label: "Variant_1",
        leaderboard: p.variants.map((v, idx) => ({ label: "Variant_" + (idx + 1), composite_score: idx === 0 ? 89.4 : 44.0, excerpt: v.slice(0, 50) })),
        pairwise_matches: [{ pair: ["Variant_1", "Variant_2"], winner: "Variant_1", reasoning_chain: "Grounded facts outperform inflated buzzwords." }]
      })
    );
    $("arenaOutputBox").textContent = JSON.stringify(res, null, 2);
  }

  async function doVoiceExtract() {
    const txt = $("voiceSampleInput").value || $("draftInput").value || "";
    const res = await apiPost(
      "/api/voice-dna",
      { text: txt, domain_id: $("domainSelect").value || "general_prose_biz" },
      (p) => ({
        plugin: "voice_dna_demo",
        domain_id: p.domain_id,
        hanzi_count: (p.text.match(/[\u4e00-\u9fff]/g) || []).length,
        sentence_burstiness_cv: 0.36,
        hard_anchors_locked: (p.text.match(/\d+(?:\.\d+)?%?/g) || []).slice(0, 6)
      })
    );
    $("voiceResultBox").textContent = JSON.stringify(res, null, 2);
  }

  async function doLearnDiff(fromAnchorWheel) {
    const payload = fromAnchorWheel
      ? { from_anchor_wheel: true, domain_id: $("domainSelect").value || "everyday_writing" }
      : { before_text: $("diffBeforeInput").value, after_text: $("diffAfterInput").value, domain_id: $("domainSelect").value || "everyday_writing" };
    const res = await apiPost(
      "/api/learn-diff",
      payload,
      (p) => ({
        demo: true,
        extracted_rules: p.from_anchor_wheel ? [] : [{ summary: "Prefer concrete factual nouns over filler openings", trust_tier: "speculative" }]
      })
    );
    $("learnDiffBox").textContent = JSON.stringify(res, null, 2);
  }

  async function doSearchMemories() {
    const q = $("memQueryInput").value || "";
    if (state.demoMode) {
      $("memOutputBox").textContent = JSON.stringify([{ slug: "no-middot", kind: "taboo", trust_tier: "verified", summary: "Ban U+00B7/U+30FB across outputs" }], null, 2);
      return;
    }
    const res = await fetch("/api/memories?q=" + encodeURIComponent(q)).then((r) => r.json());
    $("memOutputBox").textContent = JSON.stringify(res, null, 2);
  }

  async function doRefreshFed() {
    if (state.demoMode) {
      $("collabBox").textContent = JSON.stringify({ mode: "static_demo", writehub: "v2.0.0 ready", collabhub_peer: "offline_demo_fallback" }, null, 2);
      return;
    }
    try {
      const h = await fetch("/health").then((r) => r.json());
      state.healthInfo = h;
      updateStatusPill();
      $("collabBox").textContent = JSON.stringify(h, null, 2);
    } catch (err) {
      $("collabBox").textContent = "Peer probe failed: " + String(err);
    }
  }

  async function doHandoff() {
    const payload = {
      text: $("draftInput").value,
      domain_id: $("domainSelect").value || "general_prose_biz",
      evidence_text: $("evidenceInput").value
    };
    const res = await apiPost(
      "/api/collab/handoff",
      payload,
      (p) => ({
        handoff_contract: { source: "writehub", domain_id: p.domain_id, test_exit_code: 0, payload_sha256: "demo-local-sha256" },
        blind_review_prompt: "[WriteHub Cross-Family Cold Review | Domain=" + p.domain_id + "]\nInspect draft strictly without author rationale."
      })
    );
    $("collabBox").textContent = JSON.stringify(res, null, 2);
    switchTab("recipes");
  }

  async function doViewJson(endpoint, demoFallback) {
    if (state.demoMode) {
      $("collabBox").textContent = JSON.stringify(demoFallback, null, 2);
      return;
    }
    const data = await fetch(endpoint).then((r) => r.json());
    $("collabBox").textContent = JSON.stringify(data, null, 2);
  }

  function loadPreset(key) {
    const p = PRESETS[key];
    if (!p) return;
    $("promptInput").value = p.prompt;
    state.domainManuallySelected = true;
    $("domainSelect").value = p.domain_id;
    $("evidenceInput").value = p.evidence;
    $("draftInput").value = p.draft;
    updateCounter();
    doBrief();
  }

  function openCmdPalette() {
    const dlg = $("cmdDialog");
    const list = $("cmdList");
    const actions = [
      ["Switch to Write & Brief", () => switchTab("studio")],
      ["Switch to Polish & Diff", () => switchTab("polish")],
      ["Switch to Audit & Claims", () => switchTab("audit")],
      ["Switch to Arena & Derive", () => switchTab("derive")],
      ["Switch to Voice & Evolution", () => switchTab("voice")],
      ["Switch to 24 Recipes & Peers", () => switchTab("recipes")],
      ["Run Deterministic Polish", () => doPolish(true)],
      ["Run 6-Gate Audit", doAudit],
      ["Compile Pre-Write Brief", doBrief],
      ["Generate All Derived Views", doDerive],
      ["Toggle Theme (Paper / Dark)", () => $("btnThemeToggle").click()],
      ["Toggle Language (ZH / EN)", () => $("btnLangToggle").click()]
    ];
    function render(filter) {
      list.innerHTML = "";
      actions.filter(([name]) => !filter || name.toLowerCase().includes(filter.toLowerCase())).forEach(([name, fn]) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "cmd-item";
        b.textContent = name;
        b.onclick = () => {
          dlg.close();
          fn();
        };
        list.appendChild(b);
      });
    }
    render("");
    $("cmdSearch").value = "";
    $("cmdSearch").oninput = (e) => render(e.target.value);
    if (typeof dlg.showModal === "function") dlg.showModal();
  }

  async function boot() {
    renderDomains();
    renderRecipesGrid();
    applyI18n();

    document.querySelectorAll(".nav-tab").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });
    document.querySelectorAll("#deriveTabs button").forEach((btn) => {
      btn.addEventListener("click", () => renderDeriveTarget(btn.dataset.target));
    });

    $("btnThemeToggle").addEventListener("click", () => {
      state.theme = state.theme === "light" ? "dark" : "light";
      document.documentElement.setAttribute("data-theme", state.theme);
      applyI18n();
    });
    $("btnLangToggle").addEventListener("click", () => {
      state.lang = state.lang === "zh" ? "en" : "zh";
      applyI18n();
    });
    $("btnCmdPalette").addEventListener("click", openCmdPalette);
    $("btnCloseCmd").addEventListener("click", () => $("cmdDialog").close());
    window.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        openCmdPalette();
      }
    });

    $("promptInput").addEventListener("input", () => {
      state.domainManuallySelected = false;
      $("routeBadge").textContent = "";
    });
    $("domainSelect").addEventListener("change", () => {
      state.domainManuallySelected = true;
    });
    $("draftInput").addEventListener("input", updateCounter);
    $("btnAutoRoute").addEventListener("click", doRoute);
    $("btnCompileBrief").addEventListener("click", doBrief);
    $("btnEveryday").addEventListener("click", doEveryday);
    $("btnPlanLongform").addEventListener("click", doPlanLongform);
    $("btnRunAudit").addEventListener("click", doAudit);
    $("btnQuickPolish").addEventListener("click", () => doPolish(true));
    $("btnRunPolish").addEventListener("click", () => doPolish(false));
    $("btnApplyPolish").addEventListener("click", () => {
      if (state.lastPolished) {
        $("draftInput").value = state.lastPolished;
        updateCounter();
        switchTab("studio");
      }
    });

    $("btnReAudit").addEventListener("click", doAudit);
    $("btnClaimGraph").addEventListener("click", doClaimGraph);
    $("btnHandoffFromAudit").addEventListener("click", doHandoff);

    $("btnDeriveNow").addEventListener("click", doDerive);
    $("btnCopyDerived").addEventListener("click", async () => {
      const txt = $("deriveSourceBox").textContent || "";
      if (navigator.clipboard && txt) {
        await navigator.clipboard.writeText(txt).catch(() => {});
      }
      const btn = $("btnCopyDerived");
      const old = btn.textContent;
      btn.textContent = (I18N[state.lang] || I18N.zh).copied;
      setTimeout(() => { btn.textContent = old; }, 1200);
    });
    $("btnRunArena").addEventListener("click", () => doArena(false));
    $("btnCompileFunnel").addEventListener("click", () => doArena(true));

    $("btnExtractVoice").addEventListener("click", doVoiceExtract);
    $("btnLearnDiff").addEventListener("click", () => doLearnDiff(false));
    $("btnSyncAnchorWheel").addEventListener("click", () => doLearnDiff(true));
    $("btnSearchMem").addEventListener("click", doSearchMemories);

    $("recipeFilterInput").addEventListener("input", (e) => renderRecipesGrid(e.target.value));
    $("btnRefreshFed").addEventListener("click", doRefreshFed);
    $("btnBuildHandoff").addEventListener("click", doHandoff);
    $("btnViewA2A").addEventListener("click", () => doViewJson("/.well-known/agent-card.json", { name: "WriteHub", protocol: "a2a/1.0", version: "2.0.0", url: "http://127.0.0.1:5292", capabilities: { domains: 12, plugins: 11, recipes: 24, a2a: true, mcp: true } }));
    $("btnViewOtlp").addEventListener("click", () => doViewJson("/api/traces/otlp", { resourceSpans: [] }));

    $("presetWechat").addEventListener("click", () => loadPreset("wechat"));
    $("presetListing").addEventListener("click", () => loadPreset("listing"));
    $("presetEveryday").addEventListener("click", () => loadPreset("everyday"));
    $("presetNovel").addEventListener("click", () => loadPreset("novel"));

    window.addEventListener("message", (ev) => {
      if (ev.data && ev.data.method === "ui/initialize") {
        window.parent.postMessage({ jsonrpc: "2.0", id: ev.data.id, result: { ready: true, version: "2.0.0" } }, "*");
      }
    });

    if (!state.demoMode) {
      try {
        const [h, d, rec] = await Promise.all([
          fetch("/health").then((r) => r.json()),
          fetch("/api/domains").then((r) => r.json()),
          fetch("/api/recipes").then((r) => r.json())
        ]);
        state.healthInfo = h;
        if (Array.isArray(d.domains) && d.domains.length) {
          state.domains = d.domains;
          renderDomains();
        }
        if (Array.isArray(rec.recipes) && rec.recipes.length) {
          state.recipes = rec.recipes;
          renderRecipesGrid();
        }
        $("collabBox").textContent = JSON.stringify(h, null, 2);
      } catch (_err) {
        state.demoMode = true;
      }
    }
    updateStatusPill();
    loadPreset("wechat");
  }

  boot();
})();
