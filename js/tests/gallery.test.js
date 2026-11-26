import { describe, it, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";

import rr, { Options, TextDiagram } from "../railroad.js";

const {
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
	Terminal,
	NonTerminal,
	Comment,
	Skip,
} = rr;

const DEFAULT_OPTIONS = { ...Options };

function buildGallery() {
	return [
		[
			"test choice up",
			() =>
				Diagram(
					Choice(
						2,
						Group(Choice(1, Skip(), Group(Stack(Skip(), Skip()), "inner")), "top"),
						Group(Choice(1, Skip(), Group(Stack(Skip(), Skip()), "inner")), "top"),
						Skip(),
					),
				),
		],
		[
			"test choice down",
			() =>
				Diagram(
					Choice(
						0,
						Group(Choice(0, Skip(), Group(Stack(Terminal("abc"), Skip()), "inner")), "top"),
						Terminal("xyz"),
					),
				),
		],
		["comment", () => Diagram("/*", ZeroOrMore(NonTerminal("anything but * followed by /")), "*/")],
		["newline", () => Diagram(Choice(0, "\\n", "\\r\\n", "\\r", "\\f"))],
		["whitespace", () => Diagram(Choice(0, "space", "\\t", NonTerminal("newline")))],
		["hex digit", () => Diagram(NonTerminal("0-9 a-f or A-F"))],
		[
			"escape",
			() =>
				Diagram(
					"\\",
					Choice(
						0,
						NonTerminal("not newline or hex digit"),
						Sequence(
							OneOrMore(NonTerminal("hex digit"), Comment("1-6 times")),
							Optional(NonTerminal("whitespace"), "skip"),
						),
					),
				),
		],
		["<whitespace-token>", () => Diagram(OneOrMore(NonTerminal("whitespace")))],
		["ws*", () => Diagram(ZeroOrMore(NonTerminal("<whitespace-token>")))],
		[
			"<ident-token>",
			() =>
				Diagram(
					Choice(0, Skip(), "-"),
					Choice(0, NonTerminal("a-z A-Z _ or non-ASCII"), NonTerminal("escape")),
					ZeroOrMore(Choice(0, NonTerminal("a-z A-Z 0-9 _ - or non-ASCII"), NonTerminal("escape"))),
				),
		],
		["<function-token>", () => Diagram(NonTerminal("<ident-token>"), "(")],
		["<at-keyword-token>", () => Diagram("@", NonTerminal("<ident-token>"))],
		[
			"<hash-token>",
			() =>
				Diagram(
					"#",
					OneOrMore(Choice(0, NonTerminal("a-z A-Z 0-9 _ - or non-ASCII"), NonTerminal("escape"))),
				),
		],
		[
			"<string-token>",
			() =>
				Diagram(
					Choice(
						0,
						Sequence(
							'"',
							ZeroOrMore(
								Choice(
									0,
									NonTerminal('not " \\ or newline'),
									NonTerminal("escape"),
									Sequence("\\", NonTerminal("newline")),
								),
							),
							'"',
						),
						Sequence(
							"'",
							ZeroOrMore(
								Choice(
									0,
									NonTerminal("not ' \\ or newline"),
									NonTerminal("escape"),
									Sequence("\\", NonTerminal("newline")),
								),
							),
							"'",
						),
					),
				),
		],
		[
			"<url-token>",
			() =>
				Diagram(
					NonTerminal('<ident-token "url">'),
					"(",
					NonTerminal("ws*"),
					Optional(Sequence(Choice(0, NonTerminal("url-unquoted"), NonTerminal("STRING")), NonTerminal("ws*"))),
					")",
				),
		],
		[
			"url-unquoted",
			() =>
				Diagram(
					OneOrMore(
						Choice(0, NonTerminal("not \" ' ( ) \\ whitespace or non-printable"), NonTerminal("escape")),
					),
				),
		],
		[
			"<number-token>",
			() =>
				Diagram(
					Choice(1, "+", Skip(), "-"),
					Choice(
						0,
						Sequence(OneOrMore(NonTerminal("digit")), ".", OneOrMore(NonTerminal("digit"))),
						OneOrMore(NonTerminal("digit")),
						Sequence(".", OneOrMore(NonTerminal("digit"))),
					),
					Choice(
						0,
						Skip(),
						Sequence(Choice(0, "e", "E"), Choice(1, "+", Skip(), "-"), OneOrMore(NonTerminal("digit"))),
					),
				),
		],
		["<dimension-token>", () => Diagram(NonTerminal("<number-token>"), NonTerminal("<ident-token>"))],
		["<percentage-token>", () => Diagram(NonTerminal("<number-token>"), "%")],
		[
			"<unicode-range-token>",
			() =>
				Diagram(
					Choice(0, "U", "u"),
					"+",
					Choice(
						0,
						Sequence(OneOrMore(NonTerminal("hex digit"), Comment("1-6 times"))),
						Sequence(
							ZeroOrMore(NonTerminal("hex digit"), Comment("1-5 times")),
							OneOrMore("?", Comment("1 to (6 - digits) times")),
						),
						Sequence(
							OneOrMore(NonTerminal("hex digit"), Comment("1-6 times")),
							"-",
							OneOrMore(NonTerminal("hex digit"), Comment("1-6 times")),
						),
					),
				),
		],
		[
			"Stylesheet",
			() =>
				Diagram(
					ZeroOrMore(
						Choice(
							3,
							NonTerminal("<CDO-token>"),
							NonTerminal("<CDC-token>"),
							NonTerminal("<whitespace-token>"),
							NonTerminal("Qualified rule"),
							NonTerminal("At-rule"),
						),
					),
				),
		],
		[
			"Rule list",
			() =>
				Diagram(
					ZeroOrMore(
						Choice(
							1,
							NonTerminal("<whitespace-token>"),
							NonTerminal("Qualified rule"),
							NonTerminal("At-rule"),
						),
					),
				),
		],
		[
			"At-rule",
			() =>
				Diagram(
					NonTerminal("<at-keyword-token>"),
					ZeroOrMore(NonTerminal("Component value")),
					Choice(0, NonTerminal("{} block"), ";"),
				),
		],
		["Qualified rule", () => Diagram(ZeroOrMore(NonTerminal("Component value")), NonTerminal("{} block"))],
		[
			"Declaration list",
			() =>
				Diagram(
					NonTerminal("ws*"),
					Choice(
						0,
						Sequence(Optional(NonTerminal("Declaration")), Optional(Sequence(";", NonTerminal("Declaration list")))),
						Sequence(NonTerminal("At-rule"), NonTerminal("Declaration list")),
					),
				),
		],
		[
			"Declaration",
			() =>
				Diagram(
					NonTerminal("<ident-token>"),
					NonTerminal("ws*"),
					":",
					ZeroOrMore(NonTerminal("Component value")),
					Optional(NonTerminal("!important")),
				),
		],
		[
			"!important",
			() => Diagram("!", NonTerminal("ws*"), NonTerminal('<ident-token "important">'), NonTerminal("ws*")),
		],
		[
			"Component value",
			() =>
				Diagram(
					Choice(
						0,
						NonTerminal("Preserved token"),
						NonTerminal("{} block"),
						NonTerminal("() block"),
						NonTerminal("[] block"),
						NonTerminal("Function block"),
					),
				),
		],
		["{} block", () => Diagram("{", ZeroOrMore(NonTerminal("Component value")), "}")],
		["() block", () => Diagram("(", ZeroOrMore(NonTerminal("Component value")), ")")],
		["[] block", () => Diagram("[", ZeroOrMore(NonTerminal("Component value")), "]")],
		["Function block", () => Diagram(NonTerminal("<function-token>"), ZeroOrMore(NonTerminal("Component value")), ")")],
		["glob pattern", () => Diagram(AlternatingSequence(NonTerminal("ident"), "*"))],
		[
			"SQL",
			() =>
				Diagram(
					Stack(
						Sequence(
							"SELECT",
							Optional("DISTINCT", "skip"),
							Choice(
								0,
								"*",
								OneOrMore(
									Sequence(NonTerminal("expression"), Optional(Sequence("AS", NonTerminal("output_name")))),
									",",
								),
							),
							"FROM",
							OneOrMore(NonTerminal("from_item"), ","),
							Optional(Sequence("WHERE", NonTerminal("condition"))),
						),
						Sequence(
							Optional(Sequence("GROUP BY", NonTerminal("expression"))),
							Optional(Sequence("HAVING", NonTerminal("condition"))),
							Optional(
								Sequence(
									Choice(0, "UNION", "INTERSECT", "EXCEPT"),
									Optional("ALL"),
									NonTerminal("select"),
								),
							),
						),
						Sequence(
							Optional(
								Sequence(
									"ORDER BY",
									OneOrMore(Sequence(NonTerminal("expression"), Choice(0, Skip(), "ASC", "DESC")), ","),
								),
							),
							Optional(Sequence("LIMIT", Choice(0, NonTerminal("count"), "ALL"))),
							Optional(Sequence("OFFSET", NonTerminal("start"), Optional("ROWS"))),
						),
					),
				),
		],
		["Group example", () => Diagram("foo", ZeroOrMore(Group(Stack("foo", "bar"), "label")), "bar")],
		[
			"Class example",
			() =>
				Diagram(
					"foo",
					Terminal("blue", { cls: "blue" }),
					NonTerminal("blue", { cls: "blue" }),
					Comment("blue", { cls: "blue" }),
				),
		],
		["rr-alternatingsequence", () => Diagram(AlternatingSequence("foo", "bar"))],
		["rr-choice", () => Diagram(Choice(1, "1", "2", "3"))],
		[
			"rr-group",
			() => Diagram(Terminal("foo"), Group(Choice(0, NonTerminal("option 1"), NonTerminal("or two"))), Terminal("bar")),
		],
		[
			"rr-horizontalchoice",
			() =>
				Diagram(
					HorizontalChoice(
						Choice(2, "0", "1", "2", "3", "4"),
						Choice(2, "5", "6", "7", "8", "9"),
						Choice(2, "a", "b", "c", "d", "e"),
					),
				),
		],
		["rr-multchoice", () => Diagram(MultipleChoice(1, "all", "1", "2", "3"))],
		["rr-oneormore", () => Diagram(OneOrMore("foo", "bar"))],
		["rr-optional", () => Diagram(Optional("foo"), Optional("bar", true))],
		["rr-optionalsequence", () => Diagram(OptionalSequence("1", "2", "3"))],
		["rr-sequence", () => Diagram(Sequence("1", "2", "3"))],
		["rr-stack", () => Diagram(Stack("1", "2", "3"))],
		[
			"rr-title",
			() =>
				Diagram(
					Stack(Terminal("Generate"), Terminal("some")),
					OneOrMore(NonTerminal("railroad diagrams"), Comment("and more")),
				),
		],
		["rr-zeroormore-1", () => Diagram(ZeroOrMore("foo", Comment("bar")))],
		["rr-zeroormore-2", () => Diagram(ZeroOrMore("foo", Comment("bar")), ZeroOrMore("foo", Comment("bar"), true))],
		[
			"complicated-horizontalchoice-1",
			() =>
				Diagram(
					HorizontalChoice(
						Choice(0, "1", "2", "3", "4", "5"),
						Choice(4, "1", "2", "3", "4", "5"),
						Choice(2, "1", "2", "3", "4", "5"),
						Choice(3, "1", "2", "3", "4", "5"),
						Choice(1, "1", "2", "3", "4", "5"),
					),
					HorizontalChoice("1", "2", "3", "4", "5"),
				),
		],
		[
			"complicated-horizontalchoice-2",
			() => Diagram(HorizontalChoice(Choice(0, "1", "2", "3", "4"), "4", Choice(3, "1", "2", "3", "4"))),
		],
		[
			"complicated-horizontalchoice-3",
			() => Diagram(HorizontalChoice(Choice(0, "1", "2", "3", "4"), Stack("1", "2", "3"), Choice(3, "1", "2", "3", "4"))),
		],
		[
			"complicated-horizontalchoice-4",
			() => Diagram(HorizontalChoice(Choice(0, "1", "2", "3", "4"), Choice(3, "1", "2", "3", "4"), Stack("1", "2", "3"))),
		],
		[
			"complicated-horizontalchoice-5",
			() => Diagram(HorizontalChoice(Stack("1", "2", "3"), Choice(0, "1", "2", "3", "4"), Choice(3, "1", "2", "3", "4"))),
		],
		["single-stack", () => Diagram(Stack("1"))],
		[
			"complicated-optionalsequence-1",
			() => Diagram(OptionalSequence("1", Choice(2, "2", "3", "4", "5"), Stack("6", "7", "8", "9", "10"), "11")),
		],
		["labeled-start", () => Diagram(Start({ label: "Labeled Start" }), Sequence("1", "2", "3"))],
		["complex", () => ComplexDiagram(Sequence("1", "2", "3"))],
		["simple", () => Diagram(Sequence("1", "2", "3"))],
		[
			"issue-123",
			() =>
				Diagram(
					Choice(
						0,
						HorizontalChoice("A", "a"),
						HorizontalChoice("B", "b"),
						HorizontalChoice("C", "c"),
						HorizontalChoice("D", "d"),
					),
				),
		],
	];
}

describe("Gallery diagrams", () => {
	beforeEach(() => {
		Object.assign(Options, DEFAULT_OPTIONS);
		Options.ESCAPE_HTML = false;
		TextDiagram.setFormatting(TextDiagram.PARTS_UNICODE);
	});

	afterEach(() => {
		Object.assign(Options, DEFAULT_OPTIONS);
		TextDiagram.setFormatting(TextDiagram.PARTS_UNICODE);
	});

	for (const [name, factory] of buildGallery()) {
		it(`renders ${name} in SVG, standalone, Unicode, and ASCII`, () => {
			const svg = factory().toString();
			assert.match(svg, /^<svg /);
			assert.ok(svg.trimEnd().endsWith("</svg>"));

			const standalone = factory().toStandalone();
			assert.ok(standalone.includes('xmlns="http://www.w3.org/2000/svg"'));
			assert.ok(standalone.includes("<style>"));

			TextDiagram.setFormatting(TextDiagram.PARTS_UNICODE);
			const unicodeLines = factory().toText().slice(0, -1).split("\n");
			assert.equal(new Set(unicodeLines.map((l) => l.length)).size, 1);

			TextDiagram.setFormatting(TextDiagram.PARTS_ASCII);
			const asciiLines = factory().toText().slice(0, -1).split("\n");
			assert.equal(new Set(asciiLines.map((l) => l.length)).size, 1);
		});
	}
});
