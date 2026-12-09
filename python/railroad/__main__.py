"""Simple CLI for rendering a railroad diagram expression from the command line."""

from __future__ import annotations

import argparse
import sys

import railroad


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m railroad",
        description="Render a railroad diagram expression to SVG or text.",
    )
    parser.add_argument(
        "mode",
        nargs="?",
        default="svg",
        choices=["svg", "standalone", "unicode", "ascii"],
        help="Output format (default: svg).",
    )
    parser.add_argument(
        "-s",
        "--syntax",
        default="expr",
        choices=["expr", "auto", "dsl", "kdl"],
        help="Input syntax (default: expr).",
    )
    parser.add_argument(
        "-e",
        "--expr",
        help="Diagram source string (reads from stdin if omitted).",
    )
    args = parser.parse_args(argv)

    source = args.expr if args.expr is not None else sys.stdin.read()
    if args.syntax == "expr":
        namespace = {name: getattr(railroad, name) for name in railroad.__all__}
        diagram = eval(source, {"__builtins__": {}}, namespace)  # noqa: S307
        if not isinstance(diagram, railroad.Diagram):
            raise TypeError(f"Expression must evaluate to a Diagram, got {type(diagram).__name__}.")
    else:
        diagram = railroad.parse(source, syntax=args.syntax)

    if args.mode == "svg":
        diagram.writeSvg(sys.stdout.write)
    elif args.mode == "standalone":
        diagram.writeStandalone(sys.stdout.write)
    elif args.mode == "ascii":
        diagram.writeText(
            sys.stdout.write,
            options=railroad.RailroadOptions(TEXT_PARTS=railroad.TextDiagram.PARTS_ASCII),
        )
    elif args.mode == "unicode":
        diagram.writeText(
            sys.stdout.write,
            options=railroad.RailroadOptions(TEXT_PARTS=railroad.TextDiagram.PARTS_UNICODE),
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
