import test from "node:test";
import assert from "node:assert/strict";
import { buildOf, isMissingFile, isNewerBuild, shouldReload } from "../src/lib/portalBuild.js";

test("a page knows its own build from its script address", () => {
	assert.equal(buildOf("https://site/assets/volunteering/frontend/assets/index-Ab1_-x.js?v=2"), "index-Ab1_-x.js");
	assert.equal(buildOf(undefined), "");
});

test("a new build is picked up once, and never without both names", () => {
	assert.equal(isNewerBuild("index-b.js", "index-a.js", null), true);
	assert.equal(isNewerBuild("index-a.js", "index-a.js", null), false);
	assert.equal(isNewerBuild("index-b.js", "index-a.js", "index-b.js"), false);
	assert.equal(isNewerBuild(undefined, "index-a.js", null), false);
	assert.equal(isNewerBuild("index-b.js", "", null), false);
});

test("returning to the app never reloads over something typed", () => {
	const day = 24 * 60 * 60 * 1000;
	assert.equal(shouldReload({ newer: true, typed: true, installed: true, away: day }), false);
	assert.equal(shouldReload({ newer: true, typed: false, installed: false, away: 0 }), true);
	assert.equal(shouldReload({ newer: false, typed: false, installed: true, away: day }), true);
	assert.equal(shouldReload({ newer: false, typed: false, installed: true, away: 60000 }), false);
	assert.equal(shouldReload({ newer: false, typed: false, installed: false, away: day }), false);
});

test("only a replaced screen file counts as missing", () => {
	assert.equal(isMissingFile(new Error("Failed to fetch dynamically imported module: /x.js")), true);
	assert.equal(isMissingFile(new Error("Importing a module script failed.")), true);
	assert.equal(isMissingFile(new Error("Not permitted")), false);
});
