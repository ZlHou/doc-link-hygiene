#!/usr/bin/env python3
"""Zero-dependency, read-only documentation consistency and dead-link checker.

Modes (mutually exclusive):
  --scan DIR           Scan repository/directory (default: current directory)
  --worktree           Check changed files in git worktree (falls back to --scan)
  --staged             Check staged files for git pre-commit hooks
  --check-file PATH    Check a single file relative to root (for PostToolUse hooks)

Exit codes:
  0  Pass (or warnings only)
  1  Blocking error(s) found
  2  Invalid path or CLI arguments
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path, PurePosixPath
from typing import Any

VERSION = "1.0.0"

SKIP_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    ".agent_tmp",
    ".agent_reports",
    "dist",
    "build",
    "coverage",
    ".next",
    ".nuxt",
    ".pytest_cache",
}

DOC_SUFFIXES = {".md", ".markdown", ".mdx"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico", ".bmp"}

ICON_MAX_BYTES = 256 * 1024  # DSH 0.4.0-alpha.1 metadata limit (256 KiB)
DEFAULT_MAX_IMAGE_KB = 512

BILINGUAL_RULES = {
    "bilingual-missing-switcher",
    "bilingual-link-drift",
    "bilingual-version-drift",
    "bilingual-section-count",
}

ALLOWED_HTML_TAGS = {
    "a",
    "abbr",
    "b",
    "blockquote",
    "br",
    "code",
    "del",
    "details",
    "div",
    "em",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "hr",
    "i",
    "img",
    "ins",
    "kbd",
    "li",
    "mark",
    "ol",
    "p",
    "picture",
    "pre",
    "s",
    "small",
    "source",
    "span",
    "strong",
    "sub",
    "summary",
    "sup",
    "table",
    "tbody",
    "td",
    "th",
    "thead",
    "tr",
    "u",
    "ul",
    "var",
}

FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
HEADING_RE = re.compile(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
HTML_HEADING_RE = re.compile(r"<h([1-6])\b[^>]*>(.*?)</h\1>", re.IGNORECASE)
MD_LINK_RE = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)")
HTML_IMG_RE = re.compile(r"<img\b[^>]*\bsrc\s*=\s*[\"']([^\"']+)[\"']", re.IGNORECASE)
HTML_A_RE = re.compile(r"<a\b[^>]*\bhref\s*=\s*[\"']([^\"']+)[\"']", re.IGNORECASE)
INLINE_CODE_RE = re.compile(r"`[^`]*`")
BARE_ANGLE_RE = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9_-]*)(?:\s[^>]*)?>")
VERSION_TAG_RE = re.compile(r"\bv(\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)\b")
URL_IN_TEXT_RE = re.compile(r"https?://[^\s)>\"'`\]]+")
TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-{3,}:?\s*\|)+\s*:?-{3,}:?\s*\|?\s*$")
EXTERNAL_SCHEME_RE = re.compile(r"^(?:https?|mailto|tel|data|javascript|file|conversation):", re.IGNORECASE)


def _normalize_rel_path(rel_path: str) -> str:
    """Remove leading ./ and / without stripping dots from dotfiles like .gitignore."""
    normalized = rel_path.replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized.lstrip("/")


def _slugify_heading(text: str) -> str:
    """Approximate GitHub-style heading anchor slugification (supports CJK)."""
    cleaned = re.sub(r"<[^>]+>", "", text)
    cleaned = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", cleaned)
    cleaned = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", cleaned)
    cleaned = cleaned.replace("`", "").strip().lower()
    out_chars: list[str] = []
    for ch in cleaned:
        if ch.isalnum() or ch in (" ", "-", "_") or "\u4e00" <= ch <= "\u9fff":
            out_chars.append(ch)
    slug = "".join(out_chars).strip()
    slug = re.sub(r"\s+", "-", slug)
    return slug


def _strip_inline_code(line: str) -> str:
    return INLINE_CODE_RE.sub("", line)


def _split_table_cells(line: str) -> list[str]:
    """Split a Markdown table row into cells while respecting escaped pipes (\\|)."""
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith("\\|"):
        stripped = stripped[:-1]
    cells: list[str] = []
    current: list[str] = []
    escaped = False
    for ch in stripped:
        if escaped:
            current.append(ch)
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            current.append(ch)
            continue
        if ch == "|":
            cells.append("".join(current).strip())
            current = []
            continue
        current.append(ch)
    cells.append("".join(current).strip())
    return cells


def _extract_headings_and_prose(text: str) -> tuple[list[tuple[int, int, str]], list[tuple[int, str]], list[tuple[int, str]]]:
    """Parse Markdown into (headings, prose_lines, unclosed_fence_issues).

    headings: [(line_no, level, title_text)]
    prose_lines: [(line_no, line_text)] excluding fenced code blocks
    unclosed_fence_issues: [(line_no, message)]
    """
    headings: list[tuple[int, int, str]] = []
    prose_lines: list[tuple[int, str]] = []
    fence_issues: list[tuple[int, str]] = []

    in_fence = False
    fence_char = ""
    fence_len = 0
    fence_start = 0

    for idx, raw_line in enumerate(text.splitlines(), start=1):
        match = FENCE_RE.match(raw_line)
        if not in_fence:
            if match:
                token = match.group(1)
                in_fence = True
                fence_char = token[0]
                fence_len = len(token)
                fence_start = idx
                continue
            prose_lines.append((idx, raw_line))
            hm = HEADING_RE.match(raw_line)
            if hm:
                headings.append((idx, len(hm.group(1)), hm.group(2).strip()))
            else:
                for htm in HTML_HEADING_RE.finditer(raw_line):
                    headings.append((idx, int(htm.group(1)), re.sub(r"<[^>]+>", "", htm.group(2)).strip()))
        else:
            if match:
                token = match.group(1)
                if token[0] == fence_char and len(token) >= fence_len and not match.group(2).strip():
                    in_fence = False
                    fence_char = ""
                    fence_len = 0
                    fence_start = 0

    if in_fence:
        fence_issues.append((fence_start, f"Unclosed code fence ({fence_char * fence_len}) opened at line {fence_start}."))

    return headings, prose_lines, fence_issues


def _collect_anchors(text: str) -> set[str]:
    headings, _, _ = _extract_headings_and_prose(text)
    anchors: set[str] = set()
    seen: dict[str, int] = {}
    for _, _, title in headings:
        base = _slugify_heading(title)
        if not base:
            continue
        if base not in seen:
            seen[base] = 0
            anchors.add(base)
        else:
            seen[base] += 1
            anchors.add(f"{base}-{seen[base]}")
    return anchors


def _add_finding(
    findings: list[dict[str, Any]],
    path: str,
    rule: str,
    severity: str,
    message: str,
    line: int | None = None,
) -> None:
    item: dict[str, Any] = {
        "path": path,
        "rule": rule,
        "severity": severity,
        "message": message,
    }
    if line is not None:
        item["line"] = line
    findings.append(item)


def _iter_repo_files(root: Path) -> list[Path]:
    result: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fname in sorted(filenames):
            result.append(Path(dirpath) / fname)
    return result


def _get_git_files(root: Path, staged: bool) -> list[str] | None:
    cmd = ["git", "diff", "--name-only", "--diff-filter=ACMR"]
    if staged:
        cmd.append("--cached")
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    files = [_normalize_rel_path(line.strip()) for line in proc.stdout.splitlines() if line.strip()]
    if not staged:
        # Include untracked files in worktree mode
        untracked = subprocess.run(
            ["git", "ls-files", "--others", "--exclude-standard"],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
        )
        if untracked.returncode == 0:
            for line in untracked.stdout.splitlines():
                rel = _normalize_rel_path(line.strip())
                if rel and rel not in files:
                    files.append(rel)
    return files


def _read_manifest_versions(root: Path) -> tuple[dict[str, str], dict[str, Any] | None]:
    versions: dict[str, str] = {}
    pkg_data: dict[str, Any] | None = None

    pkg_path = root / "package.json"
    if pkg_path.is_file():
        try:
            data = json.loads(pkg_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                pkg_data = data
                if isinstance(data.get("version"), str) and data["version"].strip():
                    versions["package.json"] = data["version"].strip()
        except (OSError, json.JSONDecodeError):
            pass

    for rel in (".claude-plugin/plugin.json", "plugin.json"):
        p = root / rel
        if p.is_file():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("version"), str) and data["version"].strip():
                    versions[rel] = data["version"].strip()
            except (OSError, json.JSONDecodeError):
                pass

    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
            proj = data.get("project", {}) if isinstance(data, dict) else {}
            if isinstance(proj, dict) and isinstance(proj.get("version"), str) and proj["version"].strip():
                versions["pyproject.toml"] = proj["version"].strip()
        except (OSError, tomllib.TOMLDecodeError):
            pass

    cargo = root / "Cargo.toml"
    if cargo.is_file():
        try:
            data = tomllib.loads(cargo.read_text(encoding="utf-8"))
            pkg = data.get("package", {}) if isinstance(data, dict) else {}
            if isinstance(pkg, dict) and isinstance(pkg.get("version"), str) and pkg["version"].strip():
                versions["Cargo.toml"] = pkg["version"].strip()
        except (OSError, tomllib.TOMLDecodeError):
            pass

    return versions, pkg_data


def _is_readme_name(name: str) -> bool:
    return name.lower().startswith("readme") and name.lower().endswith(".md")


def _check_manifests(
    root: Path,
    findings: list[dict[str, Any]],
) -> tuple[str | None, dict[str, str]]:
    versions, pkg_data = _read_manifest_versions(root)
    canonical_version: str | None = None

    if versions:
        canonical_source = "package.json" if "package.json" in versions else next(iter(versions))
        canonical_version = versions[canonical_source]
        for rel, ver in versions.items():
            if rel != canonical_source and ver != canonical_version:
                _add_finding(
                    findings,
                    rel,
                    "version-drift",
                    "error",
                    f"Version '{ver}' in {rel} differs from canonical '{canonical_version}' in {canonical_source}.",
                )

    if pkg_data and isinstance(pkg_data.get("icon"), str):
        raw_icon = pkg_data["icon"].strip()
        if raw_icon and not EXTERNAL_SCHEME_RE.match(raw_icon):
            icon_rel = _normalize_rel_path(raw_icon)
            icon_path = (root / icon_rel).resolve()
            if not icon_path.is_file():
                _add_finding(
                    findings,
                    "package.json",
                    "broken-image",
                    "error",
                    f"Manifest icon '{raw_icon}' does not exist.",
                )
            else:
                size = icon_path.stat().st_size
                if size > ICON_MAX_BYTES:
                    _add_finding(
                        findings,
                        icon_rel,
                        "icon-too-large",
                        "error",
                        f"Manifest icon is {size // 1024} KiB, exceeding the 256 KiB limit (DSH 0.4.0-alpha.1+).",
                    )

    return canonical_version, versions


def _check_markdown_file(
    root: Path,
    doc_path: Path,
    canonical_version: str | None,
    max_image_kb: int,
    anchor_cache: dict[Path, set[str]],
    external_urls: list[tuple[str, int, str]],
    findings: list[dict[str, Any]],
) -> None:
    rel = _normalize_rel_path(doc_path.relative_to(root).as_posix())
    try:
        text = doc_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        _add_finding(findings, rel, "read-error", "warning", f"Could not read file as UTF-8: {exc}")
        return

    headings, prose_lines, fence_issues = _extract_headings_and_prose(text)
    for line_no, msg in fence_issues:
        _add_finding(findings, rel, "unclosed-code-fence", "error", msg, line_no)

    if doc_path not in anchor_cache:
        anchor_cache[doc_path] = _collect_anchors(text)

    # README title version drift check
    if _is_readme_name(doc_path.name) and canonical_version:
        for line_no, level, title in headings:
            if level == 1:
                for m in VERSION_TAG_RE.finditer(title):
                    found_ver = m.group(1)
                    if found_ver != canonical_version:
                        _add_finding(
                            findings,
                            rel,
                            "readme-version-drift",
                            "warning",
                            f"README heading declares v{found_ver}, but canonical manifest version is {canonical_version}.",
                            line_no,
                        )
                break

    # Table column consistency
    i = 0
    while i < len(prose_lines) - 1:
        line_no, line_txt = prose_lines[i]
        next_no, next_txt = prose_lines[i + 1]
        if next_no == line_no + 1 and "|" in line_txt and TABLE_SEP_RE.match(next_txt):
            expected_cols = len(_split_table_cells(next_txt))
            header_cols = len(_split_table_cells(line_txt))
            if header_cols != expected_cols:
                _add_finding(
                    findings,
                    rel,
                    "table-column-mismatch",
                    "warning",
                    f"Table header has {header_cols} columns, separator has {expected_cols}.",
                    line_no,
                )
            j = i + 2
            while j < len(prose_lines):
                row_no, row_txt = prose_lines[j]
                if row_no != prose_lines[j - 1][0] + 1 or "|" not in row_txt or not row_txt.strip():
                    break
                row_cols = len(_split_table_cells(row_txt))
                if row_cols != expected_cols:
                    _add_finding(
                        findings,
                        rel,
                        "table-column-mismatch",
                        "warning",
                        f"Table row has {row_cols} columns, expected {expected_cols}.",
                        row_no,
                    )
                j += 1
            i = j
            continue
        i += 1

    # Links, images, and bare angle placeholders
    for line_no, raw_line in prose_lines:
        clean_line = _strip_inline_code(raw_line)

        # Bare angle placeholders outside HTML whitelist
        for am in BARE_ANGLE_RE.finditer(clean_line):
            tag = am.group(2).lower()
            if tag not in ALLOWED_HTML_TAGS:
                _add_finding(
                    findings,
                    rel,
                    "bare-angle-placeholder",
                    "warning",
                    f"Unescaped '<{am.group(2)}>' may be parsed as HTML; wrap placeholders in backticks.",
                    line_no,
                )

        targets: list[tuple[bool, str]] = []
        for lm in MD_LINK_RE.finditer(clean_line):
            is_img = lm.group(1) == "!"
            targets.append((is_img, lm.group(3)))
        for im in HTML_IMG_RE.finditer(clean_line):
            targets.append((True, im.group(1)))
        for hm in HTML_A_RE.finditer(clean_line):
            targets.append((False, hm.group(1)))

        for is_img, raw_target in targets:
            target = raw_target.strip()
            if not target:
                continue
            if EXTERNAL_SCHEME_RE.match(target):
                if target.lower().startswith(("http://", "https://")):
                    external_urls.append((rel, line_no, target))
                continue

            if "\\" in target:
                _add_finding(
                    findings,
                    rel,
                    "link-backslash",
                    "warning",
                    f"Link target '{target}' contains Windows backslash; use '/'.",
                    line_no,
                )
                target = target.replace("\\", "/")

            if target.startswith("#"):
                anchor = urllib.parse.unquote(target[1:])
                if anchor and anchor.lower() not in anchor_cache[doc_path]:
                    _add_finding(
                        findings,
                        rel,
                        "broken-anchor",
                        "warning",
                        f"Anchor '#{anchor}' does not match any heading in {rel}.",
                        line_no,
                    )
                continue

            path_part, _, frag_part = target.partition("#")
            path_part = path_part.split("?", 1)[0]
            path_part = urllib.parse.unquote(path_part)
            if not path_part:
                continue

            if path_part.startswith("/"):
                resolved = (root / path_part.lstrip("/")).resolve()
            else:
                resolved = (doc_path.parent / path_part).resolve()

            if is_img and _is_readme_name(doc_path.name):
                _add_finding(
                    findings,
                    rel,
                    "image-relative-path",
                    "warning",
                    f"Relative README image '{raw_target}' may not render on npmjs.com or external hubs; consider an absolute CDN URL.",
                    line_no,
                )

            if not resolved.exists():
                rule = "broken-image" if is_img else "broken-local-link"
                label = "Image" if is_img else "Link target"
                _add_finding(
                    findings,
                    rel,
                    rule,
                    "error",
                    f"{label} '{raw_target}' does not exist (resolved relative to {rel}).",
                    line_no,
                )
                continue

            if is_img and resolved.is_file():
                size_bytes = resolved.stat().st_size
                if size_bytes > max_image_kb * 1024:
                    _add_finding(
                        findings,
                        rel,
                        "image-too-large",
                        "warning",
                        f"Image '{raw_target}' is {size_bytes // 1024} KiB (threshold: {max_image_kb} KiB).",
                        line_no,
                    )

            if frag_part and resolved.is_file() and resolved.suffix.lower() in DOC_SUFFIXES:
                if resolved not in anchor_cache:
                    try:
                        other_text = resolved.read_text(encoding="utf-8")
                        anchor_cache[resolved] = _collect_anchors(other_text)
                    except (OSError, UnicodeDecodeError):
                        anchor_cache[resolved] = set()
                anchor = urllib.parse.unquote(frag_part)
                if anchor and anchor.lower() not in anchor_cache[resolved]:
                    _add_finding(
                        findings,
                        rel,
                        "broken-anchor",
                        "warning",
                        f"Anchor '#{anchor}' not found in '{path_part}'.",
                        line_no,
                    )


def _extract_readme_summary(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    headings, prose_lines, _ = _extract_headings_and_prose(text)
    h1_ver: str | None = None
    h2_count = 0
    for _, level, title in headings:
        if level == 1 and h1_ver is None:
            m = VERSION_TAG_RE.search(title)
            if m:
                h1_ver = m.group(1)
        elif level == 2:
            h2_count += 1

    ext_links: set[str] = set()
    for _, line in prose_lines:
        clean = _strip_inline_code(line)
        for lm in MD_LINK_RE.finditer(clean):
            t = lm.group(3).strip()
            if t.lower().startswith(("http://", "https://")):
                ext_links.add(t)
        for hm in HTML_A_RE.finditer(clean):
            t = hm.group(1).strip()
            if t.lower().startswith(("http://", "https://")):
                ext_links.add(t)
        for im in HTML_IMG_RE.finditer(clean):
            t = im.group(1).strip()
            if t.lower().startswith(("http://", "https://")):
                ext_links.add(t)

    return {
        "text": text,
        "h1_version": h1_ver,
        "h2_count": h2_count,
        "ext_links": ext_links,
    }


def _check_bilingual_readmes(root: Path, findings: list[dict[str, Any]]) -> None:
    zh_path = root / "README.md"
    en_path = root / "README.en.md"
    if not (zh_path.is_file() and en_path.is_file()):
        en_path = root / "README.zh-CN.md"
        if not (zh_path.is_file() and en_path.is_file()):
            return

    try:
        a = _extract_readme_summary(zh_path)
        b = _extract_readme_summary(en_path)
    except (OSError, UnicodeDecodeError):
        return

    b_name = en_path.name
    if b_name not in a["text"]:
        _add_finding(
            findings,
            "README.md",
            "bilingual-missing-switcher",
            "warning",
            f"README.md is missing a language switcher link to {b_name}.",
        )
    if "README.md" not in b["text"]:
        _add_finding(
            findings,
            b_name,
            "bilingual-missing-switcher",
            "warning",
            f"{b_name} is missing a language switcher link to README.md.",
        )

    if a["h1_version"] and b["h1_version"] and a["h1_version"] != b["h1_version"]:
        _add_finding(
            findings,
            b_name,
            "bilingual-version-drift",
            "warning",
            f"Version mismatch: README.md declares v{a['h1_version']}, while {b_name} declares v{b['h1_version']}.",
        )

    if a["h2_count"] != b["h2_count"]:
        _add_finding(
            findings,
            b_name,
            "bilingual-section-count",
            "warning",
            f"H2 section count mismatch: README.md has {a['h2_count']}, while {b_name} has {b['h2_count']}.",
        )

    only_in_a = sorted(a["ext_links"] - b["ext_links"])
    only_in_b = sorted(b["ext_links"] - a["ext_links"])
    if only_in_a:
        _add_finding(
            findings,
            b_name,
            "bilingual-link-drift",
            "warning",
            f"External URL(s) present in README.md but missing in {b_name}: {', '.join(only_in_a[:5])}",
        )
    if only_in_b:
        _add_finding(
            findings,
            "README.md",
            "bilingual-link-drift",
            "warning",
            f"External URL(s) present in {b_name} but missing in README.md: {', '.join(only_in_b[:5])}",
        )


def _probe_url(url: str, timeout: float = 8.0) -> tuple[bool, str]:
    headers = {"User-Agent": f"doc-link-hygiene/{VERSION}"}
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, "status", 200)
                if 200 <= status < 400:
                    return True, str(status)
                if method == "HEAD" and status in (403, 405):
                    continue
                return False, f"HTTP {status}"
        except urllib.error.HTTPError as exc:
            if method == "HEAD" and exc.code in (403, 405):
                continue
            return False, f"HTTP {exc.code}"
        except Exception as exc:
            return False, str(exc)
    return False, "unreachable"


def _check_external_urls(
    external_urls: list[tuple[str, int, str]],
    findings: list[dict[str, Any]],
) -> None:
    unique_urls = sorted({u for _, _, u in external_urls})
    if not unique_urls:
        return
    results: dict[str, tuple[bool, str]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        future_map = {pool.submit(_probe_url, url): url for url in unique_urls}
        for fut in concurrent.futures.as_completed(future_map):
            url = future_map[fut]
            results[url] = fut.result()

    for rel, line_no, url in external_urls:
        ok, detail = results.get(url, (False, "unknown"))
        if not ok:
            _add_finding(
                findings,
                rel,
                "broken-external-link",
                "warning",
                f"External URL '{url}' failed check ({detail}).",
                line_no,
            )


def _apply_strict_modes(
    findings: list[dict[str, Any]],
    strict_all: bool,
    strict_bilingual: bool,
) -> None:
    for item in findings:
        if strict_all and item["severity"] == "warning":
            item["severity"] = "error"
        elif strict_bilingual and item["rule"] in BILINGUAL_RULES and item["severity"] == "warning":
            item["severity"] = "error"


def _build_report(
    mode: str,
    root: Path,
    scanned_files: int,
    findings: list[dict[str, Any]],
) -> dict[str, Any]:
    errors = sum(1 for f in findings if f["severity"] == "error")
    warnings = sum(1 for f in findings if f["severity"] == "warning")
    by_rule: dict[str, int] = {}
    for f in findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    exit_code = 1 if errors > 0 else 0
    return {
        "version": VERSION,
        "mode": mode,
        "root": str(root),
        "summary": {
            "scanned_files": scanned_files,
            "errors": errors,
            "warnings": warnings,
            "by_rule": by_rule,
        },
        "findings": findings,
        "exit_code": exit_code,
    }


def _print_human_report(report: dict[str, Any]) -> None:
    summary = report["summary"]
    print(
        f"doc-link-hygiene v{report['version']} ({report['mode']}): "
        f"scanned={summary['scanned_files']} errors={summary['errors']} warnings={summary['warnings']}"
    )
    for item in report["findings"]:
        loc = f"{item['path']}:{item['line']}" if "line" in item else item["path"]
        print(f"  [{item['severity'].upper()}] {loc} ({item['rule']}): {item['message']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="check_doc_links.py",
        description="Zero-dependency documentation consistency and dead-link checker.",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--scan", metavar="DIR", help="Scan directory (default: current directory)")
    mode_group.add_argument("--worktree", action="store_true", help="Check changed files in git worktree")
    mode_group.add_argument("--staged", action="store_true", help="Check staged files for pre-commit hooks")
    mode_group.add_argument("--check-file", metavar="PATH", help="Check a single Markdown file")

    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    parser.add_argument("--strict-all", action="store_true", help="Promote all warnings to errors")
    parser.add_argument("--strict-bilingual", action="store_true", help="Promote bilingual sync warnings to errors")
    parser.add_argument("--check-external", action="store_true", help="Probe external http(s) URLs (offline by default)")
    parser.add_argument("--max-image-kb", type=int, default=DEFAULT_MAX_IMAGE_KB, help="Max image size warning threshold in KiB")
    parser.add_argument("--version", action="version", version=f"doc-link-hygiene {VERSION}")

    args = parser.parse_args(argv)
    if args.max_image_kb <= 0:
        print("Error: --max-image-kb must be a positive integer.", file=sys.stderr)
        return 2

    if args.check_file:
        mode = "check-file"
        root = Path.cwd().resolve()
        target = (root / args.check_file).resolve()
        if not target.is_file():
            print(f"Error: file not found: {args.check_file}", file=sys.stderr)
            return 2
        md_files = [target] if target.suffix.lower() in DOC_SUFFIXES else []
    elif args.worktree:
        mode = "worktree"
        root = Path.cwd().resolve()
        git_files = _get_git_files(root, staged=False)
        if git_files is None:
            md_files = [p for p in _iter_repo_files(root) if p.suffix.lower() in DOC_SUFFIXES]
        else:
            md_files = [
                (root / rel).resolve()
                for rel in git_files
                if (root / rel).is_file() and Path(rel).suffix.lower() in DOC_SUFFIXES
            ]
    elif args.staged:
        mode = "staged"
        root = Path.cwd().resolve()
        git_files = _get_git_files(root, staged=True)
        if git_files is None:
            md_files = []
        else:
            md_files = [
                (root / rel).resolve()
                for rel in git_files
                if (root / rel).is_file() and Path(rel).suffix.lower() in DOC_SUFFIXES
            ]
    else:
        mode = "scan"
        root = Path(args.scan or ".").resolve()
        if not root.exists() or not root.is_dir():
            print(f"Error: directory not found: {root}", file=sys.stderr)
            return 2
        md_files = [p for p in _iter_repo_files(root) if p.suffix.lower() in DOC_SUFFIXES]

    findings: list[dict[str, Any]] = []
    anchor_cache: dict[Path, set[str]] = {}
    external_urls: list[tuple[str, int, str]] = []

    canonical_version: str | None = None
    if mode in ("scan", "worktree", "staged"):
        canonical_version, _ = _check_manifests(root, findings)

    for doc_path in md_files:
        _check_markdown_file(
            root=root,
            doc_path=doc_path,
            canonical_version=canonical_version,
            max_image_kb=args.max_image_kb,
            anchor_cache=anchor_cache,
            external_urls=external_urls,
            findings=findings,
        )

    if mode in ("scan", "worktree"):
        _check_bilingual_readmes(root, findings)

    if args.check_external:
        _check_external_urls(external_urls, findings)

    _apply_strict_modes(findings, strict_all=args.strict_all, strict_bilingual=args.strict_bilingual)
    report = _build_report(mode=mode, root=root, scanned_files=len(md_files), findings=findings)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _print_human_report(report)

    return int(report["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
