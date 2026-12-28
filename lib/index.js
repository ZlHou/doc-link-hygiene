import { fileURLToPath } from "node:url";
import { SKILL_NAME, SKILL_DESCRIPTION, SKILL_CONTENT } from "./skill-content.js";

const PROVIDER_NAME = "doc-link-hygiene";
const BUNDLED_SKILL_RANK = 600;
const SKILL_DIR_URL = new URL("../skills/doc-link-hygiene/", import.meta.url);
const SKILL_MD_URL = new URL("../skills/doc-link-hygiene/SKILL.md", import.meta.url);
const RESOURCE_BASE = {
	kind: "directory",
	path: fileURLToPath(SKILL_DIR_URL),
};

const INVOCATION = {
	modelInvocable: true,
	userInvocable: true,
};

const CANDIDATE = {
	name: SKILL_NAME,
	description: SKILL_DESCRIPTION,
	invocation: INVOCATION,
	provider: PROVIDER_NAME,
	source: "bundled",
	resourceBase: RESOURCE_BASE,
	rank: BUNDLED_SKILL_RANK,
	locator: SKILL_MD_URL,
};

const DEFINITION = {
	name: SKILL_NAME,
	description: SKILL_DESCRIPTION,
	invocation: INVOCATION,
	provider: PROVIDER_NAME,
	source: "bundled",
	resourceBase: RESOURCE_BASE,
	content: SKILL_CONTENT,
};

const provider = {
	name: PROVIDER_NAME,
	list: () => Promise.resolve([CANDIDATE]),
	get: () => Promise.resolve(DEFINITION),
};

/** Cordis plugin name. */
export const name = "doc-link-hygiene";

/** Service required by the bundled skill provider. */
export const inject = ["skills"];

/**
 * Register the bundled `doc-link-hygiene` skill on `ctx.skills`.
 * Uses `registerProvider` on current DSH releases and falls back to `register`
 * if running against an older registry implementation.
 */
export function apply(ctx) {
	if (typeof ctx.skills.registerProvider === "function") {
		ctx.skills.registerProvider(() => provider);
		return;
	}
	if (typeof ctx.skills.register === "function") {
		ctx.skills.register({
			...DEFINITION,
			provider: "runtime",
		});
	}
}

export default { name, inject, apply };
