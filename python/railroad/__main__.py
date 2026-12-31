"""CLI for rendering railroad diagrams from Bikeshed DSL or KDL 2.0 to SVG or text."""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname

import railroad


def _getVersion() -> str:
    dist = importlib.metadata.distribution("railroad-diagrams")
    version = dist.version
    directUrlText = dist.read_text("direct_url.json")
    if directUrlText is None:
        return version
    try:
        directUrl = json.loads(directUrlText)
    except json.JSONDecodeError:
        return version
    if not isinstance(directUrl, dict):
        return version
    dirInfo = directUrl.get("dir_info")
    url = directUrl.get("url")
    if not (isinstance(dirInfo, dict) and dirInfo.get("editable") is True and isinstance(url, str)):
        return version
    parsed = urlparse(url)
    if parsed.scheme != "file" or parsed.netloc not in ("", "localhost"):
        return version
    repoDir = Path(url2pathname(parsed.path))
    if not (repoDir / ".git").exists():
        return version
    env = {
        k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")
    }
    try:
        status = subprocess.run(
            ["git", "--no-optional-locks", "status", "--porcelain"],
            cwd=repoDir,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if status.returncode != 0:
            return version
        if status.stdout.strip():
            return f"{version}-dirty"
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=repoDir,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return version
    shortHash = result.stdout.strip()
    if result.returncode != 0 or not shortHash:
        return version
    return f"{version}-{shortHash}"


_TERMINAL_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")


def _parseScheme(value: str) -> str:
    if not value:
        raise argparse.ArgumentTypeError("scheme must not be empty.")
    return value


def _parseMaxTextCells(value: str) -> int | None:
    if value == "none":
        return None
    if not (value.isascii() and value.isdigit()):
        raise argparse.ArgumentTypeError(f"expected a non-negative integer or 'none', got {value!r}.")
    try:
        return int(value)
    except ValueError as err:
        raise argparse.ArgumentTypeError("value is too large; use 'none' to disable the limit.") from err


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m railroad",
        description="Render a Bikeshed DSL or KDL 2.0 railroad diagram to SVG or text.",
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
        default="auto",
        choices=["auto", "dsl", "kdl"],
        help="Input syntax (default: auto).",
    )
    parser.add_argument(
        "-e",
        "--expr",
        help="Diagram source string (reads from stdin if omitted).",
    )
    parser.add_argument(
        "--allow-style",
        action="store_true",
        help="Emit inline <style> elements for node styles (wrapped in @scope; trusted input only).",
    )
    parser.add_argument(
        "--allow-scheme",
        action="append",
        default=[],
        metavar="SCHEME",
        type=_parseScheme,
        help="Allow an extra href URL scheme without trailing ':' (repeatable; http/https always allowed).",
    )
    parser.add_argument(
        "--max-text-cells",
        default=railroad.RailroadOptions().MAX_TEXT_CELLS,
        metavar="N|none",
        type=_parseMaxTextCells,
        help="Maximum text diagram cells (width * height), or 'none' to disable (default: 1000000).",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="store_true",
        help="Show version and exit.",
    )
    args = parser.parse_args(argv)

    if args.version:
        sys.stdout.write(f"railroad-diagrams {_getVersion()}\n")
        return 0

    source = args.expr if args.expr is not None else sys.stdin.read()
    diagram = railroad.parse(source, syntax=args.syntax)

    options = railroad.RailroadOptions(
        TEXT_PARTS=railroad.TextDiagram.PARTS_ASCII if args.mode == "ascii" else railroad.TextDiagram.PARTS_UNICODE,
        ALLOWED_SCHEMES=set(args.allow_scheme),
        ALLOW_STYLE=args.allow_style,
        MAX_TEXT_CELLS=args.max_text_cells,
    )

    if args.mode == "svg":
        diagram.writeSvg(sys.stdout.write, options=options)
    elif args.mode == "standalone":
        diagram.writeStandalone(sys.stdout.write, options=options)
    elif args.mode in ("ascii", "unicode"):
        sys.stdout.write(_TERMINAL_CONTROL_RE.sub("\ufffd", diagram.toText(options=options)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
