import { describe, it, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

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
	Style,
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
			new Style("svg { fill: none; }"),
			new End({ type: "complex" }),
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
			new Style("svg { fill: none; }"),
			new End({ type: "complex" }),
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
			"Block: unknown=1",
		];
		for (const src of badCases) {
			assert.throws(() => parseDsl(src), ParseError, `Expected ParseError for DSL:\n${src}`);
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
			"Block width=#true",
			"Block needsSpace=#true needs-space=#false",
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
