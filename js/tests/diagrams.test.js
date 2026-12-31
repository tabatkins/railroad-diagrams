import { describe, it, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import * as rrMod from "../railroad.js";
import rr, {
	Options,
	RailroadOptions,
	DEFAULT_STYLE,
	DiagramItem,
	SvgElement,
	Diagram,
	ComplexDiagram,
	Sequence,
	Stack,
	OptionalSequence,
	AlternatingSequence,
	Choice,
	HorizontalChoice,
	MultipleChoice,
	Optional,
	OneOrMore,
	ZeroOrMore,
	Group,
	Start,
	End,
	Terminal,
	NonTerminal,
	Comment,
	Skip,
	Block,
	TextDiagram,
} from "../railroad.js";

const DEFAULT_OPTIONS = {
	...Options,
	TEXT_PARTS: { ...Options.TEXT_PARTS },
	ALLOWED_SCHEMES: [...Options.ALLOWED_SCHEMES],
};

function resetOptions() {
	Object.assign(Options, DEFAULT_OPTIONS, {
		TEXT_PARTS: { ...DEFAULT_OPTIONS.TEXT_PARTS },
		ALLOWED_SCHEMES: [...DEFAULT_OPTIONS.ALLOWED_SCHEMES],
	});
}

describe("SVG rendering and components", () => {
	beforeEach(resetOptions);
	afterEach(resetOptions);

	it("renders basic diagrams via both constructors and default helper functions", () => {
		const d1 = new Diagram("foo", new Choice(0, "bar", "baz"));
		const d2 = rr.Diagram("foo", rr.Choice(0, "bar", "baz"));
		const svg = d1.toString();
		assert.equal(svg, d2.toString());
		assert.match(svg, /^<svg class="railroad-diagram" height="[0-9.]+" viewBox="0 0 [0-9.]+ [0-9.]+" width="[0-9.]+">/);
		assert.ok(svg.includes(" />\n"));
		assert.ok(!svg.includes("xmlns="));

		// Minimal named-entity HTML/XML escaping (no markdown numeric entities).
		const escaped = rr.Diagram(
			rr.Terminal("<a & \"b\" 'c' [*_]>", { href: "https://example.com?a=1&b=2<3>", title: 'x & "y"' }),
		).toString();
		assert.ok(escaped.includes("&lt;a &amp; \"b\" 'c' [*_]&gt;</text>"));
		assert.ok(escaped.includes('xlink:href="https://example.com?a=1&amp;b=2&lt;3&gt;"'));
		assert.ok(escaped.includes('<title>x &amp; "y"</title>'));
		assert.ok(!escaped.includes("&#"));
	});

	it("handles toStandalone CSS options and cleans up attributes", () => {
		const d = rr.Diagram("foo", rr.NonTerminal("bar"));
		const standalone = d.toStandalone();
		assert.ok(standalone.includes('xmlns="http://www.w3.org/2000/svg"'));
		assert.ok(standalone.includes('xmlns:xlink="http://www.w3.org/1999/xlink"'));
		assert.match(standalone, /^<svg [^>]+>\n<style>\/\* <!\[CDATA\[ \*\/\n@scope \{\n:scope \{\n/);
		assert.ok(standalone.includes("\npath {\n"));
		assert.ok(standalone.includes("\ng.diagram-text:hover path.diagram-text {\n"));
		assert.ok(standalone.includes("}\n}\n/* ]]> */\n</style>\n<g "));
		assert.ok(!standalone.includes("svg.railroad-diagram"));
		assert.ok(standalone.includes("/*font-style: italic;*/"));
		assert.ok(DEFAULT_STYLE.includes("svg.railroad-diagram {"));
		assert.ok(DEFAULT_STYLE.includes("path.diagram-text"));

		// AST nodes hold no SVG attrs, and SvgElement.toStandalone() does not mutate its source element.
		assert.equal("attrs" in d, false);
		const formatted = d.format();
		formatted.toStandalone();
		assert.equal(formatted.attrs.xmlns, undefined);
		assert.equal(formatted.attrs["xmlns:xlink"], undefined);
		assert.ok(!d.toString().includes("<style>"));
		assert.ok(!d.toString().includes("xmlns="));

		// Custom CSS overrides DEFAULT_STYLE and is wrapped in @scope as the first child of <svg>.
		const custom = d.toStandalone(":scope { fill: red; }");
		assert.match(
			custom,
			/^<svg [^>]+>\n<style>\/\* <!\[CDATA\[ \*\/\n@scope \{\n:scope \{ fill: red; \}\n\}\n\/\* \]\]> \*\/\n<\/style>\n<g /,
		);
		assert.ok(!custom.includes("hsl(30,20%,95%)"));

		// Empty string omits <style>.
		const noCss = d.toStandalone("");
		assert.ok(!noCss.includes("<style>"));
		assert.ok(noCss.includes('xmlns="http://www.w3.org/2000/svg"'));
	});

	it("constructs ComplexDiagram as a Diagram subclass preserving explicit Start", () => {
		const d = new ComplexDiagram("a");
		assert.ok(d instanceof ComplexDiagram);
		assert.ok(d instanceof Diagram);
		assert.ok(d.items[0] instanceof Start);
		assert.equal(d.items[0].type, "complex");
		assert.ok(d.items[d.items.length - 1] instanceof End);
		assert.equal(d.items[d.items.length - 1].type, "complex");

		const labeled = rr.ComplexDiagram(rr.Start({ type: "complex", label: "Rule" }), "a");
		assert.ok(labeled.toString().includes("Rule"));
		assert.ok(labeled.toText().includes("Rule"));
	});

	it("handles empty Diagram, ComplexDiagram, and Sequence", () => {
		for (const d of [rr.Diagram(), rr.ComplexDiagram(), rr.Diagram(rr.Sequence())]) {
			assert.match(d.toString(), /^<svg /);
			assert.ok(d.toText().trim().length > 0);
		}
	});

	it("renders leaf classes, href, title, and DOM toSVG() cleanly", () => {
		const d = rr.Diagram(
			rr.Terminal("t", { href: "#t", title: "term tip", cls: "custom" }),
			rr.NonTerminal("nt", { href: "#nt", title: "nt tip" }),
			rr.Comment("c", { href: "#c", title: "comment tip", cls: "note" }),
		);
		const svg = d.toString();
		assert.ok(svg.includes('class="terminal custom"'));
		assert.ok(svg.includes('class="non-terminal"'));
		assert.ok(svg.includes('class="comment note"'));
		assert.ok(svg.includes('xlink:href="#t"'));
		assert.ok(svg.includes("<title>term tip</title>"));
		assert.ok(svg.includes("<title>nt tip</title>"));
		assert.ok(svg.includes("<title>comment tip</title>"));

		// Default leaf classes have no trailing spaces.
		const plain = rr.Diagram(rr.Terminal("a"), rr.NonTerminal("b"), rr.Comment("c")).toString();
		assert.ok(plain.includes('class="terminal"'));
		assert.ok(plain.includes('class="non-terminal"'));
		assert.ok(plain.includes('class="comment"'));

		// Mock minimal document to verify toSVG() doesn't crash on <title>.
		const prevDocument = globalThis.document;
		globalThis.document = {
			createElementNS(_ns, tag) {
				return {
					tagName: tag,
					attrs: {},
					children: [],
					textContent: "",
					setAttribute(k, v) { this.attrs[k] = v; },
					setAttributeNS(_ns2, k, v) { this.attrs[k] = v; },
					appendChild(child) { this.children.push(child); return child; },
				};
			},
		};
		try {
			const el = d.toSVG();
			assert.equal(el.tagName, "svg");
		} finally {
			globalThis.document = prevDocument;
		}
	});

	it("coerces leaf titles, escapes non-element SvgElement children, and stringifies href once", () => {
		for (const make of [rr.Terminal, rr.NonTerminal, rr.Comment]) {
			const arrNode = make("x", { title: ["<b>hi & bye</b>"] });
			assert.equal(arrNode.title, "<b>hi & bye</b>");
			const svg = rr.Diagram(arrNode).toString();
			assert.ok(svg.includes("<title>&lt;b&gt;hi &amp; bye&lt;/b&gt;</title>"));
			assert.ok(!svg.includes("<b>"));

			const numNode = make("x", { title: 123 });
			assert.equal(numNode.title, "123");
			assert.ok(rr.Diagram(numNode).toString().includes("<title>123</title>"));

			const nullNode = make("x", { title: null });
			assert.equal(nullNode.title, null);
			assert.ok(!rr.Diagram(nullNode).toString().includes("<title>"));

			const undefNode = make("x", { title: undefined });
			assert.equal(undefNode.title, undefined);
			assert.ok(!rr.Diagram(undefNode).toString().includes("<title>"));

			// Post-construction mutation is still coerced and escaped.
			const mutated = make("x");
			mutated.title = [new SvgElement("b", {}, "raw")];
			const mutatedSvg = rr.Diagram(mutated).toString();
			assert.ok(!mutatedSvg.includes("<b>"));
			assert.ok(mutatedSvg.includes("&lt;b&gt;raw&lt;/b&gt;"));
		}

		const mixed = new SvgElement("title", {}, ["<b>hi</b>", 42, new SvgElement("tspan", {}, "<ok>")]);
		assert.equal(mixed.toString(), "<title>&lt;b&gt;hi&lt;/b&gt;42<tspan>&lt;ok&gt;</tspan>\n</title>\n");

		const prevDocument = globalThis.document;
		globalThis.document = {
			createElementNS(_ns, tag) {
				return {
					tagName: tag,
					attrs: {},
					nsAttrs: {},
					children: [],
					textContent: "",
					setAttribute(k, v) {
						this.attrs[k] = v;
					},
					setAttributeNS(_ns, k, v) {
						this.nsAttrs[k] = v;
					},
					appendChild(child) {
						this.children.push(child);
						return child;
					},
				};
			},
			createTextNode(text) {
				return { nodeType: 3, text };
			},
		};
		try {
			const dom = mixed.toSVG();
			assert.deepEqual(dom.children[0], { nodeType: 3, text: "<b>hi</b>" });
			assert.deepEqual(dom.children[1], { nodeType: 3, text: "42" });
			assert.equal(dom.children[2].tagName, "tspan");
			assert.equal(dom.children[2].textContent, "<ok>");

			// SVG() ignores inherited properties on attrs.
			const inherited = Object.create({ onclick: "bad()", "xlink:href": "javascript:bad()" });
			inherited.class = "ok";
			const ownOnly = new SvgElement("g", inherited).toSVG();
			assert.deepEqual(ownOnly.attrs, { class: "ok" });
			assert.deepEqual(ownOnly.nsAttrs, {});
		} finally {
			globalThis.document = prevDocument;
		}

		let calls = 0;
		const statefulHref = {
			toString() {
				calls++;
				return calls === 1 ? "https://example.com" : "javascript:alert(1)";
			},
		};
		const hrefSvg = rr.Diagram(rr.Terminal("x", { href: statefulHref })).toString();
		assert.equal(calls, 1);
		assert.ok(hrefSvg.includes('xlink:href="https://example.com"'));
		assert.ok(!hrefSvg.includes("javascript:"));
	});

	it("respects Block options including needsSpace", () => {
		const b = new Block({ width: 60, up: 20, height: 10, down: 15, needsSpace: false });
		assert.equal(b.width, 60);
		assert.equal(b.up, 20);
		assert.equal(b.height, 10);
		assert.equal(b.down, 15);
		assert.equal(b.needsSpace, false);
		assert.match(rr.Diagram(b).toString(), /<rect /);

		const clamped = new Block({ width: -10, up: -0, height: 10000, down: 25000 });
		assert.deepEqual([clamped.width, clamped.up, clamped.height, clamped.down], [0, 0, 10000, 10000]);
		assert.ok(Object.is(clamped.up, 0));

		const extreme = new Block({ width: NaN, up: -Infinity, height: Infinity, down: "50" });
		assert.deepEqual([extreme.width, extreme.up, extreme.height, extreme.down], [0, 0, 10000, 50]);

		const fractional = new Block({ width: 0.5, up: 9999.5, height: 10000.5, down: -1e308 });
		assert.deepEqual([fractional.width, fractional.up, fractional.height, fractional.down], [0.5, 9999.5, 10000, 0]);

		// Post-construction mutations are also clamped during SVG layout.
		b.width = -5;
		b.up = 20000;
		b.height = NaN;
		b.down = Infinity;
		const rectLine = rr.Diagram(b).toString().split("\n").find((l) => l.startsWith("<rect "));
		assert.ok(rectLine);
		assert.ok(rectLine.includes('width="0"'));
		assert.ok(rectLine.includes('height="20000"'));
	});

	it("accepts boolean and 'skip' for Optional and ZeroOrMore", () => {
		assert.equal(rr.Diagram(rr.Optional("a")).toString(), rr.Diagram(rr.Optional("a", false)).toString());
		assert.equal(rr.Diagram(rr.Optional("a", true)).toString(), rr.Diagram(rr.Optional("a", "skip")).toString());
		assert.notEqual(rr.Diagram(rr.Optional("a", false)).toString(), rr.Diagram(rr.Optional("a", true)).toString());
		assert.equal(
			rr.Diagram(rr.ZeroOrMore("a", ",", true)).toString(),
			rr.Diagram(rr.ZeroOrMore("a", ",", "skip")).toString(),
		);
		assert.throws(() => rr.Optional("a", "nope"), RangeError);
	});

	it("handles single-item fallbacks and validates invalid inputs", () => {
		const optSeq1 = rr.OptionalSequence("a");
		assert.ok(optSeq1 instanceof Sequence);
		assert.equal(optSeq1.items[0].text, "a");

		const altSeq1 = rr.AlternatingSequence("a");
		assert.ok(altSeq1 instanceof Sequence);
		assert.equal(altSeq1.items[0].text, "a");

		const horiz1 = rr.HorizontalChoice("a");
		assert.ok(horiz1 instanceof Sequence);
		assert.equal(horiz1.items[0].text, "a");

		assert.throws(() => rr.Stack(), RangeError);
		assert.throws(() => rr.OptionalSequence(), RangeError);
		assert.throws(() => rr.AlternatingSequence(), RangeError);
		assert.throws(() => rr.AlternatingSequence("a", "b", "c"), RangeError);
		assert.throws(() => rr.HorizontalChoice(), RangeError);
		assert.throws(() => rr.Choice("0", "a"), TypeError);
		assert.throws(() => rr.Choice(-1, "a"), RangeError);
		assert.throws(() => rr.Choice(2, "a", "b"), RangeError);
		assert.throws(() => rr.MultipleChoice(0, "invalid", "a"), SyntaxError);
		assert.throws(() => rr.MultipleChoice(5, "any", "a"), RangeError);
		assert.throws(() => rr.Start({ type: "invalid" }), RangeError);
		assert.throws(() => rr.End({ type: "invalid" }), RangeError);
	});

	it("tags every node wrapper element with its kebab-case class", () => {
		const svg = rr.Diagram(
			rr.Sequence("a", rr.NonTerminal("b")),
			rr.Stack("c", "d"),
			rr.OptionalSequence("e", "f"),
			rr.AlternatingSequence("g", "h"),
			rr.Choice(0, "i", "j"),
			rr.MultipleChoice(0, "any", "k", "l"),
			rr.HorizontalChoice("m", "n"),
			rr.OneOrMore("o", rr.Comment("p")),
			rr.Group("q", "lbl"),
			rr.Skip(),
			rr.Block(),
		).toString();
		for (const cls of [
			"railroad-diagram",
			"start",
			"end",
			"sequence",
			"stack",
			"optional-sequence",
			"alternating-sequence",
			"choice",
			"multiple-choice",
			"horizontal-choice",
			"one-or-more",
			"group",
			"terminal",
			"non-terminal",
			"comment",
			"skip",
			"block",
		]) {
			assert.ok(svg.includes(`class="${cls}"`), `missing class ${cls}`);
		}
	});

	it("clamps HorizontalChoice SVG tracks so they do not backtrack", () => {
		const termSvg = rr.Diagram(rr.HorizontalChoice(rr.Stack("1", "2"), "3")).toString();
		assert.ok(termSvg.includes('d="M158.5 60h38.5a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10"'));
		assert.ok(termSvg.includes('d="M138.5 80a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10"'));

		const commentSvg = rr.Diagram(rr.HorizontalChoice(rr.Stack("1", "2"), rr.Comment("x"))).toString();
		assert.ok(commentSvg.includes('d="M158.5 60h27a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10"'));

		const flatBlockSvg = rr.Diagram(
			rr.HorizontalChoice(rr.Stack("1", "2"), rr.Block({ width: 40, up: 0, height: 0, down: 0 })),
		).toString();
		assert.ok(flatBlockSvg.includes('d="M158.5 60h50a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10"'));

		const skipLastSvg = rr.Diagram(rr.HorizontalChoice(rr.Stack("1", "2"), rr.Skip())).toString();
		assert.ok(skipLastSvg.includes('d="M158.5 60h0a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10"'));
		assert.ok(skipLastSvg.includes('<g class="skip">\n<path d="M158.5 40h10" />\n</g>'));
		assert.ok(skipLastSvg.includes('d="M168.5 40h10"'));

		const skipFirstSvg = rr.Diagram(rr.HorizontalChoice(rr.Skip(), "a")).toString();
		assert.ok(skipFirstSvg.includes('d="M40 40a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10h0"'));
		assert.ok(skipFirstSvg.includes('<g class="skip">\n<path d="M50 40h10" />\n</g>'));
		assert.ok(skipFirstSvg.includes('d="M60 20a10 10 0 0 1 10 10v0a10 10 0 0 0 10 10"'));
		assert.ok(skipFirstSvg.includes('d="M80 60h38.5a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10"'));

		const skipEndsSvg = rr.Diagram(rr.HorizontalChoice(rr.Skip(), "3", rr.Skip())).toString();
		assert.ok(skipEndsSvg.includes('d="M40 40a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10h68.5"'));
		assert.ok(skipEndsSvg.includes('d="M60 20a10 10 0 0 1 10 10v0a10 10 0 0 0 10 10"'));
		assert.ok(skipEndsSvg.includes('d="M80 60h68.5a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10"'));
		assert.ok(skipEndsSvg.includes('d="M128.5 40a10 10 0 0 1 10 10v0a10 10 0 0 0 10 10"'));

		const tallLastSvg = rr.Diagram(
			rr.HorizontalChoice(
				rr.Stack("1", "2"),
				rr.Block({ width: 0, up: 0, height: 20, down: 0, needsSpace: false }),
			),
		).toString();
		assert.ok(tallLastSvg.includes('d="M158.5 68h0a10 10 0 0 0 10 -10v-8a10 10 0 0 1 10 -10"'));

		const levelSvg = rr.Diagram(
			rr.HorizontalChoice(rr.Block({ width: 20, up: 0, height: 20, down: 0 }), "3"),
		).toString();
		assert.ok(levelSvg.includes('d="M90 60h20"'));
		assert.ok(levelSvg.includes('d="M110 60h38.5a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10"'));
	});

	it("walks all nodes including unlabeled Group without crashing", () => {
		const d = rr.Diagram(
			rr.Sequence("a", rr.Group(rr.OneOrMore("b", "c"), "grp")),
			rr.Group("d"),
		);
		const visited = [];
		d.walk((node) => visited.push(node.constructor.name));
		assert.deepEqual(visited, [
			"Diagram",
			"Start",
			"Sequence",
			"Terminal",
			"Group",
			"OneOrMore",
			"Terminal",
			"Terminal",
			"Comment",
			"Group",
			"Terminal",
			"End",
		]);
	});

	it("honors padding arguments and Options settings", () => {
		const d1 = rr.Diagram("a").format(10);
		const d2 = rr.Diagram("a").format(10, 20);
		const d3 = rr.Diagram("a").format(10, 20, 30);
		const d4 = rr.Diagram("a").format(10, 20, 30, 40);
		assert.equal(d2.attrs.width - d1.attrs.width, 20);
		assert.equal(d3.attrs.height - d2.attrs.height, 20);
		assert.equal(d4.attrs.width - d3.attrs.width, 20);

		Options.DEBUG = true;
		Options.DIAGRAM_CLASS = "custom-rr";
		Options.STROKE_ODD_PIXEL_LENGTH = false;
		Options.INTERNAL_ALIGNMENT = "left";
		const svgLeft = rr.Diagram(rr.Choice(0, "short", "much longer terminal")).toString();
		assert.ok(svgLeft.includes('class="custom-rr"'));
		assert.ok(!svgLeft.includes("translate(.5 .5)"));
		assert.ok(svgLeft.includes("data-updown="));

		Options.INTERNAL_ALIGNMENT = "right";
		const svgRight = rr.Diagram(rr.Choice(0, "short", "much longer terminal")).toString();
		assert.notEqual(svgLeft, svgRight);
	});

	it("exposes aligned APIs (SvgElement separation, DEFAULT_STYLE, container style, Choice.default, CLI)", () => {
		const sample = rr.Diagram("a");
		assert.equal("attrs" in sample, false);
		assert.equal("children" in sample, false);
		assert.equal("width" in sample, false);
		assert.ok(sample.format() instanceof SvgElement);

		const c = rr.Choice(1, "a", "b");
		assert.equal(c.normal, 1);
		assert.equal(c.default, 1);
		assert.ok(c.toText().includes("a"));

		const mc = rr.MultipleChoice(0, "any", "a", "b");
		assert.equal(mc.normal, 0);
		assert.equal(mc.default, 0);

		assert.equal("Style" in rr, false);
		assert.equal("Style" in rrMod, false);
		assert.equal(Options.ALLOW_STYLE, false);
		assert.equal(rr.Diagram("foo").style, undefined);
		assert.equal(rr.Diagram("foo", {}).style, undefined);
		assert.equal(rr.Diagram("foo", { style: null }).style, undefined);
		const d = rr.Diagram("foo", { style: ":scope { background: white; }" });
		assert.equal(d.style, ":scope { background: white; }");
		assert.equal(d.toString(), rr.Diagram("foo").toString());
		assert.equal(d.toStandalone(), rr.Diagram("foo").toStandalone());
		assert.equal(d.toStandalone("path { stroke: blue; }"), rr.Diagram("foo").toStandalone("path { stroke: blue; }"));
		const styleBlock = "<style>/* <![CDATA[ */\n@scope {\n:scope { background: white; }\n}\n/* ]]> */\n</style>\n";
		const styledSvg = d.toString({ ALLOW_STYLE: true });
		assert.ok(styledSvg.endsWith(`</g>\n${styleBlock}</svg>\n`));
		const styledStandalone = d.toStandalone(undefined, { ALLOW_STYLE: true });
		assert.match(styledStandalone, /^<svg [^>]+>\n<style>\/\* <!\[CDATA\[ \*\/\n@scope \{\n:scope \{\n/);
		assert.ok(styledStandalone.endsWith(`</g>\n${styleBlock}</svg>\n`));
		assert.equal(d.toText(), rr.Diagram("foo").toText());

		const cd = rr.ComplexDiagram("foo", { style: ":scope { color: teal; }" });
		assert.equal(cd.style, ":scope { color: teal; }");
		assert.ok(cd.toString({ ALLOW_STYLE: true }).includes("@scope {\n:scope { color: teal; }\n}"));
		assert.ok(
			!rr.Diagram(rr.Sequence("a", { style: "" }), rr.Terminal("b", { style: "" }), { style: "" })
				.toString({ ALLOW_STYLE: true })
				.includes("<style"),
		);
		const plainEnd = rr.Diagram("foo").format().children[0].children.find(el => el.attrs?.class === "end");
		assert.equal(plainEnd.tagName, "g");
		assert.deepEqual(plainEnd.children.map(el => el.tagName), ["path"]);

		const nested = rr.Diagram(
			rr.Start({ label: "s", style: "/* start */" }),
			rr.Terminal("t", { style: "/* term */" }),
			rr.NonTerminal("nt", { style: "/* nt */" }),
			rr.Comment("cm", { style: "/* comment */" }),
			rr.Skip(),
			rr.Block({ style: "/* block */" }),
			rr.Sequence("a", "b", { style: "path { stroke: red; }" }),
			rr.Stack("s1", "s2", { style: "/* stack */" }),
			rr.OptionalSequence("o1", "o2", { style: "/* optseq */" }),
			rr.AlternatingSequence("x", "y", { style: "/* altseq */" }),
			rr.Choice(0, "c", { style: "rect { fill: pink; }" }),
			rr.MultipleChoice(0, "any", "m1", "m2", { style: "/* mchoice */" }),
			rr.HorizontalChoice("h1", "h2", { style: "/* hchoice */" }),
			rr.Optional("opt", { style: "/* opt */" }),
			rr.OneOrMore("p", ",", { style: "/* plus */" }),
			rr.ZeroOrMore("z", ",", "skip", { style: "/* star */" }),
			rr.Group("d", "lbl", { style: "text { fill: green; }" }),
			rr.End({ style: "/* end */" }),
			{ style: ":scope { background: ivory; }" },
		);
		const unstyled = rr.Diagram(
			rr.Start({ label: "s" }),
			rr.Terminal("t"),
			rr.NonTerminal("nt"),
			rr.Comment("cm"),
			rr.Skip(),
			rr.Block(),
			rr.Sequence("a", "b"),
			rr.Stack("s1", "s2"),
			rr.OptionalSequence("o1", "o2"),
			rr.AlternatingSequence("x", "y"),
			rr.Choice(0, "c"),
			rr.MultipleChoice(0, "any", "m1", "m2"),
			rr.HorizontalChoice("h1", "h2"),
			rr.Optional("opt"),
			rr.OneOrMore("p", ","),
			rr.ZeroOrMore("z", ",", "skip"),
			rr.Group("d", "lbl"),
			rr.End(),
		);
		assert.equal(nested.toString(), unstyled.toString());
		assert.ok(!nested.toString().includes("<style"));
		assert.equal(nested.toText(), unstyled.toText());
		const nestedTypes = [];
		const unstyledTypes = [];
		nested.walk(n => nestedTypes.push(n.constructor.name));
		unstyled.walk(n => unstyledTypes.push(n.constructor.name));
		assert.deepEqual(nestedTypes, unstyledTypes);
		assert.equal(nested.toStandalone().split("<style>").length - 1, 1);
		const nestedEl = nested.format(undefined, undefined, undefined, undefined, { ALLOW_STYLE: true });
		assert.deepEqual(nestedEl.children.map(el => el.tagName), ["g", "style"]);
		assert.equal(nestedEl.children[1].children, "@scope {\n:scope { background: ivory; }\n}");
		const childGroups = cls => nestedEl.children[0].children.filter(el => el.tagName === "g" && el.attrs.class === cls);
		for (const [cls, count] of [
			["start", 1],
			["end", 1],
			["terminal", 1],
			["non-terminal", 1],
			["comment", 1],
			["block", 1],
			["sequence", 1],
			["stack", 1],
			["optional-sequence", 1],
			["alternating-sequence", 1],
			["choice", 3],
			["multiple-choice", 1],
			["horizontal-choice", 1],
			["one-or-more", 1],
			["group", 1],
		]) {
			const groups = childGroups(cls);
			assert.equal(groups.length, count, cls);
			for (const g of groups) {
				assert.equal(g.children.at(-1).tagName, "style", cls);
			}
		}
		assert.equal(nested.toString({ ALLOW_STYLE: true }).split("<style>").length - 1, 18);
		assert.equal(rr.Skip().style, undefined);
		assert.equal(rr.Skip({ style: "x" }).style, undefined);

		// Single-item fallbacks preserve style on the returned Sequence.
		for (const Ctor of [OptionalSequence, HorizontalChoice, AlternatingSequence]) {
			const single = new Ctor("a", { style: "/* one */" });
			assert.ok(single instanceof Sequence);
			assert.equal(single.style, "/* one */");
			assert.ok(rr.Diagram(single).toString({ ALLOW_STYLE: true }).includes("@scope {\n/* one */\n}"));
		}

		// Fixed-slot containers accept { style } with omitted middle optional args.
		const optNoSkip = rr.Optional("a", { style: "/* o1 */" });
		assert.equal(optNoSkip.normal, 1);
		assert.equal(optNoSkip.style, "/* o1 */");
		const optSkip = rr.Optional("a", "skip", { style: "/* o2 */" });
		assert.equal(optSkip.normal, 0);
		assert.equal(optSkip.style, "/* o2 */");
		const oomNoRep = rr.OneOrMore("a", { style: "/* p */" });
		assert.ok(oomNoRep.rep instanceof Skip);
		assert.equal(oomNoRep.style, "/* p */");
		const zomNoRep = rr.ZeroOrMore("a", { style: "/* z1 */" });
		assert.equal(zomNoRep.normal, 1);
		assert.equal(zomNoRep.style, "/* z1 */");
		assert.equal(zomNoRep.items[1].style, undefined);
		assert.ok(zomNoRep.items[1].rep instanceof Skip);
		const zomWithRep = rr.ZeroOrMore("a", ",", { style: "/* z2 */" });
		assert.equal(zomWithRep.normal, 1);
		assert.equal(zomWithRep.style, "/* z2 */");
		assert.equal(zomWithRep.items[1].rep.text, ",");
		const grpNoLabel = rr.Group("a", { style: "/* g */" });
		assert.equal(grpNoLabel.label, undefined);
		assert.equal(grpNoLabel.style, "/* g */");
		const optObjItem = rr.Optional({ style: "x" }, "skip");
		assert.equal(optObjItem.items.length, 2);
		assert.equal(optObjItem.style, undefined);
		const zomObjRep = rr.ZeroOrMore("a", { style: "x" }, "skip");
		assert.equal(zomObjRep.items[1].style, undefined);

		// Invalid container options throw TypeError; options-only non-empty containers throw RangeError.
		for (const bad of [
			() => rr.Diagram("a", { style: 123 }),
			() => rr.Sequence("a", { style: ["x"] }),
			() => rr.Group("a", { style: true }),
			() => rr.Terminal("a", { style: 123 }),
			() => rr.NonTerminal("a", { style: 123 }),
			() => rr.Comment("a", { style: 123 }),
			() => rr.Block({ style: 123 }),
			() => rr.Start({ style: 123 }),
			() => rr.End({ style: 123 }),
			() => rr.Diagram({ href: "#a" }),
			() => rr.Diagram("a", { style: "x", extra: 1 }),
			() => rr.Group("a", "lbl", "css"),
			() => rr.Optional("a", false, "css"),
		]) {
			assert.throws(bad, TypeError);
		}
		for (const empty of [
			() => rr.Stack({ style: "x" }),
			() => rr.Choice(0, { style: "x" }),
			() => rr.MultipleChoice(0, "any", { style: "x" }),
			() => rr.OptionalSequence({ style: "x" }),
			() => rr.HorizontalChoice({ style: "x" }),
			() => rr.AlternatingSequence({ style: "x" }),
		]) {
			assert.throws(empty, RangeError);
		}

		const cliPath = fileURLToPath(new URL("../cli.js", import.meta.url));
		for (const mode of ["svg", "standalone", "unicode", "ascii"]) {
			const out = execFileSync(process.execPath, [cliPath, mode, "-e", "T: foo\nChoice: 0\n\tT: bar\n\tT: baz"], {
				encoding: "utf8",
			});
			assert.ok(out.trim().length > 0);
			if (mode === "svg" || mode === "standalone") {
				assert.match(out, /^<svg /);
			}
		}
		const kdlOut = execFileSync(process.execPath, [cliPath, "svg", "-e", 't "foo"; choice 0 { t bar; t baz }'], {
			encoding: "utf8",
		});
		assert.equal(kdlOut, rr.Diagram("foo", rr.Choice(0, "bar", "baz")).toString());
		assert.throws(
			() =>
				execFileSync(process.execPath, [cliPath, "svg", "-s", "expr", "-e", 'Diagram("foo")'], {
					encoding: "utf8",
					stdio: ["ignore", "pipe", "pipe"],
				}),
			/Unknown syntax 'expr'/,
		);
		assert.throws(() =>
			execFileSync(process.execPath, [cliPath, "svg", "-e", 'Diagram("foo")'], {
				encoding: "utf8",
				stdio: ["ignore", "pipe", "pipe"],
			}),
		);

		const { version } = JSON.parse(readFileSync(new URL("../package.json", import.meta.url), "utf8"));
		for (const flag of ["-V", "--version"]) {
			const out = execFileSync(process.execPath, [cliPath, flag], { encoding: "utf8" });
			assert.equal(out, `railroad-diagrams ${version}\n`);
		}
	});

	it("supports --allow-style, --allow-scheme, and --max-text-cells in CLI", async () => {
		const { runCli } = await import("../cli.js");
		const cliPath = fileURLToPath(new URL("../cli.js", import.meta.url));
		const capture = (argv, stdin = null) => {
			let out = "";
			const origWrite = process.stdout.write;
			process.stdout.write = (chunk) => {
				out += String(chunk);
				return true;
			};
			try {
				assert.equal(runCli(argv, stdin), 0);
			} finally {
				process.stdout.write = origWrite;
			}
			return out;
		};

		const help = capture(["--help"]);
		for (const flag of ["--allow-style", "--allow-scheme", "--max-text-cells"]) {
			assert.ok(help.includes(flag), `missing ${flag} in --help`);
		}

		const styled = "Style: path { stroke: red; }\nT: foo";
		for (const mode of ["svg", "standalone"]) {
			assert.ok(!capture([mode, "-s", "dsl", "-e", styled]).includes("stroke: red"));
			assert.ok(
				capture([mode, "-s", "dsl", "--allow-style", "-e", styled]).includes(
					"@scope {\npath { stroke: red; }\n}",
				),
			);
		}

		const linked = [
			't "mail" href="mailto:a@example.com"',
			't "call" href="tel:+15550100"',
			't "web" href="https://example.com"',
			't "bad" href="javascript:alert(1)"',
		].join("\n");
		for (const mode of ["svg", "standalone"]) {
			const defaultOut = capture([mode, "-s", "kdl", "-e", linked]);
			assert.ok(defaultOut.includes('data-bad-url="mailto:a@example.com"'));
			assert.ok(defaultOut.includes('data-bad-url="tel:+15550100"'));
			const allowedOut = capture([
				mode,
				"-s",
				"kdl",
				"--allow-scheme",
				"MAILTO",
				"--allow-scheme",
				"tel",
				"-e",
				linked,
			]);
			assert.ok(allowedOut.includes('xlink:href="mailto:a@example.com"'));
			assert.ok(allowedOut.includes('xlink:href="tel:+15550100"'));
			assert.ok(allowedOut.includes('xlink:href="https://example.com"'));
			assert.ok(allowedOut.includes('data-bad-url="javascript:alert(1)"'));
		}

		const td = rr.Diagram("foo").toTextDiagram();
		const cells = td.width * td.height;
		for (const mode of ["unicode", "ascii"]) {
			assert.ok(capture([mode, "-s", "dsl", "--max-text-cells", String(cells), "-e", "T: foo"]).length > 0);
			for (const limit of [String(cells - 1), "0"]) {
				assert.throws(
					() => capture([mode, "-s", "dsl", "--max-text-cells", limit, "-e", "T: foo"]),
					/MAX_TEXT_CELLS/,
				);
			}
			assert.ok(
				capture([mode, "-s", "dsl", "--max-text-cells", "0", "--max-text-cells", "none", "-e", "T: foo"])
					.length > 0,
			);
		}

		const oversized = `T: ${"x".repeat(350_000)}\n`;
		assert.throws(() => capture(["ascii", "-s", "dsl"], oversized), /MAX_TEXT_CELLS/);
		const uncapped = execFileSync(
			process.execPath,
			[cliPath, "ascii", "-s", "dsl", "--max-text-cells", "none"],
			{ input: oversized, encoding: "utf8", maxBuffer: 4 * 1024 * 1024 },
		);
		assert.ok(uncapped.length > 1_000_000);

		for (const argv of [
			["svg", "--allow-scheme", "", "-e", "T: foo"],
			["svg", "--allow-scheme"],
			["unicode", "--max-text-cells"],
			...["-1", "", "1.5", "+5", "1_000", "1e5", "abc", "None", "\u0661\u0662"].map((bad) => [
				"unicode",
				"--max-text-cells",
				bad,
				"-e",
				"T: foo",
			]),
		]) {
			assert.throws(() => runCli(argv), Error, JSON.stringify(argv));
		}
		assert.throws(
			() => runCli(["unicode", "--max-text-cells", "9007199254740992", "-e", "T: foo"]),
			/too large/,
		);
		assert.throws(
			() =>
				execFileSync(process.execPath, [cliPath, "unicode", "--max-text-cells", "-1", "-e", "T: foo"], {
					encoding: "utf8",
					stdio: ["ignore", "pipe", "pipe"],
				}),
			(err) => err.status === 1 && /Invalid --max-text-cells/.test(err.stderr),
		);

		// CLI text modes replace C0/C1 controls (except tab/LF/CR) with U+FFFD.
		const ctrlDsl = "T: a\x00\x01\x07\x08\x0e\x1b[31m\x1f\x7f\u0080\u009b31m\u009f \t\u00a0b\n";
		const expectedDsl = "a\uFFFD\uFFFD\uFFFD\uFFFD\uFFFD\uFFFD[31m\uFFFD\uFFFD\uFFFD\uFFFD31m\uFFFD \t\u00a0b";
		const ctrlKdl = 't "x\\u{0b}\\u{0c}\\u{85}\\ry"\n';
		const expectedKdl = "x\uFFFD\uFFFD\uFFFD\ry";
		for (const mode of ["unicode", "ascii"]) {
			assert.ok(capture([mode, "-s", "dsl"], ctrlDsl).includes(expectedDsl));
			assert.ok(capture([mode, "-s", "kdl"], ctrlKdl).includes(expectedKdl));
		}
		assert.ok(capture(["svg", "-s", "dsl"], "T: a\x1b\x7f\u009bb\n").includes(">a\uFFFD\x7f\u009bb</text>"));
	});

	it("sanitizes XML 1.0-illegal characters in SVG strings and DOM toSVG()", () => {
		const raw =
			"\x00\x01\x08\t\n\x0b\x0c\r\x0e\x1b\x1f \x7f\u0080\u009f" +
			"\uD800a\uDFFFb\uDC00\uD800c\uD83D\uD83D\uDE00\uFFFD\uFFFE\uFFFF\u{1F600}";
		const clean =
			"\uFFFD\uFFFD\uFFFD\t\n\uFFFD\uFFFD\r\uFFFD\uFFFD\uFFFD \x7f\u0080\u009f" +
			"\uFFFDa\uFFFDb\uFFFD\uFFFDc\uFFFD\u{1F600}\uFFFD\uFFFD\uFFFD\u{1F600}";

		const term = rr.Terminal(raw, { title: `tip:${raw}`, cls: `c:${raw}` });
		const d = rr.Diagram(
			rr.Start({ type: "simple", label: `lbl:${raw}` }),
			term,
			rr.NonTerminal(`nt:${raw}`),
			rr.Comment(`cm:${raw}`),
			{ style: `/* ${raw} */]]></style\f>` },
		);
		const opts = { ALLOW_STYLE: true, DIAGRAM_CLASS: `rr:${raw}` };
		const svg = d.toStandalone(`/* stand:${raw} */`, opts);
		assert.ok(svg.includes(`class="rr:${clean}"`));
		assert.ok(svg.includes(`class="terminal c:${clean}"`));
		assert.ok(svg.includes(`>${clean}</text>`));
		assert.ok(svg.includes(`<title>tip:${clean}</title>`));
		assert.ok(svg.includes(`>lbl:${clean}</text>`));
		assert.ok(svg.includes(`>nt:${clean}</text>`));
		assert.ok(svg.includes(`>cm:${clean}</text>`));
		assert.ok(svg.includes(`/* ${clean} */]]\\><\\/style\uFFFD>`));
		assert.ok(svg.includes(`/* stand:${clean} */`));

		// AST fields and library toText() output stay untouched.
		assert.equal(term.text, raw);
		assert.equal(term.title, `tip:${raw}`);
		assert.equal(term.cls, `c:${raw}`);
		assert.equal(d.style, `/* ${raw} */]]></style\f>`);
		assert.ok(rr.Diagram("a\x1b[31mb").toText().includes("\x1b[31m"));

		// DOM toSVG() sanitizes attributes, textContent (including <style>), and text-node children.
		const prevDocument = globalThis.document;
		globalThis.document = {
			createElementNS(_ns, tag) {
				return {
					tagName: tag,
					attrs: {},
					nsAttrs: {},
					children: [],
					textContent: "",
					setAttribute(k, v) { this.attrs[k] = v; },
					setAttributeNS(_ns2, k, v) { this.nsAttrs[k] = v; },
					appendChild(child) { this.children.push(child); return child; },
				};
			},
			createTextNode(text) {
				return { nodeType: 3, text };
			},
		};
		try {
			const dom = d.toSVG(opts);
			assert.equal(dom.attrs.class, `rr:${clean}`);
			const styleEl = dom.children.find((c) => c.tagName === "style");
			assert.equal(styleEl.textContent, `@scope {\n/* ${clean} */]]></style\uFFFD>\n}`);
			const termEl = dom.children[0].children.find((c) => c.attrs?.class?.startsWith("terminal "));
			assert.equal(termEl.attrs.class, `terminal c:${clean}`);
			assert.equal(termEl.children.find((c) => c.tagName === "text").textContent, clean);
			assert.equal(termEl.children.find((c) => c.tagName === "title").textContent, `tip:${clean}`);

			const rawEl = new SvgElement("a", { "xlink:href": "https://example.com/\x01" }, [`x\x00\uD800\u{1F600}`]).toSVG();
			assert.equal(rawEl.nsAttrs.href, "https://example.com/\uFFFD");
			assert.deepEqual(rawEl.children[0], { nodeType: 3, text: "x\uFFFD\uFFFD\u{1F600}" });
		} finally {
			globalThis.document = prevDocument;
		}
	});

	it("escapes style contents to prevent CDATA and </style> breakout", () => {
		const cases = [
			[
				"]]></style><script>alert(1)</script>",
				String.raw`]]\><\/style><script>alert(1)<\/script>`,
			],
			[
				"/* ]]> */<script>alert(1)</script><![CDATA[",
				String.raw`/* ]]\> */<script>alert(1)<\/script><![CDATA[`,
			],
			[
				"]]]]><img src=x onerror=alert(1)>",
				String.raw`]]]]\><img src=x onerror=alert(1)>`,
			],
			[
				"</style><script>1</script></STYLE ></StYlE/x></style\n></style\t></style\f></ style></svg><<//style>",
				"<\\/style><script>1<\\/script><\\/STYLE ><\\/StYlE/x><\\/style\n><\\/style\t><\\/style\uFFFD><\\/ style><\\/svg><<\\//style>",
			],
			[
				String.raw`text::after { content: "\</style> \\</style> \]]> \\]]>"; }`,
				String.raw`text::after { content: "\<\/style> \\<\/style> \]]\> \\]]\>"; }`,
			],
			[
				String.raw`text::after { content: "<\/style> ]]\>"; }`,
				String.raw`text::after { content: "<\/style> ]]\>"; }`,
			],
			["", ""],
			["/* unclosed", "/* unclosed"],
			["trailing ]]", "trailing ]]"],
			["trailing <", "trailing <"],
			[
				"svg > g > path { fill: red; } g { & rect { fill: blue; } } @media (width < 600px) and (height <= 800px) { a[x=']'][y='1']>b { opacity: 1; } }",
				"svg > g > path { fill: red; } g { & rect { fill: blue; } } @media (width < 600px) and (height <= 800px) { a[x=']'][y='1']>b { opacity: 1; } }",
			],
		];

		for (const [css, expectedBody] of cases) {
			const d = rr.Diagram("foo", { style: css });
			assert.equal(d.style, css);
			assert.ok(!expectedBody.includes("]]>"));
			assert.ok(!expectedBody.includes("</"));
			assert.ok(!d.toString().includes("<style"));
			if (!css) {
				assert.ok(!d.toString({ ALLOW_STYLE: true }).includes("<style"));
				assert.ok(!rr.Diagram("foo").toStandalone(css).includes("<style"));
				continue;
			}
			const expectedBlock = `<style>/* <![CDATA[ */\n@scope {\n${expectedBody}\n}\n/* ]]> */\n</style>\n`;

			const outputs = [d.toString({ ALLOW_STYLE: true }), rr.Diagram("foo").toStandalone(css)];
			for (const svg of outputs) {
				assert.ok(svg.includes(expectedBlock), `missing expected block for ${JSON.stringify(css)}`);
				assert.equal(svg.split("]]>").length - 1, 1);
				assert.equal(svg.match(/<\/style/gi)?.length, 1);
			}
		}

		// DOM toSVG() assigns raw CSS via textContent without parsing markup or escaping.
		const hostile = "]]></style><script>alert(1)</script>";
		const prevDocument = globalThis.document;
		globalThis.document = {
			createElementNS(_ns, tag) {
				return {
					tagName: tag,
					attrs: {},
					children: [],
					textContent: "",
					setAttribute(k, v) { this.attrs[k] = v; },
					setAttributeNS(_ns2, k, v) { this.attrs[k] = v; },
					appendChild(child) { this.children.push(child); return child; },
				};
			},
		};
		try {
			const defaultSvgEl = rr.Diagram("foo", { style: hostile }).toSVG();
			assert.deepEqual(defaultSvgEl.children.map(el => el.tagName), ["g"]);
			assert.equal(defaultSvgEl.children[0].children.find(el => el.tagName === "style"), undefined);

			const svgEl = rr.Diagram("foo", { style: hostile }).toSVG({ ALLOW_STYLE: true });
			assert.deepEqual(svgEl.children.map(el => el.tagName), ["g", "style"]);
			assert.equal(svgEl.children[0].children.find(el => el.tagName === "style"), undefined);
			const styleEl = svgEl.children[1];
			assert.equal(styleEl.textContent, `@scope {\n${hostile}\n}`);
			assert.deepEqual(styleEl.children, []);
		} finally {
			globalThis.document = prevDocument;
		}
	});

	it("filters href schemes and honors ALLOWED_SCHEMES", () => {
		const allowed = [
			"http://example.com",
			"https://example.com/path?a=1&b=2#frag",
			"HTTP://example.com",
			"HTTPS://example.com:8443/x",
			"http://[::1]:8080/a",
			"https://a.invalid/ok",
			"http://b.invalid/ok",
			"#t",
			"#javascript:alert(1)",
			"?javascript:alert(1)",
			"foo/bar.html",
			"foo/bar:baz",
			"./javascript:alert(1)",
			"../up",
			"/abs/path",
			"/a//b",
			"&#106;avascript:alert(1)",
		];
		for (const href of allowed) {
			const svg = rr.Diagram(rr.Terminal("x", { href })).toString();
			assert.equal(svg.split("<a xlink:href=").length - 1, 1, `expected allowed: ${href}`);
			assert.ok(!svg.includes("data-bad-url"), `unexpected data-bad-url for: ${href}`);
		}
		assert.ok(
			rr.Diagram(rr.Terminal("x", { href: "&#106;avascript:alert(1)" }))
				.toString()
				.includes('xlink:href="&amp;#106;avascript:alert(1)"'),
		);

		const escapeXmlAttr = (s) =>
			s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
		const urlEscaped = [
			[
				'https://example.com/\x00\x01\x08\t\n\x0b\x0c\r\x0e\x1f a%20b\x7f\uFFFE\uFFFF\u{1F600}?x=1&y=2<3>"',
				'https://example.com/%00%01%08%09%0A%0B%0C%0D%0E%1F a%20b\x7f%EF%BF%BE%EF%BF%BF\u{1F600}?x=1&y=2<3>"',
			],
			["https://example.com/\uD800x\uDC00", "https://example.com/%EF%BF%BDx%EF%BF%BD"],
			["java\x00script:alert(1)", "java%00script:alert(1)"],
			["#sec\t1\n2\r3 4", "#sec%091%0A2%0D3 4"],
			["\x01https://example.com", "%01https://example.com"],
			["\x0bhttps://example.com", "%0Bhttps://example.com"],
			["\nhttps://example.com", "https://example.com"],
			[" \t\n\x0c\rhttps://example.com/a b\r\n\t\x0c ", "https://example.com/a b"],
			[" \x01https://example.com ", "%01https://example.com"],
			["  \t\n  ", ""],
			["\u00a0javascript:alert(1)", "\u00a0javascript:alert(1)"],
		];
		for (const [raw, expectedHref] of urlEscaped) {
			const node = rr.Terminal("x", { href: raw });
			const svg = rr.Diagram(node).toString();
			assert.ok(
				svg.includes(`xlink:href="${escapeXmlAttr(expectedHref)}"`),
				`unexpected escaped href for ${JSON.stringify(raw)}: ${svg}`,
			);
			assert.ok(!svg.includes("data-bad-url"));
			assert.equal(node.href, raw);
		}
		// Non-URL attributes keep using escapeAttr() without percent-encoding.
		assert.ok(rr.Diagram(rr.Terminal("x", { cls: "a\tb" })).toString().includes('class="terminal a\tb"'));

		const disallowed = [
			"javascript:alert(1)",
			'javascript:alert(1)" onload="alert(2)&<x>',
			"javascript:",
			"JaVaScRiPt:alert(1)",
			"  javascript:alert(1)",
			"\x00javascript:alert(1)",
			"\x01javascript:alert(1)",
			"\x0b\x0cjavascript:alert(1)",
			"\x1fjavascript:alert(1)",
			"javascript:\x08\x0e\uFFFE\uFFFF\x7f\u{1F600}",
			"javascript:\uD800x\uDC00",
			"java\tscript:alert(1)",
			"java\nscript:alert(1)",
			"java\rscript:alert(1)",
			"data:text/html,<script>alert(1)</script>",
			"vbscript:msgbox(1)",
			"file:///etc/passwd",
			"blob:https://example.com/123",
			"mailto:user@example.com",
			"tel:+15550100",
			"foo:bar",
			"//example.com",
			"//example.com/foo",
			"///example.com/foo",
			"//a.invalid",
			"//b.invalid",
			"//user@a.invalid",
			"//",
			"//?x",
			"//#x",
			String.raw`/\example.com`,
			String.raw`\/example.com`,
			String.raw`\\example.com`,
			"  //example.com",
			"/\t/example.com",
			"/\t\\example.com",
			"\x01/\\example.com",
			"http://",
			"https:",
			"http:",
			"http://[invalid",
			"//[invalid",
			"http://example.com:99999",
			"https://example.com:abc",
		];
		const plain = rr
			.Diagram(rr.Terminal("t"), rr.NonTerminal("nt"), rr.Comment("c"), rr.Group("g", rr.Comment("lbl")))
			.toString();
		const expectedSanitized = new Map([
			["\x00javascript:alert(1)", "\uFFFDjavascript:alert(1)"],
			["\x01javascript:alert(1)", "\uFFFDjavascript:alert(1)"],
			["\x0b\x0cjavascript:alert(1)", "\uFFFD\uFFFDjavascript:alert(1)"],
			["\x1fjavascript:alert(1)", "\uFFFDjavascript:alert(1)"],
			["javascript:\x08\x0e\uFFFE\uFFFF\x7f\u{1F600}", "javascript:\uFFFD\uFFFD\uFFFD\uFFFD\x7f\u{1F600}"],
			["javascript:\uD800x\uDC00", "javascript:\uFFFDx\uFFFD"],
			["\x01/\\example.com", "\uFFFD/\\example.com"],
		]);
		for (const href of disallowed) {
			const node = rr.Terminal("t", { href });
			const d = rr.Diagram(
				node,
				rr.NonTerminal("nt", { href }),
				rr.Comment("c", { href }),
				rr.Group("g", rr.Comment("lbl", { href })),
			);
			const svg = d.toString();
			const escaped = escapeXmlAttr(expectedSanitized.get(href) ?? href);
			const attr = `data-bad-url="${escaped}"`;
			assert.ok(!svg.includes("<a "), `expected disallowed: ${JSON.stringify(href)}`);
			assert.ok(!svg.includes("xlink:href"), `expected no xlink:href: ${JSON.stringify(href)}`);
			assert.equal(svg.split(`<text ${attr} `).length - 1, 2);
			assert.equal(svg.split(`<text class="comment" ${attr} `).length - 1, 2);
			assert.equal(svg.split("data-bad-url=").length - 1, 4);
			assert.equal(svg.replaceAll(` ${attr}`, ""), plain);
			assert.equal(node.href, href);
		}

		// ALLOWED_SCHEMES adds schemes case-insensitively without mutating the caller's array,
		// and http/https remain allowed regardless.
		const d = rr.Diagram(
			rr.Terminal("http", { href: "http://example.com" }),
			rr.Terminal("https", { href: "https://example.com" }),
			rr.Terminal("mail", { href: "MAILTO:user@example.com" }),
			rr.Terminal("tel", { href: "tel:+15550100" }),
			rr.Terminal("js", { href: "javascript:alert(1)" }),
			rr.Terminal("proto", { href: "//example.com" }),
		);
		const src = ["mailto", "TEL"];
		const opts = new RailroadOptions({ ALLOWED_SCHEMES: src });
		src.push("javascript");
		assert.deepEqual(opts.ALLOWED_SCHEMES, ["mailto", "tel"]);
		const svg = d.toString(opts);
		assert.ok(svg.includes('xlink:href="http://example.com"'));
		assert.ok(svg.includes('xlink:href="https://example.com"'));
		assert.ok(svg.includes('xlink:href="MAILTO:user@example.com"'));
		assert.ok(svg.includes('xlink:href="tel:+15550100"'));
		assert.ok(!svg.includes('xlink:href="javascript:alert(1)"'));
		assert.ok(!svg.includes('xlink:href="//example.com"'));
		assert.ok(svg.includes('data-bad-url="javascript:alert(1)"'));
		assert.ok(svg.includes('data-bad-url="//example.com"'));
		assert.equal(svg.split("data-bad-url=").length - 1, 2);
		assert.equal(d.toString({ ALLOWED_SCHEMES: new Set(["mailto", "tel"]) }), svg);

		const emptySvg = d.toString({ ALLOWED_SCHEMES: [] });
		assert.ok(emptySvg.includes('xlink:href="http://example.com"'));
		assert.ok(emptySvg.includes('xlink:href="https://example.com"'));
		assert.equal(emptySvg.split("<a xlink:href=").length - 1, 2);
		assert.equal(emptySvg.split("data-bad-url=").length - 1, 4);
		const colonSvg = d.toString({ ALLOWED_SCHEMES: ["mailto:"] });
		assert.ok(!colonSvg.includes('xlink:href="MAILTO:user@example.com"'));
		assert.ok(colonSvg.includes('data-bad-url="MAILTO:user@example.com"'));

		// DOM toSVG() omits disallowed <a> elements and sets data-bad-url on <text>.
		const origDocument = globalThis.document;
		const seenHrefs = [];
		const seenBadUrls = [];
		globalThis.document = {
			createElementNS(_ns, tag) {
				return {
					tag,
					children: [],
					setAttribute(k, v) {
						if (tag === "text" && k === "data-bad-url") seenBadUrls.push(String(v));
					},
					setAttributeNS(_attrNs, k, v) {
						if (tag === "a" && k === "href") seenHrefs.push(String(v));
					},
					appendChild(child) {
						this.children.push(child);
						return child;
					},
				};
			},
		};
		try {
			d.toSVG({ ALLOWED_SCHEMES: ["mailto"] });
			rr.Diagram(
				rr.Terminal("ok-ctrl", { href: " \nhttps://example.com/a\tb\x01?x=1&y=2\t " }),
				rr.Terminal("ctrl", { href: "\x01javascript:alert(1)" }),
			).toSVG();
		} finally {
			globalThis.document = origDocument;
		}
		assert.deepEqual(seenHrefs, [
			"http://example.com",
			"https://example.com",
			"MAILTO:user@example.com",
			"https://example.com/a%09b%01?x=1&y=2",
		]);
		assert.deepEqual(seenBadUrls, [
			"tel:+15550100",
			"javascript:alert(1)",
			"//example.com",
			"\uFFFDjavascript:alert(1)",
		]);

		// Direct mutation of global Options works case-insensitively, and bare strings are rejected.
		Options.ALLOWED_SCHEMES.push("MAILTO");
		assert.ok(d.toString().includes('xlink:href="MAILTO:user@example.com"'));
		assert.throws(() => new RailroadOptions({ ALLOWED_SCHEMES: "mailto" }), TypeError);
		Options.ALLOWED_SCHEMES = "mailto";
		assert.throws(() => d.toString(), TypeError);
	});

	it("supports constructing and passing RailroadOptions without mutating global state", () => {
		assert.ok(Options instanceof RailroadOptions);

		const custom = new RailroadOptions({
			DEBUG: true,
			VS: 12,
			AR: 15,
			DIAGRAM_CLASS: "custom-rr",
			STROKE_ODD_PIXEL_LENGTH: false,
			INTERNAL_ALIGNMENT: "left",
			CHAR_WIDTH: 10,
			COMMENT_CHAR_WIDTH: 8,
			ESCAPE_HTML: false,
			TEXT_PARTS: TextDiagram.PARTS_ASCII,
			ALLOWED_SCHEMES: ["mailto"],
			ALLOW_STYLE: true,
			MAX_TEXT_CELLS: 50_000,
		});

		const makeDiagram = () =>
			new Diagram(
				new Start({ label: "begin" }),
				new Choice(0, "<short>", new NonTerminal("much longer terminal")),
				new Stack("a", "bbb"),
				new OptionalSequence("x", "y"),
				new AlternatingSequence("p", "q"),
				new HorizontalChoice("h1", "h2"),
				new MultipleChoice(0, "any", "m1", "m2"),
				new OneOrMore("item", ","),
				new Group("grouped", "lbl"),
				new Comment("note"),
				new Skip(),
				new Block(),
				new End(),
			);

		const diagram = makeDiagram();
		const defaultSvg = diagram.toString();
		const defaultText = diagram.toText();

		const customSvg = diagram.toString(custom);
		const customStandalone = diagram.toStandalone(undefined, custom);
		const customText = diagram.toText(custom);
		assert.ok(customText.includes("<short>"));
		assert.ok(!customText.includes("─"));
		assert.equal(diagram.toTextDiagram(custom).toString(), customText);

		// Partial options bags resolve omitted fields against library defaults.
		assert.equal(
			diagram.toString({ VS: 12, AR: 15 }),
			diagram.toString(new RailroadOptions({ VS: 12, AR: 15 })),
		);

		// Global Options and the Diagram instance remain untouched.
		assert.deepEqual({ ...Options }, DEFAULT_OPTIONS);
		assert.equal(diagram.toString(), defaultSvg);
		assert.equal(diagram.toText(), defaultText);

		// format() returns a fresh SvgElement with the requested padding and options.
		const paddedCustom = makeDiagram().format(10, undefined, undefined, undefined, custom);
		assert.ok(paddedCustom instanceof SvgElement);
		assert.notEqual(paddedCustom.toString(), customSvg);

		// toSVG() and addTo() honor explicit options without mutating the diagram.
		const origDocument = globalThis.document;
		globalThis.document = {
			createElementNS(_ns, tag) {
				const attrs = {};
				const children = [];
				return {
					tag,
					attrs,
					children,
					setAttribute(k, v) {
						attrs[k] = String(v);
					},
					setAttributeNS(_attrNs, k, v) {
						attrs[k] = String(v);
					},
					appendChild(child) {
						children.push(child);
						return child;
					},
				};
			},
		};
		try {
			const svgEl = diagram.toSVG(custom);
			assert.equal(svgEl.attrs.class, "custom-rr");
			const parent = { children: [], appendChild(c) { this.children.push(c); } };
			diagram.addTo(parent, custom);
			assert.equal(parent.children[0].attrs.class, "custom-rr");
			assert.equal("attrs" in diagram, false);
		} finally {
			globalThis.document = origDocument;
		}

		// Layout is measured lazily, so mutating global Options applies to existing diagrams too.
		Object.assign(Options, custom);
		assert.equal(new RailroadOptions({ VS: 12 }).AR, 10);
		assert.equal(diagram.toString(), customSvg);
		const debugDiagram = makeDiagram();
		assert.equal(customSvg, debugDiagram.toString());
		assert.equal(customStandalone, debugDiagram.toStandalone());
		assert.equal(customText, debugDiagram.toText());

		// Overriding DEBUG=false clears debug attributes set during construction.
		const cleanSvg = debugDiagram.toString(new RailroadOptions({ DEBUG: false }));
		assert.ok(!cleanSvg.includes("data-updown="));
		assert.ok(!cleanSvg.includes("data-type="));
		assert.ok(debugDiagram.toString().includes("data-updown="));
	});
});
