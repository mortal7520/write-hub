<div align="center">

# WriteHub v9.0

**零运行时依赖的 Python 写作编排器：基于 AST 强约束的 5 层 / 6 阶段清晰骨架，编排 25 个本地开源引擎与 8 个可选本机生态桥接，补齐来源边界防火、条款级事实与实时撤稿核验、对白豁免中文审校、全书级 RTM、统一 LSP、A2A 发现与 4 阶段本地工作台（`:5292`）。**

[English](README.md) | [简体中文](README.zh-CN.md) | [在线静态工作台](https://mortal7520.github.io/write-hub/) | [版本发布](https://github.com/mortal7520/write-hub/releases)

[![WriteHub CI](https://github.com/mortal7520/write-hub/actions/workflows/ci.yml/badge.svg)](https://github.com/mortal7520/write-hub/actions/workflows/ci.yml)
[![GitHub Pages](https://github.com/mortal7520/write-hub/actions/workflows/pages.yml/badge.svg)](https://mortal7520.github.io/write-hub/)
[![Release](https://img.shields.io/github/v/release/mortal7520/write-hub)](https://github.com/mortal7520/write-hub/releases/latest)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)](pyproject.toml)
[![Dependencies](https://img.shields.io/badge/runtime%20deps-0%20(stdlib%20only)-2f6f4e)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-b85a3a)](LICENSE)

</div>

---

## 为什么升级到 WriteHub v9.0

WriteHub v9.0 彻底清除了历史杂物目录、所有人为代码行数与静默截断硬上限，以及深层启发式误报病灶，收敛为清晰、严格分层的 5 层 / 6 阶段写作编排架构：

1. **AST 强约束的 5 层 / 6 阶段骨架**：
   - `L1 writehub/kernel/` — 统一领域契约（`WritingTask`、`Diagnostic`、`StageResult`、`ArtifactBundle`）、14 模块 / 32 槽位声明式注册表与 4 态契约机（`READY` / `DETACHED` / `DEGRADED` / `MISSING_CONTRACT`）、反向推导 `UsedBy` 爆炸半径、库外审计回执与哈希链变更日志、带缓存与对白解析的 `DocumentIR`、增量 CJK Trigram SQLite FTS5 存储、仓库脱敏扫描与 AST 分层守卫。
   - `L2 writehub/connectors/` — 25 个本地开源引擎适配器（`ThreadPoolExecutor` 并行执行 + 内容哈希缓存、零静默截断）及 8 个可选本机生态桥接（`WebSearchCrawl`、`CollabHub`、`AnchorWheel`、`Ego-Lite`、`CuaDriver`、`Gmail`、`cf`、`NotebookLM`）。
   - `L3 writehub/stages/` — 6 个完全解耦的生命周期阶段，**阶段间零横向 import**：`intake`（采集与预写）、`knowledge`（知识库与习惯演化）、`truth`（来源边界与事实引文）、`craft`（中文质检润色与对抗审稿）、`longform`（长文叙事与全书 RTM）、`publish`（语义出版与发布遥测）。
   - `L4 writehub/surfaces/` 与 `public/` — 极薄统一门面 `WriteHubService`、`wh` CLI、环回 HTTP `:5292` 与 `/.well-known/agent-card.json` A2A 卡片、12 个 MCP 工具、统一 LSP（`wh lsp --engine writehub`）、Hooks、TUI，以及支持真正离线模式的 4 阶段工作台（`1. Brief` / `2. Truth` / `3. Craft` / `4. Publish`）。
2. **修复 10 大深层病灶，坚持诚实事实不造假分**：
   - **Truth 阶段**：任务要求与证据来源隔离防火墙（区分 `assignment_prompt`、`evidence_text` 与 `exemplar` 样文）、保留限定条件条款并支持中英文涨跌极性与主题对齐的 5 态事实核验、副标题与 LaTeX 友好的 BibTeX/DOI 核验，以及 Retraction Watch + OpenAlex + Crossref 三层实时撤稿检查。
   - **Craft 阶段**：小说角色对白豁免与软硬门禁分离、完整 6 维 Voice DNA 漂移审计、支持否定语境的敌意审稿、仅报告事实不造魔法分的动态样文校准，以及 FCP 帕累托 + GEPA 迭代改写闭环。
   - **Longform 与 Publish 阶段**：叙事工艺事实提取与改章传播债务追踪、不截断全书级 `.md/.tex/.typ/.qmd` RTM（断链、包含 DAG、未定义缩写）、语义格式路由器（`pdf`/`docx`/`redline`/`epub`/`slides`/`wechat`/`screenplay`/`card` 并保留旧别名）、人工放行草稿箱与发布后遥测飞轮。
3. **取消一切人为硬上限，只留真正确性与安全红线**：
   - 零 PyPI 运行时依赖（`dependencies = []`）、零 GPL/AGPL/EPL/SSPL/BUSL、零非法中点符（`U+00B7`/`U+30FB`）、零静默结果截断，同时完整保留 SSRF / CSRF / ReDoS / 路径沙箱隔离。

```mermaid
flowchart LR
    L1["L1 writehub/kernel\n领域契约 | 4态清单 | 缓存IR与对白 | CJK FTS5 | AST分层审计"]
    L2["L2 writehub/connectors\n25个本地开源引擎(并行+缓存) | 8个本机生态桥接"]
    S1["intake\n采集 / 侦察 / 预写 / 配方"]
    S2["knowledge\n知识库图谱 / 侧边栏改稿同步"]
    S3["truth\n来源边界 / 5态事实 / 实时撤稿"]
    S4["craft\n中文审校润色 / 6维声纹 / 编辑部 / GEPA"]
    S5["longform\n长篇叙事 / 世界账本 / 全书RTM"]
    S6["publish\n语义路由 / DOCX / EPUB3 / 草稿箱 / 遥测"]
    L4["L4 writehub/surfaces + public/\n门面 | CLI | HTTP :5292 + A2A | 12 MCP | 统一LSP | 4阶段工作台"]

    L1 --> L2
    L1 --> S1 & S2 & S3 & S4 & S5 & S6
    L2 --> S1 & S2 & S3 & S4 & S5 & S6
    S1 & S2 & S3 & S4 & S5 & S6 --> L4
```

## 25 个本地开源引擎与 8 个可选生态桥接

所有外部引擎与生态桥接均在 [modules.json](modules.json) 中声明（SPDX 与 SHA-256 指纹见 [docs/provenance.json](docs/provenance.json)）。缺失或禁用的提供方会诚实降级并回报 `status: "unavailable"` 或 `DEGRADED`。

| 类别 | 引擎 / 桥接 | 在 WriteHub v9.0 中的职责 |
| --- | --- | --- |
| **并行质检（含缓存）** | `Harper`、`Vale`（8 大规则包）、`Lychee`、`AutoCorrect`、`rumdl`、`typos` | 并行英文语法与文风、异步断链/锚点检查、中英混排排版、Markdown AST 检查与零误报拼写修复 |
| **格式转换与出版** | `Weavon`、`Typst`、`Tinymist`、`Typlite`、`Tylax`、`zhconv-rs`、`resvg`、`Ink`、`Marp`、`Wenyan`、`Afterwriting` | 沙箱化万能转换、GB/T 7714 PDF、Typst/LaTeX/MD 互转、SVG 转 PNG 卡片、幻灯片、公众号与剧本 PDF |
| **采集与本地 GPU** | `MarkItDown`、`Defuddle`、`wsc`、`yt-dlp`、`llama.cpp`、`ffmpeg` | 多源采集、环回本地 LLM（`/v1/chat/completions`）与困惑度、朗读节奏审校、音视频合成 |
| **可选本机生态桥接** | `WebSearchCrawl`、`CollabHub`、`AnchorWheel`、`Ego-Lite`、`CuaDriver`、`Gmail`、`cf`、`NotebookLM` | 实时任务侦察、跨模型盲审状态、侧边栏改稿自动回流 CIPHER、人工放行草稿箱投递 |

## 快速开始

仅需 **Python 3.10+**，无需安装任何 pip 运行时依赖。

```bash
git clone https://github.com/mortal7520/write-hub.git
cd write-hub

# 1. 检查 14 个收敛模块、25 个本地开源引擎与 8 个生态桥接状态
python -m writehub.cli module doctor --json

# 2. 并行质检（Harper + Vale 8包 + AutoCorrect + rumdl + typos + Lychee 断链 + SARIF 2.1.0）
python -m writehub.cli lint --file draft.md --domain technical_doc --links --sarif

# 3. 事实核验与实时学术撤稿检查
python -m writehub.cli fact verify --file draft.md --evidence notes.md
python -m writehub.cli fact cite --file refs.bib --live-cite

# 4. 全书级多文件 RTM 审计（.md/.tex/.typ/.qmd）
python -m writehub.cli manuscript .

# 5. 语义格式出版（pdf / docx / redline / epub / slides / wechat / screenplay / card）
python -m writehub.cli publish docx --file draft.md --out draft.docx
python -m writehub.cli publish pdf --file draft.md --out draft.pdf

# 6. 启动 4 阶段本地工作台 + MCP + A2A 发现端点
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
python -m writehub.cli arch-audit --strict --json   # 5层AST守卫、零跨阶段导入、零墓碑复活、UI安全
python -m writehub.cli module verify --json         # 14/14 四态契约核验与库外审计回执
python -m writehub.cli eval --strict --json         # 1.0000 平均 F1、0.00 正式文体误报、100% 不变量与幂等
python -m writehub.cli sanitize . --strict --json   # 零私密路径、零密钥、零受限协议、零中点符
python -m unittest discover -s tests -p "test_*.py" -v
```

- **本地安全加固（`127.0.0.1:5292`）**：环回 `Host`、`Origin`、`Sec-Fetch-Site`、`application/json` CSRF 校验、CSP + `X-Frame-Options: DENY`、`<iframe sandbox="">` 零脚本预览、`/mcp` 与 `/api/*` 等价权限隔离，以及 `weavon`/`lychee`/`resvg`/`inklecate` 沙箱边界防护；详见 [SECURITY.md](SECURITY.md)。
- **重构前归档**：v1-v6 历史版本完整保留在 [`archive/v6-monolith`](https://github.com/mortal7520/write-hub/tree/archive/v6-monolith)。
