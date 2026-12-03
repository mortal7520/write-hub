# WriteHub v4.0
零第三方运行时依赖（Python >= 3.10 标准库 + ES2022）、全模块化可拆卸的 32 域全语境写作、反清单八股鲜活度守护、五源真实文献核验、多文件手稿工程、公式无损净稿与 14 视图原生派生终端（`CLI + Studio :5292 + TUI + 32 MCP 工具 + 40 MCP 提示词模板 + A2A`）。

[**English**](./README.md) | [简体中文](./README.zh-CN.md) | [**架构设计**](./ARCHITECTURE.md) | [**工程规范**](./SPEC.md) | [**视觉规范**](./DESIGN.md) | [**更新日志**](./CHANGELOG.md)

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
