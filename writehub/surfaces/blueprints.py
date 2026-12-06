"""Pre-write writing brief compiler & editorial situation diagnoser."""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional, Tuple

from ..kernel._cap_handlers import module_manifest
from ..kernel.contracts import SCHEMA_VERSION
from ..kernel.module_bus import invoke_capability
from ..kernel.registry import compile_context_matrix, get_domain, list_domains, route_task
from .recipes import list_recipes

MODULE_MANIFEST = module_manifest("blueprints", "surface", fallback="registry_fallback")

_BP_ROWS = """
academic_paper|SCI/ACL/IEEE/arXiv LaTeX Paper|CARS Intro: Territory->Gap->Contribution;Method: objective, notation & assumptions;Evaluation: ablations, CI & bounds|Verify \\cite/BibTeX keys & monotonic Fig/Table numbering;Keep math hype-free|Can an adversarial reviewer reproduce baselines and check every cite?
academic_thesis_zh|中文核心期刊论文 / 硕博学位论文|摘要四要素：目的/方法/量化结果/结论;综述指明现有边界过渡创新点;GB/T 7714 文内[1]与文末严格一一对应|禁口水转折，数值必有实验或文献出处|摘要不看正文能否独立交代方法与量化增益？
peer_review_rebuttal|Point-by-Point Author Rebuttal|Quote reviewer question briefly;Direct Yes/No/Clarification in line 1;Anchor fix to Section/Table/Line diff|Ban combative phrasing; anchor every claim in diff|Does every concern end with an exact manuscript anchor?
patent_ip_spec|Patent Claims & Disclosure Spec|Background prior-art defect;Claim 1 explicit feature introductions;Dependent claims bound to parent|Every 所述/said MUST have strict antecedent basis|Does every 所述X appear earlier in the claim chain?
tech_security_report|Engineering Spec, RFC & Security Report|Affected scope + exact condition;Step-by-step repro + HTTP/CLI proof;Root cause line anchor + test count|Preserve clinical technical terms; zero hype|Can another engineer reproduce every claim standalone?
open_source_launch|GitHub README & Release Notes|What & Why in 2 lines;Verified architecture, ports & tests;Copy-paste quickstart + MIT & limits|Ban hyped adjectives, stacked emojis & middle dots|Does a skeptical developer understand install+verify in 20s?
api_developer_docs|API Reference, SDK & CLI Runbook|Endpoint/auth synopsis upfront;Typed schema & boundary table;Error codes + runnable curl/CLI|Keep param types and status codes exact|Can a developer integrate on first pass cleanly?
prompt_agent_spec|System Prompt, SKILL.md & Eval Rubric|Role boundary & execution order;Deterministic error fallbacks;Verification gate before completion|Zero conflicting brevity vs exhaustiveness rules|Does every failure path specify a safe fallback?
general_prose_biz|Executive Memo, Proposal & Notice|BLUF decision in top 2 lines;Options, constraints, dates & owners;Open risks + next step|Preserve formal register & intact tables|Does paragraph one convey the decision alone?
legal_contract|Contract, ToS, Privacy & NDA|Definitions + precise actor/modal;Quantified deadlines, cure window & caps;Governing law & venue|Zero informal punctuation clusters or ambiguous modals|Is every obligation bound to explicit actor and deadline?
gov_official|政务公文 / 通知通报 (GB/T 9704)|事由：背景依据+任务+时限;主体按 一、->（一）->1.->（1） 展开;责任单位、联系人及报送要求|四级序号禁跳级；禁用流行语与多叹号|层级编号、主送机关与时间节点是否完全自洽？
finance_investment_memo|Investment Memo & Business Plan|Dislocation thesis + catalyst;Revenue, margin, burn & sensitivity table;Downside cases & falsification milestones|Anchor multiples/CAGRs in dated filings|Are downside risks shown with equal rigor?
career_resume|Resume & Promotion Review (STAR/XYZ)|Role-matched compact summary;Action Verb + System + Impact Metric bullets;Concise stack & ownership|Quantify real scope; strip empty buzzwords|Does every bullet prove built scope and measurable delta?
crisis_pr_support|Crisis Statement & Incident Support|Direct acknowledgment of issue & window;Shipped remediation + compensation/workaround;Next checkpoint & escalation channel|Ban passive non-apologies|Would an upset user know exact next action in 15s?
medical_clinical|Clinical Summary & Patient Guide|Primary finding & clear action first;Plain dosing bounds (leading zero, full units);Red-flag warnings + clinician review|Zero cure guarantees; require supervision|Are dosing instructions & red flags unmistakable?
edu_courseware|Syllabus, Handout & Practice Set|Learning outcome & prerequisites;Intuition->Definition->Worked example;Exercise + grading rubric|Define new symbols before first formula|Can learners follow worked steps without skipped leaps?
news_journalism|News Dispatch & Feature (5W1H)|Inverted-pyramid 5W1H lead in <=2 paras;Direct attributed quotes;Context & verified timeline|Zero first-person reporter intrusion in news|Does paragraph 1 answer 5W1H with attribution?
bilingual_localization|EN<->ZH Localization & UI QA|Lock {var}/{{icu}}/%s tokens & units;Recast source syntax idiomatically;Check UI string length limits|Zero placeholder drops or calques|Do placeholder sets match 100% natively?
wechat_article|WeChat Column & Longform|Low-defense title + 10-char short title;Cold lead <=3 mobile paras;Grounded proof tables + calm close|Mobile blocks <=130 chars; safe inline HTML|Does every metric trace to EvidenceLedger?
xhs_cards|Xiaohongshu 3:4 Visual Card Deck|<=12-char hook cover + proof;Cards 2-4 crisp checklists (<=45 chars);Neutral scope + bookmark CTA|Zero Ad-Law absolutes or off-platform bait|Does the cover survive at 360px phone width?
ecommerce_listing|Peer Builder Digital SKU Copy|125-char above-fold deliverable;Exact file counts, formats & test scope;Who fits/skips + delivery boundary|Zero QA leaks, fake urgency or Ad-Law bans|Does it sound like an honest builder explaining files?
overseas_en_copy|English SaaS Landing & Copy|Hero persona + mechanism + metric;Workflow proof over adjectives;Transparent limits + clear CTA|Pass Competitor Swap Test & Seven Sweeps|Could a competitor swap logos onto this hero?
social_microblog|X/Twitter Thread & Weibo Post|Counter-intuitive thesis in line 1;Numbered concise insights + proof;Discussion prompt + 2-3 tags|Ban >=6 hashtag spam & engagement lures|Does line 1 earn a scroll stop cleanly?
email_newsletter_crm|Newsletter & Lifecycle Email|Specific non-clickbait subject;Immediate reader value + 1 CTA;Direct human sender voice|Ban bot greetings & competing CTAs|Would you read past line 2 in a busy inbox?
short_video_script|Spoken Short-Video Narration|[0-3s] Concrete loss/contrast hook;[3-25s] Step-by-step visual proof;[25-50s] Outcome comparison + close|Format [Visual ¦ Sec ¦ Spoken]; 180-220 Hanzi/min|Read aloud: does any beat drag past 12s?
drama_vertical|9:16 Vertical Micro-Drama Script|0-3s Frame-one visual hook;3-25s Shootable micro-acting stakes;25-60s Prop reveal + cliffhanger|Dialogue 35%-90%; VO <=30%; <=4.2 chars/s|Can a muted viewer grasp conflict in 3s?
livestream_podcast|Livestream & Podcast Cue Sheet|15s retention hook + agenda;Talking bullets + Q&A pivot cues;Timed wrap & callback|Spoken bullet cues only, no read essays|Can host glance at any beat in 1s live?
keynote_speech|Keynote, Talk & Pitch Script|Concrete story stake in 30s;3 oral structural pillars;Close on live demo/metric|Keep clauses breathable; mark [PAUSE]|Does every line breathe comfortably aloud?
novel_male|Male-Skew Serial Fiction|先写人物眼下想办成的事;让一次选择改变人物手里的筹码;如果这场冲突已经了结，可以就地收笔|对白与字数随张力弹性伸缩；设定账本退居成稿后静默提取|读完这一场，人物得到或失去了什么？
novel_female|Literary Emotional Fiction|从两个人此刻在做的事入场;挑一句对白或一个动作，让读者看见他们的关系;把最后一句留给这场戏真正发生的变化|允许高密度交锋对白与单句留白；严禁凑字数写景物过渡段|读者能从哪个动作看出两个人的关系变了？
screenplay_stage|Screenplay, Stage & Game Script|INT./EXT. location-time slugline;Present-tense visible blocking;Subtext-driven concise dialogue|Separate stage action from spoken cues|Does every scene turn value charge (+/-)?
everyday_writing|Everyday Messages, Emails & Notes|Direct answer or context upfront;Plain varied lines, no slide decks;Natural human close|Ban robotic templates & stiff sign-offs|Would you say this aloud to the recipient?
""".strip().splitlines()
_BP_SPECS: Dict[str, Tuple[str, Tuple[str, ...], Tuple[str, ...], Tuple[str, ...]]] = {
    r[0]: (r[1], tuple(r[2].split(";")), tuple(r[3].split(";")), tuple(r[4].split(";")))
    for ln in _BP_ROWS for r in ([x.replace("¦", "|") for x in ln.split("|")],)
}


def diagnose_situation(draft_text: str, voice_sample: str = "") -> Dict[str, str]:
    c = draft_text.strip()
    if not c:
        return {"mode": "A_blank_slate_build", "strategy": "Compile beats & EvidenceLedger first, then draft voice-first."}
    if voice_sample.strip() or len(c) >= 240:
        return {"mode": "B_voice_preserving_surgery", "strategy": "Preserve author cadence & spans; strip slop and lock claims."}
    return {"mode": "C_surgical_point_edit", "strategy": "Targeted clarity fixes preserving crisp short phrasing."}


def dossier_evidence_text(dossier: Optional[Mapping[str, Any]]) -> str:
    if dossier is None:
        return ""
    if not isinstance(dossier, Mapping):
        raise ValueError("research_dossier must be a JSON object")
    sources = [s for s in (dossier.get("sources") or ()) if isinstance(s, Mapping)]
    has_factual = any(s.get("source_role") in ("evidence", "evidence_only") for s in sources)
    if "work_study" in dossier and not has_factual:
        return ""
    if sources and not has_factual and all(
        s.get("source_role") in ("exemplar", "anti_exemplar", "passage_candidate", "discovery_context")
        for s in sources
    ):
        return ""
    return str(dossier.get("evidence_text") or "")


def _writer_blueprint(dom_id: str, request: str):
    bp = _BP_SPECS.get(dom_id, _BP_SPECS["general_prose_biz"])
    chinese = any("\u3400" <= ch <= "\u9fff" for ch in request)
    if dom_id in ("academic_paper", "academic_thesis_zh") and chinese:
        if any(cue in request for cue in ("实验设计", "实验方法", "方法段", "方法部分", "材料与方法")):
            bp = ("学术方法段", ("说明这次采用什么设计来回答哪个研究问题，再交代对象、对照和测量方法。",),
                  ("只写实际采用的步骤。",), ("读者能依照这些条件复现实验，并判断对照是否公平吗？",))
        elif dom_id == "academic_paper":
            bp = ("学术论文", ("先交代要回答的研究问题，以及它为何还值得研究。",),
                  ("让每项结论对应实际证据。",), ("证据能支持这个结论到什么范围？",))
    if dom_id == "ecommerce_listing" and chinese:
        bp = ("商品说明", ("先写买家要完成的事，再用一项实际交付的内容说明它适配什么情况。",),
              ("规格、交付方式和适用限制都应能核实。",),
              ("买家能判断它是否适配自己的设备或用途，以及付款后会收到什么吗？",))
    if dom_id == "general_prose_biz" and chinese:
        bp = ("商务备忘录", ("先写清这次要决定的事项，再给出建议和支持它的根据。",),
              ("区分已有根据和仍待确认的条件。",),
              ("读者能说出要作什么决定、依据是什么、还缺哪条信息吗？",))
    if dom_id == "everyday_writing" and chinese:
        bp = ("日常消息", ("先说要告诉对方的事。", "如果需要对方回应，说清希望对方怎么做。"),
              ("保留平时的称呼和原话。",), ("当面见到这个人，你会这么说吗？",))
    return bp


def study_for_writer(dossier: Optional[Mapping[str, Any]], request: str = "", domain_id: str = "") -> Optional[Dict[str, Any]]:
    study = dossier.get("work_study") if isinstance(dossier, Mapping) else None
    if not isinstance(study, Mapping):
        return None

    def fields(item, keys):
        return {key: item[key] for key in keys if isinstance(item.get(key), str)}

    def records(items):
        return [item for item in items if isinstance(item, Mapping)] if isinstance(items, list) else []

    works = []
    for work in records(study.get("works")):
        note = fields(work, ("source_id", "title", "author", "url", "reading_scope", "source_role"))
        if isinstance(work.get("discovered_via"), list):
            note["discovered_via"] = [s for s in work["discovered_via"] if isinstance(s, str)]
        note["selection_evidence"] = [fields(item, ("axis", "basis", "url", "as_of"))
                                      for item in records(work.get("selection_evidence"))]
        note["observations"] = []
        for item in records(work.get("observations")):
            observation = fields(item, ("move", "basis", "transfer", "origin"))
            if type(item.get("offset")) is int:
                observation["offset"] = item["offset"]
            note["observations"].append(observation)
        works.append(note)
    assignment = study.get("original_assignment")
    result = {"works": works, "original_assignment": fields(assignment, (
        "topic", "author_material_prompt", "composition_prompt", "readback_prompt",
    )) if isinstance(assignment, Mapping) else {}}
    for key in ("craft_questions", "selection_gaps"):
        items = study.get(key)
        result[key] = [s for s in items if isinstance(s, str)] if isinstance(items, list) else []
    if "comparison" in study:
        result["comparison"] = [fields(row, ("source_id", "move", "transfer"))
                                for row in records(study["comparison"])]
    if "shared_moves" in study:
        result["shared_moves"] = [{"move": row["move"], "source_ids": [s for s in row["source_ids"] if isinstance(s, str)]}
                                  for row in records(study["shared_moves"])
                                  if isinstance(row.get("move"), str) and isinstance(row.get("source_ids"), list)]
    if request and domain_id and dossier.get("domain_id") and domain_id != dossier["domain_id"]:
        zh = any("\u3400" <= ch <= "\u9fff" for ch in request)
        assignment = result["original_assignment"]
        assignment["topic"] = request
        if zh and domain_id in ("academic_paper", "academic_thesis_zh"):
            assignment["author_material_prompt"] = "列出你自己的研究问题、观测对象和测量记录。"
        else:
            assignment["author_material_prompt"] = ("你有哪些自己的观察、材料或经历可以写进这篇稿？" if zh else
                                                   "Which observations, records or experiences of your own belong in this piece?")
        questions = list(_writer_blueprint(domain_id, request)[3])
        result["craft_questions"] = [*questions, assignment["author_material_prompt"]]
        assignment["readback_prompt"] = " ".join([*questions, (
            "标出自己的观察和推论，核对引用的出处。" if zh else
            "Identify your own observations and inferences, and check the sources of quotations."
        )])
        references = []
        for work in works:
            if work.get("source_role") == "anti_exemplar" or not work.get("source_id"):
                continue
            note = next((obs for obs in work["observations"] if obs.get("move")), None)
            if note:
                label = f"{work['source_id']}「{note['move']}」" if zh else f"{work['source_id']} ({note['move']})"
                if transfer := note.get("transfer"):
                    label += f" — 阅读笔记的转用设想「{transfer}」" if zh else f' — the reading note proposes “{transfer}”'
                elif basis := note.get("basis"):
                    label += f" — {basis}"
                references.append(label)
        if references:
            assignment["composition_prompt"] = (
                "参考作品的做法\n" + "\n".join(references) + "\n请判断这些设想能否转用于这篇稿子。只用适合本次读者的做法和你自己的材料。"
                if zh else "Techniques from the reference works\n" + "\n".join(references)
                + "\nDecide whether these suggestions fit this piece. Use your own material to try what serves these readers."
            )
        else:
            assignment["composition_prompt"] = (
                "先补读并标出一处可复查的写法，再判断它能否用于自己的材料。" if zh else
                "Identify a technique in a passage you have read, then judge whether it suits your material."
            )
    return result


def format_writer_study(study: Mapping[str, Any], zh: bool) -> str:
    scopes = {"full_text": "全文", "excerpt": "节选", "abstract": "摘要", "snippet": "片段", "metadata": "书目信息"}
    axes = {"frontier": "前沿", "recent": "近期", "popular": "热门", "representative": "代表性"}
    lines = []
    for work in study["works"]:
        scope = work.get("reading_scope", "")
        lines.append(f"{work.get('title') or work.get('source_id', '')} ({scopes.get(scope, scope) if zh else scope})")
        for evidence in work["selection_evidence"]:
            if basis := evidence.get("basis"):
                axis = evidence.get("axis", "")
                label = axes.get(axis, axis) if zh else axis
                lines.append(f"{label} — {basis} {evidence.get('url', '')}".rstrip())
        if not work["selection_evidence"]:
            lines.append("该作品的入选理由尚待核实。" if zh else "Its selection is still unverified.")
        for item in work["observations"][:1]:
            lines.append(" — ".join(item[k] for k in ("move", "transfer") if item.get(k)))
    assignment = study["original_assignment"]
    lines.extend(assignment[k] for k in ("author_material_prompt", "composition_prompt", "readback_prompt") if assignment.get(k))
    if study["selection_gaps"]:
        missing = [axes.get(axis, axis) if zh else axis for axis in study["selection_gaps"]]
        lines.append(("尚缺选样依据：" if zh else "Selection evidence still needed for ") + ", ".join(missing))
    return "\n".join(lines)


def format_writer_audit(report: Mapping[str, Any], zh: bool) -> str:
    passed = bool(report.get("passed", True))
    blocking = list(report.get("blocking_reasons") or ())
    verdict = (
        ("机检未发现阻断项" if passed else f"发现 {len(blocking)} 处需先核实或修改")
        if zh else
        ("No blocking issues found" if passed else f"{len(blocking)} blocking issue(s) to fix or verify")
    )
    lines = [f"{verdict} ({report.get('domain_id', '')})"]
    for item in (report.get("writer_surgical_brief") or ())[:8]:
        if isinstance(item, Mapping):
            lines.append(f"- [{item.get('severity', 'info')} L{item.get('line', 1)}] {item.get('action', '')}")
    for need in (report.get("need_unlocks") or ())[:4]:
        if isinstance(need, str) and need.strip():
            lines.append(("待补依据：" if zh else "Needs evidence: ") + need.strip())
    rc = report.get("reader_check")
    if isinstance(rc, Mapping):
        if q := str(rc.get("readback_question") or "").strip():
            lines.append(("读完再问：" if zh else "Read-back question: ") + q)
        if sc := str(rc.get("mechanical_scope") or "").strip():
            lines.append(sc)
        if nt := str(rc.get("human_judgment_note") or "").strip():
            lines.append(nt)
    return "\n".join(lines)


def route_brief(request: str, domain: Optional[str], channel: Optional[str], dossier: Optional[Mapping[str, Any]]) -> dict:
    route = route_task(request, explicit_domain=domain, channel=channel)
    hint = (dossier or {}).get("domain_id")
    fiction = {"novel_male", "novel_female"}
    if route["matched_by"] == "keyword_match" and route["domain_id"] in fiction:
        audience = [("男频", "novel_male"), ("女频", "novel_female")]
        indicated = [(term, genre) for term, genre in audience if term in request]
        if len(indicated) == 1:
            term, genre = indicated[0]
            return {**route, "domain_id": genre, "profile": get_domain(genre).to_dict(), "matched_terms": [term]}
        if isinstance(hint, str) and hint in fiction and set(route["matched_terms"]) <= {"小说", "novel", "chapter", "连载", "章纲"}:
            return {"domain_id": hint, "confidence": route["confidence"], "matched_by": "dossier_context", "matched_terms": route["matched_terms"]}
    if route["matched_by"] == "default_fallback" and isinstance(hint, str) and hint in {p.domain_id for p in list_domains()}:
        return {"domain_id": hint, "confidence": route["confidence"], "matched_by": "dossier_context", "matched_terms": []}
    return route


def compile_writing_brief(
    prompt: str, *, domain_id: Optional[str] = None, channel: Optional[str] = None, audience: str = "",
    evidence_text: str = "", draft_text: str = "", voice_sample: str = "", target_length: int = 0,
    canon_summary: Optional[Mapping[str, Any]] = None,
    calibration_spec: Optional[Mapping[str, Any]] = None,
    research_dossier: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    dossier_text = dossier_evidence_text(research_dossier)
    routed = route_brief(prompt or draft_text, domain_id, channel, research_dossier)
    dom_id = str(routed["domain_id"])
    prof, bp = get_domain(dom_id), _writer_blueprint(dom_id, prompt or draft_text)

    def source_facts(text: str, label: str):
        if not text.strip():
            return []
        ledger = invoke_capability("evidence_lock:extract_ledger", {"source_text": text, "source_label": label}, fallback_fn=lambda: None)["result"]
        return ledger.facts if ledger is not None else []

    material = evidence_text.strip()
    sourced = (source_facts(material, "supplied_material") if material else
               source_facts(dossier_text, "research_dossier"))
    facts = [f.to_dict() for f in sourced[:24]]
    # A number in the assignment can be a length, a hypothesis or a fictional detail.
    # Keep these mentions separate even if the same digits occur in unrelated source material.
    mentions = [f.to_dict() for f in source_facts(prompt, "author_request")[:24]]
    voice_sum = None
    if voice_sample.strip():
        voice_sum = invoke_capability("voice_dna:extract", {"samples": voice_sample, "domain_id": dom_id}, fallback_fn=lambda: {"status": "module_detached"})["result"]
    rmin = max(40, int(target_length * 0.85)) if target_length > 0 else prof.recommended_length_min
    rmax = max(rmin + 40, int(target_length * 1.15)) if target_length > 0 else prof.recommended_length_max
    learned = invoke_capability(
        "preference_learner:retrieve",
        {"domain_id": dom_id, "limit": 5},
        fallback_fn=lambda: {"learned_rules_count": 0, "learned_rules": [], "voice_profiles": []},
    )["result"]
    _CRAFT_MODES = {
        "narrative_everyday": "tension_and_voice_first",
        "media_commerce": "authentic_stake_and_proof",
        "av_spoken": "breath_and_frame_one_hook",
        "tech_dev": "empirical_tradeoff_first",
        "academic_ip": "falsifiable_claim_and_conservation",
        "biz_gov_legal": "bluf_accountability_and_register_respect",
        "med_edu_l10n": "safety_conservation_and_clarity",
    }
    craft_mode = _CRAFT_MODES.get(prof.family, "empirical_tradeoff_first")
    if dom_id == "everyday_writing":
        craft_mode = "recipient_and_message_first"
        chk = ["先说收件人需要知道的那件事。用两个人平时会用的称呼，说清就可以收笔。"]
    elif dom_id == "screenplay_stage":
        craft_mode = "scene_and_dialogue_first"
        chk = ["把场景里的变化写成演员可以做的动作，给对白留出言外之意。"]
    elif prof.family == "av_spoken":
        chk = ["把原稿念一遍；改拗口的地方。停顿、画面和时长跟着这次录制的用途走。"]
    elif prof.family == "narrative_everyday":
        chk = [
            "照作者选定的视角和节奏写。人物此刻愿意说出口的话，可以和心里想的不同。",
            "保留对白里的口头习惯。完稿后再核对已有设定。",
        ]
    elif prof.family == "media_commerce":
        chk = [
            "带真实偏见、踩坑细节与适用边界说话（见->感->思->行），严禁编造个人经历。",
            "避开「有以下几种情况：」空转冒号列表与段首零回指空评。",
            "交付前核对真实数字与价格/合规边界。",
        ]
    else:
        chk = [
            f"尊重 `{prof.register}` 文体规范（不误伤学术被动句、公文序号或技术专名）。",
            "信息守恒：Anchor numbers/dates/cites in EvidenceLedger or mark [NEED: ...]，绝不擅自拔高论断强度或删减 ❌ 安全警示。",
            "Run writehub audit before delivery.",
        ]
    study = study_for_writer(research_dossier, prompt, dom_id)
    study_domain = (research_dossier or {}).get("domain_id")
    same_context = not study_domain or study_domain == dom_id
    selected_spec = calibration_spec or ((research_dossier or {}).get("calibration_spec") if same_context else None)
    rubric = dict(selected_spec) if isinstance(selected_spec, Mapping) and selected_spec else None
    if study is not None and rubric:
        rubric.pop("exemplar_texts_preview", None)
    return {
        **({"work_study": study} if study is not None else {}),
        "schema_version": SCHEMA_VERSION, "domain_id": dom_id, "author_request": prompt, "prompt_claims": mentions,
        "binge_craft_mode": craft_mode,
        "craft_priority": craft_mode,
        "ledger_mode": "post_draft_silent" if dom_id in ("novel_male", "novel_female", "screenplay_stage") else "evidence_locked",
        "routing": {"confidence": routed.get("confidence", 0.5), "matched_by": routed.get("matched_by", "default"), "matched_terms": routed.get("matched_terms", [])},
        "profile": prof.to_dict(), "context_matrix": compile_context_matrix(dom_id, audience=audience or "general", medium=channel or "desktop_doc"),
        "audience": audience.strip() or "Primary domain reader", "diagnosis": diagnose_situation(draft_text, voice_sample),
        "pipeline_role": bp[0], "length_budget": {"min": rmin, "max": rmax}, "dialogue_budget": {"min": prof.dialogue_min, "max": prof.dialogue_max},
        "structural_beats": list(bp[1]), "hard_limits": list(bp[2]), "cold_read_questions": list(bp[3]),
        "locked_evidence_count": len(facts), "locked_evidence": facts, "voice_dna": voice_sum, "learned_preferences": learned,
        "recommended_recipes": list_recipes(domain_id=dom_id)[:4], "canon_context": dict(canon_summary) if canon_summary else None, "prewrite_checklist": chk,
        "calibration_spec": rubric,
        "research_summary": {"dossier_id": research_dossier.get("dossier_id"), "sources_count": research_dossier.get("sources_count"), "coverage_ratio": research_dossier.get("coverage_ratio"), "knowledge_gaps": list(research_dossier.get("knowledge_gaps") or ())} if isinstance(research_dossier, Mapping) and research_dossier else None,
    }


__all__ = ["MODULE_MANIFEST", "compile_writing_brief", "diagnose_situation"]
