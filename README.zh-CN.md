<div align="center">

# WriteHub v7.0

**极简、零运行时依赖的 Python 写作编排薄壳（全仓 `< 8,000` 行），直接串联 10 个 MIT / Apache-2.0 顶级开源写作引擎，并只为上游开源覆盖不到的场景保留自研差异化内核。**

[English](README.md) | [简体中文](README.zh-CN.md) | [在线静态工作台](https://mortal7520.github.io/write-hub/) | [版本发布](https://github.com/mortal7520/write-hub/releases)

[![WriteHub CI](https://github.com/mortal7520/write-hub/actions/workflows/ci.yml/badge.svg)](https://github.com/mortal7520/write-hub/actions/workflows/ci.yml)
[![GitHub Pages](https://github.com/mortal7520/write-hub/actions/workflows/pages.yml/badge.svg)](https://mortal7520.github.io/write-hub/)
[![Release](https://img.shields.io/github/v/release/mortal7520/write-hub)](https://github.com/mortal7520/write-hub/releases/latest)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)](pyproject.toml)
[![Dependencies](https://img.shields.io/badge/runtime%20deps-0%20(stdlib%20only)-2f6f4e)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-b85a3a)](LICENSE)

</div>

---

## 为什么做 WriteHub v7.0

大多数写作工具要么只是套一层 Prompt，要么用脆弱正则重复造语法检查、Markdown 格式化和 PDF 排版的轮子。WriteHub v7.0 反过来做：

1. **成熟开源能干的，全部交给真开源引擎**：直接调度预编译的 **Rust / Go / Node（MIT / Apache-2.0）** 顶级引擎（`Harper`、`Vale`、`AutoCorrect`、`rumdl`、`typos`、`Typst`、`Marp`、`Wenyan`、`Afterwriting`、`MarkItDown`、`llama.cpp`），统一挂在可热插拔、失败诚实回报的声明式槽位总线上。
2. **自研代码只留给开源生态真正的空白**：中文合规与 PUA 安全幂等润色、5 态原子事实核验、`{{csv/json/kv}}` 数据绑定活文档、人类编辑部剧本、DF-QuAD 渐进论证数值传播、Novelcrafter 视角知识防火墙，以及绕开受限协议的零依赖原生 Word 修订追踪（`.docx`）与 EPUB 3 编译器。
3. **体量克制、高速可审计**：28 个 Python 模块（单文件严格 `<= 400` 行）、全仓 `7,670` 行、零第三方运行时依赖（`dependencies = []`）、核心质检 `0.66 ms/篇`、12 个紧凑 MCP 工具。

```mermaid
flowchart LR
    Input["草稿 / 本地知识库 / 证据 / BibTeX"] --> Core["writehub/core\nIR 行号映射 | SQLite FTS5 | 12 原型 | Manifest"]
    Core --> OSS["writehub/engines（真 MIT/Apache-2.0 开源引擎）\nHarper | Vale | AutoCorrect | rumdl | typos\nTypst | Marp | Wenyan | Afterwriting | llama.cpp"]
    Core --> Craft["writehub/craft（仅做开源空白）\n中文质检润色 | 5态事实 | 引文 | 编辑部剧本\n长篇叙事/POV | 声纹/锁 | Word红线 | EPUB3"]
    OSS --> App["writehub/app\nCLI (wh) | 本地工作台 (:5292) | 12 MCP 工具 | LSP"]
    Craft --> App
```

## 深度编排的真开源引擎

所有外部引擎均在 [modules.json](modules.json) 中声明（SPDX 元数据见 [docs/provenance.json](docs/provenance.json)）。某引擎未安装或被禁用时，系统诚实返回 `status: "unavailable"` 或优雅降级，不会崩溃。

| 引擎 | 上游仓库 | 语言 | 协议 | 在 WriteHub 中的职责 |
| --- | --- | --- | --- | --- |
| **Harper** | [Automattic/harper](https://github.com/Automattic/harper) | Rust | Apache-2.0 | 英文语法与拼写检查（`harper-cli`）及原生 LSP（`wh lsp` 直连 `harper-ls`） |
| **Vale** | [errata-ai/vale](https://github.com/errata-ai/vale) | Go | MIT | 按写作领域动态切换 AST 文风包（`Google`/`write-good`/`proselint`/`alex` + 自定义 `WriteHub` 词表） |
| **AutoCorrect** | [huacnlee/autocorrect](https://github.com/huacnlee/autocorrect) | Rust | MIT | AST 级中英文混排空格与全半角标点自动规范（`--stdin` 零磁盘 IO） |
| **rumdl** | [rvben/rumdl](https://github.com/rvben/rumdl) | Rust | MIT | 60+ 规则 Markdown AST 结构检查与 `rumdl fmt` 自动修复 |
| **typos** | [crate-ci/typos](https://github.com/crate-ci/typos) | Rust | MIT / Apache-2.0 | 零误报代码与正文拼写检查与自动纠错 |
| **Typst** | [typst/typst](https://github.com/typst/typst) | Rust | Apache-2.0 | 4 套出版模板（`default`/`academic`/`zh_report`/`memo`）+ 中文防豆腐块字体栈 + 原生 BibTeX |
| **Marp CLI** | [marp-team/marp-cli](https://github.com/marp-team/marp-cli) | Node | MIT | Markdown 幻灯片编译（`html`、`pptx`、`pdf`、讲者备注 `notes`、`png`） |
| **Wenyan CLI** | [caol64/wenyan-cli](https://github.com/caol64/wenyan-cli) | Node | Apache-2.0 | 微信公众号 8 套主题渲染与人工门控草稿箱发布 |
| **Afterwriting** | [ifrost/afterwriting-labs](https://github.com/ifrost/afterwriting-labs) | Node | MIT | 好莱坞标准 Fountain 剧本编译 PDF |
| **采集与本地 GPU** | `markitdown`、`defuddle`、`yt-dlp`、`llama.cpp`、`ffmpeg` | 混合 | MIT / Unlicense / 外部 CLI | 文档/网页/字幕采集、Vulkan GPU 困惑度计算、本地音视频字幕合成 |

## 自研差异化内核（`writehub/craft/`）

| 模块 | 解决上游开源覆盖不到的真问题 |
| --- | --- |
| [cn_lint.py](writehub/craft/cn_lint.py) / [cn_polish.py](writehub/craft/cn_polish.py) | 源码精确行号映射、带否定语境保护的中文广告法与医疗 ISMP 检查、本机私有覆盖层执行、PUA 安全且严格幂等的润色（`polish(polish(x)) == polish(x)`）、纯英文段跳过、4 层纯文本词典、可编辑 CIPHER 差分学习规则、6 信号 AIGC 防误杀审计与原创证明 ZIP。 |
| [fact_verify.py](writehub/craft/fact_verify.py) / [cite_check.py](writehub/craft/cite_check.py) | 5 态原子事实核验（`SUPPORTED` / `PARTIALLY_SUPPORTED` / `CONTRADICTED` / `UNVERIFIED` / `ABSTAINED`）、带符号数值变化、SI/中文/货币换算、主宾互换识别、`{{csv/json/kv}}` 数据绑定与 SHA-256 漂移检测、多摘要分歧审计、BibTeX/DOI 防伪。 |
| [editorial.py](writehub/craft/editorial.py) | 5 套人类编辑部剧本（Amazon PR/FAQ、McKinsey Ghost Deck、PM 范围锁、发前可控引爆、带否定语境保护的法务绿黄红）、反向防忽悠阅读、DF-QuAD 渐进论证数值传播、结构化敌意审稿人。 |
| [narrative.py](writehub/craft/narrative.py) | 黄金三章节奏审计、双语 Lorebook 跨章死亡/损毁连贯性检查、Novelcrafter 视角知识防火墙（POV Firewall）、两弧滚动大纲、Fountain 与 Final Draft（`.fdx`）互转。 |
| [voice_span.py](writehub/craft/voice_span.py) / [derive_views.py](writehub/craft/derive_views.py) | 作者声纹 Voice DNA 漂移检测、多代理并行 Span 冲突锁（`<!-- lock:start -->`）、防过度改写 Revision Guard、一源多视图衍生（X Thread / 小红书 / TL;DR / Release Notes）与零依赖 SVG 视觉卡。 |
| [redline_docx.py](writehub/craft/redline_docx.py) / [epub3.py](writehub/craft/epub3.py) | 零依赖原生 Word `.docx`（GB/T 9704 公文 / 学术 / 备忘录）含修订追踪（`w:ins` / `w:del` / `comments.xml`）与规范 EPUB 3 电子书编译。 |

## 快速开始

仅需 **Python 3.10+**，无需安装任何 pip 运行时依赖。

```bash
git clone https://github.com/mortal7520/write-hub.git
cd write-hub

# 1. 检查 28 个模块与本机已安装的外部开源引擎状态
python -m writehub.cli module doctor --json

# 2. 一键质检（Harper + Vale + AutoCorrect + rumdl + typos + 中文/行业合规）
python -m writehub.cli lint --file draft.md --domain technical_doc

# 3. 幂等润色（保留代码/公式/URL/PUA + 调用 AutoCorrect/typos/rumdl）
python -m writehub.cli polish --file draft.md --mode balanced

# 4. 出版编译（Typst PDF / Marp PPTX / Wenyan 微信 / Word 修订追踪 / EPUB 3）
python -m writehub.cli publish typst_pdf --file draft.md --out draft.pdf
python -m writehub.cli publish redline_docx --file draft.md --revised revised.md --out redline.docx

# 5. 启动本地写作工作台（Draft 静默 / Spar 切磋 / Polish 出版三模式）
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

<details>
<summary><strong>12 个 MCP 工具与核心 CLI 动词一览</strong></summary>

- **MCP 工具**：`wh_lint`、`wh_polish`、`wh_audit`、`wh_fact`、`wh_editorial`、`wh_narrative`、`wh_capture`、`wh_kb`、`wh_publish`、`wh_draftbox`、`wh_gpu`、`wh_admin`
- **CLI 命令**：`lint`、`polish`、`audit`、`fact`、`editorial`、`narrative`、`capture`、`kb`、`publish`、`draftbox`、`gpu`、`module`、`serve`、`mcp`、`lsp`、`hud`、`hook`、`arch-audit`、`sanitize`、`eval`、`bench`、`manuscript`

</details>

## 工程门禁与质量验证

每次提交均在 **Ubuntu 与 Windows** 的 **Python 3.10 / 3.12** 矩阵上运行全套门禁：

```bash
python -m writehub.cli arch-audit --strict --json   # 单文件<=400行、全仓<1万行、纯标准库AST、零循环、UI安全
python -m writehub.cli module verify --json         # 28/28 声明式模块完整性与 SHA-256 指纹
python -m writehub.cli eval --strict --json         # 1.0000 平均 F1、0.00 正式文体误报、100% 不变量与幂等
python -m writehub.cli sanitize . --strict --json   # 零私密路径、零密钥、零受限协议、零中点符
python -m unittest discover -s tests -p "test_*.py" -v
```

- **本地安全加固（`127.0.0.1:5292`）**：强制校验环回 `Host`、`Origin`、`Sec-Fetch-Site` 与 `application/json` 防 CSRF，禁止 HTTP 接口越界读写本地路径，并防护 Windows `.cmd` 命令注入；详见 [SECURITY.md](SECURITY.md)。
- **重构前归档**：v1-v6 历史版本完整保留在不可变标签 [`archive/v6-monolith`](https://github.com/mortal7520/write-hub/tree/archive/v6-monolith)。

## 许可证

MIT，详见 [LICENSE](LICENSE)。
