<div align="center">

# WriteHub v2.0

**零第三方依赖、本地优先的全局自主写作、无损润色、偏好自进化与文案工程终端（`CLI + 六工作区 Web Studio + ANSI TUI + MCP + A2A + HTTP :5292 + Hooks/HUD`）。**

[![Zero Runtime Dependencies](https://img.shields.io/badge/python-%3E%3D3.10_stdlib_only-2e6b4e?style=flat)](./pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-b85a3a?style=flat)](./LICENSE)
[![Interactive Web Studio](https://img.shields.io/badge/studio-live_demo-181715?style=flat)](https://mortal7520.github.io/write-hub/)

[**English**](./README.md) | [简体中文](./README.zh-CN.md) | [**架构设计**](./ARCHITECTURE.md) | [**工程规范**](./SPEC.md) | [**视觉规范**](./DESIGN.md) | [**更新日志**](./CHANGELOG.md)

</div>

---

## 为什么升级到 WriteHub v2

大多数 AI 写作工具常出现两个极端：要么用一段松散提示词把技术报告、商业卖货文案、正式公文与日常写字都洗成千篇一律的客服助手腔；要么在“润色去味”时悄悄改坏 Markdown 代码块、URL、性能数字或表格结构。

WriteHub v2.0 将全品类的写字、日常沟通、长篇策划、去味润色、事实核验与商业文案收敛为一个仅靠 **Python >= 3.10 标准库** 驱动的 **7 阶段自主写作终端**（零运行时第三方依赖）：

1. **12 域正交路由、日常写字分诊与 24 个配方** - 严密隔离男频、女频、9:16 竖屏漫剧、公众号长文、小红书 3:4 卡片、短视频口播、实卖清单、海外英文 SaaS、技术报告、正式公文、`everyday_writing`（7 类收件人 x 多意图日常写字蓝图）与 `open_source_launch`（双语 GitHub README/发版宣发），内置 24 个工作流配方与 17 套声明式规则包。
2. **结构不变量无损润色器 (`wh polish`)** - 将 YAML Frontmatter、任意深度反引号/波浪号围栏代码块、行内代码、含括号 URL、Markdown 表格与标题锚点封存进 PUA 掩码槽位（`\uE000WH...`），支持 `subtle` / `balanced` / `full` / `voice-match` / `formal-safe` 5 种模式与排版规范化，并在恢复后执行逐字节哈希校验与自动回滚。
3. **11 大内置专家引擎 (`11/11` 纯标准库)** - 涵盖文体计量 v2（带 `arXiv:2608.27855` `edit_mode` 编辑增量对比）、声纹保护区 (`voice_dna`)、四视角盲审团 (`editorial_council`)、广告法与谐音合规守卫 (`compliance_guard`)、Seven Sweeps 与口播秒表 (`conversion_engine`)、修改锁 (`span_lock`)、9:16 视听可拍性校验 (`script_bridge`)、退化/思维链/防误伤检查 (`degeneration_guard`)、中文翻译腔与正式公文豁免守卫 (`translationese_guard`)、`PRELUDE`/`CIPHER` + `AnchorWheel` 差量学习引擎 (`preference_learner`) 与 Schwartz 五阶段/Bradley-Terry 盲排竞技场 (`copy_arena`)。
4. **原子级事实图谱与长篇 DAG 规划 (`wh claim-graph`, `wh plan-longform`)** - 基于 `SAFE`/`FActScore` 拆分原子声明并输出精准率/召回率/F1 与 `[NEED: ...]` 缺口锁；结合 `STORM` 多视角大纲与 `AgentWrite` 整数加和字数预算 DAG 生成长篇骨架（附 22 种网文子题材矩阵）。
5. **持续自进化与可控记忆谱系 (`SQLite WAL + FTS5/CJK-BM25`)** - 从真实修改前后 diff（`wh learn-diff`）或 AnchorWheel 记录抽取正负偏好，沿 `speculative -> observed -> verified` 演进，支持 `supersedes_slug` 谱系检索与 OTLP 元数据追踪 (`/api/traces/otlp`)。
6. **暖纸墨迹 6 工作区 Studio 与 CollabHub 双枢并行** - 作为独立守护服务监听 `127.0.0.1:5292`（支持 GitHub Pages 纯静态 `?demo=1` 演示），并与同机 [CollabHub](https://github.com/mortal7520/collab-hub)（`127.0.0.1:5290`）通过 A2A、`/llms.txt`、SEP-1865 MCP App 及 SHA-256 交接契约松耦合协作；私有路径与个人黑名单全部隔离在 `$WRITEHUB_HOME/local/`，发布前经 `wh sanitize --strict` 严格把关。

---

## 30 秒快速上手

仅需 **Python >= 3.10**（无需执行任何第三方 `pip install`）。

```bash
git clone https://github.com/mortal7520/write-hub.git
cd write-hub

# 全面体检：查看 12 域、17 套规则包、24 个配方与 11 个专家插件状态
python -m writehub.cli doctor --json

# 确定性无损润色 Markdown 文档（代码、链接、表格零损坏）
python -m writehub.cli polish examples/sample_brief.md --mode balanced --json

# 日常写字快速定调（邮件/群消息/汇报）或写前编译蓝图
python -m writehub.cli everyday --prompt "给合作方回一封确认周五接口联调时间的邮件" --recipient external --intent confirm --json
python -m writehub.cli brief --prompt "写一份零依赖 Python CLI 工具的 GitHub 介绍" --evidence examples/sample_evidence.txt --json

# 长篇 STORM+AgentWrite 规划，以及联合证据账本跑全门审校
python -m writehub.cli plan-longform --prompt "撰写系统架构复盘长文" --words 4000 --json
python -m writehub.cli audit examples/sample_brief.md --domain ecommerce_listing --evidence examples/sample_evidence.txt --json

# 启动 6 工作区暖纸墨迹 Web Studio (http://127.0.0.1:5292)
python -m writehub.cli serve --port 5292

# 开源发布前严格脱敏扫描
python -m writehub.cli sanitize . --strict --json
```

---

## 接口矩阵

| 入口 | 启动方式 | 能力说明 |
| --- | --- | --- |
| 命令行 (`write-hub` / `wh`) | `python -m writehub.cli <子命令>` | `doctor`, `domains`, `route`, `init`, `brief`, `polish`, `everyday`, `learn-diff`, `plan-longform`, `claim-graph`, `arena`, `recipes`, `memory`, `lint`, `fact-lock`, `derive`, `audit`, `voice-dna`, `canon-check`, `sanitize`, `collab-status`, `hook`, `hud`, `tui`, `serve`, `mcp` |
| Web Studio 工作台 | `http://127.0.0.1:5292` | 写作与蓝图、无损润色与自进化、审校与事实图谱、多端派生与文案竞技场、声纹记忆与双枢、24 个配方库共 6 大工作区；支持浅纸/深墨、中英切换、`Ctrl+K` 与 `?demo=1` |
| Stdio 与 HTTP MCP | `wh mcp --profile full` / `POST /mcp` | JSON-RPC 2.0 暴露 20 项写作工具（`core`=10, `studio`=16, `full`=20）、`_format="toon"` 紧凑编码与 SEP-1865 UI (`ui://write-hub/studio.html`) |
| 发现协议与遥测 | `GET /.well-known/agent-card.json`, `/llms.txt`, `/api/traces/otlp` | A2A v1.0 能力卡片、代理索引文档与 OTLP GenAI 元数据跨度导出 |

生成多端 MCP、技能、全局规则与生命周期钩子配置（默认干跑预览）：

```bash
python scripts/sync_clients.py
```

---

## 相关文档

- [架构设计](./ARCHITECTURE.md)
- [OpenSpec v2.0 工程规范](./SPEC.md)
- [视觉与交互规范](./DESIGN.md)
- [上游复用与边界](./docs/UPSTREAM-REUSE.md)
- [学术研究与开源吸收矩阵](./docs/RESEARCH-ABSORPTION-MATRIX.md)
- [版本变更日志](./CHANGELOG.md)

## 开源许可

[MIT](./LICENSE)
