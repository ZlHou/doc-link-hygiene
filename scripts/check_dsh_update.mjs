#!/usr/bin/env node
/**
 * Daily @deepseek-ai/dsh update checker for doc-link-hygiene.
 */
import { execFileSync, spawnSync } from "node:child_process";
import { appendFileSync, existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const repoRoot = resolve(import.meta.dirname, "..");
const statePath = resolve(repoRoot, ".github/dsh-compat-state.json");
const readmeZhPath = resolve(repoRoot, "README.md");
const readmeEnPath = resolve(repoRoot, "README.en.md");
const reportOutPath = resolve(repoRoot, ".github/dsh-compat-failure.md");

function setOutput(key, value) {
	const ghOut = process.env.GITHUB_OUTPUT;
	if (ghOut) {
		appendFileSync(ghOut, `${key}=${String(value).replace(/\r?\n/g, " ")}\n`, "utf8");
	}
	console.log(`[output] ${key}=${value}`);
}

function getNpmJson(args) {
	const raw = execFileSync("npm", args, { encoding: "utf8" });
	return JSON.parse(raw);
}

function loadState() {
	if (!existsSync(statePath)) {
		throw new Error(`Missing state file: ${statePath}`);
	}
	return JSON.parse(readFileSync(statePath, "utf8"));
}

function updateReadmeText(text, { passed, total, newestVersion }) {
	let out = text;
	out = out.replace(/DSH-\d+%2F\d+%20versions/g, `DSH-${passed}%2F${total}%20versions`);
	out = out.replace(/\*\*\d+ \/ \d+ 完全通过\*\*/g, `**${passed} / ${total} 完全通过**`);
	out = out.replace(/\*\*\d+ \/ \d+ passed completely\*\*/g, `**${passed} / ${total} passed completely**`);
	out = out.replace(/已测试 \*\*\d+ 个版本\*\*（最高 `[^`]+`）/g, `已测试 **${total} 个版本**（最高 \`${newestVersion}\`）`);
	out = out.replace(/tested \*\*\d+ versions\*\* \(up to `[^`]+`\)/g, `tested **${total} versions** (up to \`${newestVersion}\`)`);
	return out;
}

function main() {
	const state = loadState();
	const allRaw = getNpmJson(["view", "@deepseek-ai/dsh", "versions", "--json"]);
	const allVersions = (Array.isArray(allRaw) ? allRaw : [allRaw]).filter(
		(v) => typeof v === "string" && !v.startsWith("0.0.0-stage"),
	);
	const distTagsRaw = getNpmJson(["view", "@deepseek-ai/dsh", "dist-tags", "--json"]);
	const distTags = Array.isArray(distTagsRaw) ? distTagsRaw[0] : distTagsRaw;

	const testedSet = new Set(state.testedVersions ?? []);
	const ignoredRaw = state.ignoredVersions ?? {};
	const ignoredSet = new Set(Array.isArray(ignoredRaw) ? ignoredRaw : Object.keys(ignoredRaw));
	const newVersions = allVersions.filter((v) => !testedSet.has(v) && !ignoredSet.has(v));
	if (newVersions.length === 0) {
		console.log(`No new @deepseek-ai/dsh versions found (total tested: ${testedSet.size}).`);
		setOutput("status", "noop");
		return;
	}

	const tmpDir = mkdtempSync(join(tmpdir(), "dlh-daily-"));
	const jsonPath = join(tmpDir, "report.json");
	try {
		const run = spawnSync(
			process.execPath,
			["scripts/test_dsh_compat.mjs", "--versions", newVersions.join(","), "--json", jsonPath],
			{ cwd: repoRoot, stdio: "inherit" },
		);
		if (!existsSync(jsonPath)) {
			throw new Error(`Compatibility test did not produce report (exit ${run.status})`);
		}
		const report = JSON.parse(readFileSync(jsonPath, "utf8"));
		const results = report.results ?? [];
		const passedNew = results.filter(
			(r) => r.install === "pass" && r.pluginAdd === "pass" && r.dumpConfig === "pass" && r.runtimeMount === "pass",
		);
		const failedNew = results.filter(
			(r) => !(r.install === "pass" && r.pluginAdd === "pass" && r.dumpConfig === "pass" && r.runtimeMount === "pass"),
		);

		const total = (state.testedVersions ?? []).length + newVersions.length;
		const passed = (state.passedCount ?? 0) + passedNew.length;
		const newestVersion = allVersions[allVersions.length - 1];

		if (failedNew.length > 0) {
			const lines = [
				"### New @deepseek-ai/dsh version compatibility failure",
				"",
				`- Checked at: ${new Date().toISOString()}`,
				`- New versions: ${newVersions.map((v) => `\`${v}\``).join(", ")}`,
				`- Dist-tags: \`latest=${distTags?.latest ?? "-"}\`, \`next=${distTags?.next ?? "-"}\`, \`alpha=${distTags?.alpha ?? "-"}\``,
				"",
				"| Version | Node Engine | Install | `plugin add` | `--dump-config` | Runtime Mount | Notes |",
				"| --- | --- | --- | --- | --- | --- | --- |",
				...results.map(
					(r) =>
						`| \`${r.version}\` | ${r.nodeRequired || "-"} | ${r.install} | ${r.pluginAdd} | ${r.dumpConfig} | ${r.runtimeMount} | ${r.note || "-"} |`,
				),
			];
			writeFileSync(reportOutPath, lines.join("\n") + "\n", "utf8");
			setOutput("status", "incompatible");
			setOutput("new_versions", newVersions.join(", "));
			setOutput("failed_versions", failedNew.map((r) => r.version).join(", "));
			return;
		}

		state.testedVersions = [...new Set([...(state.testedVersions ?? []), ...newVersions])];
		state.totalCount = state.testedVersions.length;
		state.passedCount = passed;
		state.failedCount = state.totalCount - passed;
		state.latest = distTags?.latest ?? state.latest;
		state.next = distTags?.next ?? state.next;
		state.alpha = distTags?.alpha ?? state.alpha;
		state.lastChecked = new Date().toISOString();
		writeFileSync(statePath, JSON.stringify(state, null, 2) + "\n", "utf8");

		const ctx = { passed, total: state.totalCount, newestVersion };
		writeFileSync(readmeZhPath, updateReadmeText(readFileSync(readmeZhPath, "utf8"), ctx), "utf8");
		writeFileSync(readmeEnPath, updateReadmeText(readFileSync(readmeEnPath, "utf8"), ctx), "utf8");

		setOutput("status", "updated");
		setOutput("new_versions", newVersions.join(", "));
		setOutput("passed", passed);
		setOutput("total", state.totalCount);
	} finally {
		rmSync(tmpDir, { recursive: true, force: true });
	}
}

main();
