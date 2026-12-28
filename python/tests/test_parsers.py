"""Tests for Bikeshed DSL and KDL 2.0 railroad diagram parsers."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from railroad import (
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
    RailroadOptions,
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
)


class ParserTests(unittest.TestCase):
    def setUp(self) -> None:
        Options.TEXT_PARTS = dict(TextDiagram.PARTS_UNICODE)

    def test_detect_syntax(self) -> None:
        self.assertEqual(detectSyntax(""), "dsl")
        self.assertEqual(detectSyntax("   \n\t\n"), "dsl")
        self.assertEqual(detectSyntax("T: foo"), "dsl")
        self.assertEqual(detectSyntax("\n  Sequence:\n    T: foo"), "dsl")
        self.assertEqual(detectSyntax("Terminal #anchor: foo"), "dsl")
        self.assertEqual(detectSyntax("Non-Terminal raw: bar"), "dsl")
        self.assertEqual(detectSyntax("S:"), "dsl")
        self.assertEqual(detectSyntax("UnknownCmd: foo"), "dsl")

        self.assertEqual(detectSyntax('T "foo"'), "kdl")
        self.assertEqual(detectSyntax("T foo"), "kdl")
        self.assertEqual(detectSyntax('T "foo: bar"'), "kdl")
        self.assertEqual(detectSyntax('T #"raw: string"#'), "kdl")
        self.assertEqual(detectSyntax('T href="https://example.com" "foo"'), "kdl")
        self.assertEqual(detectSyntax("T https://example.com"), "kdl")
        self.assertEqual(detectSyntax("T a:b"), "kdl")
        self.assertEqual(detectSyntax("// comment\nT: foo"), "kdl")
        self.assertEqual(detectSyntax("/* block */ T foo"), "kdl")
        self.assertEqual(detectSyntax("/- T ignored\nT kept"), "kdl")
        self.assertEqual(detectSyntax("Diagram {\n  T foo\n}"), "kdl")
        self.assertEqual(detectSyntax("Skip"), "kdl")
        self.assertEqual(detectSyntax("Start type=complex"), "kdl")

    def test_empty_input(self) -> None:
        emptySvg = Diagram().toSvg()
        self.assertEqual(parseDsl("").toSvg(), emptySvg)
        self.assertEqual(parseDsl("   \n\n  ").toSvg(), emptySvg)
        self.assertEqual(parseKdl("").toSvg(), emptySvg)
        self.assertEqual(parseKdl("// just a comment\n").toSvg(), emptySvg)
        self.assertEqual(parse("").toSvg(), emptySvg)

    def test_bikeshed_ident_dsl_and_kdl_match_api(self) -> None:
        expected = Diagram(
            Stack(
                Choice(
                    1,
                    Terminal("--"),
                    Sequence(
                        Optional(Terminal("-"), skip=True),
                        Choice(0, NonTerminal("a-z A-Z _ or non-ASCII"), NonTerminal("escape")),
                    ),
                ),
                ZeroOrMore(Choice(0, NonTerminal("a-z A-Z 0-9 _ - or non-ASCII"), NonTerminal("escape"))),
            )
        )
        dsl = """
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
        """
        kdlSrc = """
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
        """
        self.assertEqual(parseDsl(dsl).toSvg(), expected.toSvg())
        self.assertEqual(parseKdl(kdlSrc).toSvg(), expected.toSvg())
        self.assertEqual(parse(dsl).toSvg(), expected.toSvg())
        self.assertEqual(parse(kdlSrc).toSvg(), expected.toSvg())
        self.assertEqual(parse(dsl, syntax="bikeshed").toSvg(), expected.toSvg())

    def test_dsl_all_components_and_aliases(self) -> None:
        dsl = """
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
        """
        expected = ComplexDiagram(
            Start(type="complex", label="my-rule"),
            Sequence(
                Terminal("a:b:", href="#t-link"),
                NonTerminal("ident", href="#n-link"),
                Comment("note", href="#c-link"),
                Skip(),
            ),
            OptionalSequence(Terminal("x"), Terminal("y")),
            AlternatingSequence(OneOrMore(NonTerminal("item"), Comment(",")), Terminal("*")),
            HorizontalChoice(Terminal("A"), Terminal("B")),
            MultipleChoice(1, "all", Terminal("first"), Terminal("second")),
            ZeroOrMore(Terminal("z"), Comment("sep"), skip=True),
            Group(Stack(Terminal("top"), Terminal("bot")), "grp"),
            Block(width=40, up=10, height=20, down=10, needsSpace=False),
            Style("svg { fill: none; }"),
            End(type="complex"),
        )
        parsed = parseDsl(dsl)
        self.assertNotIn("<style", parsed.toSvg())
        self.assertEqual(parsed.toSvg(), expected.toSvg())
        allow_style = RailroadOptions(ALLOW_STYLE=True)
        self.assertEqual(parsed.toSvg(options=allow_style), expected.toSvg(options=allow_style))

    def test_dsl_whitespace_crlf_and_group_child_label(self) -> None:
        dsl = "\r\n  Diagram: simple\r\n\r\n    Group:\r\n      T: inner\r\n      C: child-label\r\n\r\n    T : spaced-colon\r\n"
        expected = Diagram(
            Group(Terminal("inner"), Comment("child-label")),
            Terminal("spaced-colon"),
        )
        self.assertEqual(parseDsl(dsl).toSvg(), expected.toSvg())

    def test_kdl_all_components_and_props(self) -> None:
        kdlSrc = """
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
        """
        expected = ComplexDiagram(
            Start(type="complex", label="my-rule"),
            Sequence(
                Terminal("a:b:", href="#t-link", title="t tip", cls="hi"),
                NonTerminal("ident", href="#n-link", title="n tip", cls="nt"),
                Comment("note", href="#c-link", title="c tip", cls="dim"),
                Skip(),
            ),
            OptionalSequence(Terminal("x"), Terminal("y")),
            AlternatingSequence(OneOrMore(NonTerminal("item"), Comment(",")), Terminal("*")),
            HorizontalChoice(Terminal("A"), Terminal("B")),
            MultipleChoice(1, "all", Terminal("first"), Terminal("second")),
            ZeroOrMore(Terminal("z"), Comment("sep"), skip=True),
            Group(Stack(Terminal("top"), Terminal("bot")), "grp"),
            Group(Terminal("only"), Comment("node-label")),
            Block(width=40, up=10, height=20, down=10, needsSpace=False),
            Style("svg { fill: none; }"),
            End(type="complex"),
        )
        parsed = parseKdl(kdlSrc)
        self.assertNotIn("<style", parsed.toSvg())
        self.assertEqual(parsed.toSvg(), expected.toSvg())
        allow_style = RailroadOptions(ALLOW_STYLE=True)
        self.assertEqual(parsed.toSvg(options=allow_style), expected.toSvg(options=allow_style))

    def test_kdl_property_variants(self) -> None:
        a = parseKdl('choice normal=1 { t a; t b }')
        b = parseKdl('choice default=1 { t a; t b }')
        c = parseKdl('choice 1 { t a; t b }')
        self.assertEqual(a.toSvg(), b.toSvg())
        self.assertEqual(b.toSvg(), c.toSvg())

        m1 = parseKdl('mchoice "all" 1 { t a; t b }')
        m2 = parseKdl('mchoice default=1 type="all" { t a; t b }')
        m3 = parseKdl('mchoice normal=1 type=all { t a; t b }')
        self.assertEqual(m1.toSvg(), m2.toSvg())
        self.assertEqual(m2.toSvg(), m3.toSvg())

        o1 = parseKdl('opt #true { t a }')
        o2 = parseKdl('opt skip { t a }')
        o3 = parseKdl('opt skip=#true { t a }')
        o4 = parseKdl('opt skip="skip" { t a }')
        self.assertEqual(o1.toSvg(), o2.toSvg())
        self.assertEqual(o2.toSvg(), o3.toSvg())
        self.assertEqual(o3.toSvg(), o4.toSvg())

        d1 = parseKdl('complex-diagram { t a }')
        d2 = parseKdl('diagram complex { t a }')
        d3 = parseKdl('diagram type=complex { t a }')
        self.assertEqual(d1.toSvg(), d2.toSvg())
        self.assertEqual(d2.toSvg(), d3.toSvg())

    def test_style_escaping_in_dsl_and_kdl(self) -> None:
        expected = (
            "<style>/* <![CDATA[ */\n@scope {\n]]\\><\\/style><script>alert(1)<\\/script>\n}\n/* ]]> */\n</style>\n"
        )
        allow_style = RailroadOptions(ALLOW_STYLE=True)
        diagrams = [
            parseDsl("Style: ]]></style><script>alert(1)</script>"),
            parseKdl('style #"]]></style><script>alert(1)</script>"#'),
            parseKdl(r'style "]]\u{3e}\u{3c}/style><script>alert(1)</script>"'),
        ]
        for d in diagrams:
            self.assertNotIn("<style", d.toSvg())
            svg = d.toSvg(options=allow_style)
            self.assertIn(expected, svg)
            self.assertEqual(svg.count("]]>"), 1)
            root = ET.fromstring(svg)
            self.assertNotIn("script", [el.tag for el in root.iter()])

    def test_href_filtering_in_dsl_and_kdl(self) -> None:
        dsl_svg = parseDsl("T #ok: a\nT rel/page: b\nT //evil.example/x: c\nN /\\evil.example/y: d\n").toSvg()
        self.assertIn('xlink:href="#ok"', dsl_svg)
        self.assertIn('xlink:href="rel/page"', dsl_svg)
        self.assertEqual(dsl_svg.count("<a xlink:href="), 2)
        self.assertIn('<text data-bad-url="//evil.example/x" ', dsl_svg)
        self.assertIn('<text data-bad-url="/\\evil.example/y" ', dsl_svg)

        kdl_diagram = parseKdl(
            't "a" href="https://example.com"\n'
            't "b" href="javascript:alert(1)"\n'
            'n "c" href="java\\u{09}script:alert(1)"\n'
            'c "d" href="mailto:user@example.com"\n'
            't "e" href="//evil.example/x"\n'
        )
        svg = kdl_diagram.toSvg()
        self.assertIn('xlink:href="https://example.com"', svg)
        self.assertEqual(svg.count("<a xlink:href="), 1)
        allowed_svg = kdl_diagram.toSvg(options=RailroadOptions(ALLOWED_SCHEMES={"mailto"}))
        self.assertIn('xlink:href="mailto:user@example.com"', allowed_svg)
        self.assertEqual(allowed_svg.count("<a xlink:href="), 2)

    def test_dsl_errors(self) -> None:
        badCases = [
            "  T: a\nT: b",  # inconsistent indentation
            "Seq:\n\tSeq:\n\t\t\tT: a",  # indent jump > 1
            "NotACommand: foo",  # unknown command
            "just text no colon",  # invalid command syntax
            "Seq extra: foo",  # prelude before colon on block
            "Seq: extra\n\tT: a",  # prelude on sequence
            "Seq:",  # 0 children
            "Stack:",  # 0 children
            "Or: abc\n\tT: a",  # non-int choice prelude
            "Or: 2\n\tT: a\n\tT: b",  # out-of-range choice index
            "Or: -1\n\tT: a",  # negative choice index
            "Opt: bad\n\tT: a",  # bad optional prelude
            "Opt:\n\tT: a\n\tT: b",  # optional needs 1 child
            "Plus:",  # OneOrMore 0 children (fixes Bikeshed bug)
            "Plus:\n\tT: a\n\tT: b\n\tT: c",  # OneOrMore 3 children (fixes Bikeshed bug)
            "Star:",  # ZeroOrMore 0 children
            "Star:\n\tT: a\n\tT: b\n\tT: c",  # ZeroOrMore 3 children
            "Star: bad\n\tT: a",  # bad ZeroOrMore prelude
            "AltSeq:\n\tT: a",  # AlternatingSequence needs 2 children
            "T: a\n\tT: b",  # Terminal with child
            "S: text",  # Skip with text
            "S:\n\tT: a",  # Skip with child
            "Seq:\n\tDiagram:\n\t\tT: a",  # nested Diagram
            "Diagram:\n\tT: a\nT: b",  # Diagram with sibling
            "MultipleChoice: 0 invalid\n\tT: a",  # bad mc type
            "Block: width=abc",  # bad block number
            "Block: unknown=1",  # unknown block prop
        ]
        for case in badCases:
            with self.subTest(case=case), self.assertRaises(ParseError):
                parseDsl(case)

    def test_kdl_errors(self) -> None:
        badCases = [
            "T {",  # invalid KDL syntax
            'T "a" skip=true',  # KDL v1 boolean rejected in strict KDL v2
            'Unknown "a"',  # unknown node
            "T",  # missing text
            'T "a" "b"',  # too many args
            "T 123",  # non-string text
            'T "a" { T "b" }',  # leaf with children
            'T "a" foo="bar"',  # unknown prop
            'T "a" cls="x" class="y"',  # conflicting cls/class
            'Skip "a"',  # skip with arg
            "Choice 1 default=1 { T a; T b }",  # conflicting pos + prop
            "Choice default=0 normal=0 { T a }",  # conflicting default + normal
            "Choice 1.5 { T a; T b }",  # float index
            "Choice #true { T a }",  # bool index
            "Choice 5 { T a }",  # out of range
            "Optional { T a; T b }",  # wrong child count
            'Optional "bad" { T a }',  # invalid skip value
            "OneOrMore { }",  # 0 children
            "OneOrMore { T a; T b; T c }",  # 3 children
            "ZeroOrMore { }",  # 0 children
            "ZeroOrMore { T a; T b; T c }",  # 3 children
            "AltSeq { T a }",  # needs 2 children
            "Seq { Diagram { T a } }",  # nested Diagram
            "Diagram { T a }\nT b",  # sibling to Diagram
            'Diagram "invalid" { T a }',  # bad Diagram type
            "Block width=#nan",  # NaN
            "Block width=#inf",  # Inf
            "Block width=#true",  # bool
            "Block needsSpace=#true needs-space=#false",  # duplicate prop
        ]
        for case in badCases:
            with self.subTest(case=case), self.assertRaises(ParseError):
                parseKdl(case)

    def test_nesting_depth_limit(self) -> None:
        def make_dsl(cmd: str, depth: int, *, with_root: bool = False) -> str:
            offset = 1 if with_root else 0
            prefix = "Diagram:\n" if with_root else ""
            body = "".join(" " * (i + offset) + f"{cmd}:\n" for i in range(depth))
            return prefix + body + " " * (depth + offset) + "T: a\n"

        self.assertTrue(parseDsl(make_dsl("Seq", 64)).toSvg().startswith("<svg "))
        self.assertTrue(parseDsl(make_dsl("Seq", 64, with_root=True)).toSvg().startswith("<svg "))
        star_dsl = parseDsl(make_dsl("Star", 64))
        self.assertTrue(star_dsl.toSvg().startswith("<svg "))
        self.assertIn("a", star_dsl.toText())

        with self.assertRaisesRegex(ParseError, r"64") as ctx:
            parseDsl(make_dsl("Seq", 65))
        self.assertEqual(ctx.exception.line, 65)
        with self.assertRaisesRegex(ParseError, r"64") as ctx:
            parseDsl(make_dsl("Seq", 65, with_root=True))
        self.assertEqual(ctx.exception.line, 66)
        with self.assertRaisesRegex(ParseError, r"64"):
            parseDsl(make_dsl("Seq", 1200))

        self.assertTrue(parseKdl("seq { " * 64 + "t a" + " }" * 64).toSvg().startswith("<svg "))
        self.assertTrue(parseKdl("diagram { " + "seq { " * 64 + "t a" + " }" * 64 + " }").toSvg().startswith("<svg "))
        self.assertTrue(parseKdl("star { " * 64 + "t a" + " }" * 64).toSvg().startswith("<svg "))

        for too_deep in (
            "seq { " * 65 + "t a" + " }" * 65,
            "diagram { " + "seq { " * 65 + "t a" + " }" * 65 + " }",
            "opt { " * 65 + "t a" + " }" * 65,
            'group "g" { ' * 65 + "t a" + " }" * 65,
            "alt-seq { t a; " * 65 + "t b" + " }" * 65,
            "seq { " * 1200 + "t a" + " }" * 1200,
        ):
            with self.assertRaisesRegex(ParseError, r"64"):
                parseKdl(too_deep)

        # SVG layout uses a single stack frame per AST node (256 ZeroOrMore = 512 AST nodes).
        node: Terminal | Choice = Terminal("a")
        for _ in range(256):
            node = ZeroOrMore(node)
        self.assertTrue(Diagram(node).toSvg().startswith("<svg "))

    def test_invalid_syntax_option(self) -> None:
        with self.assertRaises(ValueError):
            parse("T: foo", syntax="unknown")  # type: ignore[arg-type]

    def test_cli_syntaxes(self) -> None:
        env = dict(os.environ)
        pyDir = str(Path(__file__).resolve().parents[1])
        env["PYTHONPATH"] = f"{pyDir}{os.pathsep}{env['PYTHONPATH']}" if env.get("PYTHONPATH") else pyDir
        dslOut = subprocess.check_output(
            [sys.executable, "-m", "railroad", "svg", "-s", "dsl", "-e", "T: hello"],
            text=True,
            env=env,
        )
        kdlOut = subprocess.check_output(
            [sys.executable, "-m", "railroad", "svg", "-s", "kdl", "-e", 'T "hello"'],
            text=True,
            env=env,
        )
        autoOut = subprocess.check_output(
            [sys.executable, "-m", "railroad", "svg", "-s", "auto"],
            input='T "hello"\n',
            text=True,
            env=env,
        )
        expected = Diagram(Terminal("hello")).toSvg()
        self.assertEqual(dslOut, expected)
        self.assertEqual(kdlOut, expected)
        self.assertEqual(autoOut, expected)


if __name__ == "__main__":
    unittest.main()
