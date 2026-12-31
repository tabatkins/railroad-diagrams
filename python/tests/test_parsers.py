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
            End(type="complex"),
            style="svg { fill: none; }",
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
            End(type="complex"),
            style="svg { fill: none; }",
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
            parseKdl('diagram style=#"]]></style><script>alert(1)</script>"#'),
            parseKdl(r'style "]]\u{3e}\u{3c}/style><script>alert(1)</script>"'),
        ]
        for d in diagrams:
            self.assertNotIn("<style", d.toSvg())
            svg = d.toSvg(options=allow_style)
            self.assertIn(expected, svg)
            self.assertEqual(svg.count("]]>"), 1)
            root = ET.fromstring(svg)
            self.assertNotIn("script", [el.tag for el in root.iter()])

    def test_style_extraction_and_merging(self) -> None:
        dsl = """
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
        """
        kdlSrc = """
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
        """
        expected = Diagram(
            Start(type="simple", label="rule", style="/* start */"),
            Terminal("leaf", href="#t", style="/* t1 */\n/* t2 */"),
            NonTerminal("nt", style="/* nt */"),
            Comment("cm", style="/* cm */"),
            Skip(),
            Block(width=30, style="/* block */"),
            Sequence("a", "b", style="/* seq 1 */\n/* seq 2 */\n/* seq 3 */"),
            Stack("s1", "s2", style="/* stack */"),
            OptionalSequence("o1", "o2", style="/* os2 */"),
            OptionalSequence("o0", style="/* os1 */"),
            AlternatingSequence("x", "y", style="/* as 1 */\n/* as 2 */"),
            Choice(0, "c0", "c1", style="/* ch0 */"),
            Choice(1, "d0", "d1", style="/* ch1 */"),
            MultipleChoice(1, "all", "m0", "m1", style="/* mc */"),
            HorizontalChoice("h1", "h2", style="/* hc2 */"),
            HorizontalChoice("h0", style="/* hc1 */"),
            Optional("opt", style="/* opt */"),
            OneOrMore("p", Comment(","), style="/* plus */"),
            ZeroOrMore("z", Comment("sep"), skip=True, style="/* star */"),
            Group("g1", "lbl", style="/* g1 */"),
            Group("g2", Comment("child-lbl", style="/* clbl */"), style="/* g2 */"),
            Group("g3", style="/* g3 */"),
            End(type="simple", style="/* end */"),
            style=":scope { background: ivory; }\ntext { fill: navy; }",
        )
        allow_style = RailroadOptions(ALLOW_STYLE=True)
        for parsed in (parseDsl(dsl), parseKdl(kdlSrc)):
            self.assertEqual(parsed.style, expected.style)
            self.assertEqual(len(parsed.items), len(expected.items))
            self.assertEqual(parsed.toSvg(), expected.toSvg())
            self.assertEqual(parsed.toSvg(options=allow_style), expected.toSvg(options=allow_style))
            self.assertEqual(parsed.toText(), expected.toText())

        for explicit in (
            parseDsl("Diagram:\n\tStyle: /* a */\n\tT: x\n\tStyle: /* b */"),
            parseKdl('diagram { style "/* a */"; t x; style "/* b */" }'),
        ):
            self.assertEqual(explicit.style, "/* a */\n/* b */")
            self.assertEqual(
                explicit.toSvg(options=allow_style),
                Diagram("x", style="/* a */\n/* b */").toSvg(options=allow_style),
            )

        for empty_style in (parseDsl("Style:"), parseKdl('style ""'), parseKdl('diagram style=""')):
            self.assertEqual(empty_style.style, "")
            self.assertEqual(empty_style.toSvg(options=allow_style), Diagram().toSvg())

        kdlProps = parseKdl("""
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
            """)
        expectedProps = ComplexDiagram(
            Start(type="complex", style="/* st0 */\n/* st1 */"),
            Terminal("leaf", style="/* t0 */\n/* t1 */"),
            NonTerminal("nt", style="/* nt */"),
            Comment("cm", style="/* cm */"),
            Block(width=30, style="/* blk */"),
            Sequence("a", style="/* s0 */\n/* s1 */\n/* s2 */"),
            Sequence("e", style="\n/* after-empty */"),
            Stack("s1", "s2", style="/* st */"),
            OptionalSequence("o1", "o2", style="/* os2 */"),
            OptionalSequence("o0", style="/* os1 */"),
            AlternatingSequence("x", "y", style="/* as */"),
            Choice(1, "c0", "c1", style="/* ch0 */\n/* ch1 */"),
            MultipleChoice(0, "all", "m0", "m1", style="/* mc */"),
            HorizontalChoice("h1", "h2", style="/* hc2 */"),
            HorizontalChoice("h0", style="/* hc1 */"),
            Optional("opt", skip=True, style="/* opt */"),
            OneOrMore("p", Comment(","), style="/* plus */"),
            ZeroOrMore("z", Comment("sep"), skip=True, style="/* star */"),
            Group("g1", "lbl", style="/* g0 */\n/* g1 */"),
            Group("g2", Comment("clbl"), style="/* g2 */"),
            End(type="complex", style="/* e0 */\n/* e1 */"),
            style="/* d0 */\n/* d1 */\n/* d2 */",
        )
        self.assertEqual(kdlProps.style, expectedProps.style)
        self.assertEqual(kdlProps.toSvg(), expectedProps.toSvg())
        self.assertEqual(kdlProps.toSvg(options=allow_style), expectedProps.toSvg(options=allow_style))
        self.assertEqual(kdlProps.toText(), expectedProps.toText())
        diagProp = parseKdl('diagram type=simple style="/* p */" { style "/* c */"; t x }')
        self.assertEqual(diagProp.style, "/* p */\n/* c */")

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
            "Block: width=nan",  # non-finite block number
            "Block: width=Infinity",  # non-finite block number
            "Block: width=1e400",  # overflows float
            "Block: unknown=1",  # unknown block prop
            "Seq:\n\tStyle: x",  # Style-only containers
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
            "Choice: 1\n\tStyle: x\n\tT: a",  # index counts only non-Style items
            "MultipleChoice: 1\n\tStyle: x\n\tT: a",
            "T: a\n\tStyle: x\n\tT: b",  # non-Style child inside leaf
            "T: a\n\tStyle: x\n\t\tStyle: y",  # Style inside Style
            "T: a\n\tSeq:\n\t\tT: b",  # block inside leaf
            "S:\n\tStyle: x",  # Skip cannot be styled
            "Block: style=x",  # DSL Block uses Style children, not style= attr
            "Style: x\n\tT: a",  # Style with child
            "Style pre: x",  # Style with prelude
            "Style: x\nDiagram:\n\tT: a",  # Style sibling before Diagram
            "Diagram:\n\tT: a\nStyle: x",  # Style sibling after Diagram
        ]
        for case in badCases:
            with self.subTest(case=case), self.assertRaises(ParseError):
                parseDsl(case)

    def test_block_dimension_clamping(self) -> None:
        expected = Diagram(Block(width=0, up=10000, height=12.5, down=10000)).toSvg()
        for parsed in (
            parseDsl("Block: width=-10 up=1e308 height=12.5 down=50000"),
            parseKdl("block width=-10 up=1e308 height=12.5 down=50000"),
        ):
            blk = parsed.items[1]
            self.assertIsInstance(blk, Block)
            assert isinstance(blk, Block)
            self.assertEqual((blk.width, blk.up, blk.height, blk.down), (0, 10000, 12.5, 10000))
            self.assertEqual(parsed.toSvg(), expected)

    def test_kdl_errors(self) -> None:
        hugeHex = "0x" + "f" * 4000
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
            "Block width=#-inf",  # -Inf
            "Block width=1e400",  # overflows float
            "Block width=" + "9" * 400,  # overflows float
            "Block width=0x" + "f" * 300,  # hex int overflows float
            "Block width=-0x" + "f" * 300,  # negative hex int overflows float
            f"Block width={hugeHex}",  # hex int exceeds int_max_str_digits
            f"Choice {hugeHex} {{ T a }}",  # huge radix int in Choice index
            f"Choice -{hugeHex} {{ T a }}",
            f"Choice default={hugeHex} {{ T a }}",
            f"Choice normal={hugeHex} {{ T a }}",
            "Choice 0o" + "7" * 5000 + " { T a }",
            "Choice 0b" + "1" * 15000 + " { T a }",
            f"Choice (foo){hugeHex} {{ T a }}",
            f"MultipleChoice {hugeHex} {{ T a }}",  # huge radix int in MultipleChoice index
            f"MultipleChoice default={hugeHex} {{ T a }}",
            f"MultipleChoice normal={hugeHex} {{ T a }}",
            f"Block needsSpace={hugeHex}",  # huge radix int in bool/skip error paths
            f"Block needs-space={hugeHex}",
            f"Optional {hugeHex} {{ T a }}",
            f"Optional skip={hugeHex} {{ T a }}",
            f"Optional (foo){hugeHex} {{ T a }}",
            f"ZeroOrMore {hugeHex} {{ T a }}",
            f"ZeroOrMore skip={hugeHex} {{ T a }}",
            "Block width=#true",  # bool
            "Block needsSpace=#true needs-space=#false",  # duplicate prop
            'Seq { style "x" }',  # Style-only containers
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
            'Choice 1 { style "x"; T a }',  # index counts only non-Style items
            'MultipleChoice 1 { style "x"; T a }',
            'T "a" { style "x"; T "b" }',  # non-Style child inside leaf
            'Skip { style "x" }',  # Skip cannot be styled
            'T "a" { style "x" { style "y" } }',  # Style inside Style
            'style "x" { T a }',  # Style with child
            "style",  # missing CSS arg
            'style "a" "b"',  # too many args
            "style 123",  # non-string CSS arg
            'style "x" foo="bar"',  # unexpected prop
            'style "x"\nDiagram { T a }',  # Style sibling before Diagram
            'Diagram { T a }\nstyle "x"',  # Style sibling after Diagram
            "Seq style=123 { T a }",  # non-string style prop
            "Seq style=#null { T a }",
            "Diagram style=123 { T a }",
            'Seq style="x" { }',  # style prop does not satisfy child count
            'T "a" style=123',  # non-string style prop on leaves
            'Skip style="x"',
            "End style=123",
            'style "x" style="y"',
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
        self.assertTrue(parseDsl(make_dsl("Seq", 64) + " " * 65 + "Style: /* leaf */\n").toSvg().startswith("<svg "))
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
        self.assertTrue(parseKdl("seq { " * 64 + 't a { style "/* leaf */" }' + " }" * 64).toSvg().startswith("<svg "))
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
