"""Unified CJK+Latin+Numeric reading-beat tokenizer & DAG+PMI Chinese compound extractor."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from typing import Dict, List, Set, Tuple

BEAT_TOKEN_RE = re.compile(
    r"\bv?\d+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:%|ms|us|ns|s|sec|min|hr|KB|MB|GB|TB|Hz|kHz|MHz|GHz|fps|px|x|倍|万|亿))?"
    r"|[A-Za-z][A-Za-z0-9_.'+-]*"
    r"|[\u4e00-\u9fff]",
    re.I,
)
_SENT_SEP_RE = re.compile(r"[。！？!?；;\n]+")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]{2,}")

_BOUNDARY_WORDS = (
    "随后", "今天", "昨天", "明天", "目前", "当前", "已经", "正在", "刚刚", "立刻",
    "马上", "并且", "而且", "或者", "以及", "但是", "然而", "因此", "所以", "如果",
    "虽然", "尽管", "不仅", "通过", "根据", "按照", "关于", "对于", "由于", "为了",
    "我们", "你们", "他们", "她们", "自己", "这个", "那个", "这些", "那些", "其中",
)
_BOUNDARY_CHARS = frozenset("的了着过是在有和与及或而并把被将对向于从到让给但却就也都还又再更很太最不没无非我你他她它们这那之其每各某")

CORE_ZH_LEXICON: Set[str] = {
    "核心流程", "关键指标", "技术架构", "系统性能", "吞吐能力", "响应延迟", "缓存命中", "命中率",
    "故障恢复", "灰度发布", "全链路", "高并发", "低延迟", "零依赖", "模块化", "可拆卸",
    "可审计", "可扩展", "数据库", "事务隔离", "读写分离", "原子操作", "回滚机制", "安全边界",
    "权限控制", "单元测试", "集成测试", "回归测试", "基准测试", "黄金评测", "事实核查", "证据锁定",
    "引文防伪", "学术论文", "实验设计", "消融实验", "显著性", "置信区间", "标准差", "基线模型",
    "权利要求", "技术方案", "实施例", "说明书", "发明内容", "背景技术", "从属权利", "独立权利",
    "公文规范", "发文字号", "成文日期", "总体要求", "保障措施", "组织领导", "监督检查", "贯彻落实",
    "临床指南", "给药剂量", "不良反应", "禁忌症", "适应症", "随访观察", "诊断标准", "治疗方案",
    "转化漏斗", "用户痛点", "使用场景", "核心卖点", "售后服务", "规格参数", "适用人群", "避坑指南",
    "叙事节奏", "人物弧光", "伏笔回收", "冲突升级", "情绪张力", "对话留白", "视角切换", "世界观",
    "代码审查", "静态分析", "依赖注入", "接口契约", "状态机", "编译器", "解析器", "分词器",
    "内存占用", "句柄泄漏", "死锁检测", "并发控制", "异步调度", "消息队列", "负载均衡", "弹性伸缩",
    "特征工程", "损失函数", "梯度下降", "注意力机制", "上下文窗口", "推理吞吐", "量化压缩", "蒸馏训练",
    "拆解", "锁定", "复核", "验证", "重构", "优化", "部署", "监控", "告警", "演练", "归档", "交付",
}

_STOP_COMPOUNDS: Set[str] = {
    *_BOUNDARY_WORDS, "没有", "不是", "一个", "一些", "一样", "一直", "一定", "一般",
    "可以", "可能", "需要", "应该", "能够", "进行", "实现", "完成", "提供", "使用",
}


_NON_HZ_RE = re.compile(r"[^\u4e00-\u9fff]+")
_LATIN_NUM_BEAT_RE = re.compile(
    r"\bv?\d+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:%|ms|us|ns|s|sec|min|hr|KB|MB|GB|TB|Hz|kHz|MHz|GHz|fps|px|x|倍|万|亿))?"
    r"|[A-Za-z][A-Za-z0-9_.'+-]*",
    re.I,
)


def tokenize_reading_beats(text: str) -> List[str]:
    if not text:
        return []
    return BEAT_TOKEN_RE.findall(text)


def sentence_beat_lengths(text: str) -> List[int]:
    if not text:
        return []
    out: List[int] = []
    for seg in _SENT_SEP_RE.split(text):
        if len(seg) < 2:
            continue
        hz_n = len(_NON_HZ_RE.sub("", seg))
        ln_n = len(_LATIN_NUM_BEAT_RE.findall(seg)) if not seg.isascii() or any(c.isalnum() for c in seg) else 0
        cnt = hz_n + ln_n
        if cnt >= 2:
            out.append(cnt)
    return out


def _entropy(counter: Counter[str]) -> float:
    tot = sum(counter.values())
    if tot <= 1:
        return 0.0
    return -sum((c / tot) * math.log2(c / tot) for c in counter.values() if c > 0)


def _split_chunks(run: str) -> List[str]:
    s = run
    for bw in _BOUNDARY_WORDS:
        if bw in s:
            s = s.replace(bw, "|")
    buf: List[str] = []
    cur: List[str] = []
    for ch in s:
        if ch == "|" or ch in _BOUNDARY_CHARS:
            if len(cur) >= 2:
                buf.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    if len(cur) >= 2:
        buf.append("".join(cur))
    return buf


def _dag_segment_chunk(chunk: str, dynamic_lex: Set[str]) -> List[str]:
    n = len(chunk)
    lex = CORE_ZH_LEXICON | dynamic_lex
    tokens: List[str] = []
    i = 0
    while i < n:
        matched = ""
        for k in (4, 3, 2):
            if i + k <= n and chunk[i : i + k] in lex:
                matched = chunk[i : i + k]
                break
        if matched:
            tokens.append(matched)
            i += len(matched)
        elif n - i in (2, 3, 4) and i == 0:
            tokens.append(chunk)
            break
        elif n - i >= 4:
            tokens.append(chunk[i : i + 2])
            i += 2
        else:
            if n - i >= 2:
                tokens.append(chunk[i:])
            break
    return [t for t in tokens if len(t) >= 2 and t not in _STOP_COMPOUNDS]


def segment_zh_compounds(text: str, *, top_k: int = 16) -> List[Tuple[str, int]]:
    runs = _CJK_RUN_RE.findall(text)
    if not runs:
        return []
    char_cnt: Counter[str] = Counter()
    ng_cnt: Counter[str] = Counter()
    left_nb: Dict[str, Counter[str]] = defaultdict(Counter)
    right_nb: Dict[str, Counter[str]] = defaultdict(Counter)
    total_chars = 0
    chunks: List[str] = []
    for run in runs:
        for ch in run:
            char_cnt[ch] += 1
            total_chars += 1
        for ck in _split_chunks(run):
            chunks.append(ck)
            clen = len(ck)
            for k in (2, 3, 4):
                for i in range(clen - k + 1):
                    sub = ck[i : i + k]
                    if sub in _STOP_COMPOUNDS:
                        continue
                    ng_cnt[sub] += 1
                    left_nb[sub][ck[i - 1] if i > 0 else f"^_{len(chunks)}"] += 1
                    right_nb[sub][ck[i + k] if i + k < clen else f"$_{len(chunks)}"] += 1
    dynamic_lex: Set[str] = set()
    if total_chars >= 8:
        for cand, freq in ng_cnt.items():
            if freq < 2 and cand not in CORE_ZH_LEXICON:
                continue
            k = len(cand)
            best_pmi = min(
                math.log2(max(1e-9, (freq * total_chars) / max(1, ng_cnt.get(cand[:s], char_cnt[cand[0]]) * ng_cnt.get(cand[s:], char_cnt[cand[-1]]))))
                for s in range(1, k)
            )
            acc_ent = min(_entropy(left_nb[cand]), _entropy(right_nb[cand]))
            if cand in CORE_ZH_LEXICON or (freq >= 2 and best_pmi >= 1.2 and (acc_ent >= 0.5 or cand == ck)):
                dynamic_lex.add(cand)
    for ck in chunks:
        if 2 <= len(ck) <= 4 and ck not in _STOP_COMPOUNDS and ng_cnt[ck] >= 2:
            dynamic_lex.add(ck)
    final_counts: Counter[str] = Counter()
    for ck in chunks:
        for tok in _dag_segment_chunk(ck, dynamic_lex):
            final_counts[tok] += 1
    ranked = sorted(
        final_counts.items(),
        key=lambda kv: (-(kv[1] * (1.25 if len(kv[0]) >= 3 else 1.0) + (0.4 if kv[0] in CORE_ZH_LEXICON else 0.0)), -len(kv[0]), kv[0]),
    )
    return ranked[: max(1, int(top_k))]


__all__ = ["BEAT_TOKEN_RE", "CORE_ZH_LEXICON", "segment_zh_compounds", "sentence_beat_lengths", "tokenize_reading_beats"]
