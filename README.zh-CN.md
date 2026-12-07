<div align="center">

# WriteHub v8.0

**极简、零运行时依赖的 Python 写作编排薄壳（全仓 `< 10,000` 行），编排 25 个本地开源引擎（22 个 MIT/Apache-2.0 + Unlicense `yt-dlp` + 本地 `wsc` + 可选外部 `ffmpeg`），并补齐实时学术撤稿核验、文体学反 AI 味、SARIF/CriticMarkup 审校与本地实时预览工作台（`:5292`）。**

[English](README.md) | [简体中文](README.zh-CN.md) | [在线静态工作台](https://mortal7520.github.io/write-hub/) | [版本发布](https://github.com/mortal7520/write-hub/releases)

[![WriteHub CI](https://github.com/mortal7520/write-hub/actions/workflows/ci.yml/badge.svg)](https://github.com/mortal7520/write-hub/actions/workflows/ci.yml)
[![GitHub Pages](https://github.com/mortal7520/write-hub/actions/workflows/pages.yml/badge.svg)](https://mortal7520.github.io/write-hub/)
[![Release](https://img.shields.io/github/v/release/mortal7520/write-hub)](https://github.com/mortal7520/write-hub/releases/latest)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)](pyproject.toml)
[![Dependencies](https://img.shields.io/badge/runtime%20deps-0%20(stdlib%20only)-2f6f4e)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-b85a3a)](LICENSE)

</div>

---

## 为什么做 WriteHub v8.0

大多数写作工具要么只是套一层 Prompt，要么用脆弱正则重复造语法检查、格式转换和 PDF 排版的轮子。WriteHub v8.0 反过来做：

1. **成熟开源能干的，全部交给 25 个本地开源引擎**：直接调度预编译的 **Rust / Go / Node** 单二进制与外部工具链（`Weavon`、`Harper`、`Vale` 8 大规则包、`Lychee`、`Typst`、`Tinymist`、`Typlite`、`Tylax`、`AutoCorrect`、`zhconv-rs`、`rumdl`、`typos`、`resvg`、`Ink`、`Marp`、`Wenyan`、`Afterwriting`、`MarkItDown`、`Defuddle`、`llama.cpp` 等），统一挂在可热插拔、失败诚实回报的声明式总线（[modules.json](modules.json)）上。
2. **自研代码只留给开源生态真正的空白与 2026 前沿写作科学**：中文合规与 PUA 安全幂等润色、带原文引证行号的 5 态事实核验、`{{csv/json/kv}}` 数据绑定、三层实时学术引文与撤稿核验（Retraction Watch + OpenAlex + Crossref）、`arXiv:2608.27855` 改写扁平化检测、中文粒度 CriticMarkup 追踪修订、STORM/WriteHERE 预写规划、EQ-Bench v3 反 AI 味与 Arena-Hard 风格控制对比、ConStory/NST 叙事状态账本、HyperFrames 分镜与 RSS/Atom/JSON Feed，以及零依赖原生 Word 红线与 EPUB 3。
3. **体量克制、高速可审计**：29 个声明式模块（单 `.py` 文件严格 `<= 400` 行）、全仓严格 `< 10,000` 行、零第三方运行时依赖（`dependencies = []`）、核心质检 `< 5 ms/篇`（`wh bench`）、12 个紧凑 MCP 工具。

```mermaid
flowchart LR
    Input["草稿 / 本地知识库 / 证据 / BibTeX / DOI"] --> Core["writehub/core\nIR 行号映射 | SARIF/rdjsonl | SQLite FTS5 + 引文缓存 | 12 套档位"]
    Core --> OSS["writehub/engines（25 个本地开源引擎）\nWeavon | Harper | Vale 8包 | Lychee | AutoCorrect | zhconv | rumdl | typos\nTypst | Tinymist | Typlite | Tylax | resvg | Ink | Marp | Wenyan | Afterwriting | llama.cpp"]
    Core --> Craft["writehub/craft（仅做开源空白与前沿核验）\n中文质检润色 | 5态事实 | 实时撤稿 | 编辑部/EQ-Bench\n叙事/NST/POV | 文体漂移/CriticMarkup | 分镜/Feed | Word/EPUB3"]
    OSS --> App["writehub/app\nCLI (wh) | 实时预览工作台 (:5292) | 12 MCP 工具 | Harper/Tinymist LSP"]
    Craft --> App
```

## 深度编排的 25 个真开源引擎

所有外部引擎均在 [modules.json](modules.json) 中声明（SPDX 与 SHA-256 指纹见 [docs/provenance.json](docs/provenance.json)）。某引擎未安装或被禁用时，系统诚实返回 `status: "unavailable"` 或优雅降级。

| 引擎 | 上游仓库 | 语言 | 协议 | 在 WriteHub v8.0 中的职责 |
| --- | --- | --- | --- | --- |
| **Weavon** | [weavon/weavon](https://github.com/weavon/weavon) | Rust | MIT / Apache-2.0 | 沙箱化 Pandoc 3.14 替代品（56 进 / 83 出、内置免 TeX PDF、语义 `diff` 红线 DOCX、`audit` 损毁报告） |
| **Harper** | [Automattic/harper](https://github.com/Automattic/harper) | Rust | Apache-2.0 | 英文语法与拼写检查、精确偏移自动修复（接入 `wh polish`）及原生 LSP（`wh lsp`） |
| **Vale（8 大规则包）** | [errata-ai/vale](https://github.com/errata-ai/vale) | Go | MIT | 按领域切换 AST 文风包（`Google`、`Microsoft`、`Readability`、`RedHat`、`tbhb/vale-ai-tells`、`alex`、`proselint`、`write-good` + 词表） |
| **Lychee** | [lycheeverse/lychee](https://github.com/lycheeverse/lychee) | Rust | MIT / Apache-2.0 | 异步断链、锚点与本地文件引用检查（带私网 SSRF 与 `file://` 隔离防护） |
| **AutoCorrect & zhconv-rs** | [huacnlee/autocorrect](https://github.com/huacnlee/autocorrect), [Gowee/zhconv-rs](https://github.com/Gowee/zhconv-rs) | Rust | MIT / Apache-2.0 | 中英文混排空格与标点修复（`--stdin`）+ 简繁及陆台港地区词转换 |
| **rumdl & typos** | [rvben/rumdl](https://github.com/rvben/rumdl), [crate-ci/typos](https://github.com/crate-ci/typos) | Rust | MIT / Apache-2.0 | 60+ 规则 Markdown AST 检查/格式化（`--no-cache`）+ 零误报代码与正文拼写纠错 |
| **Typst + Tinymist + Typlite + Tylax** | [typst/typst](https://github.com/typst/typst), [Myriad-Dreamin/tinymist](https://github.com/Myriad-Dreamin/tinymist), [scipenai/tylax](https://github.com/scipenai/tylax) | Rust | Apache-2.0 | 6 套模板排版（含表格、Hayagriva GB/T 7714 国标引文、`json()` 数据绑定）、Typst LSP、Typst 转 MD 与 Typst↔LaTeX 互转 |
| **resvg & Ink** | [linebender/resvg](https://github.com/linebender/resvg), [inkle/ink](https://github.com/inkle/ink) | Rust / C# | MIT / Apache-2.0 | 50ms 级 SVG 转 PNG 社媒视觉卡光栅化与分支互动叙事脚本编译（`inklecate`） |
| **Marp、Wenyan 与 Afterwriting** | `marp-cli`、`wenyan-cli`、`afterwriting` | Node | MIT / Apache-2.0 | 幻灯片（`html`/`pptx`/`pdf`/`notes`/`png`）、微信公众号 8 主题渲染与好莱坞 Fountain 剧本 PDF |
| **采集、本地 GPU 与语音** | `markitdown`、`defuddle`、`wsc`、`yt-dlp`、`llama.cpp`、`ffmpeg` | 混合 | MIT / Unlicense / 外部 CLI | 多源采集、环回本地 LLM（`/v1/chat/completions`）与困惑度、朗读审校节奏检测、音视频合成 |

## 自研差异化内核与前沿写作科学（`writehub/craft/`）

| 模块 | 解决上游开源覆盖不到的真问题 |
| --- | --- |
| [cn_lint.py](writehub/craft/cn_lint.py) / [cn_polish.py](writehub/craft/cn_polish.py) | 源码精确行号映射、带否定语境保护的中文广告法与医疗 ISMP 检查、本机私有覆盖层、PUA 安全且严格幂等的润色（`Harper + AutoCorrect + typos + rumdl`）、CIPHER 差分学习、6 信号 AIGC 防误杀与原创证明 ZIP。 |
| [fact_verify.py](writehub/craft/fact_verify.py) / [cite_check.py](writehub/craft/cite_check.py) | 5 态原子事实核验（附带精确 `evidence_quote`/`evidence_line` 与可选环回本地 LLM NLI）、`{{csv/json/kv}}` 数据绑定漂移检测，以及三层 BibTeX/DOI 撤稿核验（Retraction Watch CSV + SQLite 缓存 + 实时 OpenAlex/Crossref HTTPS）。 |
| [editorial.py](writehub/craft/editorial.py) / [voice_span.py](writehub/craft/voice_span.py) | 5 套人类编辑部剧本、反向防忽悠阅读、DF-QuAD 渐进论证求解、STORM/WriteHERE 预写规划器、EQ-Bench v3 反 AI 味与 Arena-Hard-v2.0 风格控制对比、`arXiv:2608.27855` 改写扁平化检测、中文粒度 CriticMarkup、Voice DNA 与多代理 Span 锁。 |
| [narrative.py](writehub/craft/narrative.py) / [derive_views.py](writehub/craft/derive_views.py) | 黄金三章节奏审计、ConStory-Bench/NST 跨章时间线与角色状态账本、Novelcrafter 视角知识防火墙、MIT Character Card v3、Fountain 与 `.fdx` 互转、HyperFrames 视频分镜 JSON + Podcast 章节 + RSS/Atom/JSON Feed 与 SVG/PNG 卡片。 |
| [redline_docx.py](writehub/craft/redline_docx.py) / [epub3.py](writehub/craft/epub3.py) | 零依赖原生 Word `.docx`（GB/T 9704 / 学术 / 备忘录，支持表格与列表）含修订追踪（`w:ins` / `w:del` / `comments.xml` 或 `weavon diff`）与规范 EPUB 3（含表格与列表）。 |

## 快速开始

仅需 **Python 3.10+**，无需安装任何 pip 运行时依赖。

```bash
git clone https://github.com/mortal7520/write-hub.git
cd write-hub

# 1. 检查 29 个模块与本机 25 个外部开源引擎状态
python -m writehub.cli module doctor --json

# 2. 一键质检（Harper + Vale 8包 + AutoCorrect + rumdl + typos + Lychee 断链 + SARIF 2.1.0）
python -m writehub.cli lint --file draft.md --domain technical_doc --links --sarif

# 3. 实时学术引文与撤稿核验（OpenAlex + Crossref + SQLite 缓存）
python -m writehub.cli fact cite --file refs.bib --live-cite

# 4. 万能格式转换与出版（Weavon / Typst GB/T 7714 / Tylax / resvg PNG / 红线 DOCX / EPUB 3）
python -m writehub.cli publish weavon_docx --file draft.md --out draft.docx
python -m writehub.cli publish typst_pdf --file draft.md --out draft.pdf
python -m writehub.cli publish svg_png --file draft.md --title "发布卡片" --out card.svg

# 5. 启动本地实时预览工作台（Draft 静默 / Spar 切磋 / Polish 出版三模式）
python -m writehub.cli serve --host 127.0.0.1 --port 5292
```

### MCP 接入配置（12 个工具 + SEP-1865 工作台资源）

```json
{
  "mcpServers": {
    "write-hub": {
      "command": "python",
      "args": ["-m", "writehub.cli", "mcp"],
      "env": {
        "PYTHONUTF8": "1",
        "PYTHONPATH": "/path/to/write-hub"
      }
    }
  }
}
```

## 工程门禁与安全加固

每次提交均在 **Ubuntu 与 Windows** 的 **Python 3.10 / 3.12** 矩阵上运行全套门禁：

```bash
python -m writehub.cli arch-audit --strict --json   # 单文件<=400行、全仓<1万行、纯标准库AST、零循环、UI安全
python -m writehub.cli module verify --json         # 29/29 声明式模块完整性与 SHA-256 指纹
python -m writehub.cli eval --strict --json         # 1.0000 平均 F1、0.00 正式文体误报、100% 不变量与幂等
python -m writehub.cli sanitize . --strict --json   # 零私密路径、零密钥、零受限协议、零中点符
python -m unittest discover -s tests -p "test_*.py" -v
```

- **本地安全加固（`127.0.0.1:5292`）**：环回 `Host`、`Origin`、`Sec-Fetch-Site`、`application/json` CSRF 校验、CSP + `X-Frame-Options: DENY`、`<iframe sandbox="">` 零脚本预览、`/mcp` 与 `/api/*` 等价权限隔离，以及 `weavon`/`lychee`/`resvg`/`inklecate` 沙箱边界防护；详见 [SECURITY.md](SECURITY.md)。
- **重构前归档**：v1-v6 历史版本完整保留在 [`archive/v6-monolith`](https://github.com/mortal7520/write-hub/tree/archive/v6-monolith)。

## 许可证

MIT，详见 [LICENSE](LICENSE)。
