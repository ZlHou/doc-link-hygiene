import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "doc-link-hygiene" / "scripts" / "check_doc_links.py"


def run_checker(cwd: Path, *args: str) -> tuple[int, dict]:
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), *args, "--json"],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    data = json.loads(proc.stdout)
    return proc.returncode, data


class TestDocLinkHygiene(unittest.TestCase):
    def test_clean_repo_passes_strict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package.json").write_text(json.dumps({"name": "demo", "version": "1.2.3"}), encoding="utf-8")
            (root / "LICENSE").write_text("MIT\n", encoding="utf-8")
            (root / "README.md").write_text(
                "[English](README.en.md)\n\n# Demo v1.2.3\n\n## Usage\n\nSee [LICENSE](LICENSE) and [Usage](#usage).\n",
                encoding="utf-8",
            )
            (root / "README.en.md").write_text(
                "[中文](README.md)\n\n# Demo v1.2.3\n\n## Usage\n\nSee [LICENSE](LICENSE) and [Usage](#usage).\n",
                encoding="utf-8",
            )
            code, report = run_checker(root, "--scan", ".", "--strict-all")
            self.assertEqual(code, 0, report)
            self.assertEqual(report["summary"]["errors"], 0)
            self.assertEqual(report["summary"]["warnings"], 0)

    def test_detects_version_drift_and_broken_links(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package.json").write_text(json.dumps({"name": "demo", "version": "2.0.0"}), encoding="utf-8")
            (root / ".claude-plugin").mkdir()
            (root / ".claude-plugin" / "plugin.json").write_text(
                json.dumps({"name": "demo", "version": "1.9.0"}), encoding="utf-8"
            )
            (root / "README.md").write_text(
                "# Demo v1.9.0\n\nSee [missing](./nope.md) and ![img](./missing.png) and [sec](#missing-sec).\n",
                encoding="utf-8",
            )
            code, report = run_checker(root, "--scan", ".")
            self.assertEqual(code, 1)
            rules = {f["rule"] for f in report["findings"]}
            self.assertIn("version-drift", rules)
            self.assertIn("readme-version-drift", rules)
            self.assertIn("broken-local-link", rules)
            self.assertIn("broken-image", rules)
            self.assertIn("broken-anchor", rules)

    def test_ignores_links_inside_code_blocks_and_inline_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "# Demo\n\nExample `[bad](./nope.md)` and `<token>`.\n\n```markdown\n[ignored](./also-nope.md)\n```\n",
                encoding="utf-8",
            )
            code, report = run_checker(root, "--scan", ".", "--strict-all")
            self.assertEqual(code, 0, report)

    def test_detects_unclosed_fence_and_table_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "# Demo\n\n| A | B |\n| --- | --- |\n| 1 | 2 | 3 |\n| ok | x \\| y |\n\n```bash\necho hi\n",
                encoding="utf-8",
            )
            code, report = run_checker(root, "--scan", ".")
            self.assertEqual(code, 1)
            rules = {f["rule"] for f in report["findings"]}
            self.assertIn("table-column-mismatch", rules)
            self.assertIn("unclosed-code-fence", rules)

    def test_detects_bilingual_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "# Demo v1.0.0\n\n## A\n\n## B\n\n[Docs](https://example.com/docs)\n",
                encoding="utf-8",
            )
            (root / "README.en.md").write_text(
                "# Demo v1.0.1\n\n## A\n",
                encoding="utf-8",
            )
            code, report = run_checker(root, "--scan", ".", "--strict-bilingual")
            self.assertEqual(code, 1)
            rules = {f["rule"] for f in report["findings"]}
            self.assertIn("bilingual-missing-switcher", rules)
            self.assertIn("bilingual-version-drift", rules)
            self.assertIn("bilingual-section-count", rules)
            self.assertIn("bilingual-link-drift", rules)

    def test_detects_oversized_manifest_icon(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "assets").mkdir()
            (root / "assets" / "icon.png").write_bytes(b"\x89PNG" + b"0" * (260 * 1024))
            (root / "package.json").write_text(
                json.dumps({"name": "demo", "version": "1.0.0", "icon": "./assets/icon.png"}),
                encoding="utf-8",
            )
            code, report = run_checker(root, "--scan", ".")
            self.assertEqual(code, 1)
            rules = {f["rule"] for f in report["findings"]}
            self.assertIn("icon-too-large", rules)


if __name__ == "__main__":
    unittest.main()
