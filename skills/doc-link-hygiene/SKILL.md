---
name: doc-link-hygiene
description: 文档一致性与死链体检（Doc Link Hygiene）：零依赖、文件系统优先的只读文档体检规范，检测跨清单版本号漂移、本地相对路径与标题锚点死链、图片缺失与体积超限（含 DSH 256 KiB icon 限制）、双语 README 不同步及 Markdown 格式陷阱，兼容 DSH、OpenClaw、Claude Code、Codex、Antigravity (agy) 与 OpenCode。
metadata:
  version: "1.0.1"
---

# 文档一致性与死链体检（Doc Link Hygiene v1.0.1）

在 AI 辅助开发、文档更新、文件迁移与版本发布全过程中，**默认只读、离线优先、零依赖**地守护文档与清单一致性，防止“改了代码/版本号/路径，忘了同步文档与链接”。

## 三道监督门（工作期间强制执行）

### 1. 写前 / 改前检查
- 修改文件名或移动目录前，先确认哪些 `README*.md`、`docs/**/*.md` 引用了该路径。
- 升级版本号前，列出仓库全部清单（`package.json`、`.claude-plugin/plugin.json`、`pyproject.toml`、`Cargo.toml`、`README.md`、`README.en.md`），保证同步更新。
- 新增 README 图片时优先使用 **≤ 256 KiB 的轻量 PNG**（如 256×256），并使用 CDN / 绝对 URL，避免 npmjs.com 或第三方平台裂图。

### 2. 改后即时校验（Post-Edit Check）
每次修改 Markdown 文档或清单文件后，运行：
```bash
python3 skills/doc-link-hygiene/scripts/check_doc_links.py --worktree
```
单文件快速检查（适用于 `PostToolUse` Hook）：
```bash
python3 skills/doc-link-hygiene/scripts/check_doc_links.py --check-file README.md
```

### 3. 发版 / 汇报完成前出口门（Exit Gate）
在提交、打 tag 或汇报完成前运行：
```bash
python3 skills/doc-link-hygiene/scripts/check_doc_links.py --scan . --json
```
确认退出码为 `0`（无 `error`）。需要更严格检查时加 `--strict-bilingual` 或 `--strict-all`。

## 规则级别清单

- **默认阻断（`error`，exit 1）**：`version-drift`、`broken-local-link`、`broken-image`、`icon-too-large`（`package.json#icon` > 256 KiB）、`unclosed-code-fence`。
- **默认提示（`warning`，exit 0）**：`readme-version-drift`、`broken-anchor`、`link-backslash`、`image-too-large`（默认 > 512 KiB）、`image-relative-path`、`bilingual-missing-switcher`、`bilingual-link-drift`、`bilingual-version-drift`、`bilingual-section-count`、`table-column-mismatch`、`bare-angle-placeholder`、`broken-external-link`（仅 `--check-external`）。

## 运行模式（互斥）

- 全量扫描：`python3 skills/doc-link-hygiene/scripts/check_doc_links.py [--scan DIR] [--json]`
- 工作区增量：`python3 skills/doc-link-hygiene/scripts/check_doc_links.py --worktree [--json]`
- Git `pre-commit`：`python3 skills/doc-link-hygiene/scripts/check_doc_links.py --staged [--json]`
- 单文件检查：`python3 skills/doc-link-hygiene/scripts/check_doc_links.py --check-file <path> [--json]`

常用选项：`--strict-bilingual`、`--strict-all`、`--check-external`（显式联网探测外链）、`--max-image-kb N`。
退出码：`0` 通过（或仅 warning）、`1` 存在阻断性 error、`2` 路径或参数错误。
