<p align="center">
  <img src="https://cdn.jsdelivr.net/gh/ZlHou/doc-link-hygiene@main/skills/doc-link-hygiene/assets/icon-readme.png" alt="doc-link-hygiene icon" width="128" height="128" />
</p>

<p align="center">
  中文 | <a href="README.en.md">English</a>
</p>

<h1 align="center">文档一致性与死链体检（Doc Link Hygiene v1.0.1）</h1>

<p align="center">
  <a href="https://www.npmjs.com/package/doc-link-hygiene"><img src="https://img.shields.io/npm/v/doc-link-hygiene?style=flat-square&color=0969da" alt="npm version" height="20" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0969da?style=flat-square" alt="license" height="20" /></a>
  <a href="https://github.com/ZlHou/doc-link-hygiene/commits/main"><img src="https://img.shields.io/github/last-commit/ZlHou/doc-link-hygiene?style=flat-square&color=8250df" alt="last commit" height="20" /></a>
  <br />
  <img src="https://img.shields.io/badge/dependencies-0-1a7f37?style=flat-square" alt="zero dependencies" height="20" />
  <img src="https://img.shields.io/badge/DSH-58%2F58%20versions-0969da?style=flat-square" alt="DSH compatibility" height="20" />
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-57606a?style=flat-square" alt="supported platforms" height="20" />
  <a href="https://dsh-plugin.org/plugins/zlhou/doc-link-hygiene"><img src="https://dsh-plugin.org/badges/listed.svg" alt="Listed on dsh-plugin.org" height="20" /></a>
</p>

零依赖、文件系统优先的**只读文档一致性与死链体检**插件 / Agent Skill（有无 Git 均可运行）。自动拦截跨清单版本号漂移、本地相对路径与锚点死链、图片缺失与体积超限（含 DSH `256 KiB` icon 限制）、双语 README 不同步及常见 Markdown 格式陷阱。

**同时兼容**：DeepSeek Harness (**DSH**)、**OpenClaw**、**Claude Code**、**Codex**、**Antigravity (`agy`)**、**OpenCode**。

## Trust Signals（安装、权限与可信信息）

| 维度 | 说明 |
| --- | --- |
| **安装命令（Install）** | DSH：`dsh plugin add doc-link-hygiene`（指定 profile：`dsh plugin --profile web add doc-link-hygiene`）<br>OpenClaw：`openclaw plugins install npm:doc-link-hygiene` |
| **支持 Profile（Supported Profiles）** | 支持任意挂载 `ctx.skills` 服务的 DSH profile（如 `web`、`headless`、`default` / 自定义 profile）；仅注入本技能，不影响其他插件 |
| **许可证（License）** | [MIT](LICENSE) |
| **安全与依赖** | **0 运行时依赖**、无安装期构建脚本、无压缩/混淆代码 |
| **权限边界（Permissions）** | - DSH / OpenClaw 插件运行时：**无文件读取/写入、无网络请求、无子进程调用、无环境变量读取**，仅注册静态技能说明<br>- 校验脚本 [check_doc_links.py](skills/doc-link-hygiene/scripts/check_doc_links.py)：默认**离线只读**，仅在显式调用时扫描文档与清单；只有传入 `--check-external` 时才会发起外链 HTTP 探测 |
| **界面截图（Screenshots）** | 本插件为无界面（headless）Skill / 规则插件，不注入自定义 Web UI 面板（顶部图标即插件商店图标，37 KiB ≤ 256 KiB） |
| **兼容性说明（Compatibility）** | - DSH：已测试 **58 个版本**（最高 `0.4.1-alpha.1`），**58 / 58 完全通过**（已忽略 4 个存在上游缺陷的历史预发布版：`0.0.1-rc.1`、`0.0.1-rc.2`、`0.1.6-alpha.1`、`0.2.3-alpha.1`，均已在后续版本修复）<br>- OpenClaw：提供原生 `openclaw.plugin.json` 与 `lib/openclaw.js`（`skills: ["./skills"]`）<br>- 校验脚本：兼容 Windows / Linux / macOS，纯标准库 Python |

## 安装方式

### 方式一：通过 Agent 对话安装（推荐）

直接对你的 AI Agent（DSH、OpenClaw、Claude Code、Codex、Antigravity、OpenCode 等）发送以下指令即可自动完成安装：

```text
请帮我安装 doc-link-hygiene 插件（https://github.com/ZlHou/doc-link-hygiene），如果当前环境支持 DSH 插件请优先使用 dsh plugin add doc-link-hygiene；如果是 OpenClaw 请使用 openclaw plugins install npm:doc-link-hygiene；否则将其作为 Skill 安装到当前项目的 .agents/skills/ 目录。
```

### 方式二：通过 npm / CLI 安装

```bash
# DSH 插件安装（推荐）
dsh plugin add doc-link-hygiene
# 或指定 profile
dsh plugin --profile web add doc-link-hygiene

# OpenClaw 原生插件安装
openclaw plugins install npm:doc-link-hygiene

# 直接通过 npm 下载包
npm install doc-link-hygiene
```

> DSH 用户也可在 **Plugins → Add plugin** 中直接搜索/填入 `doc-link-hygiene` 或本仓库地址。

## 校验脚本用法（兼容 Windows / Linux / macOS）

> 注意：`--scan`、`--worktree`、`--staged`、`--check-file` 四个模式**互相排斥**，每次只传一个。

```bash
# 全量扫描当前目录（离线、只读、有无 Git 均可）
python3 skills/doc-link-hygiene/scripts/check_doc_links.py

# 输出结构化 JSON 报告
python3 skills/doc-link-hygiene/scripts/check_doc_links.py --scan path/to/project --json

# 工作区增量检查（无 Git 自动回退全量扫描）
python3 skills/doc-link-hygiene/scripts/check_doc_links.py --worktree

# Git pre-commit 钩子（仅检查暂存文件）
python3 skills/doc-link-hygiene/scripts/check_doc_links.py --staged

# 单文件快速校验（适用于 PostToolUse Hook）
python3 skills/doc-link-hygiene/scripts/check_doc_links.py --check-file README.md
```

### 规则级别与严格选项

- **默认阻断（`error`，exit 1）**：`version-drift`、`broken-local-link`、`broken-image`、`icon-too-large`、`unclosed-code-fence`。
- **默认提示（`warning`，exit 0）**：`readme-version-drift`、`broken-anchor`、`link-backslash`、`image-too-large`、`image-relative-path`、`bilingual-missing-switcher`、`bilingual-link-drift`、`bilingual-version-drift`、`bilingual-section-count`、`table-column-mismatch`、`bare-angle-placeholder`、`broken-external-link`（仅 `--check-external`）。
- **`--strict-bilingual`**：将双语 README 同步类规则升为 `error`。
- **`--strict-all`**：将全部 `warning` 升为 `error`。

退出码：`0` 通过（或仅 warning）、`1` 存在阻断性 error、`2` 路径不存在或参数错误。

## DSH 兼容性说明

| DSH 版本 | DSH `engines.node` | 状态 |
| --- | --- | --- |
| `0.2.3-alpha.4` | `^24.22.3 \|\| >=26.13.1` | pass |
| `0.3.0-rc.4` | `^24.22.3 \|\| >=26.13.1` | pass |
| `0.4.0-alpha.3` (`alpha`) | `^24.22.3 \|\| >=26.13.1` | pass |
| `0.4.0-rc.1` (`latest` / `next`) | `^24.22.3 \|\| >=26.13.1` | pass |

## License

MIT

## DSH Plugin Listing

This project authorizes [DSH Plugin](https://dsh-plugin.org/) (`https://dsh-plugin.org/`) to list this repository and display its plugin information.

本项目授权 [DSH Plugin](https://dsh-plugin.org/) 收录本仓库并展示插件信息。
