import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

import rr, { Diagram, ComplexDiagram } from "../railroad.js";
import { parseJsExpr } from "../../docs/js-expr.js";
import { buildPages, importMapHash } from "../../.github/scripts/build-pages.mjs";

const STRICT_IMPORT_MAP_LOADER = `
import fs from "node:fs";
import { fileURLToPath } from "node:url";

let baseUrl, entryUrl, imports, rootUrl;
export function initialize(data) {
	({ baseUrl, entryUrl, imports, rootUrl } = data);
}
export function resolve(specifier, context) {
	let resolved;
	if (specifier === entryUrl) {
		resolved = new URL(specifier);
	} else if (Object.hasOwn(imports, specifier)) {
		resolved = new URL(imports[specifier], baseUrl);
	} else if (specifier.startsWith("./") || specifier.startsWith("../")) {
		resolved = new URL(specifier, context.parentURL);
	} else {
		throw new Error(\`Unmapped specifier: \${specifier} (from \${context.parentURL})\`);
	}
	if (!resolved.href.startsWith(rootUrl)) {
		throw new Error(\`Resolved outside root: \${resolved.href}\`);
	}
	if (!fs.statSync(fileURLToPath(resolved)).isFile()) {
		throw new Error(\`Missing module file: \${resolved.href}\`);
	}
	return { url: resolved.href, format: "module", shortCircuit: true };
}
`;

function verifyGeneratorHtml(htmlPath) {
	const html = readFileSync(htmlPath, "utf8");
	assert.ok(!html.includes("esm.sh"));
	assert.ok(html.includes('<script type=module src="./generator.js"></script>'));
	assert.ok(!/\son[a-z]+\s*=/i.test(html));

	const scripts = [...html.matchAll(/<script([^>]*)>([\s\S]*?)<\/script>/g)];
	assert.equal(scripts.length, 2);
	assert.equal(scripts[0][1].trim(), 'type="importmap"');
	assert.equal(scripts[1][1].trim(), 'type=module src="./generator.js"');
	assert.equal(scripts[1][2], "");

	const cspMatch = /<meta http-equiv="Content-Security-Policy" content="([^"]+)">/.exec(html);
	assert.ok(cspMatch, "missing CSP meta tag");
	assert.ok(cspMatch.index < html.indexOf("<link "), "CSP meta must precede external resources");
	const directives = new Map(
		cspMatch[1]
			.split(";")
			.map((d) => d.trim())
			.filter(Boolean)
			.map((d) => {
				const [name, ...values] = d.split(/\s+/);
				return [name, values];
			}),
	);
	assert.deepEqual(directives.get("default-src"), ["'none'"]);
	assert.deepEqual(directives.get("script-src"), ["'self'", `'${importMapHash(html)}'`]);
	assert.deepEqual(directives.get("base-uri"), ["'none'"]);
	assert.deepEqual(directives.get("form-action"), ["'none'"]);
	assert.ok(!directives.has("frame-ancestors"), "frame-ancestors is ignored in <meta> CSP");
	assert.ok(!cspMatch[1].includes("unsafe-eval"));

	const { imports } = JSON.parse(scripts[0][2]);
	const baseUrl = pathToFileURL(htmlPath);
	for (const target of Object.values(imports)) {
		assert.match(target, /^\.\.?\//, `import map target must be relative: ${target}`);
		assert.ok(existsSync(fileURLToPath(new URL(target, baseUrl))), `missing target: ${target}`);
	}
	return imports;
}

describe("generator JS expression parser", () => {
	it("is wired into docs/generator.html and docs/generator.js without eval or new Function", () => {
		const htmlPath = fileURLToPath(new URL("../../docs/generator.html", import.meta.url));
		const jsPath = fileURLToPath(new URL("../../docs/generator.js", import.meta.url));
		const html = readFileSync(htmlPath, "utf8");
		const js = readFileSync(jsPath, "utf8");
		assert.ok(html.includes('<script type=module src="./generator.js"></script>'));
		assert.ok(js.includes('import { parseJsExpr } from "./js-expr.js";'));
		assert.ok(js.includes("parseJsExpr(input, rr)"));
		for (const src of [html, js]) {
			assert.ok(!/\beval\s*\(/.test(src));
			assert.ok(!/\bnew\s+Function\b/.test(src));
		}
		execFileSync(process.execPath, ["--check", "--input-type=module"], { input: js });
	});

	it("vendors kdljs and enforces a matching CSP import-map hash locally and in built Pages", () => {
		const repoRoot = fileURLToPath(new URL("../..", import.meta.url));
		const tmp = mkdtempSync(path.join(tmpdir(), "rr-pages-"));
		try {
			const loaderPath = path.join(tmp, "loader.mjs");
			writeFileSync(loaderPath, STRICT_IMPORT_MAP_LOADER);

			const siteDir = path.join(tmp, "site");
			buildPages(siteDir);

			for (const rel of [
				".nojekyll",
				"js/railroad.css",
				"js/railroad.js",
				"js/dsl.js",
				"js/parser.js",
				"js/vendor/kdljs/src/index.js",
				"js/vendor/kdljs/LICENSE",
				"js/vendor/chevrotain/chevrotain.min.js",
				"js/vendor/chevrotain/LICENSE.txt",
			]) {
				assert.ok(existsSync(path.join(siteDir, rel)), `missing built file: ${rel}`);
			}
			for (const rel of ["generator.html", "generator.js", "example.html"]) {
				assert.ok(!readFileSync(path.join(siteDir, rel), "utf8").includes("../js/"), rel);
			}
			const builtJs = readFileSync(path.join(siteDir, "generator.js"), "utf8");
			execFileSync(process.execPath, ["--check", "--input-type=module"], { input: builtJs });
			assert.ok(
				!readFileSync(path.join(siteDir, "js/vendor/chevrotain/chevrotain.min.js"), "utf8").includes(
					"sourceMappingURL",
				),
			);

			const expectedSvg = rr
				.Diagram(rr.Optional("+", "skip"), rr.Choice(0, rr.NonTerminal("a"), rr.NonTerminal("b")))
				.toString();
			const cases = [
				{
					htmlPath: path.join(repoRoot, "docs", "generator.html"),
					entryPath: path.join(repoRoot, "js", "parser.js"),
					rootDir: repoRoot,
				},
				{
					htmlPath: path.join(siteDir, "generator.html"),
					entryPath: path.join(siteDir, "js", "parser.js"),
					rootDir: siteDir,
				},
			];
			for (const { htmlPath, entryPath, rootDir } of cases) {
				const imports = verifyGeneratorHtml(htmlPath);
				const data = {
					baseUrl: pathToFileURL(htmlPath).href,
					entryUrl: pathToFileURL(entryPath).href,
					rootUrl: pathToFileURL(rootDir + path.sep).href,
					imports,
				};
				const runner = `
					import { register } from "node:module";
					const data = JSON.parse(process.env.LOADER_DATA);
					register(process.env.LOADER_URL, { data });
					const { parseKdl } = await import(data.entryUrl);
					process.stdout.write(parseKdl('opt skip { t "+" }\\nchoice 0 { n "a"; n "b" }').toString());
				`;
				const svg = execFileSync(
					process.execPath,
					["--disallow-code-generation-from-strings", "--input-type=module", "-e", runner],
					{
						encoding: "utf8",
						env: {
							...process.env,
							LOADER_URL: pathToFileURL(loaderPath).href,
							LOADER_DATA: JSON.stringify(data),
						},
					},
				);
				assert.equal(svg, expectedSvg);
			}
		} finally {
			rmSync(tmp, { recursive: true, force: true });
		}
	});

	it("parses the default generator example and all diagram constructors", () => {
		const defaultSrc = `Diagram(
  Optional('+', 'skip'),
  Choice(0,
    NonTerminal('name-start char'),
    NonTerminal('escape')),
  ZeroOrMore(
    Choice(0,
      NonTerminal('name char'),
      NonTerminal('escape'))))`;
		const defaultExpected = rr.Diagram(
			rr.Optional("+", "skip"),
			rr.Choice(0, rr.NonTerminal("name-start char"), rr.NonTerminal("escape")),
			rr.ZeroOrMore(rr.Choice(0, rr.NonTerminal("name char"), rr.NonTerminal("escape"))),
		);
		const parsedDefault = parseJsExpr(defaultSrc, rr);
		assert.ok(parsedDefault instanceof Diagram);
		assert.equal(parsedDefault.toString(), defaultExpected.toString());

		const fullSrc = `
			// Leading line comment
			/* Block comment */
			(new ComplexDiagram(
				Start({ type: "complex", label: "rule" }),
				Sequence(
					new Terminal("a", { href: "#a", "title": "tip", 'cls': "hi", }),
					NonTerminal("b", { href: null, title: undefined }),
					Comment("c", {}),
					Skip(),
				),
				Stack("s1", "s2"),
				OptionalSequence("o1", "o2"),
				AlternatingSequence("x", "y"),
				Choice(1, "c0", "c1"),
				HorizontalChoice("h1", "h2"),
				MultipleChoice(0, "all", "m1", "m2"),
				Optional("opt", true),
				OneOrMore("p", ","),
				ZeroOrMore("z1", null, "skip"),
				ZeroOrMore("z2", undefined, false),
				Group("g", "lbl"),
				Block({ width: 40.5, up: .5, height: 1e1, down: 2., needsSpace: false }),
				End({ type: "complex" }),
				{ style: \`svg { fill: none; }\` },
			)); // trailing comment
		`;
		const fullExpected = rr.ComplexDiagram(
			rr.Start({ type: "complex", label: "rule" }),
			rr.Sequence(
				rr.Terminal("a", { href: "#a", title: "tip", cls: "hi" }),
				rr.NonTerminal("b", { href: null, title: undefined }),
				rr.Comment("c", {}),
				rr.Skip(),
			),
			rr.Stack("s1", "s2"),
			rr.OptionalSequence("o1", "o2"),
			rr.AlternatingSequence("x", "y"),
			rr.Choice(1, "c0", "c1"),
			rr.HorizontalChoice("h1", "h2"),
			rr.MultipleChoice(0, "all", "m1", "m2"),
			rr.Optional("opt", true),
			rr.OneOrMore("p", ","),
			rr.ZeroOrMore("z1", null, "skip"),
			rr.ZeroOrMore("z2", undefined, false),
			rr.Group("g", "lbl"),
			rr.Block({ width: 40.5, up: 0.5, height: 10, down: 2, needsSpace: false }),
			rr.End({ type: "complex" }),
			{ style: "svg { fill: none; }" },
		);
		const parsedFull = parseJsExpr(fullSrc, rr);
		assert.ok(parsedFull instanceof ComplexDiagram);
		assert.ok(!parsedFull.toString().includes("<style"));
		assert.equal(parsedFull.toString(), fullExpected.toString());
		assert.equal(parsedFull.toString({ ALLOW_STYLE: true }), fullExpected.toString({ ALLOW_STYLE: true }));
	});

	it("supports node { style } options", () => {
		const src = `Diagram(
			Terminal("x", { href: "#x", style: "/* t */" }),
			Block({ style: "/* b */" }),
			Choice(0, "a", "b", { style: "/* c" + "1 */" }),
			Group("g", { style: "/* g */" }),
			Optional("o", { style: "/* o */" }),
			Sequence("s", { style: undefined }),
			Stack("t", { style: null }),
			End({ style: "/* e */" }),
			{ style: "/* d */" },
		)`;
		const expected = rr.Diagram(
			rr.Terminal("x", { href: "#x", style: "/* t */" }),
			rr.Block({ style: "/* b */" }),
			rr.Choice(0, "a", "b", { style: "/* c1 */" }),
			rr.Group("g", { style: "/* g */" }),
			rr.Optional("o", { style: "/* o */" }),
			rr.Sequence("s"),
			rr.Stack("t"),
			rr.End({ style: "/* e */" }),
			{ style: "/* d */" },
		);
		const parsed = parseJsExpr(src, rr);
		assert.equal(parsed.toString(), expected.toString());
		assert.equal(parsed.toString({ ALLOW_STYLE: true }), expected.toString({ ALLOW_STYLE: true }));
		assert.equal(parsed.toText(), expected.toText());
	});

	it("supports string escapes, plain template literals, and string/number concatenation", () => {
		const src = [
			"Diagram(",
			'  "a" + "b" + 1 + 2,',
			'  1 + 2 + "x",',
			'  "x" + (1 + +2) + -3,',
			'  Choice(0 + 1, "no", "yes"),',
			'  "\\n\\r\\t\\b\\f\\v\\0\\\'\\"\\\\\\/\\x41\\u0042\\u{1F600}",',
			'  "line1\\\nline2\\\r\nline3",',
			"  `multi\r\nline \\${ok} \\`done\\``, ",
			'  Terminal("link", { href: "https://example.com/" + "p" + 2 }),',
			")",
		].join("\n");
		const expected = rr.Diagram(
			"ab12",
			"3x",
			"x3-3",
			rr.Choice(1, "no", "yes"),
			"\n\r\t\b\f\v\0'\"\\/AB\u{1F600}",
			"line1line2line3",
			"multi\nline ${ok} `done`",
			rr.Terminal("link", { href: "https://example.com/p2" }),
		);
		assert.equal(parseJsExpr(src, rr).toString(), expected.toString());
	});

	it("handles long flat concatenation chains without overflowing the stack", () => {
		const expr = `Diagram(${Array(1000).fill('"a"').join(" + ")})`;
		assert.equal(parseJsExpr(expr, rr).toString(), rr.Diagram("a".repeat(1000)).toString());
	});

	it("rejects unsupported syntax without invoking any constructor", () => {
		const invalid = [
			"",
			"   // only a comment",
			";",
			'"hello"',
			"42",
			'Terminal("a")',
			'Diagram(Diagram("a"))',
			'Diagram(ComplexDiagram("a"))',
			'Diagram("a"); Diagram("b")',
			'Diagram("a"), Diagram("b")',
			"alert(1)",
			'Diagram("a", alert(1))',
			'eval("Diagram()")',
			'Function("return 1")()',
			'import("node:fs")',
			"constructor()",
			"toString()",
			"__proto__()",
			'Diagram("a").toString()',
			'Diagram["constructor"]',
			"Diagram`a`",
			"Diagram",
			"new Diagram",
			"new (Diagram)()",
			"new Date()",
			"Diagram(window)",
			"Diagram(this)",
			"const x = 1; Diagram(x)",
			'(() => Diagram("a"))()',
			'Diagram(["a"])',
			"Diagram(`${1}`)",
			'Diagram(1 ? "a" : "b")',
			'Diagram(x = "a")',
			"Diagram(1 - 2)",
			"Diagram(1 * 2)",
			"Diagram(1++2)",
			"Diagram(++1)",
			"Diagram(--1)",
			"Diagram(1 += 2)",
			"Diagram(07)",
			"Diagram(0x10)",
			"Diagram(10n)",
			"Diagram(1e)",
			"Diagram(1e309)",
			"Diagram(1e308 + 1e308)",
			"Diagram(1..toString())",
			"Diagram(NaN)",
			"Diagram(Infinity)",
			'Diagram("unterminated',
			'Diagram("raw\nnewline")',
			"Diagram(`unterminated",
			'Diagram("\\1")',
			'Diagram("\\01")',
			'Diagram("\\x4")',
			'Diagram("\\u123")',
			'Diagram("\\u{}")',
			'Diagram("\\u{110000}")',
			'/* unterminated Diagram("a")',
			'Diagram("a") /* unterminated',
			'Diagram(Terminal("a", { __proto__: "x" }))',
			'Diagram(Terminal("a", { constructor: "x" }))',
			'Diagram(Terminal("a", { toString: "x" }))',
			'Diagram(Terminal("a", { unknown: "x" }))',
			'Diagram(Terminal("a", { ["href"]: "#a" }))',
			'Diagram(Terminal("a", { `href`: "#a" }))',
			'Diagram(Terminal("a", { href }))',
			'Diagram(Terminal("a", { ...x }))',
			'Diagram(Terminal("a", { get href() { return "#a"; } }))',
			'Diagram(Terminal("a", { href() {} }))',
			'Diagram(Terminal("a", { title: ["<b>x</b>"] }))',
			'Diagram(Terminal("a", { title: 123 }))',
			'Diagram(Block({ width: "10" }))',
			'Diagram(Block({ needsSpace: "false" }))',
			'Diagram(Start({ type: null }))',
			'Diagram(+"1")',
			'Diagram(-"1")',
			"Diagram(true + 1)",
			'Diagram({} + "a")',
			'Diagram(Terminal("a") + "b")',
			'Diagram(Terminal("a", { href: Terminal("b") }))',
			'Style("x")',
			'Diagram(Style("x"))',
			'Diagram(new Style("x"))',
			"Diagram({ style: 123 })",
			'Diagram({ style: Style("x") })',
			'Diagram("a", , "b")',
			`${"(".repeat(300)}Diagram("a")${")".repeat(300)}`,
			`Diagram(${"Sequence(".repeat(300)}"a"${")".repeat(300)})`,
		];

		// Parse-time failures must never invoke a single constructor; eval-time
		// type errors on operands like `Terminal("a") + "b"` still throw SyntaxError.
		const evalTimeCases = new Set([
			'Diagram(Terminal("a") + "b")',
			'Diagram(Terminal("a", { href: Terminal("b") }))',
		]);

		for (const src of invalid) {
			let calls = 0;
			const spy = {};
			for (const [k, fn] of Object.entries(rr)) {
				spy[k] = (...args) => {
					calls++;
					return fn(...args);
				};
			}
			assert.throws(() => parseJsExpr(src, spy), SyntaxError, `expected SyntaxError for: ${src}`);
			if (!evalTimeCases.has(src)) {
				assert.equal(calls, 0, `expected no constructor calls for: ${src}`);
			}
		}
		assert.throws(() => parseJsExpr(123, rr), TypeError);
	});

	it("still fails cleanly if an options object is passed as a diagram child and filters bad hrefs", () => {
		assert.throws(() => parseJsExpr('Diagram({ href: "#a" })', rr), TypeError);
		assert.throws(() => parseJsExpr('Diagram({ style: "x", href: "#a" })', rr), TypeError);
		assert.throws(() => parseJsExpr('Diagram(Optional({ style: "x" }))', rr), TypeError);
		const svg = parseJsExpr('Diagram(Terminal("x", { href: "javascript:alert(1)" }))', rr).toString();
		assert.ok(!svg.includes("<a "));
		assert.ok(svg.includes('data-bad-url="javascript:alert(1)"'));
	});
});
