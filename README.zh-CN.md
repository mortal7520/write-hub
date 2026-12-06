# WriteHub v7.0（中文说明）

一个极简、零运行时依赖的 Python 写作编排薄壳（全仓代码 `< 10,000` 行，单文件严格 `<= 400` 行，`dependencies = []`），直接串联 **MIT / Apache-2.0 顶级开源写作引擎**，并只为上游开源覆盖不到的场景保留高密度差异化内核。

## 直接调用的真开源引擎（不重复造轮子）
- **英文语法 / 拼写 / 原生 LSP**：`Automattic/harper`（`harper-cli` + `harper-ls`，Rust，Apache-2.0）
- **AST 限域专业文风检查**：`errata-ai/vale`（Go，MIT，按领域动态切换 `Google` / `write-good` / `proselint` / `alex` + 自定义 `WriteHub` 词表）
- **中英文混排与标点规范**：`huacnlee/autocorrect`（Rust，MIT，AST 级保护代码块与 Obsidian 语法）
- **Markdown 结构检查与自动格式化**：`rvben/rumdl`（Rust，MIT，60+ 规则 + `fmt` 自动修复）
- **代码与正文拼写纠错**：`crate-ci/typos`（Rust，MIT/Apache-2.0，零误报高速纠错）
- **出版级 PDF / SVG 排版**：`typst/typst`（Rust，Apache-2.0，4 套模板 + 中文防豆腐块字体栈 + 原生 BibTeX）
- **Markdown 幻灯片（PPTX / HTML / PDF / 讲者备注 / PNG）**：`marp-team/marp-cli`（MIT）
- **微信公众号排版与草稿箱**：`caol64/wenyan-cli`（Apache-2.0，8 套主题 + 草稿箱发布）+ 原生 Win32 `CF_HTML`
- **好莱坞标准 Fountain 剧本 PDF**：`ifrost/afterwriting-labs`（MIT）
- **文档采集与本机 GPU**：`microsoft/markitdown`、`defuddle`、`llama.cpp` Vulkan（`llama-server` / `llama-perplexity`）、`yt-dlp`、`ffmpeg`

## 自研差异化内核（`writehub/craft/`）
只做开源生态没有、或受限许可证（如 Pandoc）不能打包的真硬核能力：
1. **中文与行业合规（`cn_lint.py`、`cn_polish.py`）**：源码精确行号映射、PUA 安全且严格幂等的中文润色、纯英文段自动跳过、4 层纯文本词典、可编辑 CIPHER 差分学习规则、6 信号 AIGC 防误杀审计、原创过程证明 ZIP。
2. **事实与引文核验（`fact_verify.py`、`cite_check.py`）**：5 态原子声明核验（`SUPPORTED` / `PARTIALLY_SUPPORTED` / `CONTRADICTED` / `UNVERIFIED` / `ABSTAINED`）、带符号数值变化、SI/中文/货币单位换算、主宾互换识别、`{{csv/json/kv}}` 数据绑定活文档与 SHA-256 漂移检查、多摘要分歧审计、BibTeX/DOI 防伪。
3. **编辑部剧本与论证（`editorial.py`）**：5 套人类编辑部剧本（Amazon PR/FAQ、McKinsey Ghost Deck、PM 范围锁、发前可控引爆、带否定语境保护的法务绿黄红）、反向防忽悠阅读、DF-QuAD 渐进论证数值传播、敌意审稿人。
4. **长篇叙事与剧本（`narrative.py`）**：黄金三章节奏审计、双语 Lorebook 跨章死亡/损毁连贯性检查、Novelcrafter 视角知识防火墙（POV Firewall）、两弧滚动大纲、Fountain 与 Final Draft `.fdx` 互转。
5. **零依赖原生出版（`redline_docx.py`、`epub3.py`）**：原生 Word `.docx`（GB/T 9704 公文 / 学术 / 备忘录）含修订追踪（`w:ins` / `w:del` / `comments.xml`）与规范 EPUB 3。

## 极简 4 目录结构（26 个 Python 文件）
- `writehub/core/`：`manifest.py`、`doc.py`、`store.py`、`sanitize.py`、`arch_audit.py`、`profiles.py`
- `writehub/engines/`：`registry.py`、`lint_oss.py`、`publish_oss.py`、`draftbox.py`、`capture_oss.py`、`kb.py`、`media_gpu.py`
- `writehub/craft/`：`cn_lint.py`、`cn_polish.py`、`fact_verify.py`、`cite_check.py`、`editorial.py`、`narrative.py`、`redline_docx.py`、`epub3.py`
- `writehub/app/`：`service.py`、`cli.py`、`http_server.py`（`:5292`）、`mcp_server.py`（12 个紧凑 MCP 工具）、`hooks.py`

## 常用命令
```bash
python -m writehub.cli module doctor --json
python -m writehub.cli lint --file draft.md --domain technical_doc
python -m writehub.cli publish typst_pdf --file draft.md --out draft.pdf
python -m writehub.cli serve --host 127.0.0.1 --port 5292
```
