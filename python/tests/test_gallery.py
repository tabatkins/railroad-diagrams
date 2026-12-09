from __future__ import annotations

import unittest
import xml.etree.ElementTree as ET
from collections.abc import Callable

import railroad
from railroad import (
    AlternatingSequence,
    Choice,
    Comment,
    Diagram,
    Group,
    HorizontalChoice,
    MultipleChoice,
    NonTerminal,
    OneOrMore,
    Optional,
    OptionalSequence,
    Sequence,
    Skip,
    Stack,
    Start,
    Terminal,
    TextDiagram,
    ZeroOrMore,
)
from test_diagrams import OptionsResetTestCase


def build_gallery() -> list[tuple[str, Callable[[], Diagram]]]:
    """All reference diagrams migrated from the original test.py."""
    return [
        (
            "test choice up",
            lambda: Diagram(
                Choice(
                    2,
                    Group(Choice(1, Skip(), Group(Stack(Skip(), Skip()), "inner")), "top"),
                    Group(Choice(1, Skip(), Group(Stack(Skip(), Skip()), "inner")), "top"),
                    Skip(),
                )
            ),
        ),
        (
            "test choice down",
            lambda: Diagram(
                Choice(
                    0,
                    Group(Choice(0, Skip(), Group(Stack(Terminal("abc"), Skip()), "inner")), "top"),
                    Terminal("xyz"),
                )
            ),
        ),
        ("comment", lambda: Diagram("/*", ZeroOrMore(NonTerminal("anything but * followed by /")), "*/")),
        ("newline", lambda: Diagram(Choice(0, "\\n", "\\r\\n", "\\r", "\\f"))),
        ("whitespace", lambda: Diagram(Choice(0, "space", "\\t", NonTerminal("newline")))),
        ("hex digit", lambda: Diagram(NonTerminal("0-9 a-f or A-F"))),
        (
            "escape",
            lambda: Diagram(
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
        ),
        ("<whitespace-token>", lambda: Diagram(OneOrMore(NonTerminal("whitespace")))),
        ("ws*", lambda: Diagram(ZeroOrMore(NonTerminal("<whitespace-token>")))),
        (
            "<ident-token>",
            lambda: Diagram(
                Choice(0, Skip(), "-"),
                Choice(0, NonTerminal("a-z A-Z _ or non-ASCII"), NonTerminal("escape")),
                ZeroOrMore(Choice(0, NonTerminal("a-z A-Z 0-9 _ - or non-ASCII"), NonTerminal("escape"))),
            ),
        ),
        ("<function-token>", lambda: Diagram(NonTerminal("<ident-token>"), "(")),
        ("<at-keyword-token>", lambda: Diagram("@", NonTerminal("<ident-token>"))),
        (
            "<hash-token>",
            lambda: Diagram(
                "#",
                OneOrMore(Choice(0, NonTerminal("a-z A-Z 0-9 _ - or non-ASCII"), NonTerminal("escape"))),
            ),
        ),
        (
            "<string-token>",
            lambda: Diagram(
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
                            )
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
                            )
                        ),
                        "'",
                    ),
                )
            ),
        ),
        (
            "<url-token>",
            lambda: Diagram(
                NonTerminal('<ident-token "url">'),
                "(",
                NonTerminal("ws*"),
                Optional(Sequence(Choice(0, NonTerminal("url-unquoted"), NonTerminal("STRING")), NonTerminal("ws*"))),
                ")",
            ),
        ),
        (
            "url-unquoted",
            lambda: Diagram(
                OneOrMore(
                    Choice(
                        0,
                        NonTerminal("not \" ' ( ) \\ whitespace or non-printable"),
                        NonTerminal("escape"),
                    )
                )
            ),
        ),
        (
            "<number-token>",
            lambda: Diagram(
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
                    Sequence(
                        Choice(0, "e", "E"),
                        Choice(1, "+", Skip(), "-"),
                        OneOrMore(NonTerminal("digit")),
                    ),
                ),
            ),
        ),
        ("<dimension-token>", lambda: Diagram(NonTerminal("<number-token>"), NonTerminal("<ident-token>"))),
        ("<percentage-token>", lambda: Diagram(NonTerminal("<number-token>"), "%")),
        (
            "<unicode-range-token>",
            lambda: Diagram(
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
        ),
        (
            "Stylesheet",
            lambda: Diagram(
                ZeroOrMore(
                    Choice(
                        3,
                        NonTerminal("<CDO-token>"),
                        NonTerminal("<CDC-token>"),
                        NonTerminal("<whitespace-token>"),
                        NonTerminal("Qualified rule"),
                        NonTerminal("At-rule"),
                    )
                )
            ),
        ),
        (
            "Rule list",
            lambda: Diagram(
                ZeroOrMore(
                    Choice(
                        1,
                        NonTerminal("<whitespace-token>"),
                        NonTerminal("Qualified rule"),
                        NonTerminal("At-rule"),
                    )
                )
            ),
        ),
        (
            "At-rule",
            lambda: Diagram(
                NonTerminal("<at-keyword-token>"),
                ZeroOrMore(NonTerminal("Component value")),
                Choice(0, NonTerminal("{} block"), ";"),
            ),
        ),
        (
            "Qualified rule",
            lambda: Diagram(ZeroOrMore(NonTerminal("Component value")), NonTerminal("{} block")),
        ),
        (
            "Declaration list",
            lambda: Diagram(
                NonTerminal("ws*"),
                Choice(
                    0,
                    Sequence(
                        Optional(NonTerminal("Declaration")),
                        Optional(Sequence(";", NonTerminal("Declaration list"))),
                    ),
                    Sequence(NonTerminal("At-rule"), NonTerminal("Declaration list")),
                ),
            ),
        ),
        (
            "Declaration",
            lambda: Diagram(
                NonTerminal("<ident-token>"),
                NonTerminal("ws*"),
                ":",
                ZeroOrMore(NonTerminal("Component value")),
                Optional(NonTerminal("!important")),
            ),
        ),
        (
            "!important",
            lambda: Diagram(
                "!",
                NonTerminal("ws*"),
                NonTerminal('<ident-token "important">'),
                NonTerminal("ws*"),
            ),
        ),
        (
            "Component value",
            lambda: Diagram(
                Choice(
                    0,
                    NonTerminal("Preserved token"),
                    NonTerminal("{} block"),
                    NonTerminal("() block"),
                    NonTerminal("[] block"),
                    NonTerminal("Function block"),
                )
            ),
        ),
        ("{} block", lambda: Diagram("{", ZeroOrMore(NonTerminal("Component value")), "}")),
        ("() block", lambda: Diagram("(", ZeroOrMore(NonTerminal("Component value")), ")")),
        ("[] block", lambda: Diagram("[", ZeroOrMore(NonTerminal("Component value")), "]")),
        (
            "Function block",
            lambda: Diagram(
                NonTerminal("<function-token>"),
                ZeroOrMore(NonTerminal("Component value")),
                ")",
            ),
        ),
        ("glob pattern", lambda: Diagram(AlternatingSequence(NonTerminal("ident"), "*"))),
        (
            "SQL",
            lambda: Diagram(
                Stack(
                    Sequence(
                        "SELECT",
                        Optional("DISTINCT", "skip"),
                        Choice(
                            0,
                            "*",
                            OneOrMore(
                                Sequence(
                                    NonTerminal("expression"),
                                    Optional(Sequence("AS", NonTerminal("output_name"))),
                                ),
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
                            )
                        ),
                    ),
                    Sequence(
                        Optional(
                            Sequence(
                                "ORDER BY",
                                OneOrMore(
                                    Sequence(NonTerminal("expression"), Choice(0, Skip(), "ASC", "DESC")),
                                    ",",
                                ),
                            )
                        ),
                        Optional(Sequence("LIMIT", Choice(0, NonTerminal("count"), "ALL"))),
                        Optional(Sequence("OFFSET", NonTerminal("start"), Optional("ROWS"))),
                    ),
                )
            ),
        ),
        (
            "Group example",
            lambda: Diagram("foo", ZeroOrMore(Group(Stack("foo", "bar"), "label")), "bar"),
        ),
        (
            "Class example",
            lambda: Diagram(
                "foo",
                Terminal("blue", cls="blue"),
                NonTerminal("blue", cls="blue"),
                Comment("blue", cls="blue"),
            ),
        ),
        ("rr-alternatingsequence", lambda: Diagram(AlternatingSequence("foo", "bar"))),
        ("rr-choice", lambda: Diagram(Choice(1, "1", "2", "3"))),
        (
            "rr-group",
            lambda: Diagram(
                Terminal("foo"),
                Group(Choice(0, NonTerminal("option 1"), NonTerminal("or two"))),
                Terminal("bar"),
            ),
        ),
        (
            "rr-horizontalchoice",
            lambda: Diagram(
                HorizontalChoice(
                    Choice(2, "0", "1", "2", "3", "4"),
                    Choice(2, "5", "6", "7", "8", "9"),
                    Choice(2, "a", "b", "c", "d", "e"),
                )
            ),
        ),
        ("rr-multchoice", lambda: Diagram(MultipleChoice(1, "all", "1", "2", "3"))),
        ("rr-oneormore", lambda: Diagram(OneOrMore("foo", "bar"))),
        ("rr-optional", lambda: Diagram(Optional("foo"), Optional("bar", True))),
        ("rr-optionalsequence", lambda: Diagram(OptionalSequence("1", "2", "3"))),
        ("rr-sequence", lambda: Diagram(Sequence("1", "2", "3"))),
        ("rr-stack", lambda: Diagram(Stack("1", "2", "3"))),
        (
            "rr-title",
            lambda: Diagram(
                Stack(Terminal("Generate"), Terminal("some")),
                OneOrMore(NonTerminal("railroad diagrams"), Comment("and more")),
            ),
        ),
        ("rr-zeroormore-1", lambda: Diagram(ZeroOrMore("foo", Comment("bar")))),
        (
            "rr-zeroormore-2",
            lambda: Diagram(ZeroOrMore("foo", Comment("bar")), ZeroOrMore("foo", Comment("bar"), True)),
        ),
        (
            "complicated-horizontalchoice-1",
            lambda: Diagram(
                HorizontalChoice(
                    Choice(0, "1", "2", "3", "4", "5"),
                    Choice(4, "1", "2", "3", "4", "5"),
                    Choice(2, "1", "2", "3", "4", "5"),
                    Choice(3, "1", "2", "3", "4", "5"),
                    Choice(1, "1", "2", "3", "4", "5"),
                ),
                HorizontalChoice("1", "2", "3", "4", "5"),
            ),
        ),
        (
            "complicated-horizontalchoice-2",
            lambda: Diagram(HorizontalChoice(Choice(0, "1", "2", "3", "4"), "4", Choice(3, "1", "2", "3", "4"))),
        ),
        (
            "complicated-horizontalchoice-3",
            lambda: Diagram(
                HorizontalChoice(Choice(0, "1", "2", "3", "4"), Stack("1", "2", "3"), Choice(3, "1", "2", "3", "4"))
            ),
        ),
        (
            "complicated-horizontalchoice-4",
            lambda: Diagram(
                HorizontalChoice(Choice(0, "1", "2", "3", "4"), Choice(3, "1", "2", "3", "4"), Stack("1", "2", "3"))
            ),
        ),
        (
            "complicated-horizontalchoice-5",
            lambda: Diagram(
                HorizontalChoice(Stack("1", "2", "3"), Choice(0, "1", "2", "3", "4"), Choice(3, "1", "2", "3", "4"))
            ),
        ),
        ("single-stack", lambda: Diagram(Stack("1"))),
        (
            "complicated-optionalsequence-1",
            lambda: Diagram(
                OptionalSequence("1", Choice(2, "2", "3", "4", "5"), Stack("6", "7", "8", "9", "10"), "11")
            ),
        ),
        ("labeled-start", lambda: Diagram(Start(label="Labeled Start"), Sequence("1", "2", "3"))),
        ("complex", lambda: Diagram(Sequence("1", "2", "3"), type="complex")),
        ("simple", lambda: Diagram(Sequence("1", "2", "3"), type="simple")),
        (
            "issue-123",
            lambda: Diagram(
                Choice(
                    0,
                    HorizontalChoice("A", "a"),
                    HorizontalChoice("B", "b"),
                    HorizontalChoice("C", "c"),
                    HorizontalChoice("D", "d"),
                )
            ),
        ),
    ]


class TestGallery(OptionsResetTestCase):
    def test_gallery_all_modes(self) -> None:
        railroad.Options.ESCAPE_HTML = False
        for name, factory in build_gallery():
            with self.subTest(diagram=name):
                svg = factory().toSvg()
                self.assertEqual(ET.fromstring(svg).tag, "svg")

                standalone = factory().toStandalone()
                self.assertEqual(ET.fromstring(standalone).tag, "{http://www.w3.org/2000/svg}svg")

                railroad.Options.TEXT_PARTS = dict(TextDiagram.PARTS_UNICODE)
                unicode_text = factory().toText()
                unicode_lines = unicode_text.splitlines()
                self.assertEqual(len({len(line) for line in unicode_lines}), 1)

                railroad.Options.TEXT_PARTS = dict(TextDiagram.PARTS_ASCII)
                ascii_text = factory().toText()
                ascii_lines = ascii_text.splitlines()
                self.assertEqual(len({len(line) for line in ascii_lines}), 1)


if __name__ == "__main__":
    unittest.main()
