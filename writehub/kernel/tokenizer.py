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


def tokenize_reading_beats(text: str) -> List[str]:
    if not text:
        return []
    return BEAT_TOKEN_RE.findall(text)


_FAST_BEAT_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9][A-Za-z0-9_.,'%+-]*")
_BEAT_NORM_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.,'%+-]*")
_NON_BEAT_RE = re.compile(r"[^\u4e00-\u9fff\x01。！？!?；;\n]+")


def sentence_beat_lengths(text: str) -> List[int]:
    if not text:
        return []
    if "\x01" not in text:
        s = _NON_BEAT_RE.sub("", _BEAT_NORM_RE.sub("\x01", text))
        return [len(seg) for seg in _SENT_SEP_RE.split(s) if len(seg) >= 2]
    subn = _FAST_BEAT_RE.subn
    return [cnt for seg in _SENT_SEP_RE.split(text) if len(seg) >= 2 and (cnt := subn("", seg)[1]) >= 2]


def _entropy(neighbors: Counter[str], frequency: int) -> float:
    # A chunk boundary contributes a distinct singleton neighbor on each occurrence.
    # Singleton terms vanish in H = log2(N) - sum(count * log2(count)) / N.
    return math.log2(frequency) - sum(n * math.log2(n) for n in neighbors.values() if n > 1) / frequency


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


def _dag_segment_chunk(chunk: str, lex: Set[str]) -> List[str]:
    n = len(chunk)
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
    runs = Counter(_CJK_RUN_RE.findall(text))
    char_cnt: Counter[str] = Counter()
    chunks: Counter[str] = Counter()
    for run, copies in runs.items():
        for ch in run:
            char_cnt[ch] += copies
        for chunk in _split_chunks(run):
            chunks[chunk] += copies

    total_chars = sum(char_cnt.values())
    ng_cnt: Counter[str] = Counter()
    for chunk, copies in chunks.items():
        for k in (2, 3, 4):
            for i in range(len(chunk) - k + 1):
                term = chunk[i:i + k]
                if term not in _STOP_COMPOUNDS:
                    ng_cnt[term] += copies

    lex = CORE_ZH_LEXICON.copy()
    candidates = set()
    for term, freq in ng_cnt.items():
        if freq < 2 or term in lex:
            continue
        if term in chunks:
            lex.add(term)
        elif total_chars >= 8 and all(
            math.log2(freq * total_chars / (ng_cnt.get(term[:i], char_cnt[term[0]]) *
                                            ng_cnt.get(term[i:], char_cnt[term[-1]]))) >= 1.2
            for i in range(1, len(term))
        ):
            candidates.add(term)
    if candidates:
        left: Dict[str, Counter[str]] = defaultdict(Counter)
        right: Dict[str, Counter[str]] = defaultdict(Counter)
        for chunk, copies in chunks.items():
            for k in (2, 3, 4):
                for i in range(len(chunk) - k + 1):
                    term = chunk[i:i + k]
                    if term in candidates:
                        if i:
                            left[term][chunk[i - 1]] += copies
                        if i + k < len(chunk):
                            right[term][chunk[i + k]] += copies
        lex.update(t for t in candidates if min(_entropy(left[t], ng_cnt[t]), _entropy(right[t], ng_cnt[t])) >= 0.5)

    final_counts: Counter[str] = Counter()
    for chunk, copies in chunks.items():
        for token in _dag_segment_chunk(chunk, lex):
            final_counts[token] += copies
    ranked = sorted(
        final_counts.items(),
        key=lambda kv: (-(kv[1] * (1.25 if len(kv[0]) >= 3 else 1.0) + (0.4 if kv[0] in CORE_ZH_LEXICON else 0.0)), -len(kv[0]), kv[0]),
    )
    return ranked[: max(1, int(top_k))]


__all__ = ["BEAT_TOKEN_RE", "CORE_ZH_LEXICON", "segment_zh_compounds", "sentence_beat_lengths", "tokenize_reading_beats"]
