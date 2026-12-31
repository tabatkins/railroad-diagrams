"""Cross-language parity verifier comparing Python, JS, and Rust railroad outputs."""

from __future__ import annotations

import argparse
import difflib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import railroad

REPO_ROOT = Path(__file__).resolve().parents[2]
JS_MODULE = REPO_ROOT / "js" / "index.js"
RUST_MANIFEST = REPO_ROOT / "rust" / "Cargo.toml"

# Parser parity cases run identically through Python and JS `parse()` + `detectSyntax()`.
PARSER_PARITY_CASES: list[dict[str, str]] = [
    {
        "name": "dsl-ident",
        "syntax": "auto",
        "source": (
            "Stack:\n"
            "\tOr: 1\n"
            "\t\tT: --\n"
            "\t\tSeq:\n"
            "\t\t\tOpt: skip\n"
            "\t\t\t\tT: -\n"
            "\t\t\tOr:\n"
            "\t\t\t\tN: a-z A-Z _ or non-ASCII\n"
            "\t\t\t\tN: escape\n"
            "\tStar:\n"
            "\t\tOr:\n"
            "\t\t\tN: a-z A-Z 0-9 _ - or non-ASCII\n"
            "\t\t\tN: escape\n"
        ),
    },
    {
        "name": "kdl-ident",
        "syntax": "auto",
        "source": (
            "stack {\n"
            "  choice 1 {\n"
            '    t "--"\n'
            "    seq {\n"
            '      opt skip { t "-" }\n'
            "      choice {\n"
            '        n "a-z A-Z _ or non-ASCII"\n'
            "        n escape\n"
            "      }\n"
            "    }\n"
            "  }\n"
            "  star {\n"
            "    choice {\n"
            '      n "a-z A-Z 0-9 _ - or non-ASCII"\n'
            "      n escape\n"
            "    }\n"
            "  }\n"
            "}\n"
        ),
    },
    {
        "name": "dsl-all-components",
        "syntax": "dsl",
        "source": (
            "ComplexDiagram:\n"
            "  Start complex: rule\n"
            "  And:\n"
            "    Terminal #t: a:b:\n"
            "    NonTerminal #n: ident\n"
            "    Comment #c: note\n"
            "    Skip:\n"
            "  OptSeq:\n"
            "    T: x\n"
            "    T: y\n"
            "  AltSeq:\n"
            "    Plus:\n"
            "      N: item\n"
            "      C: ,\n"
            "    T: *\n"
            "  HChoice:\n"
            "    T: A\n"
            "    T: B\n"
            "  MChoice: 1 all\n"
            "    T: first\n"
            "    T: second\n"
            "  Group: grp\n"
            "    Stack:\n"
            "      T: top\n"
            "      T: bot\n"
            "  Block: width=40 up=10 height=20 down=10 needs-space=false\n"
            "  End complex:\n"
        ),
    },
    {
        "name": "kdl-all-components",
        "syntax": "kdl",
        "source": (
            "// full KDL coverage\n"
            "diagram type=complex {\n"
            '  start type=complex label="rule"\n'
            "  sequence {\n"
            '    terminal "a:b:" href="#t" title="tip & <q>" class="hi"\n'
            '    non-terminal "ident" href="#n" cls="nt"\n'
            '    comment "note" href="#c" title="ctip"\n'
            "    skip\n"
            "  }\n"
            "  optional-sequence { t x; t y }\n"
            '  alternating-sequence { one-or-more { n item; c "," }; t "*" }\n'
            "  horizontal-choice { t A; t B }\n"
            '  multiple-choice 1 all { t first; t second }\n'
            '  zero-or-more skip=#true { t z; c sep }\n'
            '  group "grp" { stack { t top; t bot } }\n'
            "  block width=40 up=10 height=20 down=10 needs-space=#false\n"
            '  style "svg { fill: none; }"\n'
            "  end complex\n"
            "}\n"
        ),
    },
    {
        "name": "kdl-url-bare-string",
        "syntax": "auto",
        "source": "T https://example.com\n",
    },
    {
        "name": "dsl-style-escaping",
        "syntax": "dsl",
        "source": "T: foo\nStyle: /* ]]> */</style><script>alert(1)</script>\n",
    },
    {
        "name": "kdl-style-escaping",
        "syntax": "kdl",
        "source": 't "foo"\nstyle "]]\\u{3e}\\u{3c}/style><script>alert(1)</script>"\n',
    },
    {
        "name": "dsl-style-merging",
        "syntax": "dsl",
        "source": (
            "Style: :scope { background: ivory; }\n"
            "Start simple: rule\n"
            "  Style: /* start */\n"
            "T #t: leaf\n"
            "  Style: /* t1 */\n"
            "  Style: /* t2 */\n"
            "N: nt\n"
            "  Style: /* nt */\n"
            "C: cm\n"
            "  Style: /* cm */\n"
            "S:\n"
            "Block: width=30\n"
            "  Style: /* block */\n"
            "Seq:\n"
            "  Style: /* s1 */\n"
            "  T: a\n"
            "  Style: /* s2 */\n"
            "  T: b\n"
            "Stack:\n"
            "  Style: /* st */\n"
            "  T: s1\n"
            "  T: s2\n"
            "OptSeq:\n"
            "  Style: /* os2 */\n"
            "  T: o1\n"
            "  T: o2\n"
            "OptSeq:\n"
            "  Style: /* os1 */\n"
            "  T: o0\n"
            "AltSeq:\n"
            "  T: x\n"
            "  Style: /* as */\n"
            "  T: y\n"
            "Choice: 0\n"
            "  Style: /* ch */\n"
            "  T: c0\n"
            "  T: c1\n"
            "MChoice: 1 all\n"
            "  Style: /* mc */\n"
            "  T: m0\n"
            "  T: m1\n"
            "HChoice:\n"
            "  Style: /* hc2 */\n"
            "  T: h1\n"
            "  T: h2\n"
            "HChoice:\n"
            "  Style: /* hc1 */\n"
            "  T: h0\n"
            "Opt:\n"
            "  Style: /* opt */\n"
            "  T: opt\n"
            "Plus:\n"
            "  T: p\n"
            "  Style: /* plus */\n"
            "  C: ,\n"
            "Star: skip\n"
            "  Style: /* star */\n"
            "  T: z\n"
            "  C: sep\n"
            "Group: lbl\n"
            "  Style: /* g1 */\n"
            "  T: g1\n"
            "Group:\n"
            "  T: g2\n"
            "  Style: /* g2 */\n"
            "  C: clbl\n"
            "    Style: /* clbl */\n"
            "End simple:\n"
            "  Style: /* end */\n"
            "Style: text { fill: navy; }\n"
        ),
    },
    {
        "name": "kdl-style-merging",
        "syntax": "kdl",
        "source": (
            'style ":scope { background: ivory; }"\n'
            'start "rule" { style "/* start */" }\n'
            't "leaf" href="#t" { style "/* t1 */"; style "/* t2 */" }\n'
            'n "nt" { style "/* nt */" }\n'
            'c "cm" { style "/* cm */" }\n'
            "skip\n"
            'block width=30 { style "/* block */" }\n'
            'seq { style "/* s1 */"; t a; style "/* s2 */"; t b }\n'
            'stack { style "/* st */"; t s1; t s2 }\n'
            'opt-seq { style "/* os2 */"; t o1; t o2 }\n'
            'opt-seq { style "/* os1 */"; t o0 }\n'
            'alt-seq { t x; style "/* as */"; t y }\n'
            'choice 0 { style "/* ch */"; t c0; t c1 }\n'
            'mchoice 1 all { style "/* mc */"; t m0; t m1 }\n'
            'h-choice { style "/* hc2 */"; t h1; t h2 }\n'
            'h-choice { style "/* hc1 */"; t h0 }\n'
            'opt { style "/* opt */"; t opt }\n'
            'plus { t p; style "/* plus */"; c "," }\n'
            'star skip { style "/* star */"; t z; c sep }\n'
            'group "lbl" { style "/* g1 */"; t g1 }\n'
            'group { t g2; style "/* g2 */"; c "clbl" { style "/* clbl */" } }\n'
            'end simple { style "/* end */" }\n'
            'style "text { fill: navy; }"\n'
        ),
    },
    {
        "name": "kdl-style-prop-merging",
        "syntax": "kdl",
        "source": (
            'complex-diagram style="/* d0 */" {\n'
            '  style "/* d1 */"\n'
            '  start type=complex style="/* st0 */" { style "/* st1 */" }\n'
            '  t "leaf" style="/* t0 */" { style "/* t1 */" }\n'
            '  n "nt" style="/* nt */"\n'
            '  c "cm" style="/* cm */"\n'
            '  block width=30 style="/* blk */"\n'
            '  seq style="/* s0 */" { style "/* s1 */"; t a; style "/* s2 */" }\n'
            '  seq style="" { style "/* after-empty */"; t e }\n'
            '  stack style="/* st */" { t s1; t s2 }\n'
            '  opt-seq style="/* os2 */" { t o1; t o2 }\n'
            '  opt-seq style="/* os1 */" { t o0 }\n'
            '  alt-seq style="/* as */" { t x; t y }\n'
            '  choice default=1 style="/* ch0 */" { style "/* ch1 */"; t c0; t c1 }\n'
            '  mchoice 0 type=all style="/* mc */" { t m0; t m1 }\n'
            '  h-choice style="/* hc2 */" { t h1; t h2 }\n'
            '  h-choice style="/* hc1 */" { t h0 }\n'
            '  opt skip=#true style="/* opt */" { t opt }\n'
            '  plus style="/* plus */" { t p; c "," }\n'
            '  star skip=#true style="/* star */" { t z; c sep }\n'
            '  group label="lbl" style="/* g0 */" { style "/* g1 */"; t g1 }\n'
            '  group style="/* g2 */" { t g2; c "clbl" }\n'
            '  end complex style="/* e0 */" { style "/* e1 */" }\n'
            '  style "/* d2 */"\n'
            "}\n"
        ),
    },
    {
        "name": "dsl-href-filtering",
        "syntax": "dsl",
        "source": "T #ok: a\nT rel/page: b\nT //evil.example/x: c\nN /\\evil.example/y: d\nC //evil.example/z: e\n",
    },
    {
        "name": "kdl-href-filtering",
        "syntax": "kdl",
        "source": (
            't "a" href="https://example.com"\n'
            't "b" href="#ok"\n'
            't "c" href="javascript:alert(1)"\n'
            'n "d" href="java\\u{09}script:alert(1)"\n'
            'c "e" href="data:text/html,hi"\n'
            't "f" href="//evil.example/x"\n'
        ),
    },
    {
        "name": "dsl-block-clamping",
        "syntax": "dsl",
        "source": (
            "Block: width=-10 up=0 height=10000 down=50000\n"
            "Block: width=1e100 up=-0.5 height=12.5 down=9999.5 needs-space=false\n"
        ),
    },
    {
        "name": "kdl-block-clamping",
        "syntax": "kdl",
        "source": (
            "block width=-10 up=0 height=10000 down=50000\n"
            "block width=1e100 up=-0.5 height=12.5 down=9999.5 needs-space=#false\n"
        ),
    },
]

# Declarative specs executed identically in Python and JavaScript.
PARITY_CASES: list[dict[str, Any]] = [
    {"name": "simple-terminal", "spec": ["Diagram", "foo"]},
    {"name": "complex-diagram", "spec": ["ComplexDiagram", "foo", ["NonTerminal", "bar"]]},
    {"name": "sequence", "spec": ["Diagram", ["Sequence", "1", "2", "3"]]},
    {"name": "stack", "spec": ["Diagram", ["Stack", "short", "much longer", "mid"]]},
    {"name": "single-stack", "spec": ["Diagram", ["Stack", "1"]]},
    {"name": "choice", "spec": ["Diagram", ["Choice", 1, "1", "222", "3"]]},
    {"name": "multiple-choice-any", "spec": ["Diagram", ["MultipleChoice", 0, "any", "1", "2", "3"]]},
    {"name": "multiple-choice-all", "spec": ["Diagram", ["MultipleChoice", 1, "all", "1", "2", "3"]]},
    {
        "name": "horizontal-choice",
        "spec": [
            "Diagram",
            ["HorizontalChoice", ["Choice", 0, "A", "a"], ["Choice", 1, "B", "b"]],
        ],
    },
    {
        "name": "horizontal-choice-stack-tall-last",
        "spec": [
            "Diagram",
            ["HorizontalChoice", "1", ["Stack", "2", "3"], ["Choice", 2, "4", "5", "6"]],
        ],
    },
    {
        "name": "horizontal-choice-stack-first-below",
        "spec": [
            "Diagram",
            ["HorizontalChoice", ["Stack", "1", "2"], "3"],
        ],
    },
    {
        "name": "horizontal-choice-stack-first-level",
        "spec": [
            "Diagram",
            ["HorizontalChoice", ["Stack", "1", "2"], ["Choice", 0, "3", ["Skip"]]],
        ],
    },
    {
        "name": "horizontal-choice-stack-first-skip",
        "spec": [
            "Diagram",
            ["HorizontalChoice", ["Stack", "1", "2"], ["Skip"]],
        ],
    },
    {
        "name": "horizontal-choice-narrow-ends",
        "spec": [
            "Diagram",
            ["HorizontalChoice", ["Skip"], "3", ["Block", 5, 0, 0, 0, False]],
        ],
    },
    {
        "name": "horizontal-choice-svg-level-exit",
        "spec": [
            "Diagram",
            ["HorizontalChoice", ["Block", 20, 0, 20, 0, True], "3"],
        ],
    },
    {
        "name": "optional-sequence",
        "spec": [
            "Diagram",
            ["OptionalSequence", "1", ["Choice", 2, "2", "3", "4", "5"], ["Stack", "6", "7"], "8"],
        ],
    },
    {
        "name": "optional-sequence-tall-last",
        "spec": [
            "Diagram",
            ["OptionalSequence", "1", "2", ["Choice", 2, "3", "4", "5", "6"]],
        ],
    },
    {
        "name": "optional-sequence-stack-tall-last",
        "spec": [
            "Diagram",
            ["OptionalSequence", "1", ["Stack", "2", "3"], ["Choice", 2, "4", "5", "6"]],
        ],
    },
    {
        "name": "optional-sequence-stack-first",
        "spec": [
            "Diagram",
            ["OptionalSequence", ["Stack", "1", "2"], "3", "4"],
        ],
    },
    {
        "name": "optional-sequence-stack-first-tall-mid",
        "spec": [
            "Diagram",
            ["OptionalSequence", ["Stack", "1", "2"], ["Choice", 2, "a", "b", "c"], "4"],
        ],
    },
    {"name": "alternating-sequence", "spec": ["Diagram", ["AlternatingSequence", "foo", "longer-bar"]]},
    {"name": "optional", "spec": ["Diagram", ["Optional", "foo"], ["Optional", "bar", True]]},
    {"name": "one-or-more", "spec": ["Diagram", ["OneOrMore", "foo", ["Comment", "comma"]]]},
    {"name": "zero-or-more", "spec": ["Diagram", ["ZeroOrMore", "foo", ["Comment", "sep"], True]]},
    {"name": "group-labeled", "spec": ["Diagram", "a", ["Group", ["Choice", 0, "x", "yy"], "label"], "b"]},
    {"name": "group-unlabeled", "spec": ["Diagram", ["Group", ["Stack", "a", "b"]]]},
    {"name": "labeled-start-long", "spec": ["Diagram", ["Start", "simple", "Labeled Start"], "foo"]},
    {"name": "labeled-start-short", "spec": ["Diagram", ["Start", "complex", "x"], "foo"]},
    {"name": "block", "spec": ["Diagram", ["Block", 40, 10, 20, 10, True]]},
    {
        "name": "block-clamped",
        "spec": [
            "Diagram",
            ["Block", -50, -0.0, 20000, 1e100, True],
            ["Block", 10000.5, 9999.5, 0, 10000, False],
        ],
    },
    {"name": "inline-style", "spec": ["Diagram", "foo", {"style": ":scope { fill: none; }"}]},
    {
        "name": "inline-style-allowed",
        "allow_style": True,
        "spec": ["Diagram", "foo", {"style": ":scope { fill: none; }"}],
    },
    {
        "name": "inline-style-empty",
        "allow_style": True,
        "spec": ["Diagram", ["Sequence", "foo", {"style": ""}], {"style": ""}],
    },
    {
        "name": "inline-style-nested",
        "spec": [
            "ComplexDiagram",
            ["Start", "complex", "s", {"style": "/* start */"}],
            ["Terminal", "t", "#t", "tip", "hi", {"style": "/* term */"}],
            ["NonTerminal", "nt", {"style": "/* nt */"}],
            ["Comment", "cm", {"style": "/* cm */"}],
            ["Skip"],
            ["Block", 30, 10, 20, 10, True, {"style": "/* block */"}],
            ["Sequence", "a", "b", {"style": "path { stroke: red; }"}],
            ["Stack", "s1", "s2", {"style": "/* stack */"}],
            ["OptionalSequence", "o1", "o2", {"style": "/* optseq */"}],
            ["OptionalSequence", "o0", {"style": "/* optseq1 */"}],
            ["AlternatingSequence", "x", "y", {"style": "/* altseq */"}],
            ["AlternatingSequence", "x0", {"style": "/* altseq1 */"}],
            ["Choice", 0, "c0", "c1", {"style": "/* choice */"}],
            ["MultipleChoice", 1, "all", "m0", "m1", {"style": "/* mchoice */"}],
            ["HorizontalChoice", "h1", "h2", {"style": "/* hchoice */"}],
            ["HorizontalChoice", "h0", {"style": "/* hchoice1 */"}],
            ["Optional", "opt", {"style": "/* opt */"}],
            ["OneOrMore", "p", ["Comment", ","], {"style": "/* plus */"}],
            ["ZeroOrMore", "z", ["Comment", "sep"], True, {"style": "/* star */"}],
            ["Group", "g", "lbl", {"style": "/* group */"}],
            ["End", "complex", {"style": "/* end */"}],
            {"style": ":scope { background: ivory; }\ntext { fill: navy; }"},
        ],
    },
    {
        "name": "inline-style-nested-allowed",
        "allow_style": True,
        "spec": [
            "ComplexDiagram",
            ["Start", "complex", "s", {"style": "/* start */"}],
            ["Terminal", "t", "#t", "tip", "hi", {"style": "/* term */"}],
            ["NonTerminal", "nt", {"style": "/* nt */"}],
            ["Comment", "cm", {"style": "/* cm */"}],
            ["Skip"],
            ["Block", 30, 10, 20, 10, True, {"style": "/* block */"}],
            ["Sequence", "a", "b", {"style": "path { stroke: red; }"}],
            ["Stack", "s1", "s2", {"style": "/* stack */"}],
            ["OptionalSequence", "o1", "o2", {"style": "/* optseq */"}],
            ["OptionalSequence", "o0", {"style": "/* optseq1 */"}],
            ["AlternatingSequence", "x", "y", {"style": "/* altseq */"}],
            ["AlternatingSequence", "x0", {"style": "/* altseq1 */"}],
            ["Choice", 0, "c0", "c1", {"style": "/* choice */"}],
            ["MultipleChoice", 1, "all", "m0", "m1", {"style": "/* mchoice */"}],
            ["HorizontalChoice", "h1", "h2", {"style": "/* hchoice */"}],
            ["HorizontalChoice", "h0", {"style": "/* hchoice1 */"}],
            ["Optional", "opt", {"style": "/* opt */"}],
            ["OneOrMore", "p", ["Comment", ","], {"style": "/* plus */"}],
            ["ZeroOrMore", "z", ["Comment", "sep"], True, {"style": "/* star */"}],
            ["Group", "g", "lbl", {"style": "/* group */"}],
            ["End", "complex", {"style": "/* end */"}],
            {"style": ":scope { background: ivory; }\ntext { fill: navy; }"},
        ],
    },
    {
        "name": "inline-style-escaping",
        "allow_style": True,
        "spec": [
            "Diagram",
            "foo",
            {
                "style": (
                    "svg > path { fill: red; } @media (width < 600px) { g { & rect { fill: blue; } } }\n"
                    r'/* ]]]]> */</style></STYLE ></StYlE/x><script>1</script> "\</style> \]]>"'
                ),
            },
        ],
    },
    {
        "name": "leaf-attrs-and-escaping",
        "spec": [
            "Diagram",
            ["Terminal", "<a & \"b\" 'c' [*_]>", "https://example.com?a=1&b=2<3>", 'tip & "q"', "hi"],
            ["NonTerminal", "nt", "#nt", "nt tip", ""],
            ["Comment", "note", "#c", "c tip", "dim"],
        ],
    },
    {
        "name": "xml-illegal-chars",
        "allow_style": True,
        "spec": [
            "Diagram",
            ["Start", "simple", "s\x00\x08\t\x0b\x0c\x0e\x1b\x1f\x7f\u009b\ufffe\uffff"],
            [
                "Terminal",
                "t\x00\x01\x08\t\n\x0b\x0c\r\x0e\x1b\x1f \x7f\u0080\u009f\ufffe\uffff",
                "#ok",
                "tip\x00\x0b\x0c\x1f\t\n\r\x7f\ufffe\uffff\U0001f600",
                "cls\x01\x0c\t\ufffe\uffff\U0001f600",
            ],
            ["NonTerminal", "nt\x02\ufffe", None, "nt\x03", "nc\x04\x0c"],
            ["Comment", "cm\x07\uffff", None, "ct\x1b", "cc\x1f"],
            {"style": "/* \x00\x08\t\n\x0b\x0c\r\x1f\x7f\ufffe\uffff\U0001f600 */]]></style\x0c>"},
        ],
    },
    {
        "name": "href-scheme-filtering",
        "spec": [
            "Diagram",
            ["Terminal", "http", "http://example.com"],
            ["Terminal", "https", "https://example.com/path?a=1&b=2#frag"],
            ["Terminal", "upper", "HTTPS://example.com:8443/x"],
            ["Terminal", "base-a", "https://a.invalid/ok"],
            ["Terminal", "base-b", "http://b.invalid/ok"],
            ["Terminal", "frag", "#javascript:alert(1)"],
            ["Terminal", "query", "?javascript:alert(1)"],
            ["Terminal", "rel", "foo/bar.html"],
            ["Terminal", "dot-rel", "./javascript:alert(1)"],
            ["Terminal", "up", "../up"],
            ["Terminal", "abs", "/a//b"],
            ["Terminal", "entity", "&#106;avascript:alert(1)"],
            [
                "Terminal",
                "url-xml",
                'https://example.com/\x00\x01\x08\t\n\x0b\x0c\r\x0e\x1f a%20b\x7f\ufffe\uffff\U0001f600?x=1&y=2<3>"',
            ],
            ["NonTerminal", "url-nul", "java\x00script:alert(1)"],
            ["Comment", "url-ws", "#sec\t1\n2\r3 4"],
            ["Terminal", "url-lead", " \x01https://example.com "],
            ["Terminal", "url-trim", " \t\n\x0c\rhttps://example.com/a b\r\n\t\x0c "],
            ["Terminal", "url-vt", "\x0bhttps://example.com"],
            ["Terminal", "url-blank", "  \t\n  "],
            ["Terminal", "url-nbsp", "\u00a0javascript:alert(1)"],
            ["Terminal", "js", "javascript:alert(1)"],
            ["Terminal", "js-esc", 'javascript:alert(1)" onload="alert(2)&<x>'],
            ["Terminal", "js-case", "JaVaScRiPt:alert(1)"],
            ["Terminal", "js-space", "  javascript:alert(1)"],
            ["Terminal", "js-ctrl", "\x01javascript:alert(1)"],
            ["Terminal", "js-xml", "\x00\x0b\x0c\x1fjavascript:\x08\x0e\ufffe\uffff\x7f\U0001f600"],
            ["Terminal", "js-tab", "java\tscript:alert(1)"],
            ["Terminal", "js-nl", "java\nscript:alert(1)"],
            ["Terminal", "js-cr", "java\rscript:alert(1)"],
            ["NonTerminal", "data", "data:text/html,<script>alert(1)</script>"],
            ["Comment", "vb", "vbscript:msgbox(1)"],
            ["Group", "g", ["Comment", "lbl", "javascript:alert(1)"]],
            ["Terminal", "file", "file:///etc/passwd"],
            ["Terminal", "blob", "blob:https://example.com/123"],
            ["Terminal", "mailto", "mailto:user@example.com"],
            ["Terminal", "tel", "tel:+15550100"],
            ["Terminal", "pr", "//example.com/foo"],
            ["Terminal", "pr3", "///example.com/foo"],
            ["Terminal", "pr-a", "//a.invalid"],
            ["Terminal", "pr-b", "//b.invalid"],
            ["Terminal", "pr-empty", "//"],
            ["Terminal", "pr-fb", r"/\example.com"],
            ["Terminal", "pr-bf", r"\/example.com"],
            ["Terminal", "pr-bb", r"\\example.com"],
            ["Terminal", "pr-sp", "  //example.com"],
            ["Terminal", "pr-tab", "/\t/example.com"],
            ["Terminal", "pr-tab-b", "/\t\\example.com"],
            ["Terminal", "bad-ipv6", "http://[invalid"],
            ["Terminal", "bad-port", "http://example.com:99999"],
        ],
    },
    {
        "name": "href-allowed-schemes",
        "allowed_schemes": ["mailto", "TEL"],
        "spec": [
            "Diagram",
            ["Terminal", "http", "http://example.com"],
            ["Terminal", "https", "https://example.com"],
            ["Terminal", "mail", "mailto:user@example.com"],
            ["NonTerminal", "mail-up", "MAILTO:user@example.com"],
            ["Comment", "tel", "tel:+15550100"],
            ["Terminal", "js", "javascript:alert(1)"],
            ["Terminal", "js-esc", 'javascript:alert(1)" onload="alert(2)&<x>'],
            ["Terminal", "data", "data:text/plain,hi"],
            ["Terminal", "pr", "//example.com"],
            ["Terminal", "frag", "#ok"],
        ],
    },
]


def build_python_node(spec: Any) -> Any:
    if isinstance(spec, str):
        return spec
    kind, *args = spec
    style: str | None = None
    if args and isinstance(args[-1], dict):
        style = args.pop()["style"]
    if kind == "Diagram":
        return railroad.Diagram(*(build_python_node(a) for a in args), style=style)
    if kind == "ComplexDiagram":
        return railroad.ComplexDiagram(*(build_python_node(a) for a in args), style=style)
    if kind == "Sequence":
        return railroad.Sequence(*(build_python_node(a) for a in args), style=style)
    if kind == "Stack":
        return railroad.Stack(*(build_python_node(a) for a in args), style=style)
    if kind == "OptionalSequence":
        return railroad.OptionalSequence(*(build_python_node(a) for a in args), style=style)
    if kind == "AlternatingSequence":
        return railroad.AlternatingSequence(*(build_python_node(a) for a in args), style=style)
    if kind == "Choice":
        return railroad.Choice(args[0], *(build_python_node(a) for a in args[1:]), style=style)
    if kind == "MultipleChoice":
        return railroad.MultipleChoice(args[0], args[1], *(build_python_node(a) for a in args[2:]), style=style)
    if kind == "HorizontalChoice":
        return railroad.HorizontalChoice(*(build_python_node(a) for a in args), style=style)
    if kind == "Optional":
        return railroad.Optional(build_python_node(args[0]), *(args[1:]), style=style)
    if kind == "OneOrMore":
        return railroad.OneOrMore(*(build_python_node(a) for a in args), style=style)
    if kind == "ZeroOrMore":
        item = build_python_node(args[0])
        rep = build_python_node(args[1]) if len(args) > 1 and args[1] is not None else None
        skip = args[2] if len(args) > 2 else False
        return railroad.ZeroOrMore(item, rep, skip, style=style)
    if kind == "Group":
        return railroad.Group(*(build_python_node(a) for a in args), style=style)
    if kind == "Start":
        return railroad.Start(type=args[0], label=args[1], style=style)
    if kind == "End":
        return railroad.End(type=args[0], style=style)
    if kind == "Terminal":
        return railroad.Terminal(*args, style=style)
    if kind == "NonTerminal":
        return railroad.NonTerminal(*args, style=style)
    if kind == "Comment":
        return railroad.Comment(*args, style=style)
    if kind == "Skip":
        return railroad.Skip()
    if kind == "Block":
        return railroad.Block(*args, style=style)
    raise ValueError(f"Unknown spec kind: {kind!r}")


def collect_python_results() -> dict[str, Any]:
    results: dict[str, Any] = {}
    for debug in (False, True):
        railroad.Options.DEBUG = debug
        for align in ("center", "left", "right"):
            railroad.Options.INTERNAL_ALIGNMENT = align
            for charset_name, charset in (
                ("unicode", railroad.TextDiagram.PARTS_UNICODE),
                ("ascii", railroad.TextDiagram.PARTS_ASCII),
            ):
                railroad.Options.TEXT_PARTS = dict(charset)
                for case in PARITY_CASES:
                    railroad.Options.ALLOWED_SCHEMES = set(case.get("allowed_schemes", ()))
                    railroad.Options.ALLOW_STYLE = bool(case.get("allow_style", False))
                    diagram = build_python_node(case["spec"])
                    key = f"{case['name']}|debug={debug}|{align}|{charset_name}"
                    entry: dict[str, str] = {
                        "svg": diagram.toSvg(),
                        "text": diagram.toText(),
                    }
                    if not debug and align == "center" and charset_name == "unicode":
                        entry["standalone"] = diagram.toStandalone()
                        entry["standalone_custom"] = diagram.toStandalone(":scope { fill: red; }")
                        entry["standalone_nocss"] = diagram.toStandalone("")
                    results[key] = entry
    railroad.Options.DEBUG = False
    railroad.Options.INTERNAL_ALIGNMENT = "center"
    railroad.Options.TEXT_PARTS = dict(railroad.TextDiagram.PARTS_UNICODE)
    railroad.Options.ALLOWED_SCHEMES = set()
    railroad.Options.ALLOW_STYLE = False

    allow_style_opts = railroad.RailroadOptions(ALLOW_STYLE=True)
    for pcase in PARSER_PARITY_CASES:
        diagram = railroad.parse(pcase["source"], syntax=pcase["syntax"])  # type: ignore[arg-type]
        entry = {
            "detected": railroad.detectSyntax(pcase["source"]),
            "svg": diagram.toSvg(),
            "svg_allow_style": diagram.toSvg(options=allow_style_opts),
            "standalone": diagram.toStandalone(),
            "standalone_allow_style": diagram.toStandalone(options=allow_style_opts),
            "unicode": diagram.toText(),
        }
        railroad.Options.TEXT_PARTS = dict(railroad.TextDiagram.PARTS_ASCII)
        entry["ascii"] = diagram.toText()
        railroad.Options.TEXT_PARTS = dict(railroad.TextDiagram.PARTS_UNICODE)
        results[f"parser:{pcase['name']}"] = entry

    return results


JS_RUNNER = r"""
import { pathToFileURL } from "node:url";

const [modulePath, casesJson, parserCasesJson] = process.argv.slice(1);
const rrMod = await import(pathToFileURL(modulePath).href);
const rr = rrMod.default;
const { Options, TextDiagram, detectSyntax, parse } = rrMod;
const cases = JSON.parse(casesJson);
const parserCases = JSON.parse(parserCasesJson);

function buildLeafOpts(args) {
  const opts = {};
  if (args[1]) opts.href = args[1];
  if (args[2]) opts.title = args[2];
  if (args[3]) opts.cls = args[3];
  return opts;
}

function buildNode(spec) {
  if (typeof spec === "string") return spec;
  const [kind, ...args] = spec;
  const last = args[args.length - 1];
  const tail = last && typeof last === "object" && !Array.isArray(last) ? [args.pop()] : [];
  const styleOpt = tail[0] ?? {};
  switch (kind) {
    case "Diagram": return rr.Diagram(...args.map(buildNode), ...tail);
    case "ComplexDiagram": return rr.ComplexDiagram(...args.map(buildNode), ...tail);
    case "Sequence": return rr.Sequence(...args.map(buildNode), ...tail);
    case "Stack": return rr.Stack(...args.map(buildNode), ...tail);
    case "OptionalSequence": return rr.OptionalSequence(...args.map(buildNode), ...tail);
    case "AlternatingSequence": return rr.AlternatingSequence(...args.map(buildNode), ...tail);
    case "Choice": return rr.Choice(args[0], ...args.slice(1).map(buildNode), ...tail);
    case "MultipleChoice": return rr.MultipleChoice(args[0], args[1], ...args.slice(2).map(buildNode), ...tail);
    case "HorizontalChoice": return rr.HorizontalChoice(...args.map(buildNode), ...tail);
    case "Optional": return rr.Optional(buildNode(args[0]), args[1], ...tail);
    case "OneOrMore": return rr.OneOrMore(...args.map(buildNode), ...tail);
    case "ZeroOrMore": return rr.ZeroOrMore(buildNode(args[0]), args[1] != null ? buildNode(args[1]) : undefined, args[2], ...tail);
    case "Group": return rr.Group(...args.map(buildNode), ...tail);
    case "Start": return rr.Start({ type: args[0], label: args[1], ...styleOpt });
    case "End": return rr.End({ type: args[0], ...styleOpt });
    case "Terminal": return rr.Terminal(args[0], { ...buildLeafOpts(args), ...styleOpt });
    case "NonTerminal": return rr.NonTerminal(args[0], { ...buildLeafOpts(args), ...styleOpt });
    case "Comment": return rr.Comment(args[0], { ...buildLeafOpts(args), ...styleOpt });
    case "Skip": return rr.Skip();
    case "Block": return rr.Block({ width: args[0], up: args[1], height: args[2], down: args[3], needsSpace: args[4], ...styleOpt });
    default: throw new Error(`Unknown spec kind: ${kind}`);
  }
}

const results = {};
for (const debug of [false, true]) {
  Options.DEBUG = debug;
  for (const align of ["center", "left", "right"]) {
    Options.INTERNAL_ALIGNMENT = align;
    for (const [charsetName, charset] of [["unicode", TextDiagram.PARTS_UNICODE], ["ascii", TextDiagram.PARTS_ASCII]]) {
      Options.TEXT_PARTS = { ...charset };
      for (const c of cases) {
        Options.ALLOWED_SCHEMES = c.allowed_schemes ?? [];
        Options.ALLOW_STYLE = c.allow_style ?? false;
        const diagram = buildNode(c.spec);
        const key = `${c.name}|debug=${debug ? "True" : "False"}|${align}|${charsetName}`;
        const entry = {
          svg: diagram.toString(),
          text: diagram.toText(),
        };
        if (!debug && align === "center" && charsetName === "unicode") {
          entry.standalone = diagram.toStandalone();
          entry.standalone_custom = diagram.toStandalone(":scope { fill: red; }");
          entry.standalone_nocss = diagram.toStandalone("");
        }
        results[key] = entry;
      }
    }
  }
}
Options.DEBUG = false;
Options.INTERNAL_ALIGNMENT = "center";
Options.TEXT_PARTS = { ...TextDiagram.PARTS_UNICODE };
Options.ALLOWED_SCHEMES = [];
Options.ALLOW_STYLE = false;

for (const pc of parserCases) {
  const diagram = parse(pc.source, pc.syntax);
  const entry = {
    detected: detectSyntax(pc.source),
    svg: diagram.toString(),
    svg_allow_style: diagram.toString({ ALLOW_STYLE: true }),
    standalone: diagram.toStandalone(),
    standalone_allow_style: diagram.toStandalone(undefined, { ALLOW_STYLE: true }),
    unicode: diagram.toText(),
  };
  Options.TEXT_PARTS = { ...TextDiagram.PARTS_ASCII };
  entry.ascii = diagram.toText();
  Options.TEXT_PARTS = { ...TextDiagram.PARTS_UNICODE };
  results[`parser:${pc.name}`] = entry;
}

process.stdout.write(JSON.stringify(results));
"""


def collect_js_results(node: str) -> dict[str, Any]:
    proc = subprocess.run(
        [
            node,
            "--input-type=module",
            "-e",
            JS_RUNNER,
            str(JS_MODULE),
            json.dumps(PARITY_CASES),
            json.dumps(PARSER_PARITY_CASES),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr or proc.stdout)
    result: dict[str, Any] = json.loads(proc.stdout)
    return result


def collect_rust_results(cargo: str) -> dict[str, Any]:
    proc = subprocess.run(
        [
            cargo,
            "run",
            "--quiet",
            "--manifest-path",
            str(RUST_MANIFEST),
            "--example",
            "parity_runner",
            "--",
            json.dumps(PARITY_CASES),
            json.dumps(PARSER_PARITY_CASES),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr or proc.stdout)
    result: dict[str, Any] = json.loads(proc.stdout)
    return result


def compare_results(
    py_results: dict[str, Any], other_name: str, other_results: dict[str, Any]
) -> list[str]:
    mismatches: list[str] = []
    for key, py_val in py_results.items():
        other_val = other_results[key]
        for field, py_str in py_val.items():
            other_str = other_val[field]
            if py_str != other_str:
                diff = "".join(
                    difflib.unified_diff(
                        py_str.splitlines(keepends=True),
                        other_str.splitlines(keepends=True),
                        fromfile=f"python:{key}:{field}",
                        tofile=f"{other_name}:{key}:{field}",
                    )
                )
                mismatches.append(diff)
    return mismatches


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify byte-for-byte parity between Python, JS, and Rust railroad outputs."
    )
    parser.add_argument(
        "--require",
        action="append",
        choices=["js", "rust"],
        default=[],
        help="Fail if the specified runtime is unavailable.",
    )
    args = parser.parse_args(argv)
    required = set(args.require)

    node = shutil.which("node")
    cargo = shutil.which("cargo")

    if "js" in required and node is None:
        print("node not found on PATH; required for JS parity check.", file=sys.stderr)
        return 1
    if "rust" in required and cargo is None:
        print("cargo not found on PATH; required for Rust parity check.", file=sys.stderr)
        return 1
    if node is None and cargo is None:
        print("Neither node nor cargo found on PATH; cannot run parity check.", file=sys.stderr)
        return 1

    py_results = collect_python_results()
    targets: list[tuple[str, dict[str, Any]]] = []

    if node is not None:
        try:
            targets.append(("js", collect_js_results(node)))
        except RuntimeError as err:
            print(f"JS parity runner failed:\n{err}", file=sys.stderr)
            return 1

    if cargo is not None:
        try:
            targets.append(("rust", collect_rust_results(cargo)))
        except RuntimeError as err:
            print(f"Rust parity runner failed:\n{err}", file=sys.stderr)
            return 1

    all_mismatches: list[str] = []
    for name, other_results in targets:
        all_mismatches.extend(compare_results(py_results, name, other_results))

    if all_mismatches:
        print("\n".join(all_mismatches[:5]), file=sys.stderr)
        if len(all_mismatches) > 5:
            print(f"... and {len(all_mismatches) - 5} more mismatches.", file=sys.stderr)
        return 1

    compared = "/".join(["Python", *(name.upper() if name == "js" else name.title() for name, _ in targets)])
    print(f"Exact byte-for-byte parity verified across {len(py_results)} {compared} combinations.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
