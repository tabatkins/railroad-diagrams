from __future__ import annotations

import io
import unittest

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


if __name__ == "__main__":
    unittest.main()
