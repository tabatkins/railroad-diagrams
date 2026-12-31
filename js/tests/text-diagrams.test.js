import { describe, it, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";

import rr, { Options, RailroadOptions, TextDiagram } from "../railroad.js";

const DEFAULT_OPTIONS = { ...Options };

function resetOptions() {
	Object.assign(Options, DEFAULT_OPTIONS, { TEXT_PARTS: { ...DEFAULT_OPTIONS.TEXT_PARTS } });
}

function assertRectangular(text) {
	assert.ok(text.endsWith("\n"), "Expected trailing newline");
	const lines = text.slice(0, -1).split("\n");
	assert.ok(lines.length > 0);
	const widths = new Set(lines.map((l) => l.length));
	assert.equal(widths.size, 1, `Non-rectangular output:\n${text}`);
	return lines;
}

describe("TextDiagram primitives", () => {
	beforeEach(resetOptions);
	afterEach(resetOptions);

	it("validates constructor bounds and rectangular lines", () => {
		const td = new TextDiagram(0, 1, ["abc", "def"]);
		assert.equal(td.width, 3);
		assert.equal(td.height, 2);
		assert.equal(td.toString(), "abc\ndef\n");

		assert.throws(() => new TextDiagram(3, 0, ["abc"]));
		assert.throws(() => new TextDiagram(0, 3, ["abc"]));
		assert.throws(() => new TextDiagram(0, 0, ["abc", "de"]));
	});

	it("handles zero indices in alter()", () => {
		const td = new TextDiagram(1, 1, ["aaa", "bbb"]);
		const altered = td.alter({ entry: 0, exit: 0 });
		assert.equal(altered.entry, 0);
		assert.equal(altered.exit, 0);
		assert.deepEqual(altered.lines, ["aaa", "bbb"]);
	});

	it("supports expandWidth(), expandHeight(), and center()", () => {
		const td = new TextDiagram(0, 0, ["ab"]);
		Options.INTERNAL_ALIGNMENT = "center";
		assert.deepEqual(td.expandWidth(6).lines, ["──ab──"]);
		Options.INTERNAL_ALIGNMENT = "left";
		assert.deepEqual(td.expandWidth(5).lines, ["ab───"]);
		Options.INTERNAL_ALIGNMENT = "right";
		assert.deepEqual(td.expandWidth(5).lines, ["───ab"]);
		assert.deepEqual(
			td.expandWidth(5, new RailroadOptions({ INTERNAL_ALIGNMENT: "left" })).lines,
			["ab───"],
		);
		assert.deepEqual(
			td.appendBelow(
				new TextDiagram(0, 0, ["cdef"]),
				[],
				false,
				false,
				new RailroadOptions({ INTERNAL_ALIGNMENT: "left" }),
			).lines,
			["ab──", "cdef"],
		);
		assert.equal(Options.INTERNAL_ALIGNMENT, "right");

		const tall = td.expandHeight(4);
		assert.equal(tall.height, 4);
		assert.equal(tall.entry, 1);
		assert.equal(tall.exit, 1);
		assert.deepEqual(tall.lines, ["  ", "ab", "  ", "  "]);

		const centered = td.center(6, ".");
		assert.deepEqual(centered.lines, ["..ab.."]);

		assert.throws(() => td.expandWidth(1));
		assert.throws(() => td.expandHeight(0));
		assert.throws(() => td.center(1, " "));
		assert.throws(() => td.expand(-1, 0, 0, 0));
	});

	it("handles _padL, _padR, _maxWidth, and TEXT_PARTS validation", () => {
		assert.equal(TextDiagram._padL("ab", 6, "xy"), "xyxyab");
		assert.equal(TextDiagram._padR("ab", 6, "xy"), "abxyxy");
		assert.throws(() => TextDiagram._padL("ab", 5, "xy"));
		assert.throws(() => TextDiagram._padR("abcd", 2, "x"));

		assert.equal(
			TextDiagram._maxWidth("a", ["bb", "cccc"], 12345, new TextDiagram(0, 0, ["dd"])),
			5,
		);
		assert.equal(TextDiagram._maxWidth([]), 0);

		assert.throws(() => new RailroadOptions({ TEXT_PARTS: { ...TextDiagram.PARTS_ASCII, line: "--" } }));
		assert.equal("parts" in TextDiagram, false);
		assert.equal("setFormatting" in TextDiagram, false);
		const ascii = new RailroadOptions({ TEXT_PARTS: TextDiagram.PARTS_ASCII });
		assert.equal(ascii.TEXT_PARTS.line, "-");
		assert.deepEqual(new TextDiagram(0, 0, ["ab"]).expand(1, 1, 0, 0, ascii).lines, ["-ab-"]);
	});

	it("handles lazy composition edge cases, copy isolation, and deep chains", () => {
		const empty = new TextDiagram(0, 0, []);
		for (const zero of [
			empty.expand(5, 5, 0, 0),
			empty.expandWidth(5),
			empty.center(5, "."),
			empty.appendRight(empty, "-"),
		]) {
			assert.deepEqual([zero.width, zero.height, zero.lines], [0, 0, []]);
		}

		const paddedEmpty = empty.expand(2, 3, 1, 0);
		assert.deepEqual([paddedEmpty.width, paddedEmpty.height, paddedEmpty.lines], [5, 1, ["     "]]);
		assert.deepEqual(empty.appendRight(new TextDiagram(0, 0, ["ab"]), "-").lines, ["-ab"]);
		assert.deepEqual(new TextDiagram(0, 0, ["", ""]).lines, ["", ""]);
		assert.deepEqual(new TextDiagram(0, 0, ["ab"]).expand(0, 0, 0, 2).lines, ["ab", "  ", "  "]);
		assert.deepEqual(new TextDiagram(0, 1, ["a"]).appendRight(new TextDiagram(1, 1, ["b"]), "-").lines, ["a b"]);
		assert.deepEqual(new TextDiagram(0, 1, ["a"]).appendRight(new TextDiagram(0, 0, ["b"]), "-").lines, ["a  ", " -b"]);
		assert.deepEqual(new TextDiagram(0, 1, ["a"]).expand(1, 1, 0, 0).lines, ["─a "]);
		assert.deepEqual(TextDiagram.roundrect(empty).lines, [" ╭──╮ ", "─┼──┼─"]);
		assert.deepEqual(TextDiagram.roundrect(new TextDiagram(0, 0, ["a"])).lines, [" ╭───╮ ", "─┼─a─┼─", " ╰───╯ "]);
		assert.deepEqual(new TextDiagram(0, 0, ["ab"]).appendBelow(new TextDiagram(0, 0, ["cd"]), ["x"]).lines, ["ab", "x ", "cd"]);
		assert.deepEqual(new TextDiagram(0, 0, ["ab"]).center(6, " ").lines, ["  ab  "]);
		assert.deepEqual(new TextDiagram(0, 0, ["ab", "cd"]).center(5, ".").lines, [".ab..", ".cd.."]);
		assert.throws(() => new TextDiagram(0, 0, ["ab"]).appendBelow(new TextDiagram(0, 0, ["cd"]), ["xyz"]));
		assert.throws(() => new TextDiagram(0, 0, ["ab"]).alter({ entry: 2 }));

		const td = new TextDiagram(0, 0, ["ab"]);
		const before = td.copy();
		td.lines[0] = "cd";
		assert.deepEqual(before.lines, ["ab"]);
		assert.deepEqual(td.copy().lines, ["cd"]);
		td.lines = ["zz"];
		assert.deepEqual(td.appendRight(new TextDiagram(0, 0, ["!"]), "").lines, ["zz!"]);

		const unit = new TextDiagram(0, 0, ["a"]);
		let tall = unit;
		let wide = unit;
		const count = 50_000;
		for (let i = 1; i < count; i++) {
			tall = tall.appendBelow(unit, []);
			wide = wide.appendRight(unit, "");
		}
		assert.equal(tall.lines.length, count);
		assert.deepEqual([tall.lines[0], tall.lines[count - 1]], ["a", "a"]);
		assert.deepEqual(wide.lines, ["a".repeat(count)]);
	});
});

describe("TextDiagram rendering", () => {
	beforeEach(resetOptions);
	afterEach(resetOptions);

	it("escapes all HTML special characters when ESCAPE_HTML is true", () => {
		const d = rr.Diagram("<a & b> \"q\" 's' <c & d>");
		Options.ESCAPE_HTML = true;
		const escaped = d.toText();
		assert.ok(!escaped.includes("<"));
		assert.ok(!escaped.includes(">"));
		assert.equal(escaped.match(/&lt;/g)?.length, 2);
		assert.equal(escaped.match(/&gt;/g)?.length, 2);
		assert.equal(escaped.match(/&amp;/g)?.length, 2);
		assert.equal(escaped.match(/&quot;/g)?.length, 2);
		assert.equal(escaped.match(/&apos;/g)?.length, 2);

		Options.ESCAPE_HTML = false;
		const raw = d.toText();
		assert.ok(raw.includes("<a & b>"));
		assert.ok(raw.includes("<c & d>"));
		assertRectangular(raw);
	});

	it("renders Group labels without stray track lines", () => {
		Options.ESCAPE_HTML = false;
		for (const align of ["center", "left", "right"]) {
			Options.INTERNAL_ALIGNMENT = align;
			const d1 = rr.Diagram(rr.Group(rr.Terminal("wide terminal"), "top"));
			const lines1 = assertRectangular(d1.toText());
			const labelLine = lines1.find((l) => l.includes("top"));
			assert.ok(labelLine);
			assert.ok(!labelLine.includes("─"), `Unexpected track line in Group label (${align}): ${labelLine}`);

			assertRectangular(rr.Diagram(rr.Group(rr.Terminal("x"), "very long group label")).toText());
			assertRectangular(rr.Diagram(rr.Group(rr.Terminal("x"))).toText());
		}
	});

	it("renders short and long Start labels cleanly", () => {
		Options.ESCAPE_HTML = false;
		for (const label of ["x", "ab", "Labeled Start"]) {
			for (const type of ["simple", "complex"]) {
				const startTD = rr.Start({ type, label }).toTextDiagram();
				assert.ok(startTD.lines[0].includes(label));
				assert.ok(!startTD.lines[0].includes("─"));

				const d = rr.Diagram(rr.Start({ type, label }), "foo");
				const lines = assertRectangular(d.toText());
				assert.ok(lines.some((l) => l.includes(label)));
			}
		}
	});

	it("renders tall final items in OptionalSequence and HorizontalChoice without blank outer rows", () => {
		Options.ESCAPE_HTML = false;
		const diagrams = [
			rr.Diagram(rr.OptionalSequence(rr.Skip(), "1")),
			rr.Diagram(rr.OptionalSequence("1", "2", rr.Choice(1, "3", "4"))),
			rr.Diagram(rr.OptionalSequence("1", rr.Stack("2", "3"), rr.Choice(2, "4", "5", "6"))),
			rr.Diagram(rr.OptionalSequence(rr.Stack("1", "2"), rr.Choice(1, "3", "4"))),
			rr.Diagram(rr.HorizontalChoice(rr.Skip(), "1")),
			rr.Diagram(rr.HorizontalChoice(rr.Choice(0, "A", "a"), rr.Choice(1, "B", "b"))),
			rr.Diagram(rr.HorizontalChoice("1", rr.Stack("2", "3"), rr.Choice(2, "4", "5", "6"))),
		];

		for (const charset of [TextDiagram.PARTS_UNICODE, TextDiagram.PARTS_ASCII]) {
			Options.TEXT_PARTS = { ...charset };
			for (const align of ["center", "left", "right"]) {
				Options.INTERNAL_ALIGNMENT = align;
				for (const diagram of diagrams) {
					const text = diagram.toText();
					const lines = assertRectangular(text);
					assert.ok(lines[0].trim().length > 0, `Leading blank row in:\n${text}`);
					assert.ok(lines[lines.length - 1].trim().length > 0, `Trailing blank row in:\n${text}`);
				}
			}
		}
	});

	it("keeps skip-over and skip-under lines connected after a Stack", () => {
		Options.ESCAPE_HTML = false;

		const osMid = rr.Diagram(rr.OptionalSequence(rr.Stack("1", "2"), "3", "4"));
		const osMidLines = assertRectangular(osMid.toText());
		assert.equal(osMidLines[0].trim(), "╭───────────────╮─────────────╮");
		assert.equal(osMidLines[4].trim(), "┌─────────┘   │             │");

		const osTallMid = rr.Diagram(rr.OptionalSequence(rr.Stack("1", "2"), rr.Choice(2, "a", "b", "c"), "4"));
		const osTallTD = osTallMid.toTextDiagram();
		assert.equal(osTallTD.entry, 6);
		assert.equal(osTallTD.lines[0].trim(), "╭───────────────╮─────────────────╮");
		assert.ok(osTallTD.lines[1].includes("╭───╮"));

		const osEqMid = rr.Diagram(rr.OptionalSequence(rr.Stack("1", "2"), rr.Choice(1, "a", "b"), "4"));
		const osEqTD = osEqMid.toTextDiagram();
		assert.equal(osEqTD.entry, 2);
		assert.equal(osEqTD.lines[0].trim(), "╭───────────────╮─────────────────╮");

		const osTwoStacks = rr.Diagram(rr.OptionalSequence(rr.Stack("1", "2"), rr.Stack("3", "4"), "5"));
		assert.ok(!assertRectangular(osTwoStacks.toText())[0].trim().includes(" "));

		const hcBelow = rr.Diagram(rr.HorizontalChoice(rr.Stack("1", "2"), "3"));
		const hcBelowLines = assertRectangular(hcBelow.toText());
		assert.equal(hcBelowLines[4].trim(), "┌─────────┘ ╭──────────╯");
		assert.equal(hcBelowLines[5].trim(), "│  ╭───╮    │");
		assert.equal(hcBelowLines[6].trim(), "└──│ 2 │────╯");
		assert.equal(hcBelowLines[7].trim(), "╰───╯");

		const hcBelowOne = rr.Diagram(rr.HorizontalChoice(rr.Stack("1", "2"), rr.Group("3")));
		const hcBelowOneLines = assertRectangular(hcBelowOne.toText());
		assert.equal(hcBelowOneLines[5].trim(), "│  ╭───╮    ╭────────────────╯");
		assert.equal(hcBelowOneLines[6].trim(), "└──│ 2 │────╯");

		const hcLevel = rr.Diagram(rr.HorizontalChoice(rr.Stack("1", "2"), rr.Choice(0, "3", rr.Skip())));
		const hcLevelLines = assertRectangular(hcLevel.toText());
		assert.equal(hcLevelLines[6].trim(), "└──│ 2 │───────────────────╯");
		assert.equal(hcLevelLines[7].trim(), "╰───╯");

		const hcAboveOne = rr.Diagram(rr.HorizontalChoice(rr.Stack("1", "2"), rr.OneOrMore("3", "4")));
		const hcAboveOneLines = assertRectangular(hcAboveOne.toText());
		assert.equal(hcAboveOneLines[6].trim(), "└──│ 2 │────╮     ╰───╯    │");
		assert.equal(hcAboveOneLines[7].trim(), "╰───╯    ╰──────────────╯");

		const hcBelowThree = rr.Diagram(rr.HorizontalChoice(rr.Stack("1", "2"), "3", "4"));
		assert.equal(
			assertRectangular(hcBelowThree.toText())[4].trim(),
			"┌─────────┘ ╭──────────╰──────────╯",
		);

		const diagrams = [
			osMid,
			osTallMid,
			osEqMid,
			osTwoStacks,
			hcBelow,
			hcBelowOne,
			hcLevel,
			hcAboveOne,
			hcBelowThree,
			rr.Diagram(rr.HorizontalChoice(rr.Stack("1", "2"), rr.Choice(0, "3", "4"))),
			rr.Diagram(rr.HorizontalChoice(rr.Stack("1", "2"), rr.Choice(1, "3", "4"))),
		];
		for (const charset of [TextDiagram.PARTS_UNICODE, TextDiagram.PARTS_ASCII]) {
			Options.TEXT_PARTS = { ...charset };
			for (const align of ["center", "left", "right"]) {
				Options.INTERNAL_ALIGNMENT = align;
				for (const diagram of diagrams) {
					const text = diagram.toText();
					const lines = assertRectangular(text);
					assert.ok(lines[0].trim().length > 0, `Leading blank row in:\n${text}`);
					assert.ok(lines[lines.length - 1].trim().length > 0, `Trailing blank row in:\n${text}`);
				}
			}
		}
	});

	it("renders every component across all alignments and character sets", () => {
		Options.ESCAPE_HTML = false;
		const diagrams = [
			rr.Diagram("foo", rr.NonTerminal("bar"), rr.Comment("baz"), rr.Skip(), rr.Block()),
			rr.ComplexDiagram("foo"),
			rr.Diagram(rr.Sequence("1", "2", "3")),
			rr.Diagram(rr.Stack("short", "much longer", "mid")),
			rr.Diagram(rr.OptionalSequence("1", rr.Choice(1, "2", "3"), "4")),
			rr.Diagram(rr.AlternatingSequence("short", "much longer")),
			rr.Diagram(rr.AlternatingSequence("much longer", "short")),
			rr.Diagram(rr.AlternatingSequence(rr.Skip(), rr.Skip())),
			rr.Diagram(rr.Choice(1, "short", "medium", "much longer")),
			rr.Diagram(rr.MultipleChoice(0, "any", "one", "two", "three")),
			rr.Diagram(rr.MultipleChoice(1, "all", "one", "two", "three")),
			rr.Diagram(rr.HorizontalChoice(rr.Choice(0, "A", "a"), rr.Choice(1, "B", "b"))),
			rr.Diagram(rr.Optional("foo"), rr.Optional("bar", true)),
			rr.Diagram(rr.OneOrMore("short", "much longer repeat")),
			rr.Diagram(rr.OneOrMore("much longer item", "r")),
			rr.Diagram(rr.ZeroOrMore("foo", rr.Comment("sep"))),
			rr.Diagram(rr.Group(rr.Stack("a", "bb"), "group")),
		];

		for (const charset of [TextDiagram.PARTS_UNICODE, TextDiagram.PARTS_ASCII]) {
			Options.TEXT_PARTS = { ...charset };
			for (const align of ["center", "left", "right"]) {
				Options.INTERNAL_ALIGNMENT = align;
				for (const diagram of diagrams) {
					assertRectangular(diagram.toText());
				}
			}
		}
	});

	it("enforces MAX_TEXT_CELLS in toText() while leaving toTextDiagram() uncapped", () => {
		assert.equal(new RailroadOptions().MAX_TEXT_CELLS, 1_000_000);
		assert.equal(Options.MAX_TEXT_CELLS, 1_000_000);
		assert.equal(new RailroadOptions({ MAX_TEXT_CELLS: undefined }).MAX_TEXT_CELLS, 1_000_000);
		assert.ok(Object.is(new RailroadOptions({ MAX_TEXT_CELLS: -0 }).MAX_TEXT_CELLS, 0));

		// Cells are counted as width * height before newlines and HTML escaping.
		const d = rr.Diagram("<a & b>");
		const td = d.toTextDiagram({ MAX_TEXT_CELLS: 0 });
		const cells = td.width * td.height;
		const escaped = d.toText({ MAX_TEXT_CELLS: cells, ESCAPE_HTML: true });
		assert.ok(escaped.length > cells);
		assert.equal(escaped, d.toText());

		for (const limit of [cells - 1, 0]) {
			assert.throws(() => d.toText({ MAX_TEXT_CELLS: limit }), {
				name: "RangeError",
				message: /MAX_TEXT_CELLS/,
			});
		}

		assert.equal(rr.Sequence().toText({ MAX_TEXT_CELLS: 0 }), "\n");
		assert.throws(() => rr.Terminal("foo").toText({ MAX_TEXT_CELLS: 1 }), RangeError);

		// Invalid option values are rejected at construction and on mutated global Options.
		for (const bad of [true, false, 1.5, NaN, Infinity, -Infinity, "10"]) {
			assert.throws(() => new RailroadOptions({ MAX_TEXT_CELLS: bad }), TypeError);
		}
		assert.throws(() => new RailroadOptions({ MAX_TEXT_CELLS: -1 }), RangeError);

		Options.MAX_TEXT_CELLS = cells - 1;
		assert.throws(() => d.toText(), RangeError);
		for (const bad of [NaN, undefined, "10"]) {
			Options.MAX_TEXT_CELLS = bad;
			assert.throws(() => d.toText(), TypeError);
		}
		Options.MAX_TEXT_CELLS = -1;
		assert.throws(() => d.toText(), { name: "RangeError", message: /non-negative/ });
		Options.MAX_TEXT_CELLS = 1_000_000;

		// null disables the default cap.
		const overDefault = rr.Diagram(rr.Terminal("x".repeat(350_000)));
		const overTD = overDefault.toTextDiagram();
		assert.ok(overTD.width * overTD.height > 1_000_000);
		assert.throws(() => overDefault.toText(), { name: "RangeError", message: /MAX_TEXT_CELLS/ });
		const rendered = overDefault.toText({ MAX_TEXT_CELLS: null });
		assert.equal(rendered.length, (overTD.width + 1) * overTD.height);

		// Huge sparse diagrams fail before materializing grids or O(N * height) connectors.
		const skips = Array.from({ length: 2000 }, () => rr.Skip());
		const hugeDiagrams = [
			rr.Diagram(rr.Stack("x".repeat(10_000), ...skips.slice(0, 1000))),
			rr.Diagram(rr.OptionalSequence(rr.Stack(...skips), ...skips)),
			rr.Diagram(rr.HorizontalChoice(rr.Choice(1999, ...skips), rr.Stack(...skips), ...skips)),
		];
		for (const huge of hugeDiagrams) {
			const hugeTD = huge.toTextDiagram();
			assert.ok(hugeTD.width * hugeTD.height > 1_000_000);
			assert.throws(() => huge.toText(), { name: "RangeError", message: /MAX_TEXT_CELLS/ });
		}

		assert.deepEqual(TextDiagram._fromRuns(0, 0, 2, [["x", 0], ["\t ", 1], ["  ", 1]]).lines, ["\t ", "  "]);
		assert.throws(() => TextDiagram._fromRuns(0, 0, 2, [["x", 1]]));
	});
});
