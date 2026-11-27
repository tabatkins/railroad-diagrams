"""Cross-language parity verifier comparing Python and JS railroad outputs."""

from __future__ import annotations

import difflib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import railroad

REPO_ROOT = Path(__file__).resolve().parents[2]
JS_MODULE = REPO_ROOT / "js" / "railroad.js"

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
    {"name": "inline-style", "spec": ["Diagram", "foo", ["Style", "svg { fill: none; }"]]},
    {
        "name": "leaf-attrs-and-escaping",
        "spec": [
            "Diagram",
            ["Terminal", "<a & \"b\" 'c' [*_]>", "https://example.com?a=1&b=2<3>", 'tip & "q"', "hi"],
            ["NonTerminal", "nt", "#nt", "nt tip", ""],
            ["Comment", "note", "#c", "c tip", "dim"],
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
        railroad.DEBUG = debug
        for align in ("center", "left", "right"):
            railroad.INTERNAL_ALIGNMENT = align
            for charset_name, charset in (
                ("unicode", railroad.TextDiagram.PARTS_UNICODE),
                ("ascii", railroad.TextDiagram.PARTS_ASCII),
            ):
                railroad.TextDiagram.setFormatting(charset)
                for case in PARITY_CASES:
                    diagram = build_python_node(case["spec"])
                    key = f"{case['name']}|debug={debug}|{align}|{charset_name}"
                    entry: dict[str, str] = {
                        "svg": diagram.toSvg(),
                        "text": diagram.toText(),
                    }
                    if not debug and align == "center" and charset_name == "unicode":
                        entry["standalone"] = diagram.toStandalone()
                        entry["standalone_nocss"] = diagram.toStandalone("")
                    results[key] = entry
    railroad.DEBUG = False
    railroad.INTERNAL_ALIGNMENT = "center"
    railroad.TextDiagram.setFormatting(railroad.TextDiagram.PARTS_UNICODE)
    return results


JS_RUNNER = r"""
import { pathToFileURL } from "node:url";

const [modulePath, casesJson] = process.argv.slice(1);
const rrMod = await import(pathToFileURL(modulePath).href);
const rr = rrMod.default;
const { Options, TextDiagram } = rrMod;
const cases = JSON.parse(casesJson);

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
      TextDiagram.setFormatting(charset);
      for (const c of cases) {
        const diagram = buildNode(c.spec);
        const key = `${c.name}|debug=${debug ? "True" : "False"}|${align}|${charsetName}`;
        const entry = {
          svg: diagram.toString(),
          text: diagram.toText(),
        };
        if (!debug && align === "center" && charsetName === "unicode") {
          entry.standalone = diagram.toStandalone();
          entry.standalone_nocss = diagram.toStandalone("");
        }
        results[key] = entry;
      }
    }
  }
}
process.stdout.write(JSON.stringify(results));
"""


def main() -> int:
    node = shutil.which("node")
    if node is None:
        print("node not found on PATH; cannot run JS parity check.", file=sys.stderr)
        return 1

    py_results = collect_python_results()
    proc = subprocess.run(
        [node, "--input-type=module", "-e", JS_RUNNER, str(JS_MODULE), json.dumps(PARITY_CASES)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        print(proc.stderr or proc.stdout, file=sys.stderr)
        return proc.returncode
    js_results: dict[str, Any] = json.loads(proc.stdout)

    mismatches: list[str] = []
    for key, py_val in py_results.items():
        js_val = js_results[key]
        for field, py_str in py_val.items():
            js_str = js_val[field]
            if py_str != js_str:
                diff = "".join(
                    difflib.unified_diff(
                        py_str.splitlines(keepends=True),
                        js_str.splitlines(keepends=True),
                        fromfile=f"python:{key}:{field}",
                        tofile=f"js:{key}:{field}",
                    )
                )
                mismatches.append(diff)

    if mismatches:
        print("\n".join(mismatches[:5]), file=sys.stderr)
        if len(mismatches) > 5:
            print(f"... and {len(mismatches) - 5} more mismatches.", file=sys.stderr)
        return 1

    print(f"Exact byte-for-byte parity verified across {len(py_results)} Python/JS combinations.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
