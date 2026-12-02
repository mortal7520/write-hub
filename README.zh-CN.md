# WriteHub v3.0
零第三方依赖（Python >= 3.10 标准库 + ES2022）全语境写作、动态标尺、自主深研、多文件工程写作、公式无损净稿与 11 视图派生终端（`CLI + Studio :5292 + TUI + 29 MCP 工具 + A2A`）。

[**English**](./README.md) | [简体中文](./README.zh-CN.md) | [**架构设计**](./ARCHITECTURE.md) | [**工程规范**](./SPEC.md) | [**视觉规范**](./DESIGN.md) | [**更新日志**](./CHANGELOG.md)

## 核心能力
1. **32 域全语境（7 大族群）与四轴矩阵**：SCI LaTeX 论文、硕博论文、Rebuttal、专利权属、RFC/OSS/API/Agent 规范、合同/GB-T 9704 公文/投研/简历/公关、临床/教案/5W1H 新闻/L10n、公众号/小红书/SKU/出海/微博/EDM、短视频/短剧/直播/演讲、小说/剧本/日常写字，配套 **40 配方** 与 **23 规则包**。
2. **动态标尺校准与自主深度调研（`wh recon`, `wh calibrate`, `wh research`）**：不依赖单一死板阈值，按检索到的标杆样章动态诱导任务级检验标尺，多跳检索同类内容（`agent-reach` / OpenAlex / GitHub）并识别多源数值矛盾、章节覆盖缺口与 `BibTeX`/`GB/T 7714` 引用。
3. **重型多文档写作工程（`wh manuscript`）**：跨文件校验 `\label`/`\ref`/`\cite`/Markdown 链接、跨章数学符号与术语一致性、缩写首次展开、无依据断言密度与 `RTM` 需求追踪矩阵。
4. **公式安全净稿与 16 专家插件（`wh polish`, `wh audit`, `wh xray`）**：PUA 掩码保护数学公式与表格并自动校验回滚；16 插件涵盖 X 光、动态标尺、深研档案、多文档工程、SAFE 事实图、声纹 DNA 与 11 视图派生。
5. **三层实测性能与半幅体积（`wh bench`）**：Trie 正则自动机、`DocumentIR` 与 PEP 273 `plugins.pyz`（体积 `<=50%`）。三层实测提速：热缓存复用路径 **>=100x**、单篇未见过冷文本单趟约 **~3x-15x**、批量流对比 v2 CLI 启动 **>=100x**。

## 快速开始
```bash
python scripts/pack_pyz.py --verify && python -m writehub.cli doctor --json
python -m writehub.cli recon --topic "deterministic rubric synthesis" --json
python -m writehub.cli manuscript . --domain tech_security_report --json
python -m writehub.cli polish examples/sample_brief.md --mode formal-safe --json
python -m writehub.cli bench --iterations 60 --json
python -m writehub.cli sanitize . --strict --json
```
开源许可：[MIT](./LICENSE)
