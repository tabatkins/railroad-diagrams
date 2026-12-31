import { describe, it, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

import * as indexMod from "../index.js";
import rr, {
	AlternatingSequence,
	Block,
	Choice,
	Comment,
	ComplexDiagram,
	Diagram,
	End,
	Group,
	HorizontalChoice,
	MultipleChoice,
	NonTerminal,
	OneOrMore,
	Optional,
	OptionalSequence,
	Options,
	ParseError,
	Sequence,
	Skip,
	Stack,
	Start,
	Terminal,
	TextDiagram,
	ZeroOrMore,
	detectSyntax,
	parse,
	parseDsl,
	parseKdl,
} from "../index.js";
import { parseDsl as parseDslStandalone } from "../dsl.js";

const DEFAULT_OPTIONS = { ...Options };

function resetOptions() {
	Object.assign(Options, DEFAULT_OPTIONS, { TEXT_PARTS: { ...DEFAULT_OPTIONS.TEXT_PARTS } });
}

describe("DSL and KDL 2.0 parsers", () => {
	beforeEach(resetOptions);
	afterEach(resetOptions);

	it("detects DSL vs KDL syntax accurately", () => {
		assert.equal(detectSyntax(""), "dsl");
		assert.equal(detectSyntax("   \n\t\n"), "dsl");
		assert.equal(detectSyntax("T: foo"), "dsl");
		assert.equal(detectSyntax("\n  Sequence:\n    T: foo"), "dsl");
		assert.equal(detectSyntax("Terminal #anchor: foo"), "dsl");
		assert.equal(detectSyntax("Non-Terminal raw: bar"), "dsl");
		assert.equal(detectSyntax("S:"), "dsl");
		assert.equal(detectSyntax("UnknownCmd: foo"), "dsl");

		assert.equal(detectSyntax('T "foo"'), "kdl");
		assert.equal(detectSyntax("T foo"), "kdl");
		assert.equal(detectSyntax('T "foo: bar"'), "kdl");
		assert.equal(detectSyntax('T #"raw: string"#'), "kdl");
		assert.equal(detectSyntax('T href="https://example.com" "foo"'), "kdl");
		assert.equal(detectSyntax("T https://example.com"), "kdl");
		assert.equal(detectSyntax("T a:b"), "kdl");
		assert.equal(detectSyntax("// comment\nT: foo"), "kdl");
		assert.equal(detectSyntax("/* block */ T foo"), "kdl");
		assert.equal(detectSyntax("/- T ignored\nT kept"), "kdl");
		assert.equal(detectSyntax("Diagram {\n  T foo\n}"), "kdl");
		assert.equal(detectSyntax("Skip"), "kdl");
		assert.equal(detectSyntax("Start type=complex"), "kdl");
	});

	it("handles empty and comment-only input", () => {
		const emptySvg = new Diagram().toString();
		assert.equal(parseDsl("").toString(), emptySvg);
		assert.equal(parseDsl("   \n\n  ").toString(), emptySvg);
		assert.equal(parseDslStandalone("").toString(), emptySvg);
		assert.equal(parseKdl("").toString(), emptySvg);
		assert.equal(parseKdl("// just a comment\n").toString(), emptySvg);
		assert.equal(parse("").toString(), emptySvg);
	});

	it("parses Bikeshed IDENT example identically in DSL, KDL, and API", () => {
		const expected = new Diagram(
			new Stack(
				new Choice(
					1,
					new Terminal("--"),
					new Sequence(
						new Optional(new Terminal("-"), true),
						new Choice(0, new NonTerminal("a-z A-Z _ or non-ASCII"), new NonTerminal("escape")),
					),
				),
				new ZeroOrMore(new Choice(0, new NonTerminal("a-z A-Z 0-9 _ - or non-ASCII"), new NonTerminal("escape"))),
			),
		);
		const dsl = `
		Stack:
			Or: 1
				T: --
				Seq:
					Opt: skip
						T: -
					Or:
						N: a-z A-Z _ or non-ASCII
						N: escape
			Star:
				Or:
					N: a-z A-Z 0-9 _ - or non-ASCII
					N: escape
		`;
		const kdlSrc = `
		stack {
			choice 1 {
				t "--"
				seq {
					opt skip { t "-" }
					or {
						n "a-z A-Z _ or non-ASCII"
						n escape
					}
				}
			}
			zero-or-more {
				choice {
					non-terminal "a-z A-Z 0-9 _ - or non-ASCII"
					non-terminal escape
				}
			}
		}
		`;
		assert.equal(parseDsl(dsl).toString(), expected.toString());
		assert.equal(parseKdl(kdlSrc).toString(), expected.toString());
		assert.equal(parse(dsl).toString(), expected.toString());
		assert.equal(parse(kdlSrc).toString(), expected.toString());
		assert.equal(parse(dsl, "bikeshed").toString(), expected.toString());
	});

	it("supports all components and aliases in DSL", () => {
		const dsl = `
		ComplexDiagram:
			Start complex: my-rule
			And:
				Terminal #t-link: a:b:
				NonTerminal #n-link: ident
				Comment #c-link: note
				Skip:
			OptionalSequence:
				T: x
				T: y
			AlternatingSequence:
				Plus:
					N: item
					C: ,
				T: *
			HorizontalChoice:
				T: A
				T: B
			MultipleChoice: 1 all
				T: first
				T: second
			ZeroOrMore: skip
				T: z
				C: sep
			Group: grp
				Stack:
					T: top
					T: bot
			Block: width=40 up=10 height=20 down=10 needs-space=false
			Style: svg { fill: none; }
			End complex:
		`;
		const expected = new ComplexDiagram(
			new Start({ type: "complex", label: "my-rule" }),
			new Sequence(
				new Terminal("a:b:", { href: "#t-link" }),
				new NonTerminal("ident", { href: "#n-link" }),
				new Comment("note", { href: "#c-link" }),
				new Skip(),
			),
			new OptionalSequence(new Terminal("x"), new Terminal("y")),
			new AlternatingSequence(new OneOrMore(new NonTerminal("item"), new Comment(",")), new Terminal("*")),
			new HorizontalChoice(new Terminal("A"), new Terminal("B")),
			new MultipleChoice(1, "all", new Terminal("first"), new Terminal("second")),
			new ZeroOrMore(new Terminal("z"), new Comment("sep"), true),
			new Group(new Stack(new Terminal("top"), new Terminal("bot")), "grp"),
			new Block({ width: 40, up: 10, height: 20, down: 10, needsSpace: false }),
			new End({ type: "complex" }),
			{ style: "svg { fill: none; }" },
		);
		const parsed = parseDsl(dsl);
		assert.ok(!parsed.toString().includes("<style"));
		assert.equal(parsed.toString(), expected.toString());
		assert.equal(parsed.toString({ ALLOW_STYLE: true }), expected.toString({ ALLOW_STYLE: true }));
	});

	it("supports all components and properties in KDL", () => {
		const kdlSrc = `
		// Full component coverage
		diagram type=complex {
			start type=complex label="my-rule"
			sequence {
				terminal "a:b:" href="#t-link" title="t tip" class="hi"
				non-terminal "ident" href="#n-link" title="n tip" cls="nt"
				comment "note" href="#c-link" title="c tip" class="dim"
				skip
			}
			opt-seq {
				t x
				t y
			}
			alt-seq {
				one-or-more {
					n item
					c ","
				}
				t "*"
			}
			h-choice {
				t A
				t B
			}
			multiple-choice 1 "all" {
				t first
				t second
			}
			star skip=#true {
				t z
				c sep
			}
			group label="grp" {
				stack {
					t top
					t bot
				}
			}
			group {
				t only
				comment "node-label"
			}
			block width=40 up=10 height=20 down=10 needs-space=#false
			style "svg { fill: none; }"
			end complex
		}
		`;
		const expected = new ComplexDiagram(
			new Start({ type: "complex", label: "my-rule" }),
			new Sequence(
				new Terminal("a:b:", { href: "#t-link", title: "t tip", cls: "hi" }),
				new NonTerminal("ident", { href: "#n-link", title: "n tip", cls: "nt" }),
				new Comment("note", { href: "#c-link", title: "c tip", cls: "dim" }),
				new Skip(),
			),
			new OptionalSequence(new Terminal("x"), new Terminal("y")),
			new AlternatingSequence(new OneOrMore(new NonTerminal("item"), new Comment(",")), new Terminal("*")),
			new HorizontalChoice(new Terminal("A"), new Terminal("B")),
			new MultipleChoice(1, "all", new Terminal("first"), new Terminal("second")),
			new ZeroOrMore(new Terminal("z"), new Comment("sep"), true),
			new Group(new Stack(new Terminal("top"), new Terminal("bot")), "grp"),
			new Group(new Terminal("only"), new Comment("node-label")),
			new Block({ width: 40, up: 10, height: 20, down: 10, needsSpace: false }),
			new End({ type: "complex" }),
			{ style: "svg { fill: none; }" },
		);
		const parsed = parseKdl(kdlSrc);
		assert.ok(!parsed.toString().includes("<style"));
		assert.equal(parsed.toString(), expected.toString());
		assert.equal(parsed.toString({ ALLOW_STYLE: true }), expected.toString({ ALLOW_STYLE: true }));
	});

	it("handles KDL property/argument variants equivalently", () => {
		assert.equal(
			parseKdl("choice normal=1 { t a; t b }").toString(),
			parseKdl("choice default=1 { t a; t b }").toString(),
		);
		assert.equal(
			parseKdl("choice 1 { t a; t b }").toString(),
			parseKdl("choice default=1 { t a; t b }").toString(),
		);
		assert.equal(
			parseKdl('mchoice "all" 1 { t a; t b }').toString(),
			parseKdl('mchoice default=1 type="all" { t a; t b }').toString(),
		);
		assert.equal(
			parseKdl("opt #true { t a }").toString(),
			parseKdl("opt skip { t a }").toString(),
		);
		assert.equal(
			parseKdl("opt skip=#true { t a }").toString(),
			parseKdl('opt skip="skip" { t a }').toString(),
		);
		assert.equal(
			parseKdl("complex-diagram { t a }").toString(),
			parseKdl("diagram complex { t a }").toString(),
		);
		assert.equal(
			parseKdl("diagram type=complex { t a }").toString(),
			parseKdl("diagram complex { t a }").toString(),
		);
	});

	it("escapes hostile style contents from DSL and KDL", () => {
		const expected =
			"<style>/* <![CDATA[ */\n@scope {\n]]\\><\\/style><script>alert(1)<\\/script>\n}\n/* ]]> */\n</style>\n";
		const diagrams = [
			parseDsl("Style: ]]></style><script>alert(1)</script>"),
			parseKdl('style #"]]></style><script>alert(1)</script>"#'),
			parseKdl('diagram style=#"]]></style><script>alert(1)</script>"#'),
			parseKdl(String.raw`style "]]\u{3e}\u{3c}/style><script>alert(1)</script>"`),
		];
		for (const d of diagrams) {
			assert.ok(!d.toString().includes("<style"));
			const svg = d.toString({ ALLOW_STYLE: true });
			assert.ok(svg.includes(expected));
			assert.equal(svg.split("]]>").length - 1, 1);
			assert.equal(svg.match(/<\/style/gi)?.length, 1);
		}
	});

	it("extracts and merges Style nodes into container style options", () => {
		assert.equal("Style" in indexMod, false);
		const dsl = `
		Style: :scope { background: ivory; }
		Start simple: rule
			Style: /* start */
		T #t: leaf
			Style: /* t1 */
			Style: /* t2 */
		N: nt
			Style: /* nt */
		C: cm
			Style: /* cm */
		S:
		Block: width=30
			Style: /* block */
		Seq:
			Style: /* seq 1 */
			T: a
			Style: /* seq 2 */
			T: b
			Style: /* seq 3 */
		Stack:
			Style: /* stack */
			T: s1
			T: s2
		OptSeq:
			Style: /* os2 */
			T: o1
			T: o2
		OptSeq:
			Style: /* os1 */
			T: o0
		AltSeq:
			Style: /* as 1 */
			T: x
			Style: /* as 2 */
			T: y
		Choice: 0
			Style: /* ch0 */
			T: c0
			T: c1
		Choice: 1
			T: d0
			Style: /* ch1 */
			T: d1
		MultipleChoice: 1 all
			Style: /* mc */
			T: m0
			T: m1
		HChoice:
			Style: /* hc2 */
			T: h1
			T: h2
		HChoice:
			Style: /* hc1 */
			T: h0
		Opt:
			Style: /* opt */
			T: opt
		Plus:
			T: p
			Style: /* plus */
			C: ,
		Star: skip
			Style: /* star */
			T: z
			C: sep
		Group: lbl
			Style: /* g1 */
			T: g1
		Group:
			T: g2
			Style: /* g2 */
			C: child-lbl
				Style: /* clbl */
		Group:
			T: g3
			Style: /* g3 */
		End simple:
			Style: /* end */
		Style: text { fill: navy; }
		`;
		const kdlSrc = `
		style ":scope { background: ivory; }"
		start "rule" { style "/* start */" }
		t "leaf" href="#t" { style "/* t1 */"; style "/* t2 */" }
		n "nt" { style "/* nt */" }
		c "cm" { style "/* cm */" }
		skip
		block width=30 { style "/* block */" }
		seq { style "/* seq 1 */"; t a; style "/* seq 2 */"; t b; style "/* seq 3 */" }
		stack { style "/* stack */"; t s1; t s2 }
		opt-seq { style "/* os2 */"; t o1; t o2 }
		opt-seq { style "/* os1 */"; t o0 }
		alt-seq { style "/* as 1 */"; t x; style "/* as 2 */"; t y }
		choice 0 { style "/* ch0 */"; t c0; t c1 }
		choice 1 { t d0; style "/* ch1 */"; t d1 }
		mchoice 1 all { style "/* mc */"; t m0; t m1 }
		h-choice { style "/* hc2 */"; t h1; t h2 }
		h-choice { style "/* hc1 */"; t h0 }
		opt { style "/* opt */"; t opt }
		plus { t p; style "/* plus */"; c "," }
		star skip { style "/* star */"; t z; c sep }
		group "lbl" { style "/* g1 */"; t g1 }
		group { t g2; style "/* g2 */"; c "child-lbl" { style "/* clbl */" } }
		group { t g3; style "/* g3 */" }
		end simple { style "/* end */" }
		style "text { fill: navy; }"
		`;
		const expected = new Diagram(
			new Start({ type: "simple", label: "rule", style: "/* start */" }),
			new Terminal("leaf", { href: "#t", style: "/* t1 */\n/* t2 */" }),
			new NonTerminal("nt", { style: "/* nt */" }),
			new Comment("cm", { style: "/* cm */" }),
			new Skip(),
			new Block({ width: 30, style: "/* block */" }),
			new Sequence("a", "b", { style: "/* seq 1 */\n/* seq 2 */\n/* seq 3 */" }),
			new Stack("s1", "s2", { style: "/* stack */" }),
			new OptionalSequence("o1", "o2", { style: "/* os2 */" }),
			new OptionalSequence("o0", { style: "/* os1 */" }),
			new AlternatingSequence("x", "y", { style: "/* as 1 */\n/* as 2 */" }),
			new Choice(0, "c0", "c1", { style: "/* ch0 */" }),
			new Choice(1, "d0", "d1", { style: "/* ch1 */" }),
			new MultipleChoice(1, "all", "m0", "m1", { style: "/* mc */" }),
			new HorizontalChoice("h1", "h2", { style: "/* hc2 */" }),
			new HorizontalChoice("h0", { style: "/* hc1 */" }),
			new Optional("opt", { style: "/* opt */" }),
			new OneOrMore("p", new Comment(","), { style: "/* plus */" }),
			new ZeroOrMore("z", new Comment("sep"), true, { style: "/* star */" }),
			new Group("g1", "lbl", { style: "/* g1 */" }),
			new Group("g2", new Comment("child-lbl", { style: "/* clbl */" }), { style: "/* g2 */" }),
			new Group("g3", { style: "/* g3 */" }),
			new End({ type: "simple", style: "/* end */" }),
			{ style: ":scope { background: ivory; }\ntext { fill: navy; }" },
		);
		for (const parsed of [parseDsl(dsl), parseKdl(kdlSrc)]) {
			assert.equal(parsed.style, expected.style);
			assert.equal(parsed.items.length, expected.items.length);
			assert.equal(parsed.toString(), expected.toString());
			assert.equal(parsed.toString({ ALLOW_STYLE: true }), expected.toString({ ALLOW_STYLE: true }));
			assert.equal(parsed.toText(), expected.toText());
		}

		for (const explicit of [
			parseDsl("Diagram:\n\tStyle: /* a */\n\tT: x\n\tStyle: /* b */"),
			parseKdl('diagram { style "/* a */"; t x; style "/* b */" }'),
		]) {
			assert.equal(explicit.style, "/* a */\n/* b */");
			assert.equal(
				explicit.toString({ ALLOW_STYLE: true }),
				new Diagram("x", { style: "/* a */\n/* b */" }).toString({ ALLOW_STYLE: true }),
			);
		}

		for (const emptyStyle of [parseDsl("Style:"), parseKdl('style ""'), parseKdl('diagram style=""')]) {
			assert.equal(emptyStyle.style, "");
			assert.equal(emptyStyle.toString({ ALLOW_STYLE: true }), new Diagram().toString());
		}

		const kdlProps = parseKdl(`
			complex-diagram style="/* d0 */" {
				style "/* d1 */"
				start type=complex style="/* st0 */" { style "/* st1 */" }
				t "leaf" style="/* t0 */" { style "/* t1 */" }
				n "nt" style="/* nt */"
				c "cm" style="/* cm */"
				block width=30 style="/* blk */"
				seq style="/* s0 */" { style "/* s1 */"; t a; style "/* s2 */" }
				seq style="" { style "/* after-empty */"; t e }
				stack style="/* st */" { t s1; t s2 }
				opt-seq style="/* os2 */" { t o1; t o2 }
				opt-seq style="/* os1 */" { t o0 }
				alt-seq style="/* as */" { t x; t y }
				choice default=1 style="/* ch0 */" { style "/* ch1 */"; t c0; t c1 }
				mchoice 0 type=all style="/* mc */" { t m0; t m1 }
				h-choice style="/* hc2 */" { t h1; t h2 }
				h-choice style="/* hc1 */" { t h0 }
				opt skip=#true style="/* opt */" { t opt }
				plus style="/* plus */" { t p; c "," }
				star skip=#true style="/* star */" { t z; c sep }
				group label="lbl" style="/* g0 */" { style "/* g1 */"; t g1 }
				group style="/* g2 */" { t g2; c "clbl" }
				end complex style="/* e0 */" { style "/* e1 */" }
				style "/* d2 */"
			}
		`);
		const expectedProps = new ComplexDiagram(
			new Start({ type: "complex", style: "/* st0 */\n/* st1 */" }),
			new Terminal("leaf", { style: "/* t0 */\n/* t1 */" }),
			new NonTerminal("nt", { style: "/* nt */" }),
			new Comment("cm", { style: "/* cm */" }),
			new Block({ width: 30, style: "/* blk */" }),
			new Sequence("a", { style: "/* s0 */\n/* s1 */\n/* s2 */" }),
			new Sequence("e", { style: "\n/* after-empty */" }),
			new Stack("s1", "s2", { style: "/* st */" }),
			new OptionalSequence("o1", "o2", { style: "/* os2 */" }),
			new OptionalSequence("o0", { style: "/* os1 */" }),
			new AlternatingSequence("x", "y", { style: "/* as */" }),
			new Choice(1, "c0", "c1", { style: "/* ch0 */\n/* ch1 */" }),
			new MultipleChoice(0, "all", "m0", "m1", { style: "/* mc */" }),
			new HorizontalChoice("h1", "h2", { style: "/* hc2 */" }),
			new HorizontalChoice("h0", { style: "/* hc1 */" }),
			new Optional("opt", true, { style: "/* opt */" }),
			new OneOrMore("p", new Comment(","), { style: "/* plus */" }),
			new ZeroOrMore("z", new Comment("sep"), true, { style: "/* star */" }),
			new Group("g1", "lbl", { style: "/* g0 */\n/* g1 */" }),
			new Group("g2", new Comment("clbl"), { style: "/* g2 */" }),
			new End({ type: "complex", style: "/* e0 */\n/* e1 */" }),
			{ style: "/* d0 */\n/* d1 */\n/* d2 */" },
		);
		assert.equal(kdlProps.style, expectedProps.style);
		assert.equal(kdlProps.toString(), expectedProps.toString());
		assert.equal(kdlProps.toString({ ALLOW_STYLE: true }), expectedProps.toString({ ALLOW_STYLE: true }));
		assert.equal(kdlProps.toText(), expectedProps.toText());
		assert.equal(
			parseKdl('diagram type=simple style="/* p */" { style "/* c */"; t x }').style,
			"/* p */\n/* c */",
		);
	});

	it("filters disallowed hrefs from DSL and KDL", () => {
		const dslSvg = parseDsl("T #ok: a\nT rel/page: b\nT //evil.example/x: c\nN /\\evil.example/y: d\n").toString();
		assert.ok(dslSvg.includes('xlink:href="#ok"'));
		assert.ok(dslSvg.includes('xlink:href="rel/page"'));
		assert.equal(dslSvg.split("<a xlink:href=").length - 1, 2);
		assert.ok(dslSvg.includes('<text data-bad-url="//evil.example/x" '));
		assert.ok(dslSvg.includes('<text data-bad-url="/\\evil.example/y" '));

		const kdlDiagram = parseKdl(
			't "a" href="https://example.com"\n' +
				't "b" href="javascript:alert(1)"\n' +
				'n "c" href="java\\u{09}script:alert(1)"\n' +
				'c "d" href="mailto:user@example.com"\n' +
				't "e" href="//evil.example/x"\n',
		);
		const svg = kdlDiagram.toString();
		assert.ok(svg.includes('xlink:href="https://example.com"'));
		assert.equal(svg.split("<a xlink:href=").length - 1, 1);
		const allowedSvg = kdlDiagram.toString({ ALLOWED_SCHEMES: ["mailto"] });
		assert.ok(allowedSvg.includes('xlink:href="mailto:user@example.com"'));
		assert.equal(allowedSvg.split("<a xlink:href=").length - 1, 2);
	});

	it("raises ParseError on invalid DSL inputs", () => {
		const badCases = [
			"  T: a\nT: b",
			"Seq:\n\tSeq:\n\t\t\tT: a",
			"NotACommand: foo",
			"just text no colon",
			"Seq extra: foo",
			"Seq: extra\n\tT: a",
			"Seq:",
			"Stack:",
			"Or: abc\n\tT: a",
			"Or: 2\n\tT: a\n\tT: b",
			"Or: -1\n\tT: a",
			"Opt: bad\n\tT: a",
			"Opt:\n\tT: a\n\tT: b",
			"Plus:",
			"Plus:\n\tT: a\n\tT: b\n\tT: c",
			"Star:",
			"Star:\n\tT: a\n\tT: b\n\tT: c",
			"Star: bad\n\tT: a",
			"AltSeq:\n\tT: a",
			"T: a\n\tT: b",
			"S: text",
			"S:\n\tT: a",
			"Seq:\n\tDiagram:\n\t\tT: a",
			"Diagram:\n\tT: a\nT: b",
			"MultipleChoice: 0 invalid\n\tT: a",
			"Block: width=abc",
			"Block: width=nan",
			"Block: width=Infinity",
			"Block: width=1e400",
			"Block: unknown=1",
			"Seq:\n\tStyle: x",
			"Stack:\n\tStyle: x",
			"Choice: 0\n\tStyle: x",
			"Opt:\n\tStyle: x",
			"Plus:\n\tStyle: x",
			"Star:\n\tStyle: x",
			"Group:\n\tStyle: x",
			"Group: lbl\n\tStyle: x",
			"OptSeq:\n\tStyle: x",
			"HChoice:\n\tStyle: x",
			"AltSeq:\n\tT: a\n\tStyle: x",
			"MultipleChoice: 0\n\tStyle: x",
			"Choice: 1\n\tStyle: x\n\tT: a",
			"MultipleChoice: 1\n\tStyle: x\n\tT: a",
			"T: a\n\tStyle: x\n\tT: b",
			"T: a\n\tStyle: x\n\t\tStyle: y",
			"T: a\n\tSeq:\n\t\tT: b",
			"S:\n\tStyle: x",
			"Block: style=x",
			"Style: x\n\tT: a",
			"Style pre: x",
			"Style: x\nDiagram:\n\tT: a",
			"Diagram:\n\tT: a\nStyle: x",
		];
		for (const src of badCases) {
			assert.throws(() => parseDsl(src), ParseError, `Expected ParseError for DSL:\n${src}`);
		}
	});

	it("clamps Block dimensions to 0..10000 in DSL and KDL", () => {
		const expected = new Diagram(new Block({ width: 0, up: 10000, height: 12.5, down: 10000 })).toString();
		for (const parsed of [
			parseDsl("Block: width=-10 up=1e308 height=12.5 down=50000"),
			parseKdl("block width=-10 up=1e308 height=12.5 down=50000"),
		]) {
			const blk = parsed.items[1];
			assert.ok(blk instanceof Block);
			assert.deepEqual([blk.width, blk.up, blk.height, blk.down], [0, 10000, 12.5, 10000]);
			assert.equal(parsed.toString(), expected);
		}
	});

	it("raises ParseError on invalid KDL inputs", () => {
		const badCases = [
			"T {",
			'T "a" skip=true',
			'Unknown "a"',
			"T",
			'T "a" "b"',
			"T 123",
			'T "a" { T "b" }',
			'T "a" foo="bar"',
			'T "a" cls="x" class="y"',
			'Skip "a"',
			"Choice 1 default=1 { T a; T b }",
			"Choice default=0 normal=0 { T a }",
			"Choice 1.5 { T a; T b }",
			"Choice #true { T a }",
			"Choice 5 { T a }",
			"Optional { T a; T b }",
			'Optional "bad" { T a }',
			"OneOrMore { }",
			"OneOrMore { T a; T b; T c }",
			"ZeroOrMore { }",
			"ZeroOrMore { T a; T b; T c }",
			"AltSeq { T a }",
			"Seq { Diagram { T a } }",
			"Diagram { T a }\nT b",
			'Diagram "invalid" { T a }',
			"Block width=#nan",
			"Block width=#inf",
			"Block width=#-inf",
			"Block width=1e400",
			"Block width=" + "9".repeat(400),
			"Block width=0x" + "f".repeat(300),
			"Block width=-0x" + "f".repeat(300),
			"Block width=#true",
			"Block needsSpace=#true needs-space=#false",
			'Seq { style "x" }',
			'Stack { style "x" }',
			'Choice 0 { style "x" }',
			'Optional { style "x" }',
			'OneOrMore { style "x" }',
			'ZeroOrMore { style "x" }',
			'Group { style "x" }',
			'Group "lbl" { style "x" }',
			'OptSeq { style "x" }',
			'HChoice { style "x" }',
			'AltSeq { T a; style "x" }',
			'MultipleChoice 0 { style "x" }',
			'Choice 1 { style "x"; T a }',
			'MultipleChoice 1 { style "x"; T a }',
			'T "a" { style "x"; T "b" }',
			'Skip { style "x" }',
			'T "a" { style "x" { style "y" } }',
			'style "x" { T a }',
			"style",
			'style "a" "b"',
			"style 123",
			'style "x" foo="bar"',
			'style "x"\nDiagram { T a }',
			'Diagram { T a }\nstyle "x"',
			"Seq style=123 { T a }",
			"Seq style=#null { T a }",
			"Diagram style=123 { T a }",
			'Seq style="x" { }',
			'T "a" style=123',
			'Skip style="x"',
			"End style=123",
			'style "x" style="y"',
		];
		for (const src of badCases) {
			assert.throws(() => parseKdl(src), ParseError, `Expected ParseError for KDL:\n${src}`);
		}
	});

	it("enforces nesting depth limit in DSL and KDL and catches kdljs stack overflow", () => {
		const makeDsl = (cmd, depth, withRoot = false) => {
			const offset = withRoot ? 1 : 0;
			const lines = withRoot ? ["Diagram:"] : [];
			for (let i = 0; i < depth; i++) {
				lines.push(" ".repeat(i + offset) + `${cmd}:`);
			}
			lines.push(" ".repeat(depth + offset) + "T: a");
			return lines.join("\n") + "\n";
		};

		assert.match(parseDsl(makeDsl("Seq", 64)).toString(), /^<svg /);
		assert.match(parseDsl(makeDsl("Seq", 64) + " ".repeat(65) + "Style: /* leaf */\n").toString(), /^<svg /);
		assert.match(parseDsl(makeDsl("Seq", 64, true)).toString(), /^<svg /);
		const starDsl = parseDsl(makeDsl("Star", 64));
		assert.match(starDsl.toString(), /^<svg /);
		assert.ok(starDsl.toText().includes("a"));

		assert.throws(
			() => parseDsl(makeDsl("Seq", 65)),
			err => err instanceof ParseError && err.line === 65 && err.message.includes("64"),
		);
		assert.throws(
			() => parseDsl(makeDsl("Seq", 65, true)),
			err => err instanceof ParseError && err.line === 66 && err.message.includes("64"),
		);
		assert.throws(
			() => parseDsl(makeDsl("Seq", 1200)),
			err => err instanceof ParseError && err.message.includes("64"),
		);

		assert.match(parseKdl("seq { ".repeat(64) + "t a" + " }".repeat(64)).toString(), /^<svg /);
		assert.match(parseKdl("seq { ".repeat(64) + 't a { style "/* leaf */" }' + " }".repeat(64)).toString(), /^<svg /);
		assert.match(parseKdl("diagram { " + "seq { ".repeat(64) + "t a" + " }".repeat(64) + " }").toString(), /^<svg /);
		assert.match(parseKdl("star { ".repeat(64) + "t a" + " }".repeat(64)).toString(), /^<svg /);

		for (const tooDeep of [
			"seq { ".repeat(65) + "t a" + " }".repeat(65),
			"diagram { " + "seq { ".repeat(65) + "t a" + " }".repeat(65) + " }",
			"opt { ".repeat(65) + "t a" + " }".repeat(65),
			'group "g" { '.repeat(65) + "t a" + " }".repeat(65),
			"alt-seq { t a; ".repeat(65) + "t b" + " }".repeat(65),
		]) {
			assert.throws(
				() => parseKdl(tooDeep),
				err => err instanceof ParseError && err.message.includes("64"),
			);
		}

		// Deep inputs that overflow kdljs before AST building are converted to ParseError.
		assert.throws(() => parseKdl("seq { ".repeat(600) + "t a" + " }".repeat(600)), ParseError);
		assert.throws(() => parseKdl("/* ".repeat(5000) + " */".repeat(5000) + "t a"), ParseError);
	});

	it("handles wide containers and tall TextDiagrams without call-stack overflow", () => {
		const count = 150_000;
		const indentedSkips = "\tS:\n".repeat(count);
		for (const header of ["Seq:", "Stack:", "Choice: 100000", "MultipleChoice: 100000 all", "OptSeq:", "HChoice:"]) {
			const d = parseDsl(`${header}\n${indentedSkips}`);
			assert.equal(d.items[1].items.length, count);
			if (header === "Stack:") {
				assert.equal(d.format().tagName, "svg");
			} else if (header.startsWith("Choice:") || header.startsWith("MultipleChoice:")) {
				assert.equal(d.items[1].normal, 100_000);
			}
		}
		assert.equal(parseDsl("S:\n".repeat(count)).items.length, count + 2);
		const complex = parseDsl(`ComplexDiagram:\n${indentedSkips}`);
		assert.ok(complex instanceof ComplexDiagram);
		assert.equal(complex.items.length, count + 2);

		const lines = new Array(count).fill("a");
		assert.equal(TextDiagram._maxWidth(lines), 1);
		const td = new TextDiagram(0, 0, lines);
		assert.equal(td.expandHeight(count + 2).height, count + 2);
		assert.equal(TextDiagram.rect(td).height, count + 2);
	});

	it("supports -s/--syntax in CLI", () => {
		const cliPath = fileURLToPath(new URL("../cli.js", import.meta.url));
		const expected = rr.Diagram(rr.Terminal("hello")).toString();

		const dslOut = execFileSync(process.execPath, [cliPath, "svg", "-s", "dsl", "-e", "T: hello"], {
			encoding: "utf8",
		});
		const kdlOut = execFileSync(process.execPath, [cliPath, "svg", "-s", "kdl", "-e", 'T "hello"'], {
			encoding: "utf8",
		});
		const autoOut = execFileSync(process.execPath, [cliPath, "svg", "-s", "auto"], {
			input: 'T "hello"\n',
			encoding: "utf8",
		});
		assert.equal(dslOut, expected);
		assert.equal(kdlOut, expected);
		assert.equal(autoOut, expected);
	});
});
