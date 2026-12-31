from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import tempfile
import tomllib
import unittest
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

import railroad
from railroad import (
    DEFAULT_STYLE,
    AlternatingSequence,
    Block,
    Choice,
    Comment,
    ComplexDiagram,
    Diagram,
    DiagramItem,
    End,
    Group,
    HorizontalChoice,
    MultipleChoice,
    NonTerminal,
    OneOrMore,
    Optional,
    OptionalSequence,
    Options,
    RailroadOptions,
    Sequence,
    Skip,
    Stack,
    Start,
    SvgElement,
    Terminal,
    TextDiagram,
    ZeroOrMore,
)
from railroad.__main__ import main as cli_main

OPTION_NAMES = (
    "DEBUG",
    "VS",
    "AR",
    "DIAGRAM_CLASS",
    "STROKE_ODD_PIXEL_LENGTH",
    "INTERNAL_ALIGNMENT",
    "CHAR_WIDTH",
    "COMMENT_CHAR_WIDTH",
    "ESCAPE_HTML",
    "TEXT_PARTS",
    "ALLOWED_SCHEMES",
    "ALLOW_STYLE",
    "MAX_TEXT_CELLS",
)


class OptionsResetTestCase(unittest.TestCase):
    """Base test case that restores railroad.Options."""

    def setUp(self) -> None:
        self._saved_options = {
            name: val.copy() if isinstance(val, dict | set | list) else val
            for name in OPTION_NAMES
            for val in (getattr(Options, name),)
        }

    def tearDown(self) -> None:
        for name, value in self._saved_options.items():
            setattr(Options, name, value.copy() if isinstance(value, dict | set | list) else value)


class TestSvgRendering(OptionsResetTestCase):
    def test_basic_diagram_outputs_valid_svg_xml(self) -> None:
        d = Diagram("foo", Choice(0, "bar", "baz"))
        svg = d.toSvg()
        self.assertEqual(str(d), svg)

        buf = io.StringIO()
        d.writeSvg(buf.write)
        self.assertEqual(buf.getvalue(), svg)

        root = ET.fromstring(svg)
        self.assertEqual(root.tag, "svg")
        self.assertEqual(root.attrib["class"], "railroad-diagram")
        self.assertIn("width", root.attrib)
        self.assertIn("height", root.attrib)
        self.assertIn("viewBox", root.attrib)
        self.assertNotIn("xmlns", root.attrib)

    def test_standalone_svg_css_and_namespace_cleanup(self) -> None:
        d = Diagram("foo", NonTerminal("bar"))
        standalone = d.toStandalone()
        root = ET.fromstring(standalone)
        self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
        styles = root.findall("{http://www.w3.org/2000/svg}style")
        self.assertEqual(len(styles), 1)
        self.assertEqual(root[0].tag, "{http://www.w3.org/2000/svg}style")
        self.assertEqual(root[1].tag, "{http://www.w3.org/2000/svg}g")
        style_text = styles[0].text or ""
        self.assertTrue(style_text.startswith("/*  */\n@scope {\n:scope {\n"))
        self.assertTrue(style_text.endswith("}\n}\n/*  */\n"))
        self.assertIn("\npath {\n", style_text)
        self.assertIn("\ng.diagram-text:hover path.diagram-text {\n", style_text)
        self.assertNotIn("svg.railroad-diagram", style_text)
        self.assertIn("svg.railroad-diagram {", DEFAULT_STYLE)
        self.assertIn("path.diagram-text", DEFAULT_STYLE)

        # AST nodes hold no SVG attrs, and SvgElement.toStandalone() does not mutate itself.
        self.assertFalse(hasattr(d, "attrs"))
        formatted = d.format()
        formatted.toStandalone()
        self.assertNotIn("xmlns", formatted.attrs)
        self.assertNotIn("xmlns:xlink", formatted.attrs)
        inline = d.toSvg()
        self.assertNotIn("<style>", inline)
        self.assertNotIn("xmlns=", inline)

        # Custom CSS overrides DEFAULT_STYLE and is wrapped in @scope as the first child of <svg>.
        custom = d.toStandalone(css=":scope { fill: red; }")
        self.assertIn("<style>/* <![CDATA[ */\n@scope {\n:scope { fill: red; }\n}\n/* ]]> */\n</style>\n", custom)
        self.assertNotIn("hsl(30,20%,95%)", custom)
        self.assertEqual(ET.fromstring(custom)[0].tag, "{http://www.w3.org/2000/svg}style")

        # Empty string omits <style> altogether.
        no_css = d.toStandalone(css="")
        self.assertNotIn("<style>", no_css)
        self.assertIn('xmlns="http://www.w3.org/2000/svg"', no_css)

        # writeStandalone matches toStandalone.
        buf = io.StringIO()
        d.writeStandalone(buf.write)
        self.assertEqual(buf.getvalue(), standalone)

    def test_complex_diagram(self) -> None:
        d1 = Diagram("a", type="complex")
        d2 = ComplexDiagram("a")
        self.assertIsInstance(d2, Diagram)
        self.assertIsInstance(d2, ComplexDiagram)
        self.assertEqual(d1.toSvg(), d2.toSvg())
        self.assertEqual(d1.toText(), d2.toText())
        self.assertIn("ComplexDiagram(", repr(d2))

        # Explicit labeled Start is preserved by ComplexDiagram.
        d3 = ComplexDiagram(Start("complex", label="Rule"), "a")
        self.assertIn("Rule", d3.toSvg())
        self.assertIn("Rule", d3.toText())

    def test_empty_diagrams_and_sequence(self) -> None:
        for d in (Diagram(), ComplexDiagram(), Diagram(Sequence())):
            root = ET.fromstring(d.toSvg())
            self.assertEqual(root.tag, "svg")
            self.assertTrue(d.toText().strip())

    def test_leaf_classes_href_and_title(self) -> None:
        d = Diagram(
            Terminal("t", href="#t", title="term tip", cls="custom"),
            NonTerminal("nt", href="#nt", title="nt tip"),
            Comment("c", href="#c", title="comment tip", cls="note"),
        )
        svg = d.toStandalone()
        root = ET.fromstring(svg)
        ns = {"svg": "http://www.w3.org/2000/svg", "xlink": "http://www.w3.org/1999/xlink"}

        groups = root.findall(".//svg:g[@class]", ns)
        classes = [g.attrib["class"] for g in groups]
        self.assertIn("terminal custom", classes)
        self.assertIn("non-terminal", classes)
        self.assertIn("comment note", classes)

        # Regression: each <a> must contain exactly one <text>, never duplicated.
        anchors = root.findall(".//svg:a", ns)
        self.assertEqual(len(anchors), 3)
        for anchor in anchors:
            texts = anchor.findall("svg:text", ns)
            self.assertEqual(len(texts), 1)

        titles = [el.text for el in root.findall(".//svg:title", ns)]
        self.assertEqual(titles, ["term tip", "nt tip", "comment tip"])

    def test_leaf_title_and_svg_element_text_coercion(self) -> None:
        for cls in (Terminal, NonTerminal, Comment):
            el_node = cls("x", title=SvgElement("b", text="hi"))  # type: ignore[arg-type]
            self.assertEqual(el_node.title, "<b>hi</b>\n")
            svg = Diagram(el_node).toSvg()
            self.assertNotIn("<b>", svg)
            self.assertIn("<title>&lt;b&gt;hi&lt;/b&gt;\n</title>", svg)

            list_node = cls("x", title=["<b>hi</b>"])  # type: ignore[arg-type]
            list_svg = Diagram(list_node).toSvg()
            self.assertNotIn("<b>", list_svg)
            self.assertIn("&lt;b&gt;hi&lt;/b&gt;", list_svg)

            num_node = cls("x", title=123)  # type: ignore[arg-type]
            self.assertEqual(num_node.title, "123")
            self.assertIn("<title>123</title>", Diagram(num_node).toSvg())

            none_node = cls("x", title=None)
            self.assertIsNone(none_node.title)
            self.assertNotIn("<title", Diagram(none_node).toSvg())

            mutated = cls("x")
            mutated.title = SvgElement("b", text="raw")  # type: ignore[assignment]
            mutated_svg = Diagram(mutated).toSvg()
            self.assertNotIn("<b>", mutated_svg)
            self.assertIn("<title>&lt;b&gt;raw&lt;/b&gt;\n</title>", mutated_svg)

        self.assertEqual(SvgElement("title", text=None).toSvg(), "<title />\n")
        self.assertEqual(SvgElement("title", text="").toSvg(), "<title />\n")
        self.assertEqual(
            SvgElement("title", text=SvgElement("b", text="hi")).toSvg(),  # type: ignore[arg-type]
            "<title>&lt;b&gt;hi&lt;/b&gt;\n</title>\n",
        )
        mixed = SvgElement("title")
        mixed.children = ["<b>hi</b>", 42, SvgElement("tspan", text="<ok>")]  # type: ignore[list-item]
        self.assertEqual(mixed.toSvg(), "<title>&lt;b&gt;hi&lt;/b&gt;42<tspan>&lt;ok&gt;</tspan>\n</title>\n")

    def test_default_leaf_classes_have_no_trailing_space(self) -> None:
        d = Diagram(Terminal("a"), NonTerminal("b"), Comment("c"))
        svg = d.toSvg()
        self.assertIn('class="terminal"', svg)
        self.assertIn('class="non-terminal"', svg)
        self.assertIn('class="comment"', svg)

    def test_block_component(self) -> None:
        b = Block(width=60, up=20, height=10, down=15, needsSpace=False)
        self.assertEqual(b.width, 60)
        self.assertEqual(b.up, 20)
        self.assertEqual(b.height, 10)
        self.assertEqual(b.down, 15)
        self.assertFalse(b.needsSpace)
        d = Diagram(b)
        root = ET.fromstring(d.toSvg())
        self.assertEqual(root.tag, "svg")
        self.assertIn("Block(", repr(b))

        clamped = Block(width=-10, up=-0.0, height=10000, down=25000)
        self.assertEqual((clamped.width, clamped.up, clamped.height, clamped.down), (0, 0, 10000, 10000))
        self.assertIsInstance(clamped.up, int)

        extreme = Block(width=float("nan"), up=float("-inf"), height=float("inf"), down=10**500)
        self.assertEqual((extreme.width, extreme.up, extreme.height, extreme.down), (0, 0, 10000, 10000))

        fractional = Block(width=0.5, up=9999.5, height=10000.5, down=-(10**500))
        self.assertEqual((fractional.width, fractional.up, fractional.height, fractional.down), (0.5, 9999.5, 10000, 0))

        # Post-construction mutations are also clamped during SVG layout.
        b.width = -5
        b.up = 20000
        b.height = float("nan")
        b.down = 10**500
        rect = ET.fromstring(Diagram(b).toSvg()).find(".//g[@class='block']/rect")
        assert rect is not None
        self.assertEqual(rect.attrib["width"], "0")
        self.assertEqual(rect.attrib["height"], "20000")

    def test_optional_and_zero_or_more_skip_values(self) -> None:
        self.assertEqual(Diagram(Optional("a")).toSvg(), Diagram(Optional("a", False)).toSvg())
        self.assertEqual(Diagram(Optional("a", True)).toSvg(), Diagram(Optional("a", "skip")).toSvg())
        self.assertNotEqual(Diagram(Optional("a", False)).toSvg(), Diagram(Optional("a", True)).toSvg())
        self.assertEqual(
            Diagram(ZeroOrMore("a", ",", True)).toSvg(),
            Diagram(ZeroOrMore("a", ",", "skip")).toSvg(),
        )
        with self.assertRaises(ValueError):
            Optional("a", "invalid")  # type: ignore[arg-type]

    def test_single_item_fallbacks_and_validation(self) -> None:
        self.assertIsInstance(OptionalSequence("a"), Sequence)
        self.assertIsInstance(AlternatingSequence("a"), Sequence)
        self.assertIsInstance(HorizontalChoice("a"), Sequence)

        with self.assertRaises(ValueError):
            Stack()
        with self.assertRaises(ValueError):
            OptionalSequence()
        with self.assertRaises(ValueError):
            AlternatingSequence()
        with self.assertRaises(ValueError):
            AlternatingSequence("a", "b", "c")
        with self.assertRaises(ValueError):
            HorizontalChoice()
        with self.assertRaises(TypeError):
            Choice(True, "a")
        with self.assertRaises(IndexError):
            Choice(-1, "a")
        with self.assertRaises(IndexError):
            Choice(2, "a", "b")
        with self.assertRaises(ValueError):
            MultipleChoice(0, "invalid", "a", "b")
        with self.assertRaises(IndexError):
            MultipleChoice(5, "any", "a")
        with self.assertRaises(ValueError):
            Diagram("a", type="invalid")
        with self.assertRaises(ValueError):
            Start(type="invalid")
        with self.assertRaises(ValueError):
            End(type="invalid")

    def test_all_containers_and_multiple_choice(self) -> None:
        d = Diagram(
            Sequence("a", "b"),
            Stack("c", "d"),
            OptionalSequence("e", "f", "g"),
            AlternatingSequence("h", "i"),
            Choice(1, "j", "k", "l"),
            MultipleChoice(0, "any", "m", "n"),
            MultipleChoice(1, "all", "o", "p", "q"),
            HorizontalChoice("r", "s", "t"),
            Optional("u"),
            OneOrMore("v", ","),
            ZeroOrMore("w", Comment("sep")),
            Group("x", "lbl"),
            Group("y"),
            Skip(),
            Block(),
        )
        root = ET.fromstring(d.toStandalone())
        self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
        classes = {el.attrib["class"] for el in root.iter() if "class" in el.attrib}
        self.assertTrue(
            {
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
                "comment",
                "skip",
                "block",
            }.issubset(classes)
        )

    def test_horizontal_choice_svg_does_not_backtrack(self) -> None:
        # lowerTrack is floored at 2*AR even when the first item is taller than it.
        term_svg = Diagram(HorizontalChoice(Stack("1", "2"), "3")).toSvg()
        self.assertIn('d="M158.5 60h38.5a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10"', term_svg)
        self.assertIn('d="M138.5 80a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10"', term_svg)

        comment_svg = Diagram(HorizontalChoice(Stack("1", "2"), Comment("x"))).toSvg()
        self.assertIn('d="M158.5 60h27a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10"', comment_svg)

        flat_block_svg = Diagram(HorizontalChoice(Stack("1", "2"), Block(width=40, up=0, height=0, down=0))).toSvg()
        self.assertIn('d="M158.5 60h50a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10"', flat_block_svg)

        # Narrow first and flat last items are widened to AR so upper/lower tracks don't backtrack
        # and adjacent branches stay attached to the horizontal spans.
        skip_last_svg = Diagram(HorizontalChoice(Stack("1", "2"), Skip())).toSvg()
        self.assertIn('d="M158.5 60h0a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10"', skip_last_svg)
        self.assertIn('<g class="skip">\n<path d="M158.5 40h10" />\n</g>', skip_last_svg)
        self.assertIn('d="M168.5 40h10"', skip_last_svg)

        skip_first_svg = Diagram(HorizontalChoice(Skip(), "a")).toSvg()
        self.assertIn('d="M40 40a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10h0"', skip_first_svg)
        self.assertIn('<g class="skip">\n<path d="M50 40h10" />\n</g>', skip_first_svg)
        self.assertIn('d="M60 20a10 10 0 0 1 10 10v0a10 10 0 0 0 10 10"', skip_first_svg)
        self.assertIn('d="M80 60h38.5a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10"', skip_first_svg)

        skip_ends_svg = Diagram(HorizontalChoice(Skip(), "3", Skip())).toSvg()
        self.assertIn('d="M40 40a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10h68.5"', skip_ends_svg)
        self.assertIn('d="M60 20a10 10 0 0 1 10 10v0a10 10 0 0 0 10 10"', skip_ends_svg)
        self.assertIn('d="M80 60h68.5a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10"', skip_ends_svg)
        self.assertIn('d="M128.5 40a10 10 0 0 1 10 10v0a10 10 0 0 0 10 10"', skip_ends_svg)

        # A tall last item already gets an extra AR of exit space, so it isn't padded further.
        tall_last_svg = Diagram(
            HorizontalChoice(Stack("1", "2"), Block(width=0, up=0, height=20, down=0, needsSpace=False))
        ).toSvg()
        self.assertIn('d="M158.5 68h0a10 10 0 0 0 10 -10v-8a10 10 0 0 1 10 -10"', tall_last_svg)

        # When the first item exits right on lowerTrack, connect straight across instead of v-20.
        level_svg = Diagram(HorizontalChoice(Block(width=20, up=0, height=20, down=0), "3")).toSvg()
        self.assertIn('d="M90 60h20"', level_svg)
        self.assertIn('d="M110 60h38.5a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10"', level_svg)

    def test_walk_preorder_depth_first(self) -> None:
        d = Diagram(
            Sequence("a", Group(OneOrMore("b", "c"), "grp")),
            Group("d"),
        )
        visited: list[str] = []
        d.walk(lambda node: visited.append(type(node).__name__))
        self.assertEqual(
            visited,
            [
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
            ],
        )

    def test_format_padding_variants(self) -> None:
        d1 = Diagram("a").format(10)
        d2 = Diagram("a").format(10, 20)
        d3 = Diagram("a").format(10, 20, 30)
        d4 = Diagram("a").format(10, 20, 30, 40)
        self.assertEqual(float(d2.attrs["width"]) - float(d1.attrs["width"]), 20)
        self.assertEqual(float(d3.attrs["height"]) - float(d2.attrs["height"]), 20)
        self.assertEqual(float(d4.attrs["width"]) - float(d3.attrs["width"]), 20)

    def test_options_affect_svg_output(self) -> None:
        Options.DEBUG = True
        Options.DIAGRAM_CLASS = "custom-rr"
        Options.STROKE_ODD_PIXEL_LENGTH = False
        Options.VS = 12
        Options.AR = 15
        Options.CHAR_WIDTH = 10
        Options.COMMENT_CHAR_WIDTH = 8
        Options.INTERNAL_ALIGNMENT = "left"

        d = Diagram(Choice(0, "short", "much longer terminal"), Comment("note"))
        svg = d.toSvg()
        root = ET.fromstring(svg)
        self.assertEqual(root.attrib["class"], "custom-rr")
        self.assertNotIn("translate(.5 .5)", svg)
        self.assertIn("data-updown=", svg)
        self.assertIn('data-type="choice"', svg)
        self.assertIn('data-type="comment"', svg)

        Options.INTERNAL_ALIGNMENT = "right"
        svg_right = Diagram(Choice(0, "short", "much longer terminal")).toSvg()
        self.assertNotEqual(svg, svg_right)

    def test_explicit_railroad_options(self) -> None:
        custom = RailroadOptions(
            DEBUG=True,
            VS=12,
            AR=15,
            DIAGRAM_CLASS="custom-rr",
            STROKE_ODD_PIXEL_LENGTH=False,
            INTERNAL_ALIGNMENT="left",
            CHAR_WIDTH=10,
            COMMENT_CHAR_WIDTH=8,
            ESCAPE_HTML=False,
            TEXT_PARTS=TextDiagram.PARTS_ASCII,
            ALLOWED_SCHEMES={"mailto"},
            ALLOW_STYLE=True,
            MAX_TEXT_CELLS=50_000,
        )
        default_snapshot = {
            name: val.copy() if isinstance(val, dict | set | list) else val
            for name in OPTION_NAMES
            for val in (getattr(Options, name),)
        }

        def make_diagram() -> Diagram:
            return Diagram(Choice(0, "<short>", "much longer terminal"), Comment("note"))

        diagram = make_diagram()
        default_svg = diagram.toSvg()
        default_text = diagram.toText()

        custom_svg = diagram.toSvg(options=custom)
        buf = io.StringIO()
        diagram.writeSvg(buf.write, options=custom)
        self.assertEqual(buf.getvalue(), custom_svg)

        custom_standalone = diagram.toStandalone(options=custom)
        buf = io.StringIO()
        diagram.writeStandalone(buf.write, options=custom)
        self.assertEqual(buf.getvalue(), custom_standalone)

        custom_text = diagram.toText(options=custom)
        buf = io.StringIO()
        diagram.writeText(buf.write, options=custom)
        self.assertEqual(buf.getvalue(), custom_text)
        self.assertIn("<short>", custom_text)
        self.assertNotIn("─", custom_text)
        self.assertEqual(
            "\n".join(diagram.toTextDiagram(options=custom).lines) + "\n",
            custom_text,
        )

        # Global Options and the Diagram instance remain untouched.
        self.assertEqual({name: getattr(Options, name) for name in OPTION_NAMES}, default_snapshot)
        self.assertEqual(diagram.toSvg(), default_svg)
        self.assertEqual(diagram.toText(), default_text)

        # AST nodes stay free of SVG/layout state.
        self.assertFalse(hasattr(diagram, "attrs"))
        self.assertFalse(hasattr(diagram, "children"))
        self.assertFalse(hasattr(diagram, "width"))

        # format() returns a fresh SvgElement with the requested padding and options.
        padded_custom = make_diagram().format(10, options=custom)
        self.assertIsInstance(padded_custom, SvgElement)
        self.assertNotEqual(padded_custom.toSvg(), custom_svg)

        # Layout is measured lazily, so mutating global Options applies to existing diagrams too.
        for name in OPTION_NAMES:
            setattr(Options, name, getattr(custom, name))
        self.assertEqual(diagram.toSvg(), custom_svg)
        debug_diagram = make_diagram()
        self.assertEqual(custom_svg, debug_diagram.toSvg())
        self.assertEqual(custom_standalone, debug_diagram.toStandalone())
        self.assertEqual(custom_text, debug_diagram.toText())

        # Overriding DEBUG=False removes debug attributes populated at construction time.
        clean_svg = debug_diagram.toSvg(options=RailroadOptions(DEBUG=False))
        self.assertNotIn("data-updown=", clean_svg)
        self.assertNotIn("data-type=", clean_svg)
        self.assertIn("data-updown=", debug_diagram.toSvg())

    def test_xml_escaping_in_svg_text_and_attrs(self) -> None:
        d = Diagram(Terminal("<a & \"b\" 'c'>", href="https://example.com?a=1&b=2<3>", title='x & "y"'))
        svg = d.toStandalone()
        root = ET.fromstring(svg)
        self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
        # Minimal named-entity escaping: text escapes & < > only; attrs escape & < > " only.
        self.assertIn("&lt;a &amp; \"b\" 'c'&gt;</text>", svg)
        self.assertIn('xlink:href="https://example.com?a=1&amp;b=2&lt;3&gt;"', svg)
        self.assertIn("<title>x &amp; \"y\"</title>", svg)
        # Self-closing empty elements and no trailing .0 on integer coordinates.
        self.assertIn(" />", svg)
        self.assertNotIn(".0\"", svg)
        self.assertNotIn("h0.0", svg)

    def test_xml_illegal_chars_sanitized_in_svg(self) -> None:
        raw = "\x00\x01\x08\t\n\x0b\x0c\r\x0e\x1b\x1f \x7f\u0080\u009f\ud800a\udfff\ufffd\ufffe\uffff\U0001f600"
        clean = (
            "\ufffd\ufffd\ufffd\t\n\ufffd\ufffd\r\ufffd\ufffd\ufffd "
            "\x7f\u0080\u009f\ufffda\ufffd\ufffd\ufffd\ufffd\U0001f600"
        )
        self.assertEqual(railroad.escapeAttr(f'{raw}&<>"'), f"{clean}&amp;&lt;&gt;&quot;")
        self.assertEqual(railroad.escapeHtml(f'{raw}&<>"'), f'{clean}&amp;&lt;&gt;"')

        term = Terminal(raw, title=f"tip:{raw}", cls=f"c:{raw}")
        d = Diagram(
            Start("simple", label=f"lbl:{raw}"),
            term,
            NonTerminal(f"nt:{raw}"),
            Comment(f"cm:{raw}"),
            style=f"/* {raw} */]]></style\f>",
        )
        opts = RailroadOptions(ALLOW_STYLE=True, DIAGRAM_CLASS=f"rr:{raw}")
        svg = d.toStandalone(css=f"/* stand:{raw} */", options=opts)
        ET.fromstring(svg)
        self.assertIn(f'class="rr:{clean}"', svg)
        self.assertIn(f'class="terminal c:{clean}"', svg)
        self.assertIn(f">{clean}</text>", svg)
        self.assertIn(f"<title>tip:{clean}</title>", svg)
        self.assertIn(f">lbl:{clean}</text>", svg)
        self.assertIn(f">nt:{clean}</text>", svg)
        self.assertIn(f">cm:{clean}</text>", svg)
        self.assertIn(f"/* {clean} */]]\\><\\/style\ufffd>", svg)
        self.assertIn(f"/* stand:{clean} */", svg)

        # AST fields and library toText() output stay untouched.
        self.assertEqual(term.text, raw)
        self.assertEqual(term.title, f"tip:{raw}")
        self.assertEqual(term.cls, f"c:{raw}")
        self.assertEqual(d.style, f"/* {raw} */]]></style\f>")
        self.assertIn("\x1b[31m", Diagram("a\x1b[31mb").toText())

    def test_style_escaping_prevents_markup_injection(self) -> None:
        class TagRecorder(HTMLParser):
            def __init__(self) -> None:
                super().__init__()
                self.tags: list[tuple[str, str]] = []

            def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
                self.tags.append(("start", tag))

            def handle_endtag(self, tag: str) -> None:
                self.tags.append(("end", tag))

        cases = [
            (
                "]]></style><script>alert(1)</script>",
                r"]]\><\/style><script>alert(1)<\/script>",
            ),
            (
                "/* ]]> */<script>alert(1)</script><![CDATA[",
                r"/* ]]\> */<script>alert(1)<\/script><![CDATA[",
            ),
            (
                "]]]]><img src=x onerror=alert(1)>",
                r"]]]]\><img src=x onerror=alert(1)>",
            ),
            (
                "</style><script>1</script></STYLE ></StYlE/x></style\n></style\t></ style></svg><<//style>",
                "<\\/style><script>1<\\/script><\\/STYLE ><\\/StYlE/x><\\/style\n><\\/style\t><\\/ style><\\/svg><<\\//style>",
            ),
            (
                "</style\f><script>1</script>",
                "<\\/style\ufffd><script>1<\\/script>",
            ),
            (
                r'text::after { content: "\</style> \\</style> \]]> \\]]>"; }',
                r'text::after { content: "\<\/style> \\<\/style> \]]\> \\]]\>"; }',
            ),
            (
                r'text::after { content: "<\/style> ]]\>"; }',
                r'text::after { content: "<\/style> ]]\>"; }',
            ),
            ("", ""),
            ("/* unclosed", "/* unclosed"),
            ("trailing ]]", "trailing ]]"),
            ("trailing <", "trailing <"),
            (
                "svg > g > path { fill: red; } g { & rect { fill: blue; } } "
                "@media (width < 600px) and (height <= 800px) { a[x=']'][y='1']>b { opacity: 1; } }",
                "svg > g > path { fill: red; } g { & rect { fill: blue; } } "
                "@media (width < 600px) and (height <= 800px) { a[x=']'][y='1']>b { opacity: 1; } }",
            ),
        ]

        allow_style = RailroadOptions(ALLOW_STYLE=True)
        for css, expected_body in cases:
            with self.subTest(css=css):
                d = Diagram("foo", style=css)
                self.assertEqual(d.style, css)
                expected_scoped = f"@scope {{\n{expected_body}\n}}"
                expected_block = f"<style>/* <![CDATA[ */\n{expected_scoped}\n/* ]]> */\n</style>\n"
                self.assertNotIn("]]>", expected_body)
                self.assertNotIn("</", expected_body)
                self.assertNotIn("<style", d.toSvg())

                if not css:
                    self.assertNotIn("<style", d.toSvg(options=allow_style))
                    self.assertNotIn("<style", Diagram("foo").toStandalone(css=css))
                    continue

                outputs = [
                    d.toSvg(options=allow_style),
                    Diagram("foo").toStandalone(css=css),
                ]

                for svg in outputs:
                    self.assertIn(expected_block, svg)
                    self.assertEqual(svg.count("]]>"), 1)
                    root = ET.fromstring(svg)
                    local_tags = [el.tag.rsplit("}", 1)[-1] for el in root.iter()]
                    self.assertNotIn("script", local_tags)
                    self.assertNotIn("img", local_tags)
                    self.assertEqual(local_tags.count("style"), 1)
                    style_el = next(el for el in root.iter() if el.tag.rsplit("}", 1)[-1] == "style")
                    self.assertEqual(len(style_el), 0)
                    self.assertEqual(style_el.text, f"/*  */\n{expected_scoped}\n/*  */\n")

                    parser = TagRecorder()
                    parser.feed(svg)
                    parser.close()
                    self.assertEqual(parser.tags.count(("start", "style")), 1)
                    self.assertEqual(parser.tags.count(("end", "style")), 1)
                    self.assertNotIn("script", [tag for _, tag in parser.tags])
                    self.assertNotIn("img", [tag for _, tag in parser.tags])

    def test_href_scheme_filtering_and_allowed_schemes(self) -> None:
        allowed = [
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
        ]
        for href in allowed:
            with self.subTest(allowed=href):
                svg = Diagram(Terminal("x", href=href)).toStandalone()
                self.assertEqual(svg.count("<a xlink:href="), 1)
                self.assertNotIn("data-bad-url", svg)
                root = ET.fromstring(svg)
                links = [el for el in root.iter() if el.tag.rsplit("}", 1)[-1] == "a"]
                self.assertEqual(len(links), 1)
                self.assertEqual(links[0].attrib["{http://www.w3.org/1999/xlink}href"], href)

        # Entity-like strings remain escaped so HTML/XML parsers never decode them into a scheme.
        entity_svg = Diagram(Terminal("x", href="&#106;avascript:alert(1)")).toSvg()
        self.assertIn('xlink:href="&amp;#106;avascript:alert(1)"', entity_svg)

        # Allowed hrefs percent-encode XML 1.0-illegal chars and XML-normalized whitespace
        # (tab, LF, CR), while leaving ASCII spaces, existing % escapes, and escapeAttr() alone.
        url_escaped = [
            (
                'https://example.com/\x00\x01\x08\t\n\x0b\x0c\r\x0e\x1f a%20b\x7f\ufffe\uffff\U0001f600?x=1&y=2<3>"',
                'https://example.com/%00%01%08%09%0A%0B%0C%0D%0E%1F a%20b\x7f%EF%BF%BE%EF%BF%BF\U0001f600?x=1&y=2<3>"',
            ),
            ("https://example.com/\ud800\udc00", "https://example.com/%EF%BF%BD%EF%BF%BD"),
            ("java\x00script:alert(1)", "java%00script:alert(1)"),
            ("#sec\t1\n2\r3 4", "#sec%091%0A2%0D3 4"),
            ("\x01https://example.com", "%01https://example.com"),
            ("\x0bhttps://example.com", "%0Bhttps://example.com"),
            ("\nhttps://example.com", "https://example.com"),
            (" \t\n\x0c\rhttps://example.com/a b\r\n\t\x0c ", "https://example.com/a b"),
            (" \x01https://example.com ", "%01https://example.com"),
            ("  \t\n  ", ""),
            ("\u00a0javascript:alert(1)", "\u00a0javascript:alert(1)"),
        ]
        for raw, expected_href in url_escaped:
            with self.subTest(url_escaped=raw):
                node = Terminal("x", href=raw)
                svg = Diagram(node).toStandalone()
                self.assertIn(f'xlink:href="{railroad.escapeAttr(expected_href)}"', svg)
                self.assertNotIn("data-bad-url", svg)
                root = ET.fromstring(svg)
                links = [el for el in root.iter() if el.tag.rsplit("}", 1)[-1] == "a"]
                self.assertEqual(len(links), 1)
                self.assertEqual(links[0].attrib["{http://www.w3.org/1999/xlink}href"], expected_href)
                self.assertEqual(node.href, raw)
        self.assertEqual(railroad.escapeAttr("a\tb\nc\rd\x01"), "a\tb\nc\rd\ufffd")

        disallowed = [
            "javascript:alert(1)",
            'javascript:alert(1)" onload="alert(2)&<x>',
            "javascript:",
            "JaVaScRiPt:alert(1)",
            "  javascript:alert(1)",
            "\x00javascript:alert(1)",
            "\x01javascript:alert(1)",
            "\x0b\x0cjavascript:alert(1)",
            "\x1fjavascript:alert(1)",
            "javascript:\x08\x0e\ufffe\uffff\x7f\U0001f600",
            "javascript:\ud800\udc00",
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
            r"/\example.com",
            r"\/example.com",
            r"\\example.com",
            "  //example.com",
            "/\t/example.com",
            "/\t\\example.com",
            "\x01/\\example.com",
            "http://[invalid",
            "//[invalid",
            "http://example.com:99999",
            "https://example.com:abc",
        ]
        plain = Diagram(
            Terminal("t"),
            NonTerminal("nt"),
            Comment("c"),
            Group("g", Comment("lbl")),
        ).toSvg()
        expected_sanitized = {
            "\x00javascript:alert(1)": "\ufffdjavascript:alert(1)",
            "\x01javascript:alert(1)": "\ufffdjavascript:alert(1)",
            "\x0b\x0cjavascript:alert(1)": "\ufffd\ufffdjavascript:alert(1)",
            "\x1fjavascript:alert(1)": "\ufffdjavascript:alert(1)",
            "javascript:\x08\x0e\ufffe\uffff\x7f\U0001f600": "javascript:\ufffd\ufffd\ufffd\ufffd\x7f\U0001f600",
            "javascript:\ud800\udc00": "javascript:\ufffd\ufffd",
            "\x01/\\example.com": "\ufffd/\\example.com",
        }
        for href in disallowed:
            with self.subTest(disallowed=href):
                node = Terminal("t", href=href)
                d = Diagram(
                    node,
                    NonTerminal("nt", href=href),
                    Comment("c", href=href),
                    Group("g", Comment("lbl", href=href)),
                )
                svg = d.toSvg()
                escaped = railroad.escapeAttr(expected_sanitized.get(href, href))
                attr = f'data-bad-url="{escaped}"'
                self.assertNotIn("<a ", svg)
                self.assertNotIn("xlink:href", svg)
                self.assertEqual(svg.count(f"<text {attr} "), 2)
                self.assertEqual(svg.count(f'<text class="comment" {attr} '), 2)
                self.assertEqual(svg.count("data-bad-url="), 4)
                self.assertEqual(svg.replace(f" {attr}", ""), plain)
                ET.fromstring(svg)
                self.assertEqual(node.href, href)

        # data-bad-url is attribute-escaped so quotes/markup cannot inject attributes.
        breakout = 'javascript:alert(1)" onload="alert(2)&<x>'
        breakout_root = ET.fromstring(Diagram(Terminal("x", href=breakout)).toSvg())
        text_el = next(el for el in breakout_root.iter() if el.tag == "text")
        self.assertEqual(text_el.attrib["data-bad-url"], breakout)
        self.assertNotIn("onload", text_el.attrib)

        # ALLOWED_SCHEMES adds schemes case-insensitively without mutating the AST or caller's set,
        # and http/https remain allowed regardless.
        d = Diagram(
            Terminal("http", href="http://example.com"),
            Terminal("https", href="https://example.com"),
            Terminal("mail", href="MAILTO:user@example.com"),
            Terminal("tel", href="tel:+15550100"),
            Terminal("js", href="javascript:alert(1)"),
            Terminal("proto", href="//example.com"),
        )
        src = {"mailto", "TEL"}
        opts = RailroadOptions(ALLOWED_SCHEMES=src)
        src.add("javascript")
        self.assertEqual(opts.ALLOWED_SCHEMES, {"mailto", "tel"})
        svg = d.toSvg(options=opts)
        self.assertIn('xlink:href="http://example.com"', svg)
        self.assertIn('xlink:href="https://example.com"', svg)
        self.assertIn('xlink:href="MAILTO:user@example.com"', svg)
        self.assertIn('xlink:href="tel:+15550100"', svg)
        self.assertNotIn('xlink:href="javascript:alert(1)"', svg)
        self.assertNotIn('xlink:href="//example.com"', svg)
        self.assertIn('data-bad-url="javascript:alert(1)"', svg)
        self.assertIn('data-bad-url="//example.com"', svg)
        self.assertEqual(svg.count("data-bad-url="), 2)

        # Empty ALLOWED_SCHEMES still permits http and https; trailing colon does not match.
        empty_svg = d.toSvg(options=RailroadOptions(ALLOWED_SCHEMES=set()))
        self.assertIn('xlink:href="http://example.com"', empty_svg)
        self.assertIn('xlink:href="https://example.com"', empty_svg)
        self.assertEqual(empty_svg.count("<a xlink:href="), 2)
        self.assertEqual(empty_svg.count("data-bad-url="), 4)
        colon_svg = d.toSvg(options=RailroadOptions(ALLOWED_SCHEMES={"mailto:"}))
        self.assertNotIn('xlink:href="MAILTO:user@example.com"', colon_svg)
        self.assertIn('data-bad-url="MAILTO:user@example.com"', colon_svg)

        # Direct mutation of global Options works case-insensitively, and bare strings are rejected.
        Options.ALLOWED_SCHEMES.add("MAILTO")
        self.assertIn('xlink:href="MAILTO:user@example.com"', d.toSvg())
        with self.assertRaises(TypeError):
            RailroadOptions(ALLOWED_SCHEMES="mailto")  # type: ignore[arg-type]
        Options.ALLOWED_SCHEMES = "mailto"  # type: ignore[assignment]
        with self.assertRaises(TypeError):
            d.toSvg()

    def test_reprs(self) -> None:
        items: list[DiagramItem] = [
            Diagram("a"),
            ComplexDiagram("a"),
            Sequence("a", "b"),
            Stack("a", "b"),
            OptionalSequence("a", "b"),
            AlternatingSequence("a", "b"),
            Choice(0, "a", "b"),
            MultipleChoice(0, "any", "a", "b"),
            HorizontalChoice("a", "b"),
            OneOrMore("a", ","),
            Group("a", "lbl"),
            Start("simple", "lbl"),
            End("complex"),
            Terminal("a"),
            NonTerminal("b"),
            Comment("c"),
            Skip(),
            Block(),
        ]
        for item in items:
            self.assertTrue(repr(item))

    def test_cli_entrypoint(self) -> None:
        for mode in ("svg", "standalone", "unicode", "ascii"):
            buf = io.StringIO()
            old_stdout = io.StringIO()
            import sys

            orig = sys.stdout
            try:
                sys.stdout = buf
                rc = cli_main([mode, "-e", "T: foo\nChoice: 0\n\tT: bar\n\tT: baz"])
            finally:
                sys.stdout = orig
            self.assertEqual(rc, 0)
            out = buf.getvalue()
            self.assertTrue(out.strip())
            if mode in ("svg", "standalone"):
                ET.fromstring(out)
            del old_stdout

        kdl_buf = io.StringIO()
        with contextlib.redirect_stdout(kdl_buf):
            self.assertEqual(cli_main(["svg", "-e", 't "foo"; choice 0 { t bar; t baz }']), 0)
        self.assertEqual(kdl_buf.getvalue(), Diagram("foo", Choice(0, "bar", "baz")).toSvg())

        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
            cli_main(["svg", "-s", "expr", "-e", 'Diagram("foo")'])
        self.assertEqual(ctx.exception.code, 2)
        with self.assertRaises(railroad.ParseError):
            cli_main(["svg", "-e", 'Diagram("foo")'])

    def test_cli_config_flags(self) -> None:
        def run(argv: list[str], stdin_text: str | None = None) -> str:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                if stdin_text is None:
                    rc = cli_main(argv)
                else:
                    import sys

                    orig_stdin = sys.stdin
                    try:
                        sys.stdin = io.StringIO(stdin_text)
                        rc = cli_main(argv)
                    finally:
                        sys.stdin = orig_stdin
            self.assertEqual(rc, 0)
            return out.getvalue()

        help_buf = io.StringIO()
        with contextlib.redirect_stdout(help_buf), self.assertRaises(SystemExit) as help_ctx:
            cli_main(["--help"])
        self.assertEqual(help_ctx.exception.code, 0)
        for flag in ("--allow-style", "--allow-scheme", "--max-text-cells"):
            self.assertIn(flag, help_buf.getvalue())

        # --allow-style applies to svg and standalone.
        styled = "Style: path { stroke: red; }\nT: foo"
        for mode in ("svg", "standalone"):
            self.assertNotIn("stroke: red", run([mode, "-s", "dsl", "-e", styled]))
            self.assertIn("@scope {\npath { stroke: red; }\n}", run([mode, "-s", "dsl", "--allow-style", "-e", styled]))

        # --allow-scheme is repeatable and case-insensitive; http/https stay allowed, others stay blocked.
        linked = (
            't "mail" href="mailto:a@example.com"\n'
            't "call" href="tel:+15550100"\n'
            't "web" href="https://example.com"\n'
            't "bad" href="javascript:alert(1)"'
        )
        for mode in ("svg", "standalone"):
            default_out = run([mode, "-s", "kdl", "-e", linked])
            self.assertIn('data-bad-url="mailto:a@example.com"', default_out)
            self.assertIn('data-bad-url="tel:+15550100"', default_out)
            allowed_out = run([mode, "-s", "kdl", "--allow-scheme", "MAILTO", "--allow-scheme", "tel", "-e", linked])
            self.assertIn('xlink:href="mailto:a@example.com"', allowed_out)
            self.assertIn('xlink:href="tel:+15550100"', allowed_out)
            self.assertIn('xlink:href="https://example.com"', allowed_out)
            self.assertIn('data-bad-url="javascript:alert(1)"', allowed_out)

        # --max-text-cells enforces exact bounds, treats 0 as 0, and supports 'none' (last wins).
        td = Diagram("foo").toTextDiagram()
        cells = td.width * td.height
        for mode in ("unicode", "ascii"):
            self.assertTrue(run([mode, "-s", "dsl", "--max-text-cells", str(cells), "-e", "T: foo"]))
            for limit in (str(cells - 1), "0"):
                with self.assertRaisesRegex(ValueError, "MAX_TEXT_CELLS"):
                    run([mode, "-s", "dsl", "--max-text-cells", limit, "-e", "T: foo"])
            self.assertTrue(
                run([mode, "-s", "dsl", "--max-text-cells", "0", "--max-text-cells", "none", "-e", "T: foo"])
            )

        oversized = "T: " + "x" * 350_000 + "\n"
        with self.assertRaisesRegex(ValueError, "MAX_TEXT_CELLS"):
            run(["ascii", "-s", "dsl"], stdin_text=oversized)
        uncapped = run(["ascii", "-s", "dsl", "--max-text-cells", "none"], stdin_text=oversized)
        self.assertGreater(len(uncapped), 1_000_000)

        # Invalid and missing flag arguments exit with argparse code 2.
        bad_argvs = [
            ["svg", "--allow-scheme", "", "-e", "T: foo"],
            ["svg", "--allow-scheme"],
            ["unicode", "--max-text-cells"],
            *(
                ["unicode", "--max-text-cells", bad, "-e", "T: foo"]
                for bad in ("-1", "", "1.5", "+5", "1_000", "1e5", "abc", "None", "\u0661\u0662")
            ),
        ]
        for argv in bad_argvs:
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                cli_main(argv)
            self.assertEqual(ctx.exception.code, 2, argv)

        err_buf = io.StringIO()
        with contextlib.redirect_stderr(err_buf), self.assertRaises(SystemExit) as ctx:
            cli_main(["unicode", "--max-text-cells", "9" * 5000, "-e", "T: foo"])
        self.assertEqual(ctx.exception.code, 2)
        self.assertIn("too large", err_buf.getvalue())

    def test_cli_sanitizes_terminal_controls_in_text_output(self) -> None:
        import sys

        def run_stdin(argv: list[str], stdin_text: str) -> str:
            out = io.StringIO()
            orig_stdin = sys.stdin
            try:
                sys.stdin = io.StringIO(stdin_text)
                with contextlib.redirect_stdout(out):
                    self.assertEqual(cli_main(argv), 0)
            finally:
                sys.stdin = orig_stdin
            return out.getvalue()

        dsl = "T: a\x00\x01\x07\x08\x0e\x1b[31m\x1f\x7f\u0080\u009b31m\u009f \t\u00a0b\n"
        expected_dsl = "a\ufffd\ufffd\ufffd\ufffd\ufffd\ufffd[31m\ufffd\ufffd\ufffd\ufffd31m\ufffd \t\u00a0b"
        kdl = 't "x\\u{0b}\\u{0c}\\u{85}\\ry"\n'
        expected_kdl = "x\ufffd\ufffd\ufffd\ry"
        for mode in ("unicode", "ascii"):
            self.assertIn(expected_dsl, run_stdin([mode, "-s", "dsl"], dsl))
            self.assertIn(expected_kdl, run_stdin([mode, "-s", "kdl"], kdl))

        # SVG mode applies XML 1.0 sanitization (replaces ESC, keeps XML-legal DEL and C1).
        svg = run_stdin(["svg", "-s", "dsl"], "T: a\x1b\x7f\u009bb\n")
        self.assertIn(">a\ufffd\x7f\u009bb</text>", svg)

    def test_cli_version(self) -> None:
        repoRoot = Path(__file__).resolve().parents[2]
        version = tomllib.loads((repoRoot / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
        expected = version
        if (repoRoot / ".git").exists():
            status = subprocess.check_output(
                ["git", "--no-optional-locks", "status", "--porcelain"],
                cwd=repoRoot,
                text=True,
            ).strip()
            if status:
                expected = f"{version}-dirty"
            else:
                shortHash = subprocess.check_output(
                    ["git", "rev-parse", "--short", "HEAD"],
                    cwd=repoRoot,
                    text=True,
                ).strip()
                expected = f"{version}-{shortHash}"
        for flag in ("-V", "--version"):
            with self.subTest(flag=flag):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = cli_main([flag])
                self.assertEqual(rc, 0)
                self.assertEqual(buf.getvalue(), f"railroad-diagrams {expected}\n")

    def test_cli_version_direct_url_cases(self) -> None:
        def fakeDist(directUrl: str | None) -> mock.Mock:
            dist = mock.Mock()
            dist.version = "1.2.3"
            dist.read_text.return_value = directUrl
            return dist

        def runVersion(directUrl: str | None) -> str:
            buf = io.StringIO()
            with (
                mock.patch("importlib.metadata.distribution", return_value=fakeDist(directUrl)),
                contextlib.redirect_stdout(buf),
            ):
                self.assertEqual(cli_main(["--version"]), 0)
            return buf.getvalue()

        repoRoot = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as tmp:
            tmpPath = Path(tmp) / "repo dir"
            tmpPath.mkdir()
            nonHashCases = [
                None,
                "not json",
                json.dumps({"url": repoRoot.as_uri(), "dir_info": {}}),
                json.dumps({"url": repoRoot.as_uri(), "dir_info": {"editable": False}}),
                json.dumps({"url": "https://example.com/repo.git", "vcs_info": {"vcs": "git", "commit_id": "abcdef0"}}),
                json.dumps({"url": tmpPath.as_uri(), "dir_info": {"editable": True}}),
            ]
            for directUrl in nonHashCases:
                with self.subTest(directUrl=directUrl):
                    self.assertEqual(runVersion(directUrl), "railroad-diagrams 1.2.3\n")

            (tmpPath / ".git").mkdir()
            editableUrl = json.dumps({"url": tmpPath.as_uri(), "dir_info": {"editable": True}})
            with mock.patch("subprocess.run", side_effect=FileNotFoundError):
                self.assertEqual(runVersion(editableUrl), "railroad-diagrams 1.2.3\n")
            failed = subprocess.CompletedProcess(["git"], returncode=128, stdout="", stderr="fatal")
            clean = subprocess.CompletedProcess(["git"], returncode=0, stdout="", stderr="")
            dirty = subprocess.CompletedProcess(
                ["git"], returncode=0, stdout=" M python/railroad/__main__.py\n", stderr=""
            )
            rev = subprocess.CompletedProcess(["git"], returncode=0, stdout="deadbee\n", stderr="")
            with mock.patch("subprocess.run", return_value=failed):
                self.assertEqual(runVersion(editableUrl), "railroad-diagrams 1.2.3\n")
            with mock.patch("subprocess.run", return_value=dirty) as dirtyMock:
                self.assertEqual(runVersion(editableUrl), "railroad-diagrams 1.2.3-dirty\n")
            self.assertEqual(dirtyMock.call_count, 1)
            with mock.patch("subprocess.run", side_effect=[clean, failed]):
                self.assertEqual(runVersion(editableUrl), "railroad-diagrams 1.2.3\n")
            gitEnv = {
                "GIT_DIR": "/other/.git",
                "GIT_WORK_TREE": "/other",
                "GIT_COMMON_DIR": "/other/.git",
                "GIT_INDEX_FILE": "/other/.git/index",
            }
            with (
                mock.patch.dict(os.environ, gitEnv),
                mock.patch("subprocess.run", side_effect=[clean, rev]) as runMock,
            ):
                self.assertEqual(runVersion(editableUrl), "railroad-diagrams 1.2.3-deadbee\n")
            self.assertEqual(runMock.call_count, 2)
            for call in runMock.call_args_list:
                self.assertEqual(call.kwargs["cwd"], tmpPath)
                for key in gitEnv:
                    self.assertNotIn(key, call.kwargs["env"])

    def test_aligned_apis_options_style_subcomponent_text_and_normal(self) -> None:
        # Options is a plain RailroadOptions dataclass without top-level module mirrors.
        self.assertIsInstance(Options, RailroadOptions)
        self.assertFalse(hasattr(railroad, "VS"))
        Options.VS = 14
        self.assertEqual(Options.VS, 14)

        # Choice and MultipleChoice expose both .normal and .default.
        c = Choice(1, "a", "b")
        self.assertEqual(c.normal, 1)
        self.assertEqual(c.default, 1)
        mc = MultipleChoice(0, "any", "a", "b")
        self.assertEqual(mc.normal, 0)
        self.assertEqual(mc.default, 0)

        # Sub-components support .toText(), .writeText(), and .toTextDiagram().
        self.assertTrue(c.toTextDiagram().lines)
        self.assertIn("a", c.toText())
        buf = io.StringIO()
        c.writeText(buf.write)
        self.assertEqual(buf.getvalue(), c.toText())

        # Container style is omitted by default (and when empty), and when ALLOW_STYLE=True
        # is wrapped in @scope without affecting layout, walk(), or text output.
        self.assertFalse(hasattr(railroad, "Style"))
        self.assertNotIn("Style", railroad.__all__)
        self.assertFalse(Options.ALLOW_STYLE)
        allow_style = RailroadOptions(ALLOW_STYLE=True)
        self.assertIsNone(Diagram("foo").style)
        d = Diagram("foo", style=":scope { background: white; }")
        self.assertEqual(d.style, ":scope { background: white; }")
        self.assertEqual(d.toSvg(), Diagram("foo").toSvg())
        self.assertEqual(d.toStandalone(), Diagram("foo").toStandalone())
        self.assertEqual(
            d.toStandalone(css="path { stroke: blue; }"),
            Diagram("foo").toStandalone(css="path { stroke: blue; }"),
        )
        svg = d.toSvg(options=allow_style)
        self.assertIn("<style>/* <![CDATA[ */\n@scope {\n:scope { background: white; }\n}\n/* ]]> */\n</style>", svg)
        root = ET.fromstring(svg)
        self.assertEqual([child.tag for child in root], ["g", "style"])
        self.assertEqual(root[0].findall(".//style"), [])
        standalone_root = ET.fromstring(d.toStandalone(options=allow_style))
        ns = "{http://www.w3.org/2000/svg}"
        self.assertEqual([child.tag for child in standalone_root], [f"{ns}style", f"{ns}g", f"{ns}style"])
        self.assertIn("hsl(30,20%,95%)", standalone_root[0].text or "")
        self.assertIn(":scope { background: white; }", standalone_root[2].text or "")
        self.assertEqual(d.toText(), Diagram("foo").toText())

        cd = ComplexDiagram("foo", style=":scope { color: teal; }")
        self.assertEqual(cd.style, ":scope { color: teal; }")
        self.assertIn("@scope {\n:scope { color: teal; }\n}", cd.toSvg(options=allow_style))
        self.assertNotIn(
            "<style",
            Diagram(Sequence("a", style=""), Terminal("b", style=""), style="").toSvg(options=allow_style),
        )
        plain_end = ET.fromstring(Diagram("foo").toSvg()).find(".//g[@class='end']")
        assert plain_end is not None
        self.assertEqual([child.tag for child in plain_end], ["path"])

        # Nested node styles are omitted by default and sit inside their node <g> when allowed.
        nested = Diagram(
            Start(label="s", style="/* start */"),
            Terminal("t", style="/* term */"),
            NonTerminal("nt", style="/* nt */"),
            Comment("cm", style="/* comment */"),
            Skip(),
            Block(style="/* block */"),
            Sequence("a", "b", style="path { stroke: red; }"),
            Stack("s1", "s2", style="/* stack */"),
            OptionalSequence("o1", "o2", style="/* optseq */"),
            AlternatingSequence("x", "y", style="/* altseq */"),
            Choice(0, "c", style="rect { fill: pink; }"),
            MultipleChoice(0, "any", "m1", "m2", style="/* mchoice */"),
            HorizontalChoice("h1", "h2", style="/* hchoice */"),
            Optional("opt", style="/* opt */"),
            OneOrMore("p", ",", style="/* plus */"),
            ZeroOrMore("z", ",", skip=True, style="/* star */"),
            Group("d", "lbl", style="text { fill: green; }"),
            End(style="/* end */"),
            style=":scope { background: ivory; }",
        )
        unstyled = Diagram(
            Start(label="s"),
            Terminal("t"),
            NonTerminal("nt"),
            Comment("cm"),
            Skip(),
            Block(),
            Sequence("a", "b"),
            Stack("s1", "s2"),
            OptionalSequence("o1", "o2"),
            AlternatingSequence("x", "y"),
            Choice(0, "c"),
            MultipleChoice(0, "any", "m1", "m2"),
            HorizontalChoice("h1", "h2"),
            Optional("opt"),
            OneOrMore("p", ","),
            ZeroOrMore("z", ",", skip=True),
            Group("d", "lbl"),
            End(),
        )
        nested_default = nested.toSvg()
        self.assertEqual(nested_default, unstyled.toSvg())
        self.assertNotIn("<style", nested_default)
        self.assertEqual(nested.toText(), unstyled.toText())
        nested_types: list[type[DiagramItem]] = []
        unstyled_types: list[type[DiagramItem]] = []
        nested.walk(lambda n: nested_types.append(type(n)))
        unstyled.walk(lambda n: unstyled_types.append(type(n)))
        self.assertEqual(nested_types, unstyled_types)
        ET.fromstring(nested_default)
        nested_standalone_default = ET.fromstring(nested.toStandalone())
        self.assertEqual(len(nested_standalone_default.findall(f".//{ns}style")), 1)
        self.assertEqual(nested_standalone_default[0].tag, f"{ns}style")
        nested_root = ET.fromstring(nested.toSvg(options=allow_style))
        self.assertEqual([child.tag for child in nested_root], ["g", "style"])
        self.assertIn(":scope { background: ivory; }", nested_root[1].text or "")
        for cls, count in (
            ("start", 1),
            ("end", 1),
            ("terminal", 1),
            ("non-terminal", 1),
            ("comment", 1),
            ("skip", 0),
            ("block", 1),
            ("sequence", 1),
            ("stack", 1),
            ("optional-sequence", 1),
            ("alternating-sequence", 1),
            ("choice", 3),
            ("multiple-choice", 1),
            ("horizontal-choice", 1),
            ("one-or-more", 1),
            ("group", 1),
        ):
            self.assertEqual(len(nested_root[0].findall(f".//g[@class='{cls}']/style")), count, cls)

        # Single-item fallbacks preserve style on the returned Sequence.
        for fallback_cls in (OptionalSequence, HorizontalChoice, AlternatingSequence):
            single = fallback_cls("a", style="/* one */")
            self.assertIsInstance(single, Sequence)
            self.assertEqual(single.style, "/* one */")
            self.assertIn("@scope {\n/* one */\n}", Diagram(single).toSvg(options=allow_style))

        # repr includes style only when set, and style must be a keyword-only str | None.
        self.assertEqual(repr(Sequence()), "Sequence()")
        self.assertEqual(repr(Sequence(style="a")), "Sequence(style='a')")
        self.assertEqual(repr(ComplexDiagram(style="")), "ComplexDiagram(style='')")
        self.assertEqual(repr(Diagram(style="a")), "Diagram(style='a')")
        self.assertEqual(repr(Skip()), "Skip()")
        self.assertFalse(hasattr(Skip(), "style"))
        self.assertIn("style='a'", repr(Terminal("x", style="a")))
        self.assertNotIn("style=", repr(Terminal("x")))
        self.assertIn("style='a'", repr(Group("x", style="a")))
        self.assertNotIn("style=", repr(Group("x")))
        for bad_call in (
            lambda: Diagram("a", style=123),  # type: ignore[arg-type]
            lambda: Sequence("a", style=["x"]),  # type: ignore[arg-type]
            lambda: Optional("a", style=123),  # type: ignore[arg-type]
            lambda: OneOrMore("a", style=["x"]),  # type: ignore[arg-type]
            lambda: ZeroOrMore("a", style=False),  # type: ignore[arg-type]
            lambda: Group("a", style=True),  # type: ignore[arg-type]
            lambda: OptionalSequence("a", style=1),  # type: ignore[arg-type]
            lambda: Terminal("a", style=123),  # type: ignore[arg-type]
            lambda: NonTerminal("a", style=123),  # type: ignore[arg-type]
            lambda: Comment("a", style=123),  # type: ignore[arg-type]
            lambda: Block(style=123),  # type: ignore[arg-type]
            lambda: Start(style=123),  # type: ignore[arg-type]
            lambda: End(style=123),  # type: ignore[arg-type]
            lambda: Skip(style="a"),  # type: ignore[call-arg]
            lambda: End("simple", "css"),  # type: ignore[call-arg]
            lambda: Group("a", "lbl", "css"),  # type: ignore[call-arg]
            lambda: Optional("a", False, "css"),  # type: ignore[call-arg]
        ):
            with self.assertRaises(TypeError):
                bad_call()


if __name__ == "__main__":
    unittest.main()
