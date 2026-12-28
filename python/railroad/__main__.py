"""Simple CLI for rendering a railroad diagram expression from the command line."""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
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
