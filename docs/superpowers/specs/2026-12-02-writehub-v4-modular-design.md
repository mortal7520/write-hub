# WriteHub v4.0 可拆卸模块化与高可审计工程架构设计规格书

> [!IMPORTANT]
> **状态**：Approved Design Specification (2026-12-02)
> **目标路径**：公开源码仓 `<write-hub-repo>` 与隔离运行时 `$WRITEHUB_HOME`（`:5292`）。

| 维度 | 核心架构目标 | 验收红线 |
| --- | --- | --- |
| 模块化 | 微内核 + 五大物理插槽目录 | 删任意可选模块 0 崩溃 |
| 治理门禁 | `arch-audit` + `eval` + `profile` + `review-pack` + `migrations` | 零跨槽私调、零无基准退化 |
| 零依赖与纯净度 | Python >= 3.10 标准库 (`dependencies = []`), Private Use Area (`PUA`) 掩码, Directed Acyclic Graph (`DAG`) 边界, Python Enhancement Proposal (`PEP`) 562 兼容桥 | `sanitize . --strict` 0 告警 |

---

## 1. 意图与设计初衷（Intent & The Why）

WriteHub v3.0 拥有极速单进程确定性底座与 PUA 结构掩码能力，但受制于人为设定的 `size_half_passed`（半体积字节锁），将 37 个业务模块压缩焊死进单个二进制归档 `writehub/plugins.pyz`（1 空格缩进混淆、全仓 23 个规则包削减至仅 76 条规则），不仅限制了语义核查、引文防伪与成品交付深度，更造成 `git diff` 黑盒化、单模块无法物理拆卸、升级优化缺乏定量回归标尺。

WriteHub v4.0 完全对齐 `CollabHub` 与 `WebSearchCrawl` 的工程范式，围绕三大核心原则重建：
1. **100% 物理模块化与可拆卸（Delete-Safe & Hot-Pluggable）**：微内核与五大插槽（规则包、专家插件、交付渲染器、外部侧车适配器、交互协议面）物理隔离；删掉任意非内核文件或拔掉外部服务 0 报错运行，插上即自动点亮对应 10x 战力。
2. **原生级易审计、易 Review（Auditability & Reviewability）**：源码 100% 恢复标准 4 空格 PEP 8 可读树、单文件行数受控、内置零依赖 AST 模块依赖边界强门禁（复刻 `tach` / `import-linter` 架构契约），每条审计发现自带完整溯源回执，支持一键生成 SHA-256 签名「金鱼盲审包（Review Pack）」。
3. **全周期易检查、易热升级、易定量优化（Inspect, Upgrade & Optimize Ready）**：内置 6 套离线定量黄金评测集（Precision / Recall / F1 / FPR / P99 延迟差分门禁）、模块与单规则微秒级火焰剖析器（含死规则与高频误伤雷达），以及自动原子备份的 SQLite 版本迁移与一键回滚。

---

## 2. 目标、非目标与反目标（Goals, Non-Goals & Anti-Goals）

### 2.1 核心目标（Goals）
1. **单一声明式注册表 `modules.json`、单向依赖反向推导与六层物理拆分**：在仓库根目录建立声明式清单 `modules.json`（统一注册全部业务插件、渲染器与 8 个外部能力插槽 `capability_slots`；仅在模块侧单向声明 `uses_slots`，由 `kernel/module_bus.py` 自动反向推导每个插槽的爆炸半径 `used_by`，杜绝双表分裂；每个模块完整声明 `required_paths`、`contracts: {inputs, outputs, owned_tables, read_grants}`、`verify_cmd`、`upgrade_policy: {verify_cmd, rollback_cmd}`、`upstream: {name, version, license}`、量化 `kill_switch`，并用 `tombstones` 永久封禁已退役的 `writehub/plugins.pyz` 与 `size_half_passed` 字节压缩锁防止死灰复燃），重构为 `kernel/`、`packs/`、`plugins/`、`renderers/`、`adapters/`、`surfaces/` 清晰目录树。
2. **四态契约机（拔掉不报错、缺件必抓包）与 Spec/Status 严格读写分离**：支持一键 `wh module list | status | verify [id] | enable <id> | disable <id> | swap <slot> <provider>` 以及环境变量覆盖（`WRITEHUB_DISABLE_MODULES`、`WRITEHUB_SLOT_<SLOT>`）与私有覆盖文件 `$WRITEHUB_HOME/local/modules-override.json`，**运行时绝不回写改动受 Git 追踪的 `modules.json`**；四态契约机在禁用时自动标为 `DETACHED` / `SKIPPED` 且零误报红灯，在启用但缺失 `required_paths` 时精准报 `BROKEN` 抓出缺失项；实时健康回执（含 `generation == observed_generation`、SHA-256 指纹与 Conditions）与追加式哈希链变更账本（`modules-changelog.jsonl`）独立落盘至 `$WRITEHUB_HOME/data/status/`。
3. **五大工程治理支柱**：内置 `wh arch-audit`（AST 依赖边界、`<= 400` 行单文件上限、零裸 `except`、`modules.json` 清单完整性、`tombstones` 复活拦截与 SQLite `set_authorizer` 表归属校验）、`wh eval`（黄金评测与对抗安全套件）、`wh profile`（微秒级模块/规则剖析器与 Kill-Switch 监控）、`wh review-pack`（跨模型家族无偏见审查包）与 `wh upgrade-check`（SQLite 原子备份迁移回滚 + 全端配置漂移巡检）。
4. **12 项 10x 能力插槽化落地**：统一中英数分词与 PMI 抽词、600+ 预编译分层规则库、五元组极性/算术/语义二代事实图谱、`zlib` 信息增益与 PARL 自校验动态标尺、PUA 保险丝下三遍结构重写、五源引文防伪与撤稿门禁、WebSearchCrawl 全文 Claim-Pack 深研、CIPHER 语境 $k$-NN 与 GEPA 演化、审稿隔离单入口编排与跨族双盲竞技场、纯标准库 `.docx` / 3:4 SVG / 可选 `typst` PDF 交付器、Web Studio 双层内联热力画布，以及实盘门禁钩子与 `wh bootstrap` 历史语料自举。
5. **100% 向后兼容契约**：`pyproject.toml` 严格维持 `dependencies = []`；通过顶层懒加载兼容桥保证既有 `import writehub.<mod>`、36 个旧 CLI 子命令与 29 个旧 MCP 工具协议 100% 不断链。

### 2.2 非目标（Non-Goals）
- 不在 WriteHub 内存储任何云端大模型 API Key 或商业账户凭据（严格遵循工作区权威桥接原则）；外部计算仅走本机回环侧车或有状态交接协议。
- 默认离线操作（`wh lint`、`wh audit`、`wh polish`）绝不主动发起公网请求；公网引文查验与本机侧车仅在显式参数（如 `--verify-online`、`--live`、`--tier local|agent`）开启时触发。

### 2.3 反目标（Anti-Goals — 触碰即验收失败）
- **严禁假可拆卸或污染 `modules.json`**：物理删除或禁用任意可选模块/插槽，若导致核心命令崩溃或在健康检查/Linter/评测中误报红灯，视为失败；运行时将动态健康状态或时间戳写回 `modules.json` 污染 Git Diff，视为失败。
- **严禁巨石混淆文件**：所有 `.py` 文件统一采用标准 4 空格缩进、公开接口类型注解与职责 docstring；模块化单文件严格控制在 **`<= 400` 行**以内（大型组件拆分为同目录子包 `<id>/`），禁止裸 `except:` 或静默 `except Exception: pass`。
- **严禁无基准退化与隐私/协议污染**：任何升级不得导致 `wh eval` 黄金集出现未授权 F1 下降或 FPR 飙升；公开仓严禁混入个人路径、私有 IP、密钥、GPL/AGPL/LGPL/SSPL 代码或任何 Unicode 中圆点（`U+00B7` / `U+30FB`）。

---

## 3. 备选架构方案与选型记录（Approaches Considered）

1. **方案 A（用户已选定）：单仓微内核 + 五大物理插槽目录 + 级联降级侧车适配器**
   - 物理拆分为独立插槽目录，单模块自包含 `MODULE_MANIFEST`，支持文件级物理删除拆卸与 `modules.json` 软开关双控，配备 AST 架构门禁。与 `WebSearchCrawl` 及 `CollabHub` 架构同构。
2. **方案 B（已排除）：Core + 多独立 Python Namespace 子包**
   - 拆分为多个独立安装子包，因显著增加本地免安装 `PYTHONPATH` 调试与多端同步复杂度而排除。
3. **方案 C（已排除）：保留单文件 `plugins.pyz` + 配置文件软开关**
   - 属于逻辑屏蔽而非物理可拆卸，源码仍锁在二进制包中，不利于 Git PR Review 与 AST 静态审计。

---

## 4. 关键边界收口规范（Builder Check Resolved Contracts）

1. **原子拆卸粒度与 `<= 400` 行上限协同规则**：
   - 每个可拆卸单元统一在根级 `modules.json` 声明，对应插槽目录下的顶层条目：单文件 `<slot>/<id>.py` 或目录子包 `<slot>/<id>/__init__.py`（展开超过 400 行时在子包内拆分私有模块 `from ._sub import ...`）。
   - `arch_linter.py` 强制校验每个模块化文件 `<= 400` 行，允许同一子包内部相对导入，严禁任何跨插件、跨渲染器、跨适配器的横向导入（包括动态 `importlib.import_module` 字面量），也严禁 `kernel/` 导入任何上层目录。物理删除 `<slot>/<id>.py` 或整个 `<slot>/<id>/` 文件夹即为完整卸载，健康探针记为 `DETACHED`（非红灯报错）。
   - 跨媒介共享中间表示置于 `kernel/transcreate_ir.py`，使 `renderers/*` 下所有渲染器 100% 彼此零依赖。

2. **100% 零云端凭据执行模型（`--tier local|agent` 与 `wh evolve` 边界）**：
   - **`--tier deterministic`（默认）**：纯 `kernel/` 150+ 句式算子与五元组算术核查，`<2ms` 完成。
   - **`--tier local`**：通过 `adapters/wsc_bridge.py` 按需连接本机 `WebSearchCrawl` 现成运行的 **Vulkan `llama.cpp` 侧车（`NuExtract-2.0-2B` GBNF 结构化分类抽取与 `Qwen3-Reranker-0.6B`）** 执行本地语义蕴含（NLI）判别与句法改写。
   - **`--tier agent`**：采用有状态 PUA 检查点交接协议（`prepare -> commit`）。`prepare` 将草稿锁定为带 SHA-8 指纹的 PUA 掩码文本并由 `ObjectionIsolator` 生成无污染正向手术单，存入 `store.py` 返回 `checkpoint_id`；`commit` 接收改后文本，强制校验 PUA SHA-256 不变量后还原落盘，篡改即回滚。
   - **`wh evolve` 写入边界**：演化产出的个人偏好权重与增强蓝图严格只写入私有目录 `$WRITEHUB_HOME/local/evolved/` 与本地 SQLite，绝不自动篡改公开仓 `packs/*.json` 或污染 `evals/fixtures/`。

3. **模块拔除时的 CLI / MCP 契约稳定性与工具暴露矩阵**：
   - **静态 Schema + 结构化降级回执**：CLI 子命令与 MCP `tools/list` 保持稳定 Schema；若背后可选模块被物理删除或禁用，单调该工具返回 `{"ok": false, "status": "module_detached", "module_id": "...", "fallback_hint": "..."}`（聚合 `audit`/`derive` 自动静默跳过并在 `module_receipts` 标注）。
   - **克制的 MCP Token 占用**：新增治理维护命令（`arch-audit`、`eval`、`profile`、`review-pack`、`upgrade-check`、`bootstrap`、`evolve`）暴露于 CLI 与 `:5292` HTTP API；MCP 侧仅新增 `writehub_pipeline`（`core`）、`writehub_cite_check`（`studio`）、`writehub_modules`（`full`），总计 32 个 MCP 工具（`13 / 23 / 32`）。

4. **Windows 实盘钩子延迟口径**：
   - `<2ms` 指 `:5292` 守护进程内 `/api/hook` 与进程内 `run_hook()` 的核心审计耗时；`surfaces/hooks.py` 作为客户端入口采用零业务模块顶层导入的标准库回环转发器，保持全仓 100% 纯 Python 免编译。
