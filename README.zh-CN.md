<div align="center">

# WriteHub

**独立的零第三方依赖全局写作、文案与内容工程终端（`CLI + Web Studio + ANSI TUI + MCP + A2A + HTTP :5292`）。**

[![Zero Runtime Dependencies](https://img.shields.io/badge/python-%3E%3D3.10_stdlib_only-2e6b4e?style=flat)](./pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-b85a3a?style=flat)](./LICENSE)
[![Interactive Web Studio](https://img.shields.io/badge/studio-live_demo-181715?style=flat)](https://mortal7520.github.io/write-hub/)

[**English**](./README.md) | [简体中文](./README.zh-CN.md) | [**架构设计**](./ARCHITECTURE.md) | [**工程规范**](./SPEC.md) | [**视觉规范**](./DESIGN.md)

</div>

---

## 为什么做 WriteHub

大多数 AI 写作工具常出现两个极端：要么用一段松散提示词把技术报告、商业卖货文案、日常邮件都洗成千篇一律的客服助手腔；要么在“润色去味”时悄悄改掉性能数字、价格或文件清单，凭空编造未验证结论。

WriteHub 将全品类的写字与文案工作收敛为一个仅靠 **Python >= 3.10 标准库** 驱动的 **6 阶段确定性写作终端**（零运行时第三方依赖）：

1. **12 域正交路由与文风防火墙** - 严密隔离男频长篇、女频文学慢烧、9:16 竖屏漫剧、公众号长文、小红书 3:4 卡片、短视频口播、闲鱼/二手实卖文案、海外英文落地页、技术与漏洞报告、正式公文、`everyday_writing`（日常邮件/消息/写字）与 `open_source_launch`（双语 GitHub README/发版宣发），杜绝体裁互串。
2. **写前蓝图编译器 (`writehub brief`)** - 在落笔前自动做 Situation A/B/C 分诊，锁定段落节拍、字数与对白配比、一手证据账本及作者 `voice_dna` 声纹基线。
3. **7 大内置专家引擎 (`7/7` 纯标准库)** - 涵盖多语域定量文体计量 (`stylometry_v2`)、声纹提取与保护区防抹平 (`voice_dna`)、四视角盲审团与 Elo 盲排 (`editorial_council`)、广告法 17 类与谐音导流合规守卫 (`compliance_guard`)、Seven Sweeps 与口播 CPM 秒表 (`conversion_engine`)、并行修改区间互斥锁 (`span_lock`)、9:16 视听可拍性校验 (`script_bridge`)。
4. **事实锁与 `[NEED: ...]` 缺口阻断 (`EvidenceLedger`)** - 自动提取来源数据、版本、金额、日期与 URL，拦截篡改与夸大词汇，缺据不编造而是抛出精确 `[NEED: ...]` 补充指令。
5. **单母稿多端派生 (`deriver`)** - 一份母稿直接编译为微信 2026 编辑器兼容 HTML（`<section><p>` 避开短词加粗断行）、小红书 3:4 卡片、带读秒估算的口播台本及实卖清单。
6. **暖纸墨迹 4 工作区 Studio 与 CollabHub 双枢配合** - 独立监听 `127.0.0.1:5292`（同时支持 GitHub Pages 纯静态离线演示），并与同机 [CollabHub](https://github.com/mortal7520/collab-hub)（`127.0.0.1:5290`）通过 A2A 卡片、SEP-1865 MCP App 及 SHA-256 交接契约松耦合协同；私有路径与本地停损规则全数隔离在 `$WRITEHUB_HOME/local/`，发仓前经 `writehub sanitize` 自动脱敏把关。

---

## 30 秒快速上手

仅需 **Python >= 3.10**（无需执行任何第三方 `pip install`）。

```bash
git clone https://github.com/mortal7520/write-hub.git
cd write-hub

# 全面体检：查看 12 域、15 套规则包与 7 个专家模块挂载情况
python -m writehub.cli doctor --json

# 写前先编译结构蓝图与事实账本
python -m writehub.cli brief --prompt "写一份零依赖 Python CLI 工具的 GitHub 介绍" --evidence examples/sample_evidence.txt --json

# 联合证据账本跑六门统一审校
python -m writehub.cli audit examples/sample_brief.md --domain ecommerce_listing --evidence examples/sample_evidence.txt --json

# 一份母稿派生公众号 / 小红书 / 口播 / 商品清单
python -m writehub.cli derive examples/sample_brief.md --targets wechat,xhs,short_video,ecommerce --evidence examples/sample_evidence.txt --out out/demo

# 启动 4 工作区暖纸墨迹 Web Studio (http://127.0.0.1:5292)
python -m writehub.cli serve --port 5292

# 开源发布前脱敏扫描
python -m writehub.cli sanitize . --json
```

---

## 接口矩阵

| 入口 | 启动方式 | 能力说明 |
| --- | --- | --- |
| 命令行 (`write-hub` / `wh`) | `python -m writehub.cli <子命令>` | `doctor`, `domains`, `route`, `init`, `brief`, `lint`, `fact-lock`, `derive`, `audit`, `voice-dna`, `canon-check`, `sanitize`, `collab-status`, `tui`, `serve`, `mcp` |
| Web Studio 工作台 | `http://127.0.0.1:5292` | 写作与蓝图、六门审校、多端派生、声纹与双枢联动四工作区，支持浅纸/深墨主题、中英切换、`Ctrl+K` 与 `?demo=1` |
| Stdio 与 HTTP MCP | `write-hub mcp` / `POST /mcp` | JSON-RPC 2.0 暴露 12 项写作工具、`_format="toon"` 紧凑输出与 SEP-1865 UI 资源 (`ui://write-hub/studio.html`) |
| A2A 能力发现 | `GET /.well-known/agent-card.json` | 向工程协调器公开 WriteHub 能力描述 |

生成客户端 MCP 接入配置（默认仅干跑预览）：

```bash
python scripts/sync_clients.py
```

---

## 开源许可

[MIT](./LICENSE)
