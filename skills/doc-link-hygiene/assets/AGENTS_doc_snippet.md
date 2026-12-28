## 文档一致性与死链规范（Doc Link Hygiene）

- 移动、重命名或删除文件/目录后，必须同步更新相关 Markdown 中的相对链接与图片路径。
- 升级版本号时，必须同步 `package.json`、`.claude-plugin/plugin.json`、`README.md`、`README.en.md` 等清单与标题版本。
- 若仓库同时维护 `README.md` 与 `README.en.md`，保持顶部互跳语言切换链接、外链集合、安装命令与章节结构一致。
- `package.json#icon` 指向的本地图标不得超过 `256 KiB`；README 图片优先使用轻量 PNG 与绝对/CDN URL。
- 表格中的字面竖线必须转义为 `\|`，非 HTML 占位符（如 `<token>`、`<path>`）请用反引号包裹。
- 提交或发版前运行 `python3 skills/doc-link-hygiene/scripts/check_doc_links.py --scan . --strict-all`（确认退出码 `0`）。
