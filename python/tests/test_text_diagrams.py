from __future__ import annotations

import io
import unittest
from typing import Any

import railroad
from railroad import (
    AlternatingSequence,
    Block,
    Choice,
    Comment,
    ComplexDiagram,
    Diagram,
    Group,
    HorizontalChoice,
    MultipleChoice,
    NonTerminal,
    OneOrMore,
    Optional,
    OptionalSequence,
    RailroadOptions,
    Sequence,
    Skip,
    Stack,
    Start,
    Terminal,
    TextDiagram,
    ZeroOrMore,
)
from test_diagrams import OptionsResetTestCase


class TestTextDiagramPrimitives(OptionsResetTestCase):
    def test_constructor_validation(self) -> None:
        td = TextDiagram(0, 1, ["abc", "def"])
        self.assertEqual(td.width, 3)
        self.assertEqual(td.height, 2)
        self.assertEqual(str(td), "abc\ndef\n")

        with self.assertRaises(AssertionError):
            TextDiagram(3, 0, ["abc"])
        with self.assertRaises(AssertionError):
            TextDiagram(0, 3, ["abc"])
        with self.assertRaises(AssertionError):
            TextDiagram(0, 0, ["abc", "de"])

    def test_alter_handles_zero_indices(self) -> None:
        td = TextDiagram(1, 1, ["aaa", "bbb"])
        altered = td.alter(entry=0, exit=0)
        self.assertEqual(altered.entry, 0)
        self.assertEqual(altered.exit, 0)
        self.assertEqual(altered.lines, ["aaa", "bbb"])

    def test_expand_width_and_height_and_center(self) -> None:
        td = TextDiagram(0, 0, ["ab"])
        railroad.Options.INTERNAL_ALIGNMENT = "center"
        widened = td.expandWidth(6)
        self.assertEqual(widened.lines, ["──ab──"])
        railroad.Options.INTERNAL_ALIGNMENT = "left"
        self.assertEqual(td.expandWidth(5).lines, ["ab───"])
        railroad.Options.INTERNAL_ALIGNMENT = "right"
        self.assertEqual(td.expandWidth(5).lines, ["───ab"])
        self.assertEqual(td.expandWidth(5, options=RailroadOptions(INTERNAL_ALIGNMENT="left")).lines, ["ab───"])
        self.assertEqual(
            td.appendBelow(TextDiagram(0, 0, ["cdef"]), [], options=RailroadOptions(INTERNAL_ALIGNMENT="left")).lines,
            ["ab──", "cdef"],
        )
        self.assertEqual(railroad.Options.INTERNAL_ALIGNMENT, "right")

        tall = td.expandHeight(4)
        self.assertEqual(tall.height, 4)
        self.assertEqual(tall.entry, 1)
        self.assertEqual(tall.exit, 1)
        self.assertEqual(tall.lines, ["  ", "ab", "  ", "  "])

        centered = td.center(6, ".")
        self.assertEqual(centered.lines, ["..ab.."])

        with self.assertRaises(ValueError):
            td.expandWidth(1)
        with self.assertRaises(ValueError):
            td.expandHeight(0)
        with self.assertRaises(ValueError):
            td.center(1, " ")
        with self.assertRaises(ValueError):
            td.expand(-1, 0, 0, 0)

    def test_pad_and_max_width_and_formatting(self) -> None:
        self.assertEqual(TextDiagram._padL("ab", 6, "xy"), "xyxyab")
        self.assertEqual(TextDiagram._padR("ab", 6, "xy"), "abxyxy")
        with self.assertRaises(ValueError):
            TextDiagram._padL("ab", 5, "xy")
        with self.assertRaises(ValueError):
            TextDiagram._padR("abcd", 2, "x")

        self.assertEqual(TextDiagram._maxWidth("a", ["bb", "cccc"], 12345, TextDiagram(0, 0, ["dd"])), 5)
        self.assertEqual(TextDiagram._maxWidth([]), 0)

        with self.assertRaises(ValueError):
            RailroadOptions(TEXT_PARTS={**TextDiagram.PARTS_ASCII, "line": "--"})
        self.assertFalse(hasattr(TextDiagram, "parts"))
        self.assertFalse(hasattr(TextDiagram, "setFormatting"))
        ascii_opts = RailroadOptions(TEXT_PARTS=TextDiagram.PARTS_ASCII)
        self.assertEqual(ascii_opts.TEXT_PARTS["line"], "-")
        self.assertEqual(TextDiagram(0, 0, ["ab"]).expand(1, 1, 0, 0, options=ascii_opts).lines, ["-ab-"])

    def test_lazy_composition_edge_cases_and_deep_chains(self) -> None:
        empty = TextDiagram(0, 0, [])
        for zero in (
            empty.expand(5, 5, 0, 0),
            empty.expandWidth(5),
            empty.center(5, "."),
            empty.appendRight(empty, "-"),
        ):
            self.assertEqual((zero.width, zero.height, zero.lines), (0, 0, []))

        padded_empty = empty.expand(2, 3, 1, 0)
        self.assertEqual((padded_empty.width, padded_empty.height, padded_empty.lines), (5, 1, ["     "]))
        self.assertEqual(empty.appendRight(TextDiagram(0, 0, ["ab"]), "-").lines, ["-ab"])
        self.assertEqual(TextDiagram(0, 0, ["", ""]).lines, ["", ""])
        self.assertEqual(TextDiagram(0, 0, ["ab"]).expand(0, 0, 0, 2).lines, ["ab", "  ", "  "])
        self.assertEqual(TextDiagram(0, 1, ["a"]).appendRight(TextDiagram(1, 1, ["b"]), "-").lines, ["a b"])
        self.assertEqual(TextDiagram(0, 1, ["a"]).appendRight(TextDiagram(0, 0, ["b"]), "-").lines, ["a  ", " -b"])
        self.assertEqual(TextDiagram(0, 1, ["a"]).expand(1, 1, 0, 0).lines, ["─a "])
        self.assertEqual(TextDiagram.roundrect(empty).lines, [" ╭──╮ ", "─┼──┼─"])
        self.assertEqual(TextDiagram.roundrect(TextDiagram(0, 0, ["a"])).lines, [" ╭───╮ ", "─┼─a─┼─", " ╰───╯ "])
        self.assertEqual(
            TextDiagram(0, 0, ["ab"]).appendBelow(TextDiagram(0, 0, ["cd"]), ["x"]).lines, ["ab", "x ", "cd"]
        )
        self.assertEqual(TextDiagram(0, 0, ["ab"]).center(6, " ").lines, ["  ab  "])
        self.assertEqual(TextDiagram(0, 0, ["ab", "cd"]).center(5, ".").lines, [".ab..", ".cd.."])
        with self.assertRaises(ValueError):
            TextDiagram(0, 0, ["ab"]).appendBelow(TextDiagram(0, 0, ["cd"]), ["xyz"])
        with self.assertRaises(AssertionError):
            TextDiagram(0, 0, ["ab"]).alter(entry=2)

        # Mutating .lines does not leak into earlier copies, and is kept by later copies.
        td = TextDiagram(0, 0, ["ab"])
        before = td.copy()
        td.lines[0] = "cd"
        self.assertEqual(before.lines, ["ab"])
        self.assertEqual(td.copy().lines, ["cd"])
        td.lines = ["zz"]
        self.assertEqual(td.appendRight(TextDiagram(0, 0, ["!"]), "").lines, ["zz!"])

        # Deep appendBelow/appendRight chains materialize and drop iteratively.
        unit = TextDiagram(0, 0, ["a"])
        tall = unit
        wide = unit
        count = 50_000
        for _ in range(count - 1):
            tall = tall.appendBelow(unit, [])
            wide = wide.appendRight(unit, "")
        self.assertEqual(len(tall.lines), count)
        self.assertEqual((tall.lines[0], tall.lines[-1]), ("a", "a"))
        self.assertEqual(wide.lines, ["a" * count])


class TestTextDiagramRendering(OptionsResetTestCase):
    def _assert_rectangular(self, text: str) -> list[str]:
        self.assertTrue(text.endswith("\n"))
        lines = text.splitlines()
        self.assertGreater(len(lines), 0)
        widths = {len(line) for line in lines}
        self.assertEqual(len(widths), 1, f"Non-rectangular output:\n{text}")
        return lines

    def test_html_escaping_all_occurrences(self) -> None:
        d = Diagram("<a & b> \"q\" 's' <c & d>")
        railroad.Options.ESCAPE_HTML = True
        escaped = d.toText()
        self.assertNotIn("<", escaped)
        self.assertNotIn(">", escaped)
        self.assertEqual(escaped.count("&lt;"), 2)
        self.assertEqual(escaped.count("&gt;"), 2)
        self.assertEqual(escaped.count("&amp;"), 2)
        self.assertEqual(escaped.count("&quot;"), 2)
        self.assertEqual(escaped.count("&apos;"), 2)

        buf = io.StringIO()
        d.writeText(buf.write)
        self.assertEqual(buf.getvalue(), escaped)

        railroad.Options.ESCAPE_HTML = False
        raw = d.toText()
        self.assertIn("<a & b>", raw)
        self.assertIn("<c & d>", raw)
        self._assert_rectangular(raw)
        self.assertEqual(d.toText(options=RailroadOptions(ESCAPE_HTML=True)), escaped)

    def test_group_label_has_no_stray_track_lines(self) -> None:
        railroad.Options.ESCAPE_HTML = False
        for align in ("center", "left", "right"):
            railroad.Options.INTERNAL_ALIGNMENT = align
            # Narrow label above wider group box
            d1 = Diagram(Group(Terminal("wide terminal"), "top"))
            lines1 = self._assert_rectangular(d1.toText())
            label_line = next(line for line in lines1 if "top" in line)
            self.assertNotIn("─", label_line, f"Unexpected track line in Group label ({align}): {label_line!r}")

            # Wide label above narrower group box
            d2 = Diagram(Group(Terminal("x"), "very long group label"))
            self._assert_rectangular(d2.toText())

            # Unlabeled group
            d3 = Diagram(Group(Terminal("x")))
            self._assert_rectangular(d3.toText())

    def test_start_short_and_long_labels(self) -> None:
        railroad.Options.ESCAPE_HTML = False
        for label in ("x", "ab", "Labeled Start"):
            for dtype in ("simple", "complex"):
                start_td = Start(dtype, label=label).toTextDiagram()
                self.assertIn(label, start_td.lines[0])
                self.assertNotIn("─", start_td.lines[0])

                d = Diagram(Start(dtype, label=label), "foo")
                lines = self._assert_rectangular(d.toText())
                self.assertTrue(any(label in line for line in lines))

    def test_tall_final_item_has_no_leading_blank_rows(self) -> None:
        railroad.Options.ESCAPE_HTML = False
        diagrams = [
            Diagram(OptionalSequence(Skip(), "1")),
            Diagram(OptionalSequence("1", "2", Choice(1, "3", "4"))),
            Diagram(OptionalSequence("1", Stack("2", "3"), Choice(2, "4", "5", "6"))),
            Diagram(OptionalSequence(Stack("1", "2"), Choice(1, "3", "4"))),
            Diagram(HorizontalChoice(Skip(), "1")),
            Diagram(HorizontalChoice(Choice(0, "A", "a"), Choice(1, "B", "b"))),
            Diagram(HorizontalChoice("1", Stack("2", "3"), Choice(2, "4", "5", "6"))),
        ]
        for charset in (TextDiagram.PARTS_UNICODE, TextDiagram.PARTS_ASCII):
            railroad.Options.TEXT_PARTS = dict(charset)
            for align in ("center", "left", "right"):
                railroad.Options.INTERNAL_ALIGNMENT = align
                for diagram in diagrams:
                    lines = self._assert_rectangular(diagram.toText())
                    self.assertTrue(lines[0].strip(), f"Leading blank row in:\n{diagram.toText()}")
                    self.assertTrue(lines[-1].strip(), f"Trailing blank row in:\n{diagram.toText()}")

    def test_skip_lines_stay_connected_after_stack(self) -> None:
        railroad.Options.ESCAPE_HTML = False

        os_mid = Diagram(OptionalSequence(Stack("1", "2"), "3", "4"))
        os_mid_lines = self._assert_rectangular(os_mid.toText())
        self.assertEqual(os_mid_lines[0].strip(), "╭───────────────╮─────────────╮")
        self.assertEqual(os_mid_lines[4].strip(), "┌─────────┘   │             │")

        os_tall_mid = Diagram(OptionalSequence(Stack("1", "2"), Choice(2, "a", "b", "c"), "4"))
        os_tall_td = os_tall_mid.toTextDiagram()
        self.assertEqual(os_tall_td.entry, 6)
        self.assertEqual(os_tall_td.lines[0].strip(), "╭───────────────╮─────────────────╮")
        self.assertIn("╭───╮", os_tall_td.lines[1])

        os_eq_mid = Diagram(OptionalSequence(Stack("1", "2"), Choice(1, "a", "b"), "4"))
        os_eq_td = os_eq_mid.toTextDiagram()
        self.assertEqual(os_eq_td.entry, 2)
        self.assertEqual(os_eq_td.lines[0].strip(), "╭───────────────╮─────────────────╮")

        os_two_stacks = Diagram(OptionalSequence(Stack("1", "2"), Stack("3", "4"), "5"))
        self.assertNotIn(" ", self._assert_rectangular(os_two_stacks.toText())[0].strip())

        hc_below = Diagram(HorizontalChoice(Stack("1", "2"), "3"))
        hc_below_lines = self._assert_rectangular(hc_below.toText())
        self.assertEqual(hc_below_lines[4].strip(), "┌─────────┘ ╭──────────╯")
        self.assertEqual(hc_below_lines[5].strip(), "│  ╭───╮    │")
        self.assertEqual(hc_below_lines[6].strip(), "└──│ 2 │────╯")
        self.assertEqual(hc_below_lines[7].strip(), "╰───╯")

        hc_below_one = Diagram(HorizontalChoice(Stack("1", "2"), Group("3")))
        hc_below_one_lines = self._assert_rectangular(hc_below_one.toText())
        self.assertEqual(hc_below_one_lines[5].strip(), "│  ╭───╮    ╭────────────────╯")
        self.assertEqual(hc_below_one_lines[6].strip(), "└──│ 2 │────╯")

        hc_level = Diagram(HorizontalChoice(Stack("1", "2"), Choice(0, "3", Skip())))
        hc_level_lines = self._assert_rectangular(hc_level.toText())
        self.assertEqual(hc_level_lines[6].strip(), "└──│ 2 │───────────────────╯")
        self.assertEqual(hc_level_lines[7].strip(), "╰───╯")

        hc_above_one = Diagram(HorizontalChoice(Stack("1", "2"), OneOrMore("3", "4")))
        hc_above_one_lines = self._assert_rectangular(hc_above_one.toText())
        self.assertEqual(hc_above_one_lines[6].strip(), "└──│ 2 │────╮     ╰───╯    │")
        self.assertEqual(hc_above_one_lines[7].strip(), "╰───╯    ╰──────────────╯")

        hc_below_three = Diagram(HorizontalChoice(Stack("1", "2"), "3", "4"))
        self.assertEqual(
            self._assert_rectangular(hc_below_three.toText())[4].strip(),
            "┌─────────┘ ╭──────────╰──────────╯",
        )

        diagrams = [
            os_mid,
            os_tall_mid,
            os_eq_mid,
            os_two_stacks,
            hc_below,
            hc_below_one,
            hc_level,
            hc_above_one,
            hc_below_three,
            Diagram(HorizontalChoice(Stack("1", "2"), Choice(0, "3", "4"))),
            Diagram(HorizontalChoice(Stack("1", "2"), Choice(1, "3", "4"))),
        ]
        for charset in (TextDiagram.PARTS_UNICODE, TextDiagram.PARTS_ASCII):
            railroad.Options.TEXT_PARTS = dict(charset)
            for align in ("center", "left", "right"):
                railroad.Options.INTERNAL_ALIGNMENT = align
                for diagram in diagrams:
                    text = diagram.toText()
                    lines = self._assert_rectangular(text)
                    self.assertTrue(lines[0].strip(), f"Leading blank row in:\n{text}")
                    self.assertTrue(lines[-1].strip(), f"Trailing blank row in:\n{text}")

    def test_all_components_across_alignments_and_charsets(self) -> None:
        railroad.Options.ESCAPE_HTML = False
        diagrams = [
            Diagram("foo", NonTerminal("bar"), Comment("baz"), Skip(), Block()),
            ComplexDiagram("foo"),
            Diagram(Sequence("1", "2", "3")),
            Diagram(Stack("short", "much longer", "mid")),
            Diagram(OptionalSequence("1", Choice(1, "2", "3"), "4")),
            Diagram(AlternatingSequence("short", "much longer")),
            Diagram(AlternatingSequence("much longer", "short")),
            Diagram(AlternatingSequence(Skip(), Skip())),
            Diagram(Choice(1, "short", "medium", "much longer")),
            Diagram(MultipleChoice(0, "any", "one", "two", "three")),
            Diagram(MultipleChoice(1, "all", "one", "two", "three")),
            Diagram(HorizontalChoice(Choice(0, "A", "a"), Choice(1, "B", "b"))),
            Diagram(Optional("foo"), Optional("bar", True)),
            Diagram(OneOrMore("short", "much longer repeat")),
            Diagram(OneOrMore("much longer item", "r")),
            Diagram(ZeroOrMore("foo", Comment("sep"))),
            Diagram(Group(Stack("a", "bb"), "group")),
        ]
        for charset in (TextDiagram.PARTS_UNICODE, TextDiagram.PARTS_ASCII):
            railroad.Options.TEXT_PARTS = dict(charset)
            for align in ("center", "left", "right"):
                railroad.Options.INTERNAL_ALIGNMENT = align
                for diagram in diagrams:
                    self._assert_rectangular(diagram.toText())

    def test_max_text_cells(self) -> None:
        self.assertEqual(RailroadOptions().MAX_TEXT_CELLS, 1_000_000)
        self.assertEqual(railroad.Options.MAX_TEXT_CELLS, 1_000_000)

        # Cells are counted as width * height before newlines and HTML escaping.
        d = Diagram("<a & b>")
        td = d.toTextDiagram(options=RailroadOptions(MAX_TEXT_CELLS=0))
        cells = td.width * td.height
        escaped = d.toText(options=RailroadOptions(MAX_TEXT_CELLS=cells, ESCAPE_HTML=True))
        self.assertGreater(len(escaped), cells)
        self.assertEqual(escaped, d.toText())

        for limit in (cells - 1, 0):
            opts = RailroadOptions(MAX_TEXT_CELLS=limit)
            with self.assertRaisesRegex(ValueError, "MAX_TEXT_CELLS"):
                d.toText(options=opts)
            buf = io.StringIO()
            with self.assertRaisesRegex(ValueError, "MAX_TEXT_CELLS"):
                d.writeText(buf.write, options=opts)
            self.assertEqual(buf.getvalue(), "")

        # Zero-cell diagrams fit within MAX_TEXT_CELLS=0; sub-components also enforce the cap.
        self.assertEqual(Sequence().toText(options=RailroadOptions(MAX_TEXT_CELLS=0)), "\n")
        with self.assertRaisesRegex(ValueError, "MAX_TEXT_CELLS"):
            Terminal("foo").toText(options=RailroadOptions(MAX_TEXT_CELLS=1))

        # Invalid option values are rejected at construction and on mutated global Options.
        bad_types: tuple[Any, ...] = (True, False, 1.5, "10")
        for bad in bad_types:
            with self.assertRaises(TypeError):
                RailroadOptions(MAX_TEXT_CELLS=bad)
        with self.assertRaises(ValueError):
            RailroadOptions(MAX_TEXT_CELLS=-1)

        railroad.Options.MAX_TEXT_CELLS = cells - 1
        with self.assertRaisesRegex(ValueError, "MAX_TEXT_CELLS"):
            d.toText()
        railroad.Options.MAX_TEXT_CELLS = -1
        with self.assertRaisesRegex(ValueError, "non-negative"):
            d.toText()
        bad_opt: Any = True
        railroad.Options.MAX_TEXT_CELLS = bad_opt
        with self.assertRaises(TypeError):
            d.toText()
        railroad.Options.MAX_TEXT_CELLS = 1_000_000

        # None disables the default cap.
        over_default = Diagram(Terminal("x" * 350_000))
        over_td = over_default.toTextDiagram()
        self.assertGreater(over_td.width * over_td.height, 1_000_000)
        with self.assertRaisesRegex(ValueError, "MAX_TEXT_CELLS"):
            over_default.toText()
        rendered = over_default.toText(options=RailroadOptions(MAX_TEXT_CELLS=None))
        self.assertEqual(len(rendered), (over_td.width + 1) * over_td.height)

        # Huge sparse diagrams fail before materializing grids or O(N * height) connectors.
        skips = [Skip() for _ in range(2000)]
        huge_diagrams = [
            Diagram(Stack("x" * 10_000, *skips[:1000])),
            Diagram(OptionalSequence(Stack(*skips), *skips)),
            Diagram(HorizontalChoice(Choice(1999, *skips), Stack(*skips), *skips)),
        ]
        for huge in huge_diagrams:
            huge_td = huge.toTextDiagram()
            self.assertGreater(huge_td.width * huge_td.height, 1_000_000)
            with self.assertRaisesRegex(ValueError, "MAX_TEXT_CELLS"):
                huge.toText()

        # _fromRuns ignores non-positive counts and preserves non-space whitespace.
        self.assertEqual(TextDiagram._fromRuns(0, 0, 2, [("x", 0), ("\t ", 1), ("  ", 1)]).lines, ["\t ", "  "])
        with self.assertRaises(AssertionError):
            TextDiagram._fromRuns(0, 0, 2, [("x", 1)])


if __name__ == "__main__":
    unittest.main()
