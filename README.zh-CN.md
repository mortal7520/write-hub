# WriteHub v4.0

WriteHub 为不同场合的文字做写前研究和编辑。写论文时，先看同行怎样提出问题、建立对照、限定结论；写商品页时，看买家需要哪份证明才敢下单；写小说时，读人物如何开口、读者是在什么时候察觉异样的。目标是用自己的材料写出适合这位读者的作品。

可以从近期新作、前沿探索、平台热榜和代表作分别取样。每份参考记录为什么选、实际读到哪里，读者也可以查看某条写法观察的出处。选出值得借鉴的做法后，带着自己的论点、交付物或人物动笔。给家里发条消息时，照样可以直接写一句。


[**English**](./README.md) | [简体中文](./README.zh-CN.md) | [**更新日志**](./CHANGELOG.md) | [**安全策略**](./SECURITY.md)

## 从一条消息开始

```bash
python -m writehub.cli brief --prompt "给妈妈发条消息，说我今晚晚点回去，别等我吃饭。" --audience "妈妈"
```

写作简报会保留你的原话，给出一个适合收件人的起笔建议。你可以直接写：“妈，我今晚晚点回，你先吃，别等我。” 这是写作者据此写的一种版本。

换成商品介绍时，把能负责的材料单独交给它。下面的要求里有一个待验证的目标，材料里有一份具体的交付清单。查看简报就能分清两者。

```bash
python -m writehub.cli brief --prompt "写商品介绍。希望节省 80% 时间，目前还没有测试。" --domain ecommerce_listing --evidence examples/sample_evidence.txt
```

## 核心能力
1. **单声明式注册表与物理可拆卸微内核（`modules.json`, `wh module`）**：6 层单向无环架构（`kernel -> plugins / renderers / adapters -> surfaces -> facade`），45 个清单注册单元（41 个可拆卸单元 + 4 个核心表面）与 8 个外部能力槽位（`READY | DETACHED | SKIPPED | BROKEN`），单文件严格 `<= 400` 行，Spec 与 Status 完全分离，SQLite `set_authorizer` 表级写隔离。
2. **32 域 7 大族群反清单化与经验语料去 AI 味（`vitality_guard`）**：基于 `arXiv:2605.12474` 与 283 万字中文人类/AI 对比语料，保护网文爽点钩子与人物对白（`"md": true`）、短促爆发句、临床安全否定词与学术认知谦逊度，内置 **23 规则包（653 条规则）** 与 **40 配方**。
3. **五元组数值蕴含、五源文献真伪核验与信息增益动态标尺（`wh cite-check`, `wh calibrate`, `wh pipeline`）**：支持极性反转/主客体互换/单位换算核查，联检 Crossref/OpenAlex/S2/arXiv/DBLP 识别撤稿、劫持 `DOI` 与幽灵引用并输出精准 `GB/T 7714`，配套 `PUA` 掩码分段式状态机流水线。
4. **14 视图零依赖原生派生与多格式手稿工程（`wh derive`, `wh manuscript`）**：纯标准库生成 `GB/T 9704` 版记公文 `.docx`、`1080x1440` 小红书 `SVG` 卡片组、`Typst` 学术源码/PDF 与公众号四主题，跨 `.md`/`.tex`/`.typ`/`.qmd` 核验交叉引用与 `RTM` 需求矩阵。
5. **五支柱治理门禁与百倍性能（`wh arch-audit`, `wh eval`, `wh profile`, `wh review-pack`, `wh upgrade-check`）**：静态架构门禁、黄金语料回归门禁、变更拓扑审查包、影子库迁移预演、Studio 行内热力图画布与单点秒修侧栏，实测热路径与批量流 **>=100x** 提速。

## 快速开始
```bash
python -m writehub.cli arch-audit --strict --json && python -m writehub.cli module verify --json
python -m writehub.cli eval --strict --json
python -m writehub.cli pipeline examples/sample_brief.md --action polish --json
python -m writehub.cli cite-check examples/sample_brief.md --offline --json
python -m writehub.cli manuscript . --domain tech_security_report --json
python -m writehub.cli sanitize . --strict --json
```
开源许可：[MIT](./LICENSE)
