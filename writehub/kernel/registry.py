"""32-domain profile registry, keyword task router, 4-axis context matrix & firewall guard."""

from __future__ import annotations
import re
from typing import Any, Dict, List, Mapping, Optional, Tuple
from ._pack_compiler import _UNSAFE_LOWER
from .contracts import DomainProfile, _load_overlay_ref
from .fast_core import compile_trie_regex, get_ir
_DOMAIN_ROWS = """
academic_paper|SCI/ACL/IEEE/arXiv LaTeX Paper|en|academic_scholarly|0-0.05|1200-12000|common_en_humanizer,academic_latex|LOCK-CHR,[SFX],拍下发货,绝绝子,game-changer|IMRaD+CARS+\\cite/BibTeX check;Keep math & tabular intact|unified|academic_ip
academic_thesis_zh|中文期刊/硕博论文/基金标书|zh|academic_zh|0-0.05|1500-30000|common_zh_quaiwei,academic_latex|LOCK-CHR,[SFX],绝绝子,拍下秒发,家人,yyds|摘要四要素+GB/T 7714引文闭环;禁口水转折|unified|academic_ip
peer_review_rebuttal|Peer-Review Author Rebuttal|en|scholarly_rebuttal|0-0.05|400-6000|common_en_humanizer,academic_latex|Obviously you missed,You failed to read,LOCK-CHR,全网最低|Quote reviewer concern+Section/Table diff;Zero defensive tone|unified|academic_ip
patent_ip_spec|Patent Claims & Disclosure Spec|zh|patent_claims|0-0|500-15000|legal_gov_formal,academic_latex|大概,差不多,绝绝子,LOCK-CHR,最先进|Enforce 所述/said antecedent basis;Bind claim refs|unified|academic_ip
tech_security_report|Spec, RFC, Postmortem & Security Report|en|en_clinical|0-0.1|100-8000|common_en_humanizer,tech_security|game-changing,unlock the power,全网最低,震碎|Summary+repro+HTTP/code proof;Preserve clinical terms|track_02|tech_dev
open_source_launch|README, Release Notes & Show HN|en|oss_launch|0-0.1|120-6000|common_en_humanizer,open_source_launch|LOCK-CHR,拍下发货,全网最低,震碎|Mechanism+metrics+runnable CLI;Zero hype or middle dots|unified|tech_dev
api_developer_docs|API Reference, SDK Guide & Runbook|en|dev_docs|0-0.05|150-8000|common_en_humanizer,tech_security|LOCK-CHR,震碎,delve into the tapestry|Endpoint+auth+schema+curl+errors;Unambiguous types|unified|tech_dev
prompt_agent_spec|System Prompt, SKILL.md & Eval Rubric|en|instruction_deterministic|0-0.05|120-6000|common_en_humanizer,prompt_microblog_live|LOCK-CHR,拍下发货,delve into|Invariants+tool order+fallbacks;No conflicting rules|unified|tech_dev
general_prose_biz|Executive Memo, Proposal & Notice|zh|formal_prose|0-0.3|80-5000|common_zh_quaiwei,general_prose_biz|LOCK-CHR,[SFX],拍下自动发,系统提示：|BLUF conclusion first;Preserve lists/tables|unified|biz_gov_legal
legal_contract|Contracts, ToS, Privacy & NDA|zh|legal_normative|0-0|300-20000|common_zh_quaiwei,legal_gov_formal|绝绝子,震惊,yyds,大概可能,LOCK-CHR|Actor+obligation+cure period+forum;No slang|unified|biz_gov_legal
gov_official|政务公文 / 通知通报 (GB/T 9704)|zh|official_document|0-0.05|150-8000|common_zh_quaiwei,legal_gov_formal|绝绝子,家人们,拍下秒发,LOCK-CHR,[SFX]|GB/T 9704四级序号 一/(一)/1./(1);规范日期文号|unified|biz_gov_legal
finance_investment_memo|Investment Memo & Business Plan|zh|financial_analytical|0-0.05|400-10000|common_zh_quaiwei,legal_gov_formal,ad_law_cn|稳赚不赔,保本保息,日入过万,LOCK-CHR,闭眼入|Anchor TAM/CAGR in filings;State downside risk|unified|biz_gov_legal
career_resume|Resume & Promotion Review (STAR/XYZ)|zh|career_impact|0-0.05|120-3500|common_zh_quaiwei,crisis_career_comms|全面赋能业务闭环,精通所有主流,LOCK-CHR,全网最低|Quantify XYZ/STAR scope & delta;Cut hollow adjectives|unified|biz_gov_legal
crisis_pr_support|Crisis Statement & Incident Support|zh|empathetic_accountable|0-0.15|100-3000|common_zh_quaiwei,crisis_career_comms|由于不可抗力导致体验不佳,LOCK-CHR,全网最低|Root cause+window+fix+remedy;No passive deflection|unified|biz_gov_legal
medical_clinical|Clinical Summary & Patient Guide|zh|clinical_health|0-0.15|150-6000|common_zh_quaiwei,medical_clinical|包治百病,彻底根治,永不复发,无任何副作用,LOCK-CHR|Safe dosing+red flags+clinician step;Zero cure claims|unified|med_edu_l10n
edu_courseware|Syllabus, Lecture & Lab Guide|zh|pedagogical_clear|0-0.25|200-8000|common_zh_quaiwei,academic_latex|LOCK-CHR,拍下秒发,全网最低|Objective->Intuition->Example->Exercise;Define symbols|unified|med_edu_l10n
news_journalism|News Dispatch & Feature (5W1H)|zh|journalistic_factual|0-0.3|200-6000|common_zh_quaiwei,general_prose_biz|笔者认为,小编觉得,LOCK-CHR,震碎,绝绝子|5W1H lead in <=2 paras+attribution;No first-person view|unified|med_edu_l10n
bilingual_localization|EN<->ZH Localization & UI QA|zh|l10n_natural|0-0.3|20-6000|common_zh_quaiwei,common_en_humanizer,localization_bilingual|LOCK-CHR,TBD_TRANSLATE|100% {var}/{{icu}}/%s symmetry;Recast calques|unified|med_edu_l10n
wechat_article|WeChat Essay & Column|zh|nonfiction_column|0-0.25|1000-4500|common_zh_quaiwei,wechat_article,ad_law_cn|LOCK-CHR,[SFX],系统提示：,本章完待续,主角光环|EvidenceLedger claims;Mobile <=4 screen lines|unified|media_commerce
xhs_cards|Xiaohongshu 3:4 Visual Card Deck|zh|social_cards|0-0.2|120-1000|common_zh_quaiwei,xhs_cards,ad_law_cn|LOCK-CHR,剪映工程导出,本章待续,敬请关注后续连载|Cover <=12 chars, slide <=45 chars;No off-platform bait|unified|media_commerce
ecommerce_listing|Peer Marketplace & Digital SKU Copy|zh|ecommerce_human|0-0.3|120-1400|common_zh_quaiwei,ecommerce_listing,ad_law_cn,conversion_cro|免责声明,内部复核,待补充截图,AI生成仅供参考,LOCK-CHR,[SFX],本章完|Sound like real builder;State file counts & boundaries|unified|media_commerce
overseas_en_copy|English SaaS & Landing Copy|en|en_landing|0-0.2|80-3000|common_en_humanizer,overseas_en|LOCK-CHR,拍下发货,剪映|Concrete workflows/benchmarks;Pass Competitor Swap Test|unified|media_commerce
social_microblog|X/Twitter Thread, Weibo & Jike|zh|microblog_punchy|0-0.25|40-2000|common_zh_quaiwei,prompt_microblog_live,ad_law_cn|LOCK-CHR,本章完待续,拍下自动发|Sharp thesis in first 2 lines;Keep 2-3 high-signal tags|unified|media_commerce
email_newsletter_crm|Newsletter & Lifecycle Email|en|newsletter_direct|0-0.25|100-2500|common_en_humanizer,overseas_en,conversion_cro|I hope this email finds you well,LOCK-CHR,拍下发货|Open on reader value;1 clear CTA without spam fluff|unified|media_commerce
short_video_script|Spoken Short-Video Script|zh|spoken_video|0.2-1|180-1200|short_video_spoken,ad_law_cn|综上所述,在当今数字化时代,参考文献,不可否认的是|[Visual ¦ Sec ¦ Spoken] format;180-220 Hanzi/min + 3s hook|track_08|av_spoken
drama_vertical|9:16 Vertical Micro-Drama Script|zh|script_av|0.35-0.9|350-1500|drama_vertical,ad_law_cn|小说章回,心理独白长篇,参考文献,脚注[1]|3s frame-one hook;Shootable micro-acting, <=30% VO|track_08|av_spoken
livestream_podcast|Livestream & Podcast Cue Sheet|zh|live_conversational|0.3-1|200-4000|short_video_spoken,prompt_microblog_live,ad_law_cn|综上所述,参考文献,LOCK-CHR|Verbal hooks, Q&A pivots & timeboxes;Spoken cadence|unified|av_spoken
keynote_speech|Keynote, Pitch & Talk Script|zh|oratory_cadence|0-0.3|250-5000|common_zh_quaiwei,literary_editorial|LOCK-CHR,[SFX],拍下自动发,参考文献|Spoken breath rhythm+concrete story;Cut nested modifiers|unified|av_spoken
novel_male|Male-Skew Serial Fiction|zh|fiction_cold|0.05-0.78|1500-5500|common_zh_quaiwei,novel_male|LOCK-CHR,LOCK-BG,LOCK-STY,[SFX],[CAMERA],剪映工程导出,三秒钩子,口播原词,蓝链挂载,拍下秒发,七天无理由,微商代理|预期差与筹码反杀优先；活人对白豁免方言限制|track_02|narrative_everyday
novel_female|Female-Skew Emotional Fiction|zh|fiction_angst|0.05-0.75|1500-5000|common_zh_quaiwei,novel_female,literary_editorial|LOCK-CHR,LOCK-BG,[SFX],剪映工程导出,系统提示,经验包,签到成功,拍下自动发|潜台词拉扯与具体微动作优先；零系统任务面板|track_09|narrative_everyday
screenplay_stage|Screenplay, Stage & Game Script|zh|stage_screenplay|0.3-0.85|300-8000|drama_vertical,literary_editorial|拍下自动发,参考文献,本章完待续|Standard INT./EXT. slugs+playable action;Crisp dialogue|track_08|narrative_everyday
everyday_writing|Everyday Messages, Emails & Notes|zh|everyday_human|0-0.35|40-2500|common_zh_quaiwei,everyday_writing|LOCK-CHR,[SFX],拍下自动发,系统提示：,本章完待续|Plain direct voice;Skip robotic sign-offs & forced decks|unified|narrative_everyday
""".strip().splitlines()
def _parse_domains() -> Dict[str, DomainProfile]:
    out: Dict[str, DomainProfile] = {}
    for ln in _DOMAIN_ROWS:
        did, nm, lg, rg, dl, lm, pk, fb, rl, tr, fam = [x.replace("¦", "|") for x in ln.split("|")]
        d0, d1 = dl.split("-")
        l0, l1 = lm.split("-")
        out[did] = DomainProfile(
            domain_id=did, display_name=nm, language=lg, register=rg,
            dialogue_min=float(d0), dialogue_max=float(d1),
            recommended_length_min=int(l0), recommended_length_max=int(l1),
            default_packs=tuple(pk.split(",")), forbidden_cross_domain_terms=tuple(fb.split(",")),
            audience_rules=tuple(rl.split(";")), lead_track=tr, family=fam,
        )
    return out
_DOMAINS: Dict[str, DomainProfile] = _parse_domains()
_KW_ROWS = """
peer_review_rebuttal|rebuttal,reviewer #,response letter,审稿意见,审稿回复,修回说明,point-by-point
patent_ip_spec|patent,antecedent basis,独立权利要求,从属权利要求,专利,技术交底书,invention disclosure
academic_thesis_zh|毕业论文,硕博论文,开题报告,自然基金,核心期刊,文献综述,gb/t 7714,期刊论文
academic_paper|arxiv,latex,\\cite{,\\bibitem,imrad,abstract,manuscript,paper,neurips,icml,acl,ieee,实验设计,实验方法,方法段,方法部分,材料与方法,学术论文,研究论文,methods section,experimental design,study design
api_developer_docs|api reference,sdk guide,endpoint,curl,cli manual,runbook,接口文档,开发手册
prompt_agent_spec|system prompt,skill.md,agents.md,eval rubric,agent prompt,提示词规范
legal_contract|contract,nda,terms of service,privacy policy,合同,协议条款,甲方,乙方,免责条款
gov_official|通知,请示,批复,政务,公文,红头,纪要,通报,gb/t 9704
general_prose_biz|决策备忘录,商务备忘录,执行摘要,executive memo,decision memo
finance_investment_memo|investment memo,earnings,business plan,投研,财报,估值,尽调,商业计划书
career_resume|resume,cv,cover letter,简历,述职,绩效,求职,晋升答辩
crisis_pr_support|crisis,incident notice,apology statement,公关声明,致歉声明,客诉,事故通告
medical_clinical|discharge summary,clinical,patient guide,病历,出院小结,医学科普,用药,临床,诊疗
edu_courseware|courseware,syllabus,lesson plan,讲义,教案,教材,试题,课程大纲
news_journalism|5w1h,press release,news dispatch,新闻稿,通稿,深度报道,调查通讯
bilingual_localization|l10n,i18n,localization,translate,本地化,双语对照,译文校对,ui文案
social_microblog|twitter,x thread,weibo,jike,zhihu,微博,即刻,知乎,推特
email_newsletter_crm|newsletter,edm,drip sequence,订阅信,产品周刊
livestream_podcast|livestream,podcast,直播话术,直播间,播客,对谈提纲
keynote_speech|keynote,speech,pitch deck,演讲稿,发布会,致辞,路演
screenplay_stage|screenplay,int.,ext.,stage play,电影剧本,话剧,分场剧本
open_source_launch|show hn,release notes,开源发布,github readme,open source launch,changelog launch
everyday_writing|写邮件,回复邮件,写封邮件,发邮件,email,reply,日常写字,日常消息,朋友圈,请假条,道歉信,感谢信,everyday writing,personal email,daily note,写信,便签
tech_security_report|bug bounty,vulnerability,idor,bola,cve,poc,postmortem,漏洞,渗透,复现步骤,架构设计,readme
overseas_en_copy|landing page,saas,pricing page,hero copy,english copy,product hunt,changelog,出海,英文落地页
drama_vertical|漫剧,短剧,分镜,9:16,dynamic comic,storyboard,ep00
short_video_script|口播,短视频,抖音脚本,视频号脚本,b站口播,3秒钩子,short video,tiktok script
xhs_cards|小红书,图文卡片,3:4卡片,cardkit,xhs
wechat_article|公众号,微信长文,看一看,搜一搜,专栏,wechat article
ecommerce_listing|闲鱼,商品文案,商品页,详情页,主图文案,卖家话术,listing,sku,ecommerce
novel_female|女频,言情,虐恋,be美学,言情小说,female fiction
novel_male|小说,连载,男频,悬疑小说,奇观,章纲,chapter,novel
""".strip().splitlines()
_ROUTE_KEYWORDS: Tuple[Tuple[str, Tuple[str, ...]], ...] = tuple((d, tuple(k.split(","))) for ln in _KW_ROWS for d, _, k in (ln.partition("|"),))
# Recognize a request to message someone without maintaining a list of recipients.
_CHAT_REQUEST = re.compile(
    r"^\s*(?:(?:请|麻烦)你?\s*)?(?:(?:帮|替)我\s*)?给"
    r"[^\s，。！？、；：,.!?;:“”「」]{1,24}?"
    r"(?P<action>发(?:一?[条个])?(?:消息|短信|微信)|回(?:复)?一句(?:话)?)"
    r"(?=$|[\s，。！？、；：,.!?;:“”「」]|说|问|告诉|提醒|请)"
)
# An offer followed by a closing purchase instruction is stronger evidence
# of sales copy than a mention of an order or a quoted shopping conversation.
_PURCHASE_PITCH = re.compile(
    r"(?:^|[，,。！？!\n])[^，,。！？!?“”「」\n]{0,80}?(?:省下|节省|立省|直降|低至|到手价|限时优惠)"
    r"[^，,。！？!?“”「」\n]{0,80}[，,。！!；;\n]\s*"
    r"(?P<action>(?:赶紧|赶快|现在就|立即|马上)(?:下单|购买|抢购))(?:吧)?[。！!.\s]*$"
)
_TRIE_CACHE: Dict[str, Optional[re.Pattern[str]]] = {}
def list_domains() -> List[DomainProfile]:
    return [_DOMAINS[k] for k in sorted(_DOMAINS)]
def get_domain(domain_id: str) -> DomainProfile:
    k = domain_id.strip().lower()
    if k not in _DOMAINS:
        raise KeyError(f"Unknown domain '{domain_id}'. Valid ({len(_DOMAINS)}): {', '.join(sorted(_DOMAINS))}")
    return _DOMAINS[k]
def compile_context_matrix(domain_id: str, *, audience: str = "general", medium: str = "desktop_doc", register_shift: str = "balanced", goal: str = "inform") -> Dict[str, Any]:
    prof = get_domain(domain_id)
    aud, med, sh, g = (audience or "general").strip().lower(), (medium or "desktop_doc").strip().lower(), (register_shift or "balanced").strip().lower(), (goal or "inform").strip().lower()
    cap = {"mobile_feed": 120, "card_3x4": 45, "spoken_cue": 55, "chat_im": 140, "desktop_doc": 280, "latex_journal": 420, "print_formal": 360}.get(med, 240)
    jargon = {"layperson": "Define acronyms; use concrete examples.", "peer_engineer": "Preserve exact specs, HTTP codes & commands.", "reviewer_scholar": "Cite baselines, ablations, CI bounds & limits.", "executive": "BLUF first 2 lines with impact, risk & owner.", "counsel_regulator": "Binding modals, strict statutory precision.", "patient_family": "Clear dosing language + clinician review note."}.get(aud, "Match audience baseline concisely.")
    frm = {"formal_prose", "en_clinical", "academic_scholarly", "academic_zh", "scholarly_rebuttal", "legal_normative", "official_document", "clinical_health", "patent_claims", "financial_analytical"}
    pm = "formal-safe" if (prof.register in frm or sh in ("formal", "clinical", "legal")) else ("subtle" if sh == "preserve_voice" else "balanced")
    gr = list(prof.audience_rules)
    if prof.family == "academic_ip":
        gr.append("Cross-check citation<->bibliography keys and Fig/Table order.")
    elif prof.domain_id == "gov_official":
        gr.append("Enforce GB/T 9704 4-level clause hierarchy.")
    elif prof.domain_id == "bilingual_localization":
        gr.append("Verify 100% {var}/{{icu}}/%s placeholder symmetry.")
    return {"domain_id": prof.domain_id, "family": prof.family, "language": prof.language, "base_register": prof.register, "axes": {"audience": aud, "medium": med, "register_shift": sh, "goal": g}, "max_para_chars": cap, "jargon_policy": jargon, "recommended_polish_mode": pm, "protected_invariants": ["frontmatter", "fenced_code", "indented_code", "html_blocks", "tables", "inline_code", "urls", "headings", "latex_math", "citations", "gfm_alerts", "placeholders"], "guardrails": gr}
def route_task(prompt_or_text: str, *, explicit_domain: Optional[str] = None, channel: Optional[str] = None) -> Dict[str, Any]:
    if explicit_domain and explicit_domain.strip():
        prof = get_domain(explicit_domain)
        return {"domain_id": prof.domain_id, "confidence": 1.0, "matched_by": "explicit", "matched_terms": [], "profile": prof.to_dict()}
    hay, best, bhits, matched = f"{channel or ''} {prompt_or_text}".lower(), "general_prose_biz", 0, []
    for d, kws in _ROUTE_KEYWORDS:
        if len(hits := [k for k in kws if k in hay]) > bhits:
            bhits, best, matched = len(hits), d, hits
    if bhits == 0 and channel and (ch := channel.strip().lower()) in _DOMAINS:
        best, bhits, matched = ch, 1, [ch]
    if not bhits and (request := _CHAT_REQUEST.match(str(prompt_or_text))):
        best, bhits, matched = "everyday_writing", 1, [request.group("action")]
    if not bhits and (pitch := _PURCHASE_PITCH.search(str(prompt_or_text))):
        best, bhits, matched = "ecommerce_listing", 1, [pitch.group("action")]
    prof = _DOMAINS[best]
    return {"domain_id": prof.domain_id, "confidence": round(min(1.0, 0.45 + 0.18 * bhits) if bhits else 0.35, 2), "matched_by": "keyword_match" if bhits else "default_fallback", "matched_terms": matched, "profile": prof.to_dict()}
_BL_CACHE: Dict[str, Tuple[Optional[Tuple[str, ...]], List[Tuple[str, str, Tuple[re.Pattern[str], ...]]]]] = {}
def _compiled_blacklist(ov: Mapping[str, Any]) -> Tuple[Optional[Tuple[str, ...]], List[Tuple[str, str, Tuple[re.Pattern[str], ...]]]]:
    rules = ov.get("blacklist_rules", ())
    if not rules:
        return None, []
    ck = repr(rules)
    if ck in _BL_CACHE:
        return _BL_CACHE[ck]
    out: List[Tuple[str, str, Tuple[re.Pattern[str], ...]]] = []
    toks, toks_ok = [], True
    for rule in rules:
        if not isinstance(rule, Mapping):
            continue
        rid, rsn = str(rule.get("id", "blacklist-rule")), str(rule.get("reason", "Retired stop-loss item"))
        pats = []
        for pat in rule.get("patterns", ()):
            if not (ps := str(pat)):
                continue
            try:
                cp = re.compile(ps, flags=re.I)
            except re.error:
                continue
            pats.append(cp)
            if toks_ok:
                cln = re.sub(r"\\(?:b|s[*+]?)", " ", ps) if ("|" not in ps and "?" not in ps and "{0" not in ps) else ""
                lits = [m.lower() for m in re.findall(r"[A-Za-z0-9\u4e00-\u9fff_-]{3,}", cln)] if (cln and not any(c in ".^$*+?{}[]\\|()" for c in cln)) else []
                if lits:
                    toks.append(max(lits, key=len))
                else:
                    toks_ok = False
        if pats:
            out.append((rid, rsn, tuple(pats)))
    if len(_BL_CACHE) > 32:
        _BL_CACHE.clear()
    val = (tuple(dict.fromkeys(toks)) if (toks_ok and toks) else None, out)
    _BL_CACHE[ck] = val
    return val
def check_firewalls_and_blacklist(text: str, domain_id: str, *, overlay: Optional[Mapping[str, Any]] = None, doc_ir: Any = None) -> Dict[str, Any]:
    prof = get_domain(domain_id)
    ov = overlay if overlay is not None else _load_overlay_ref()
    ir = doc_ir if doc_ir is not None else get_ir(text)
    findings: List[Dict[str, Any]] = []
    if prof.domain_id not in _TRIE_CACHE:
        _TRIE_CACHE[prof.domain_id] = compile_trie_regex(prof.forbidden_cross_domain_terms)
    for code, terms, msg_pfx in (("cross-domain-bleed", prof.forbidden_cross_domain_terms, f"Domain '{prof.domain_id}' forbids"),):
        tr = _TRIE_CACHE[prof.domain_id]
        if tr is not None:
            seen: set[str] = set()
            for m in tr.finditer(text):
                if (t := m.group(0)) not in seen:
                    seen.add(t)
                    findings.append({"code": code, "severity": "blocking", "line": ir.line_at(m.start(), "raw"), "term": t, "message": f"{msg_pfx} cross-domain phrasing: {t}"})
    dom_ov = ov.get("domain_overrides", {}).get(prof.domain_id, {}) if isinstance(ov.get("domain_overrides"), Mapping) else {}
    if isinstance(dom_ov, Mapping) and dom_ov.get("forbidden_terms"):
        if (otr := compile_trie_regex([str(x) for x in dom_ov["forbidden_terms"] if str(x)])) is not None:
            seen_o: set[str] = set()
            for m in otr.finditer(text):
                if (t := m.group(0)) not in seen_o:
                    seen_o.add(t)
                    findings.append({"code": "overlay-domain-forbidden", "severity": "blocking", "line": ir.line_at(m.start(), "raw"), "term": t, "message": f"Local overlay forbids in '{prof.domain_id}': {t}"})
    req_toks, bl_rules = _compiled_blacklist(ov)
    if req_toks is not None and not _UNSAFE_LOWER.search(text):
        lowered = text.lower()
        if not any(token in lowered for token in req_toks):
            bl_rules = ()
    for rid, rsn, pats in bl_rules:
        for pat in pats:
            if match := pat.search(text):
                findings.append({"code": f"stop-loss-blacklist:{rid}", "severity": "blocking", "line": ir.line_at(match.start(), "raw"), "term": match.group(), "message": f"Matched blacklist [{rid}]: {rsn}"})
                break
    return {"passed": not any(f["severity"] == "blocking" for f in findings), "domain_id": prof.domain_id, "register": prof.register, "findings": findings}
