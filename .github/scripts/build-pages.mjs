#!/usr/bin/env node
// Assemble the static GitHub Pages site, vendoring the locked kdljs and
// chevrotain ESM files from js/node_modules and updating generator.html's
// import-map CSP hash after rewriting paths.

import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const REPO_ROOT = fileURLToPath(new URL("../..", import.meta.url));
const IMPORT_MAP_RE = /<script type="importmap">([\s\S]*?)<\/script>/;
const VENDOR_REWRITES = [
	["../js/node_modules/kdljs/src/index.js", "./js/vendor/kdljs/src/index.js"],
	["../js/node_modules/chevrotain/lib/chevrotain.min.mjs", "./js/vendor/chevrotain/chevrotain.min.js"],
];

export function importMapHash(html) {
	const match = IMPORT_MAP_RE.exec(html);
	if (!match) {
		throw new Error("Missing <script type=\"importmap\"> in generator.html.");
	}
	// HTML parsers normalize CRLF to LF before computing CSP inline script hashes.
	const body = match[1].replaceAll("\r\n", "\n");
	return `sha256-${createHash("sha256").update(body, "utf8").digest("base64")}`;
}

export function buildPages(outDir) {
	const docsDir = path.join(REPO_ROOT, "docs");
	const jsDir = path.join(REPO_ROOT, "js");
	const outJsDir = path.join(outDir, "js");

	fs.mkdirSync(outJsDir, { recursive: true });
	fs.cpSync(docsDir, outDir, { recursive: true });

	for (const file of ["railroad.css", "railroad.js", "dsl.js", "parser.js"]) {
		fs.copyFileSync(path.join(jsDir, file), path.join(outJsDir, file));
	}

	// Vendor kdljs (pure ESM) and chevrotain's pre-bundled ESM file (renamed to .js
	// for unambiguous MIME typing, without its unshipped source map comment).
	const kdlSrc = path.join(jsDir, "node_modules", "kdljs");
	const kdlOut = path.join(outJsDir, "vendor", "kdljs");
	fs.mkdirSync(kdlOut, { recursive: true });
	fs.cpSync(path.join(kdlSrc, "src"), path.join(kdlOut, "src"), { recursive: true });
	fs.copyFileSync(path.join(kdlSrc, "LICENSE"), path.join(kdlOut, "LICENSE"));

	const chevSrc = path.join(jsDir, "node_modules", "chevrotain");
	const chevOut = path.join(outJsDir, "vendor", "chevrotain");
	fs.mkdirSync(chevOut, { recursive: true });
	const chevBundle = fs
		.readFileSync(path.join(chevSrc, "lib", "chevrotain.min.mjs"), "utf8")
		.replace(/\r?\n?\/\/# sourceMappingURL=[^\r\n]*\r?\n?$/, "\n");
	fs.writeFileSync(path.join(chevOut, "chevrotain.min.js"), chevBundle);
	fs.copyFileSync(path.join(chevSrc, "LICENSE.txt"), path.join(chevOut, "LICENSE.txt"));

	for (const file of ["generator.js", "example.html"]) {
		const target = path.join(outDir, file);
		fs.writeFileSync(target, fs.readFileSync(target, "utf8").replaceAll("../js/", "./js/"));
	}

	const generatorPath = path.join(outDir, "generator.html");
	let generatorHtml = fs.readFileSync(generatorPath, "utf8");
	const oldHash = importMapHash(generatorHtml);
	if (!generatorHtml.includes(`'${oldHash}'`)) {
		throw new Error(`docs/generator.html CSP is missing expected import-map hash '${oldHash}'.`);
	}
	for (const [from, to] of VENDOR_REWRITES) {
		if (!generatorHtml.includes(from)) {
			throw new Error(`docs/generator.html is missing expected import-map target '${from}'.`);
		}
		generatorHtml = generatorHtml.replaceAll(from, to);
	}
	generatorHtml = generatorHtml.replaceAll("../js/", "./js/");
	const newHash = importMapHash(generatorHtml);
	generatorHtml = generatorHtml.replace(`'${oldHash}'`, `'${newHash}'`);
	fs.writeFileSync(generatorPath, generatorHtml);

	fs.writeFileSync(path.join(outDir, ".nojekyll"), "");
}

const isMain = process.argv[1] && import.meta.url === pathToFileURL(fs.realpathSync(process.argv[1])).href;
if (isMain) {
	const outDir = process.argv[2];
	if (!outDir) {
		process.stderr.write("Usage: node .github/scripts/build-pages.mjs <out-dir>\n");
		process.exitCode = 1;
	} else {
		buildPages(path.resolve(outDir));
	}
}
