"""Source-attributed reading notes for a writer preparing an original piece."""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Mapping, Sequence
from urllib.parse import urlsplit

from ...kernel.registry import get_domain


_AXES = ("frontier", "recent", "popular", "representative")
_SCOPES = {"full_text", "excerpt", "abstract", "snippet", "metadata"}
# Each cue locates something the writer can inspect. It cannot score the quality of a work.
_MOVES = {
    "comparison": (r"baseline|compared (?:with|to)|control group|对照组|相比|基线",
                   "安排对照", "用自己的同条件对照解释差异，给出评价口径。"),
    "boundary": (r"limitation|only when|out of scope|局限|仅适用|不适用|尚未验证",
                 "交代边界", "写出自己的结论在哪些条件下还没有得到支持。"),
    "gap": (r"little is known|prior work|existing (?:studies|benchmarks)|研究空白|已有研究|现有方法",
            "提出尚待回答的问题", "用自己的研究问题指出已有工作具体留下了什么。"),
    "spec": (r"specifications|kit contents|compatible with|规格|适配|随附|包装清单",
             "把承诺落到规格", "选择一个买家要完成的任务，用自己的交付清单说明是否适用。"),
    "action": (r"how (?:it|this) works|how to|步骤|操作方法|使用方法",
               "展示怎么用", "用自己的材料演示第一步，让读者判断能否照做。"),
    "dialogue": (r"“[^”\n]{1,120}”|「[^」\n]{1,120}」",
                 "直接引语", "用自己角色知道的事写对白，让读者从措辞判断两人的距离。"),
    "time": (r"years later|years earlier|the next morning|多年后|那年|第二天|几年前",
             "移动叙述时间", "选择自己故事里一个值得跳过的时间段，让后果先出现。"),
    "worked": (r"for example|worked example|例如|举例",
               "用实例解释", "用自己的案例演示一遍，再说这个例子能说明什么。"),
    "anomaly": (r"却没有|并没有|唯独|反常|不对劲|停了下来|没说话|没抬头|\binstead of\b|\bdidn't answer\b|\bstopped mid\b|\bonly one left\b|\blooked away\b",
                "制造细部反差", "放一个读者能自己察觉的小异样，不必由叙述者跳出来点破。"),
    "sensory": (r"声音|气味|温度|指尖|掌心|玻璃|雨点|热气|油烟|铁锈|灯光|冷风|\bsmell\b|\bwarmth\b|\bfingers\b|\bglass\b|\brain\b|\bsteam\b|\bshadow\b|\bhum\b",
                "用动作和感官落笔", "挑一个能摸到、听到或看到的具体动作替代情绪总结。"),
    "stake": (r"如果你|当你|每次|最怕|犹豫|踩坑|返工|报废|\bwhen you\b|\bbefore you\b|\bstuck with\b|\bwaste time\b|\btrade-?off\b",
              "先落到读者处境", "开头直接点出读者此刻要处理的具体麻烦，再亮出你的做法。"),
    "evaluation": (r"ablation|dataset|metric|sample size|confidence interval|p\s*[<≤]|消融|样本量|评测集|指标|置信区间",
                   "交代评测口径", "写明你测了什么、样本多大，以及去掉某一步后会怎样变化。"),
}
_GUIDES = {
    "academic_ip": (("gap", "comparison", "evaluation", "boundary"), "这篇文章用什么证据排除了另一种解释？",
                    "写下你真正研究的问题、可供复核的数据或文献，以及最强的替代解释。"),
    "tech_dev": (("comparison", "worked", "boundary"), "哪些条件让读者能够复现结论？",
                 "提供自己的约束、测量和失败案例。"),
    "media_commerce": (("stake", "spec", "action", "boundary"), "读者原先犹豫什么，读到哪里有了判断依据？",
                       "列出你访问过的用户、能展示的交付物和能核验的承诺。"),
    "narrative_everyday": (("dialogue", "anomaly", "sensory", "time"), "作者在哪一刻给读者新信息，又把什么留到了后面？",
                           "给出自己的角色、处境、关系和一次不可撤回的选择。"),
    "av_spoken": (("dialogue", "action", "time"), "哪条信息靠声音或画面传达？",
                  "选择自己能录到的一段声音、动作或对话。"),
    "biz_gov_legal": (("worked", "comparison", "boundary"), "读者需要据此作哪个决定？",
                      "准备你自己的决策事项、约束和可追溯的依据。"),
    "med_edu_l10n": (("worked", "action", "boundary"), "作者怎样照顾读者的知识起点和使用情境？",
                     "写明受众已知什么、要完成什么，以及哪些说法需要专业复核。"),
}
_EVERYDAY = (("dialogue", "worked"), "这句话适合你和对方的关系吗？", "留下你自己平时会用的称呼，以及确实要传达的事。")
_READER_CHECK = {
    "academic_ip": "请同行标出结论的依据，再给出一种仍能解释这些材料的可能。",
    "media_commerce": "请目标读者说出吸引他的具体理由、他接下来能做什么，以及还有哪个问题妨碍他决定。",
    "narrative_everyday": "请读者指出在哪个细节察觉了变化，哪些事此刻只有作者知道。",
    "tech_dev": "让一位同行按文中的条件走一遍，标出第一次需要猜测的地方。",
    "av_spoken": "让听众只听一遍，说出在哪一拍跟丢了人、动作或意思。",
    "biz_gov_legal": "请收件人复述需要作的决定，并指出能支持该决定的材料。",
    "med_edu_l10n": "请目标读者用自己的话复述适用条件和下一步。",
}


def _http_url(value: Any) -> str:
    if isinstance(value, str):
        try:
            p = urlsplit(value)
            if p.scheme in ("https", "http") and p.hostname and not (p.username or p.password):
                return value
        except ValueError:
            return ""
    return ""


def _records(value):
    return (item for item in value if isinstance(item, Mapping)) if isinstance(value, (list, tuple)) else ()


def _notes(source, scope, moves):
    if scope == "metadata":
        return []
    notes = []
    for item in _records(source.get("craft_notes")):
        if all(isinstance(item.get(k), str) and item[k].strip() for k in ("move", "basis", "transfer")):
            notes.append({**{k: item[k].strip() for k in ("move", "basis", "transfer")}, "origin": "supplied_reading_note"})
    if notes or scope == "snippet":
        return notes
    passage = str(source.get("text") or source.get("abstract") or source.get("snippet") or "")
    if not passage or passage == source.get("title"):
        return []
    for key in moves:
        pattern, move, transfer = _MOVES[key]
        match = re.search(pattern, passage, re.I)
        if match:
            notes.append({"move": move, "basis": f"所供文本第 {match.start() + 1} 个字符处出现「{match[0][:18]}」。",
                          "transfer": transfer, "origin": "textual_cue", "offset": match.start()})
    return notes


def build_work_study(domain_id: str, topic: str, sources: Sequence[Mapping[str, Any]]) -> dict:
    """Keep evidence of selection, reading depth, and transfer separate."""
    profile = get_domain(domain_id)
    moves, question, material = _EVERYDAY if domain_id == "everyday_writing" else _GUIDES[profile.family]
    works, supported = [], set()
    for src in sources:
        if src.get("source_role") in ("evidence_only", "passage_candidate", "discovery_context"):
            continue
        scope = src.get("reading_scope")
        if not isinstance(scope, str) or scope not in _SCOPES:
            scope = "abstract" if src.get("abstract") else "excerpt" if src.get("text") and src.get("text") != src.get("title") else "snippet" if src.get("snippet") else "metadata"
        selection = []
        for item in _records(src.get("selection_evidence")):
            axis, basis = item.get("axis"), item.get("basis")
            url, as_of = _http_url(item.get("url")), str(item.get("as_of") or "").strip()
            if isinstance(axis, str) and axis in _AXES and isinstance(basis, str) and basis.strip() and url and (as_of or axis not in ("recent", "popular")):
                selection.append({"axis": axis, "basis": basis.strip(), "url": url, "as_of": as_of})
                supported.add(axis)
        published = str(src.get("published_at") or src.get("published") or "")[:10]
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", published) and _http_url(src.get("url")):
            try:
                age = (date.today() - date.fromisoformat(published)).days
            except ValueError:
                age = -1
            if 0 <= age < 365 and not any(item["axis"] == "recent" for item in selection):
                selection.append({"axis": "recent", "basis": f"来源元数据所列发布日期 {published}，位于本次回溯的 365 天内。",
                                  "url": src["url"], "as_of": date.today().isoformat()})
                supported.add("recent")
        works.append({"source_id": src.get("source_id", ""), "title": src.get("title", ""), "url": _http_url(src.get("url")),
                      "discovered_via": src.get("query_angles") or [], "source_role": src.get("source_role") or "exemplar", "reading_scope": scope, "selection_evidence": selection,
                      "observations": _notes(src, scope, moves) if src.get("source_role") != "anti_exemplar" else []})
    comparison = []
    for work in works:
        if work["observations"] and work["source_role"] != "anti_exemplar":
            n = work["observations"][0]
            comparison.append({"source_id": work["source_id"], "move": n["move"], "transfer": n["transfer"]})
    by_move = {}
    for work in works:
        for observation in work["observations"]:
            ids = by_move.setdefault(observation["move"], [])
            if work["source_id"] not in ids:
                ids.append(work["source_id"])
    shared = [{"move": move, "source_ids": ids} for move, ids in by_move.items() if len(ids) >= 2]
    craft_questions = [question]
    if domain_id in ("academic_paper", "academic_thesis_zh", "peer_review_rebuttal"):
        craft_questions += ["哪项证据支持哪条结论？它还兼容什么替代解释？",
                            "哪些是自己的分析，哪些要引用前人？保留术语和不确定性，逐句删去无法辩护的空话。"]
    composition = "先补读一段能支撑判断的原文，记下写法和位置，再用自己的材料起草。"
    if len(comparison) >= 2:
        first = comparison[0]
        other = next((option for option in comparison[1:] if option["move"] != first["move"]), comparison[1])
        if first["move"] == other["move"]:
            composition = (f"对照 {first['source_id']}、{other['source_id']} 如何做到「{first['move']}」。"
                           f"在自己的稿子里试两步：{first['transfer']} {other['transfer']} 写完检查两步是否都服务同一目的。")
        else:
            composition = (f"试把 {first['source_id']} 的「{first['move']}」与 {other['source_id']} 的「{other['move']}」用在同一份稿。"
                           f"{first['transfer']} {other['transfer']} 写完回到「{topic}」，看两处是否都帮到了同一位读者。")
    elif comparison:
        first = comparison[0]
        composition = f"试用 {first['source_id']} 的「{first['move']}」处理自己的材料。{first['transfer']}"
    readback = ("收件人看完知道你想告诉他什么吗？念一遍，听听是不是你平常会说的话。"
                if domain_id == "everyday_writing" else _READER_CHECK[profile.family])
    return {"works": works, "craft_questions": craft_questions,
            "selection_gaps": [a for a in _AXES if a not in supported],
            "comparison": comparison, "shared_moves": shared,
            "original_assignment": {"topic": topic, "author_material_prompt": material,
                "composition_prompt": composition,
                "readback_prompt": readback + " 标出属于你的新观察、证据或情节，核对借用的事实和引文。"}}


_CAUSAL_LEAP_RE = re.compile(r"(?:直接证明|证明了|导致|因此说明|从而证明|\b(?:proves?\s+that|causes?|therefore\s+confirms?)\b)", re.I)
_INFER_MARK_RE = re.compile(r"(?:\[Inference\]|推测|可能|或许|假设|\b(?:hypothesis|might|may|suggests?|plausibly)\b)", re.I)
_MULTI_CITE_RE = re.compile(r"\[S\d+\]|\\cite[a-zA-Z]*\{[^}]+\}")


def summarize_source_diversity(sources: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    hosts: Dict[str, int] = {}
    for s in sources:
        if (u := _http_url(s.get("url"))):
            h = (urlsplit(u).hostname or "").lower()
            if h:
                hosts[h] = hosts.get(h, 0) + 1
    total = sum(hosts.values())
    dom_host, dom_cnt = max(hosts.items(), key=lambda kv: kv[1], default=("", 0))
    share = round(dom_cnt / total, 3) if total else 0.0
    return {"urls_count": total, "unique_hosts": len(hosts), "dominant_host": dom_host, "dominant_share": share, "concentrated": total >= 3 and share > 0.75}


def check_cross_source_inference(text: str) -> List[Dict[str, Any]]:
    hits: List[Dict[str, Any]] = []
    for ln_no, line in enumerate(text.splitlines(), start=1):
        for sent in re.split(r"[。！？!?；;]+|(?<!\d)\.\s+", line):
            s = sent.strip()
            if not s or _INFER_MARK_RE.search(s):
                continue
            cites = set(_MULTI_CITE_RE.findall(s))
            if len(cites) >= 2 and _CAUSAL_LEAP_RE.search(s):
                hits.append({
                    "rule_id": "research-unmarked-cross-source-inference", "severity": "advisory", "line": ln_no,
                    "message": "Sentence combines multiple sources into an unhedged causal inference.",
                    "excerpt": s[:64], "suggestion": "Mark cross-source synthesis with [Inference] or hedge causal strength.",
                })
                return hits
    return hits
