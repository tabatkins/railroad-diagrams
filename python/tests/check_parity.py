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
        "name": "optional-sequence",
        "spec": [
            "Diagram",
            ["OptionalSequence", "1", ["Choice", 2, "2", "3", "4", "5"], ["Stack", "6", "7"], "8"],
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
    {"name": "inline-style", "spec": ["Diagram", "foo", ["Style", ":scope { fill: none; }"]]},
    {
        "name": "inline-style-allowed",
        "allow_style": True,
        "spec": ["Diagram", "foo", ["Style", ":scope { fill: none; }"]],
    },
    {"name": "inline-style-empty", "allow_style": True, "spec": ["Diagram", "foo", ["Style", ""]]},
    {
        "name": "inline-style-nested",
        "spec": [
            "Diagram",
            ["Style", ":scope { background: ivory; }"],
            ["Sequence", "a", ["Style", "path { stroke: red; }"], "b"],
            ["Style", "text { fill: navy; }"],
        ],
    },
    {
        "name": "inline-style-nested-allowed",
        "allow_style": True,
        "spec": [
            "Diagram",
            ["Style", ":scope { background: ivory; }"],
            ["Sequence", "a", ["Style", "path { stroke: red; }"], "b"],
            ["Style", "text { fill: navy; }"],
        ],
    },
    {
        "name": "inline-style-escaping",
        "allow_style": True,
        "spec": [
            "Diagram",
            "foo",
            [
                "Style",
                "svg > path { fill: red; } @media (width < 600px) { g { & rect { fill: blue; } } }\n"
                r'/* ]]]]> */</style></STYLE ></StYlE/x><script>1</script> "\</style> \]]>"',
            ],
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
    if kind == "Diagram":
        return railroad.Diagram(*(build_python_node(a) for a in args))
    if kind == "ComplexDiagram":
        return railroad.ComplexDiagram(*(build_python_node(a) for a in args))
    if kind == "Sequence":
        return railroad.Sequence(*(build_python_node(a) for a in args))
    if kind == "Stack":
        return railroad.Stack(*(build_python_node(a) for a in args))
    if kind == "OptionalSequence":
        return railroad.OptionalSequence(*(build_python_node(a) for a in args))
    if kind == "AlternatingSequence":
        return railroad.AlternatingSequence(*(build_python_node(a) for a in args))
    if kind == "Choice":
        return railroad.Choice(args[0], *(build_python_node(a) for a in args[1:]))
    if kind == "MultipleChoice":
        return railroad.MultipleChoice(args[0], args[1], *(build_python_node(a) for a in args[2:]))
    if kind == "HorizontalChoice":
        return railroad.HorizontalChoice(*(build_python_node(a) for a in args))
    if kind == "Optional":
        return railroad.Optional(build_python_node(args[0]), *(args[1:]))
    if kind == "OneOrMore":
        return railroad.OneOrMore(*(build_python_node(a) for a in args))
    if kind == "ZeroOrMore":
        item = build_python_node(args[0])
        rep = build_python_node(args[1]) if len(args) > 1 and args[1] is not None else None
        skip = args[2] if len(args) > 2 else False
        return railroad.ZeroOrMore(item, rep, skip)
    if kind == "Group":
        return railroad.Group(*(build_python_node(a) for a in args))
    if kind == "Start":
        return railroad.Start(type=args[0], label=args[1])
    if kind == "Terminal":
        return railroad.Terminal(*args)
    if kind == "NonTerminal":
        return railroad.NonTerminal(*args)
    if kind == "Comment":
        return railroad.Comment(*args)
    if kind == "Skip":
        return railroad.Skip()
    if kind == "Block":
        return railroad.Block(*args)
    if kind == "Style":
        return railroad.Style(args[0])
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
  switch (kind) {
    case "Diagram": return rr.Diagram(...args.map(buildNode));
    case "ComplexDiagram": return rr.ComplexDiagram(...args.map(buildNode));
    case "Sequence": return rr.Sequence(...args.map(buildNode));
    case "Stack": return rr.Stack(...args.map(buildNode));
    case "OptionalSequence": return rr.OptionalSequence(...args.map(buildNode));
    case "AlternatingSequence": return rr.AlternatingSequence(...args.map(buildNode));
    case "Choice": return rr.Choice(args[0], ...args.slice(1).map(buildNode));
    case "MultipleChoice": return rr.MultipleChoice(args[0], args[1], ...args.slice(2).map(buildNode));
    case "HorizontalChoice": return rr.HorizontalChoice(...args.map(buildNode));
    case "Optional": return rr.Optional(buildNode(args[0]), args[1]);
    case "OneOrMore": return rr.OneOrMore(...args.map(buildNode));
    case "ZeroOrMore": return rr.ZeroOrMore(buildNode(args[0]), args[1] != null ? buildNode(args[1]) : undefined, args[2]);
    case "Group": return rr.Group(...args.map(buildNode));
    case "Start": return rr.Start({ type: args[0], label: args[1] });
    case "Terminal": return rr.Terminal(args[0], buildLeafOpts(args));
    case "NonTerminal": return rr.NonTerminal(args[0], buildLeafOpts(args));
    case "Comment": return rr.Comment(args[0], buildLeafOpts(args));
    case "Skip": return rr.Skip();
    case "Block": return rr.Block({ width: args[0], up: args[1], height: args[2], down: args[3], needsSpace: args[4] });
    case "Style": return rr.Style(args[0]);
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
