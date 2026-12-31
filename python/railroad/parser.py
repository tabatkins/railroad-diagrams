"""Parsers for railroad diagrams: Bikeshed's indentation DSL and KDL 2.0."""

from __future__ import annotations

import dataclasses
import decimal
import math
import re
import sys
from typing import Any, Literal

import kdl

from .diagram import (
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
    Sequence,
    Skip,
    Stack,
    Start,
    Terminal,
    ZeroOrMore,
)

__all__ = [
    "ParseError",
    "detectSyntax",
    "parse",
    "parseDsl",
    "parseKdl",
]

type Syntax = Literal["auto", "dsl", "kdl", "bikeshed"]
type DetectedSyntax = Literal["dsl", "kdl"]


class ParseError(ValueError):
    """Raised when a railroad diagram description cannot be parsed."""

    def __init__(self, message: str, *, line: int | None = None) -> None:
        super().__init__(message)
        self.line = line


_BLOCK_COMMANDS: dict[str, str] = {
    "diagram": "Diagram",
    "complexdiagram": "ComplexDiagram",
    "and": "Sequence",
    "seq": "Sequence",
    "sequence": "Sequence",
    "stack": "Stack",
    "optseq": "OptionalSequence",
    "optionalsequence": "OptionalSequence",
    "altseq": "AlternatingSequence",
    "alternatingsequence": "AlternatingSequence",
    "or": "Choice",
    "choice": "Choice",
    "hchoice": "HorizontalChoice",
    "horizontalchoice": "HorizontalChoice",
    "mchoice": "MultipleChoice",
    "multiplechoice": "MultipleChoice",
    "opt": "Optional",
    "optional": "Optional",
    "plus": "OneOrMore",
    "oneormore": "OneOrMore",
    "star": "ZeroOrMore",
    "zeroormore": "ZeroOrMore",
    "group": "Group",
}

_LEAF_COMMANDS: dict[str, str] = {
    "t": "Terminal",
    "terminal": "Terminal",
    "n": "NonTerminal",
    "nonterminal": "NonTerminal",
    "c": "Comment",
    "comment": "Comment",
    "s": "Skip",
    "skip": "Skip",
    "start": "Start",
    "end": "End",
    "block": "Block",
    "style": "Style",
}

# Normalized lookup: normalized_key -> (canonical_name, is_block)
_NORMALIZED_COMMANDS: dict[str, tuple[str, bool]] = {
    **{k: (v, True) for k, v in _BLOCK_COMMANDS.items()},
    **{k: (v, False) for k, v in _LEAF_COMMANDS.items()},
}

# Fast-path direct lookup covering PascalCase, lowercase, kebab-case, and short aliases
# so common spellings avoid .lower()/.replace() allocations entirely.
_COMMAND_TABLE: dict[str, tuple[str, bool]] = {
    **_NORMALIZED_COMMANDS,
    "Diagram": ("Diagram", True),
    "ComplexDiagram": ("ComplexDiagram", True),
    "complex-diagram": ("ComplexDiagram", True),
    "And": ("Sequence", True),
    "Seq": ("Sequence", True),
    "Sequence": ("Sequence", True),
    "Stack": ("Stack", True),
    "OptSeq": ("OptionalSequence", True),
    "opt-seq": ("OptionalSequence", True),
    "OptionalSequence": ("OptionalSequence", True),
    "optional-sequence": ("OptionalSequence", True),
    "AltSeq": ("AlternatingSequence", True),
    "alt-seq": ("AlternatingSequence", True),
    "AlternatingSequence": ("AlternatingSequence", True),
    "alternating-sequence": ("AlternatingSequence", True),
    "Or": ("Choice", True),
    "Choice": ("Choice", True),
    "HChoice": ("HorizontalChoice", True),
    "h-choice": ("HorizontalChoice", True),
    "HorizontalChoice": ("HorizontalChoice", True),
    "horizontal-choice": ("HorizontalChoice", True),
    "MChoice": ("MultipleChoice", True),
    "m-choice": ("MultipleChoice", True),
    "MultipleChoice": ("MultipleChoice", True),
    "multiple-choice": ("MultipleChoice", True),
    "Opt": ("Optional", True),
    "Optional": ("Optional", True),
    "Plus": ("OneOrMore", True),
    "OneOrMore": ("OneOrMore", True),
    "one-or-more": ("OneOrMore", True),
    "Star": ("ZeroOrMore", True),
    "ZeroOrMore": ("ZeroOrMore", True),
    "zero-or-more": ("ZeroOrMore", True),
    "Group": ("Group", True),
    "T": ("Terminal", False),
    "Terminal": ("Terminal", False),
    "N": ("NonTerminal", False),
    "NonTerminal": ("NonTerminal", False),
    "non-terminal": ("NonTerminal", False),
    "Non-Terminal": ("NonTerminal", False),
    "C": ("Comment", False),
    "Comment": ("Comment", False),
    "S": ("Skip", False),
    "Skip": ("Skip", False),
    "Start": ("Start", False),
    "End": ("End", False),
    "Block": ("Block", False),
    "Style": ("Style", False),
}

_FIRST_NONBLANK_LINE_RE = re.compile(r"\S[^\r\n]*")
_DSL_HEAD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]*\s*:")
_DSL_LEAF_PRELUDE_RE = re.compile(
    r"(?:T|Terminal|N|Non-?Terminal|C|Comment|S|Skip|Start|End|Block|Style)\s+[^\s:{}\"=][^:{}\"=]*:(?:\s|$)",
    re.IGNORECASE,
)
_VALID_IDENT_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
_KDL_SINGLE_CHAR_STARTS = frozenset('("#{')
_KDL_SLASH_SECONDS = frozenset("/*-")
_KDL_PARSE_CONFIG = kdl.ParseConfig(version=2)
_KDL_HAS_ARGS_PROPS = "args" in getattr(kdl.Node, "__dataclass_fields__", ())

_MAX_DEPTH = 64

_PROPS_STYLE = frozenset({"style"})
_PROPS_TYPE = frozenset({"type", "style"})
_PROPS_LEAF = frozenset({"href", "title", "cls", "class", "style"})
_PROPS_START = frozenset({"type", "label", "style"})
_PROPS_BLOCK = frozenset({"width", "up", "height", "down", "needsSpace", "needs-space", "style"})
_PROPS_CHOICE = frozenset({"default", "normal", "style"})
_PROPS_MULTI_CHOICE = frozenset({"default", "normal", "type", "style"})
_PROPS_SKIP = frozenset({"skip", "style"})
_PROPS_LABEL = frozenset({"label", "style"})


def _normalizeCommand(name: str) -> str:
    return name.lower().replace("-", "").replace("_", "")


def _lookupCommand(name: str) -> tuple[str, bool] | None:
    entry = _COMMAND_TABLE.get(name)
    if entry is not None:
        return entry
    return _NORMALIZED_COMMANDS.get(_normalizeCommand(name))


def detectSyntax(source: str) -> DetectedSyntax:
    """Detect whether *source* uses Bikeshed's indentation DSL (``"dsl"``) or KDL 2.0 (``"kdl"``)."""
    match = _FIRST_NONBLANK_LINE_RE.search(source)
    if match is None:
        return "dsl"
    firstLine = match.group(0)
    c0 = firstLine[0]
    if c0 in _KDL_SINGLE_CHAR_STARTS or (c0 == "/" and len(firstLine) > 1 and firstLine[1] in _KDL_SLASH_SECONDS):
        return "kdl"
    if _DSL_HEAD_RE.match(firstLine) or _DSL_LEAF_PRELUDE_RE.match(firstLine):
        return "dsl"
    return "kdl"


def parse(source: str, syntax: Syntax = "auto") -> Diagram:
    """Parse a railroad diagram description in either Bikeshed DSL or KDL 2.0 syntax."""
    if syntax == "auto":
        mode: str = detectSyntax(source)
    elif syntax in ("dsl", "kdl", "bikeshed"):
        mode = syntax
    else:
        mode = syntax.lower()
        if mode == "auto":
            mode = detectSyntax(source)
    if mode in ("dsl", "bikeshed"):
        return parseDsl(source)
    if mode == "kdl":
        return parseKdl(source)
    raise ValueError(f"Unknown syntax {syntax!r}; expected 'auto', 'dsl', or 'kdl'.")


# ---------------------------------------------------------------------------
# Bikeshed indentation-based mini-language (DSL)
# ---------------------------------------------------------------------------


type _StyledLeaf = Terminal | NonTerminal | Comment | Start | End | Block


@dataclasses.dataclass(slots=True)
class _BlockFrame:
    canonical: str
    rawName: str
    prelude: str
    children: list[DiagramItem]
    styles: list[str]
    line: int
    leaf: _StyledLeaf | None = None


def _mergeStyles(styles: list[str]) -> str | None:
    return "\n".join(styles) if styles else None


def _parseDslInt(raw: str, cmd: str, line: int) -> int:
    try:
        return int(raw)
    except ValueError as err:
        raise ParseError(
            f"Line {line} - {cmd} preludes must be an integer. Got:\n{raw}",
            line=line,
        ) from err


def _parseDslBlockAttrs(text: str, line: int) -> Block:
    kwargs: dict[str, Any] = {}
    if text:
        for token in text.split():
            if "=" not in token:
                raise ParseError(
                    f"Line {line} - Block arguments must be key=value pairs. Got:\n{token}",
                    line=line,
                )
            k, v = token.split("=", 1)
            kNorm = _normalizeCommand(k)
            if kNorm in ("width", "up", "height", "down"):
                try:
                    num = float(v)
                except ValueError as err:
                    raise ParseError(
                        f"Line {line} - Block '{k}' must be a number. Got:\n{v}",
                        line=line,
                    ) from err
                if not math.isfinite(num):
                    raise ParseError(
                        f"Line {line} - Block '{k}' must be a finite number. Got:\n{v}",
                        line=line,
                    )
                kwargs[kNorm] = int(num) if num.is_integer() else num
            elif kNorm == "needsspace":
                vLow = v.lower()
                if vLow == "true":
                    kwargs["needsSpace"] = True
                elif vLow == "false":
                    kwargs["needsSpace"] = False
                else:
                    raise ParseError(
                        f"Line {line} - Block '{k}' must be 'true' or 'false'. Got:\n{v}",
                        line=line,
                    )
            else:
                raise ParseError(f"Line {line} - Unknown Block property '{k}'.", line=line)
    return Block(**kwargs)


def _buildDslDiagramNode(frame: _BlockFrame) -> Diagram:
    style = _mergeStyles(frame.styles)
    if frame.canonical == "ComplexDiagram":
        if frame.prelude:
            raise ParseError(
                f"Line {frame.line} - ComplexDiagram commands cannot have preludes.",
                line=frame.line,
            )
        return ComplexDiagram(*frame.children, style=style)
    diagramType = frame.prelude or "simple"
    if diagramType == "simple":
        return Diagram(*frame.children, style=style)
    if diagramType == "complex":
        return ComplexDiagram(*frame.children, style=style)
    raise ParseError(
        f"Line {frame.line} - Diagram preludes must be nothing, 'simple', or 'complex'. Got:\n{frame.prelude}",
        line=frame.line,
    )


def _buildDslLeaf(cmd: str, prelude: str | None, text: str, line: int) -> _StyledLeaf:
    if cmd == "Terminal":
        return Terminal(text, href=prelude)
    if cmd == "NonTerminal":
        return NonTerminal(text, href=prelude)
    if cmd == "Comment":
        return Comment(text, href=prelude)
    if cmd == "Start":
        startType = prelude or "simple"
        if startType not in ("simple", "complex"):
            raise ParseError(
                f"Line {line} - Start preludes must be nothing, 'simple', or 'complex'. Got:\n{prelude}",
                line=line,
            )
        return Start(type=startType, label=text or None)
    if cmd == "End":
        if text:
            raise ParseError(f"Line {line} - End commands cannot have text.", line=line)
        endType = prelude or "simple"
        if endType not in ("simple", "complex"):
            raise ParseError(
                f"Line {line} - End preludes must be nothing, 'simple', or 'complex'. Got:\n{prelude}",
                line=line,
            )
        return End(type=endType)
    if cmd == "Block":
        if prelude:
            raise ParseError(f"Line {line} - Block commands cannot have preludes.", line=line)
        return _parseDslBlockAttrs(text, line)
    raise ParseError(f"Line {line} - Unknown command '{cmd}'.", line=line)


def _finishDslBlock(frame: _BlockFrame) -> DiagramItem:
    style = _mergeStyles(frame.styles)
    if frame.leaf is not None:
        frame.leaf.style = style
        return frame.leaf
    cmd = frame.canonical
    line = frame.line
    prelude = frame.prelude
    children = frame.children

    if cmd == "Sequence":
        if prelude:
            raise ParseError(f"Line {line} - Sequence commands cannot have preludes.", line=line)
        if not children:
            raise ParseError(f"Line {line} - Sequence commands need at least one child.", line=line)
        return Sequence(*children, style=style)

    if cmd == "Choice":
        default = 0 if not prelude else _parseDslInt(prelude, "Choice", line)
        if not children:
            raise ParseError(f"Line {line} - Choice commands need at least one child.", line=line)
        if default < 0 or default >= len(children):
            raise ParseError(
                f"Line {line} - Choice index {default} is out of range for {len(children)} children.",
                line=line,
            )
        return Choice(default, *children, style=style)

    if cmd == "Optional":
        if prelude and prelude != "skip":
            raise ParseError(
                f"Line {line} - Optional preludes must be nothing or 'skip'. Got:\n{prelude}",
                line=line,
            )
        if len(children) != 1:
            raise ParseError(f"Line {line} - Optional commands need exactly one child.", line=line)
        return Optional(children[0], skip=(prelude == "skip"), style=style)

    if cmd == "Stack":
        if prelude:
            raise ParseError(f"Line {line} - Stack commands cannot have preludes.", line=line)
        if not children:
            raise ParseError(f"Line {line} - Stack commands need at least one child.", line=line)
        return Stack(*children, style=style)

    if cmd == "OneOrMore":
        if prelude:
            raise ParseError(f"Line {line} - OneOrMore commands cannot have preludes.", line=line)
        if not (1 <= len(children) <= 2):
            raise ParseError(f"Line {line} - OneOrMore commands must have one or two children.", line=line)
        return OneOrMore(*children, style=style)

    if cmd == "ZeroOrMore":
        if prelude and prelude != "skip":
            raise ParseError(
                f"Line {line} - ZeroOrMore preludes must be nothing or 'skip'. Got:\n{prelude}",
                line=line,
            )
        if not (1 <= len(children) <= 2):
            raise ParseError(f"Line {line} - ZeroOrMore commands must have one or two children.", line=line)
        repeat = children[1] if len(children) == 2 else None
        return ZeroOrMore(children[0], repeat=repeat, skip=(prelude == "skip"), style=style)

    if cmd == "Group":
        if prelude:
            if len(children) != 1:
                raise ParseError(
                    f"Line {line} - Group commands with a label prelude need exactly one child.",
                    line=line,
                )
            return Group(children[0], prelude, style=style)
        if not (1 <= len(children) <= 2):
            raise ParseError(f"Line {line} - Group commands must have one or two children.", line=line)
        return Group(children[0], children[1] if len(children) == 2 else None, style=style)

    if cmd == "OptionalSequence":
        if prelude:
            raise ParseError(f"Line {line} - OptionalSequence commands cannot have preludes.", line=line)
        if not children:
            raise ParseError(f"Line {line} - OptionalSequence commands need at least one child.", line=line)
        return OptionalSequence(*children, style=style)

    if cmd == "AlternatingSequence":
        if prelude:
            raise ParseError(f"Line {line} - AlternatingSequence commands cannot have preludes.", line=line)
        if len(children) != 2:
            raise ParseError(
                f"Line {line} - AlternatingSequence commands need exactly two children.",
                line=line,
            )
        return AlternatingSequence(children[0], children[1], style=style)

    if cmd == "HorizontalChoice":
        if prelude:
            raise ParseError(f"Line {line} - HorizontalChoice commands cannot have preludes.", line=line)
        if not children:
            raise ParseError(f"Line {line} - HorizontalChoice commands need at least one child.", line=line)
        return HorizontalChoice(*children, style=style)

    if cmd == "MultipleChoice":
        parts = prelude.split() if prelude else []
        default = 0
        mcType = "any"
        if len(parts) == 1:
            if parts[0] in ("any", "all"):
                mcType = parts[0]
            else:
                default = _parseDslInt(parts[0], "MultipleChoice", line)
        elif len(parts) == 2:
            default = _parseDslInt(parts[0], "MultipleChoice", line)
            if parts[1] not in ("any", "all"):
                raise ParseError(
                    f"Line {line} - MultipleChoice type must be 'any' or 'all'. Got:\n{parts[1]}",
                    line=line,
                )
            mcType = parts[1]
        elif len(parts) > 2:
            raise ParseError(
                f"Line {line} - MultipleChoice prelude must be '[index] [any|all]'. Got:\n{prelude}",
                line=line,
            )
        if not children:
            raise ParseError(f"Line {line} - MultipleChoice commands need at least one child.", line=line)
        if default < 0 or default >= len(children):
            raise ParseError(
                f"Line {line} - MultipleChoice index {default} is out of range for {len(children)} children.",
                line=line,
            )
        return MultipleChoice(default, mcType, *children, style=style)

    raise ParseError(f"Line {line} - Unknown command '{frame.rawName}'.", line=line)


def parseDsl(source: str) -> Diagram:
    """Parse Bikeshed's significant-whitespace railroad diagram mini-language."""
    rawLines = source.splitlines()
    initialIndent: str | None = None
    initialLen = 0
    indentText: str | None = None
    indentLen = 0
    indentChar = ""

    root = _BlockFrame(canonical="__root__", rawName="Diagram", prelude="", children=[], styles=[], line=0)
    stack: list[_BlockFrame] = [root]
    hasRootDiagram = False
    lastIndent = 0
    prevChildless: str | None = None
    prevChildlessLine = 0

    for lineNum, rawLine in enumerate(rawLines, 1):
        if not rawLine or rawLine.isspace():
            continue

        lineLen = len(rawLine)
        if initialIndent is None:
            pos = 0
            while pos < lineLen and rawLine[pos].isspace():
                pos += 1
            initialIndent = rawLine[:pos]
            initialLen = pos
            indent = 0
        else:
            if initialLen:
                if not rawLine.startswith(initialIndent):
                    raise ParseError(
                        f"Inconsistent indentation: line {lineNum} is indented less than the first line.",
                        line=lineNum,
                    )
                pos = initialLen
            else:
                pos = 0

            if indentText is None:
                if rawLine[pos].isspace():
                    wsEnd = pos + 1
                    while wsEnd < lineLen and rawLine[wsEnd].isspace():
                        wsEnd += 1
                    indentText = rawLine[pos:wsEnd]
                    indentLen = wsEnd - pos
                    indentChar = indentText if indentLen == 1 else ""
                    indent = 1
                    pos = wsEnd
                else:
                    indent = 0
            else:
                indent = 0
                if indentChar:
                    while pos < lineLen and rawLine[pos] == indentChar:
                        indent += 1
                        pos += 1
                else:
                    while rawLine.startswith(indentText, pos):
                        indent += 1
                        pos += indentLen
                while pos < lineLen and rawLine[pos].isspace():
                    pos += 1

        if indent > lastIndent + 1:
            raise ParseError(
                f"Line {lineNum} jumps more than 1 indent level from the previous line:\n{rawLine[pos:].strip()}",
                line=lineNum,
            )

        if prevChildless is not None and indent == lastIndent + 1:
            raise ParseError(
                f"Line {prevChildlessLine} - {prevChildless} commands cannot have children.",
                line=prevChildlessLine,
            )

        colon = rawLine.find(":", pos)
        if colon == -1:
            raise ParseError(
                f"Line {lineNum} doesn't contain a valid railroad-diagram command. Got:\n{rawLine[pos:].strip()}",
                line=lineNum,
            )

        head = rawLine[pos:colon].strip()
        if not head:
            raise ParseError(
                f"Line {lineNum} doesn't contain a valid railroad-diagram command. Got:\n{rawLine[pos:].strip()}",
                line=lineNum,
            )

        headParts = head.split(None, 1)
        rawName = headParts[0]
        beforeColon = headParts[1] if len(headParts) == 2 else None

        entry = _COMMAND_TABLE.get(rawName)
        if entry is None:
            entry = _NORMALIZED_COMMANDS.get(_normalizeCommand(rawName))
            if entry is None:
                if _VALID_IDENT_RE.fullmatch(rawName):
                    raise ParseError(f"Line {lineNum} - Unknown command '{rawName}'.", line=lineNum)
                raise ParseError(
                    f"Line {lineNum} doesn't contain a valid railroad-diagram command. Got:\n{rawLine[pos:].strip()}",
                    line=lineNum,
                )

        canonical, isBlock = entry
        afterColon = rawLine[colon + 1 :].strip()

        while len(stack) > indent + 1:
            finished = stack.pop()
            if finished.canonical in ("Diagram", "ComplexDiagram"):
                if len(stack) > 1:
                    raise ParseError(
                        f"Line {finished.line} - {finished.canonical} cannot be nested inside another command.",
                        line=finished.line,
                    )
                raise ParseError(
                    f"Line {finished.line} - {finished.canonical} must be the sole top-level command.",
                    line=finished.line,
                )
            stack[-1].children.append(_finishDslBlock(finished))

        if stack[-1].leaf is not None and canonical != "Style":
            parent = stack[-1]
            raise ParseError(
                f"Line {parent.line} - {parent.canonical} commands can only have Style children.",
                line=parent.line,
            )

        lastIndent = indent

        if isBlock:
            if beforeColon is not None:
                raise ParseError(
                    f"Line {lineNum} doesn't match the grammar 'Command: optional-prelude'. Got:\n{rawLine[pos:].strip()}",
                    line=lineNum,
                )
            if canonical in ("Diagram", "ComplexDiagram"):
                if indent > 0:
                    raise ParseError(
                        f"Line {lineNum} - {canonical} cannot be nested inside another command.",
                        line=lineNum,
                    )
                if root.children or root.styles:
                    raise ParseError(
                        f"Line {lineNum} - {canonical} must be the sole top-level command.",
                        line=lineNum,
                    )
                hasRootDiagram = True
            elif len(stack) - (1 if hasRootDiagram else 0) > _MAX_DEPTH:
                raise ParseError(
                    f"Line {lineNum} - Maximum nesting depth of {_MAX_DEPTH} exceeded.",
                    line=lineNum,
                )
            stack.append(_BlockFrame(canonical, rawName, afterColon, [], [], lineNum))
            prevChildless = None
        elif canonical == "Style":
            if beforeColon:
                raise ParseError(f"Line {lineNum} - Style commands cannot have preludes.", line=lineNum)
            stack[-1].styles.append(afterColon)
            prevChildless = "Style"
            prevChildlessLine = lineNum
        elif canonical == "Skip":
            if beforeColon:
                raise ParseError(f"Line {lineNum} - Skip commands cannot have preludes.", line=lineNum)
            if afterColon:
                raise ParseError(f"Line {lineNum} - Skip commands cannot have text.", line=lineNum)
            stack[-1].children.append(Skip())
            prevChildless = "Skip"
            prevChildlessLine = lineNum
        else:
            leaf = _buildDslLeaf(canonical, beforeColon, afterColon, lineNum)
            stack.append(_BlockFrame(canonical, rawName, "", [], [], lineNum, leaf))
            prevChildless = None

    while len(stack) > 1:
        finished = stack.pop()
        if finished.canonical in ("Diagram", "ComplexDiagram"):
            if len(stack) > 1:
                raise ParseError(
                    f"Line {finished.line} - {finished.canonical} cannot be nested inside another command.",
                    line=finished.line,
                )
            if root.children or root.styles:
                raise ParseError(
                    f"Line {finished.line} - {finished.canonical} must be the sole top-level command.",
                    line=finished.line,
                )
            return _buildDslDiagramNode(finished)
        stack[-1].children.append(_finishDslBlock(finished))

    return Diagram(*root.children, style=_mergeStyles(root.styles))


# ---------------------------------------------------------------------------
# KDL 2.0 parser
# ---------------------------------------------------------------------------


def _unwrapKdlValue(val: Any) -> Any:
    if isinstance(val, kdl.Value):
        return val.value
    return val


def _kdlNodeParts(node: Any) -> tuple[list[Any], dict[str, Any]]:
    """Extract positional args and properties across kdl-py 1.3.0 (entries) and 1.3.1+/1.4+ (args/props)."""
    if _KDL_HAS_ARGS_PROPS:
        rawArgs: list[Any] = node.args
        rawProps: dict[str, Any] = node.props
        args = [_unwrapKdlValue(v) for v in rawArgs] if any(isinstance(v, kdl.Value) for v in rawArgs) else rawArgs
        props = (
            {k: _unwrapKdlValue(v) for k, v in rawProps.items()}
            if rawProps and any(isinstance(v, kdl.Value) for v in rawProps.values())
            else rawProps
        )
        return args, props
    args = []
    props = {}
    for key, val in node.entries:
        unwrapped = _unwrapKdlValue(val)
        if key is None:
            args.append(unwrapped)
        else:
            props[key] = unwrapped
    return args, props


def _kdlRejectProps(props: dict[str, Any], cmd: str) -> None:
    if props:
        firstKey = next(iter(props))
        raise ParseError(f"{cmd} does not accept property '{firstKey}'.")


def _kdlCheckNoExtraProps(props: dict[str, Any], allowed: frozenset[str], cmd: str) -> None:
    if props:
        for key in props:
            if key not in allowed:
                raise ParseError(f"{cmd} does not accept property '{key}'.")


def _kdlExpectStr(val: Any, context: str) -> str:
    if not isinstance(val, str):
        raise ParseError(f"{context} must be a string, got {type(val).__name__}.")
    return val


def _kdlExpectInt(val: Any, context: str) -> int:
    if isinstance(val, bool):
        raise ParseError(f"{context} must be an integer, got bool.")
    if isinstance(val, int):
        if val < -sys.maxsize - 1 or val > sys.maxsize:
            # Avoid formatting val: huge radix ints can exceed Python's int_max_str_digits.
            raise ParseError(f"{context} integer is out of range.")
        return val
    if isinstance(val, float | decimal.Decimal):
        fval = float(val)
        if math.isfinite(fval) and fval.is_integer():
            return int(fval)
    raise ParseError(f"{context} must be an integer, got {val!r}.")


def _kdlExpectNumber(val: Any, context: str) -> int | float:
    if isinstance(val, bool):
        raise ParseError(f"{context} must be a number, got bool.")
    if isinstance(val, int):
        try:
            float(val)
        except OverflowError as err:
            # Avoid formatting val: huge hex ints can exceed Python's int_max_str_digits.
            raise ParseError(f"{context} must be a finite number (integer out of range).") from err
        return val
    if isinstance(val, float | decimal.Decimal):
        fval = float(val)
        if math.isfinite(fval):
            return int(fval) if fval.is_integer() else fval
    raise ParseError(f"{context} must be a finite number, got {val!r}.")


def _kdlExpectBool(val: Any, context: str) -> bool:
    if not isinstance(val, bool):
        raise ParseError(f"{context} must be a boolean, got {type(val).__name__}.")
    return val


def _kdlExpectSkip(val: Any, cmd: str) -> bool:
    if isinstance(val, bool):
        return val
    if val == "skip":
        return True
    got = repr(val) if isinstance(val, str) else type(val).__name__
    raise ParseError(f"{cmd} skip option must be a boolean or 'skip', got {got}.")


def _parseKdlStyle(node: Any) -> str:
    if node.nodes:
        raise ParseError("Style nodes cannot have children.")
    args, props = _kdlNodeParts(node)
    _kdlRejectProps(props, "Style")
    if len(args) != 1:
        raise ParseError("Style requires exactly one CSS string argument.")
    return _kdlExpectStr(args[0], "Style css")


def _splitKdlChildren(rawChildren: list[Any], props: dict[str, Any], cmd: str) -> tuple[list[Any], str | None]:
    children: list[Any] = []
    styles: list[str] = []
    if "style" in props:
        styles.append(_kdlExpectStr(props["style"], f"{cmd} 'style'"))
    for child in rawChildren:
        entry = _lookupCommand(child.name)
        if entry is not None and entry[0] == "Style":
            styles.append(_parseKdlStyle(child))
        else:
            children.append(child)
    return children, _mergeStyles(styles)


def parseKdl(source: str) -> Diagram:
    """Parse a KDL 2.0 railroad diagram description."""
    try:
        doc = kdl.parse(source, _KDL_PARSE_CONFIG)
    except kdl.ParseError as err:
        raise ParseError(f"Invalid KDL: {err}") from err

    nodes = doc.nodes
    if not nodes:
        return Diagram()

    if len(nodes) == 1:
        firstEntry = _lookupCommand(nodes[0].name)
        if firstEntry is not None and firstEntry[0] in ("Diagram", "ComplexDiagram"):
            return _buildKdlDiagramNode(nodes[0], firstEntry[0])

    items: list[DiagramItem] = []
    styles: list[str] = []
    for node in nodes:
        entry = _lookupCommand(node.name)
        if entry is not None and entry[0] in ("Diagram", "ComplexDiagram"):
            raise ParseError(f"{entry[0]} must be the sole top-level node.")
        if entry is not None and entry[0] == "Style":
            styles.append(_parseKdlStyle(node))
        else:
            items.append(_buildKdlItem(node, entry))
    return Diagram(*items, style=_mergeStyles(styles))


def _buildKdlDiagramNode(node: Any, canonical: str) -> Diagram:
    args, props = _kdlNodeParts(node)
    children, style = _splitKdlChildren(node.nodes, props, canonical)
    items = [_buildKdlItem(c) for c in children]

    if canonical == "ComplexDiagram":
        if args:
            raise ParseError("ComplexDiagram does not accept positional arguments.")
        _kdlCheckNoExtraProps(props, _PROPS_STYLE, "ComplexDiagram")
        return ComplexDiagram(*items, style=style)

    _kdlCheckNoExtraProps(props, _PROPS_TYPE, "Diagram")
    if len(args) > 1:
        raise ParseError("Diagram accepts at most one positional argument ('simple' or 'complex').")
    if args and "type" in props:
        raise ParseError("Diagram cannot specify both a positional type argument and a 'type' property.")
    if args:
        diagramType = _kdlExpectStr(args[0], "Diagram type")
    elif "type" in props:
        diagramType = _kdlExpectStr(props["type"], "Diagram 'type'")
    else:
        diagramType = "simple"

    if diagramType == "simple":
        return Diagram(*items, style=style)
    if diagramType == "complex":
        return ComplexDiagram(*items, style=style)
    raise ParseError(f"Diagram type must be 'simple' or 'complex', got {diagramType!r}.")


def _buildKdlLeaf(
    cmd: str,
    clsFactory: type[Terminal] | type[NonTerminal] | type[Comment],
    args: list[Any],
    props: dict[str, Any],
    children: list[Any],
    style: str | None,
) -> DiagramItem:
    if children:
        raise ParseError(f"{cmd} nodes can only have Style children.")
    if len(args) != 1:
        raise ParseError(f"{cmd} requires exactly one text argument.")
    text = _kdlExpectStr(args[0], f"{cmd} text")
    if not props:
        return clsFactory(text, style=style)
    _kdlCheckNoExtraProps(props, _PROPS_LEAF, cmd)
    if "cls" in props and "class" in props:
        raise ParseError(f"{cmd} cannot specify both 'cls' and 'class' properties.")
    href = _kdlExpectStr(props["href"], f"{cmd} 'href'") if "href" in props else None
    title = _kdlExpectStr(props["title"], f"{cmd} 'title'") if "title" in props else None
    clsRaw = props["cls"] if "cls" in props else props.get("class")
    cls = _kdlExpectStr(clsRaw, f"{cmd} 'cls'") if clsRaw is not None else ""
    return clsFactory(text, href=href, title=title, cls=cls, style=style)


def _buildKdlItem(node: Any, entry: tuple[str, bool] | None = None, depth: int = 0) -> DiagramItem:
    if entry is None:
        entry = _lookupCommand(node.name)
    if entry is None:
        raise ParseError(f"Unknown node '{node.name}'.")
    cmd, isBlock = entry
    if cmd in ("Diagram", "ComplexDiagram"):
        raise ParseError(f"{cmd} cannot be nested inside another node.")
    nextDepth = depth + 1
    if isBlock and nextDepth > _MAX_DEPTH:
        raise ParseError(f"Maximum nesting depth of {_MAX_DEPTH} exceeded.")

    args, props = _kdlNodeParts(node)
    if cmd == "Skip":
        if args:
            raise ParseError("Skip does not accept arguments.")
        _kdlRejectProps(props, "Skip")
        if node.nodes:
            raise ParseError("Skip nodes cannot have children.")
        return Skip()
    children, style = _splitKdlChildren(node.nodes, props, cmd)

    if cmd == "Terminal":
        return _buildKdlLeaf("Terminal", Terminal, args, props, children, style)
    if cmd == "NonTerminal":
        return _buildKdlLeaf("NonTerminal", NonTerminal, args, props, children, style)
    if cmd == "Comment":
        return _buildKdlLeaf("Comment", Comment, args, props, children, style)

    if cmd == "Sequence":
        if args:
            raise ParseError("Sequence does not accept positional arguments.")
        _kdlCheckNoExtraProps(props, _PROPS_STYLE, "Sequence")
        if not children:
            raise ParseError("Sequence requires at least one child.")
        return Sequence(*[_buildKdlItem(c, None, nextDepth) for c in children], style=style)

    if cmd == "Choice":
        _kdlCheckNoExtraProps(props, _PROPS_CHOICE, "Choice")
        if "default" in props and "normal" in props:
            raise ParseError("Choice cannot specify both 'default' and 'normal'.")
        if len(args) > 1:
            raise ParseError("Choice accepts at most one positional argument (default index).")
        if args and ("default" in props or "normal" in props):
            raise ParseError("Choice cannot specify both a positional index and a 'default'/'normal' property.")
        if args:
            default = _kdlExpectInt(args[0], "Choice index")
        elif "default" in props:
            default = _kdlExpectInt(props["default"], "Choice 'default'")
        elif "normal" in props:
            default = _kdlExpectInt(props["normal"], "Choice 'normal'")
        else:
            default = 0
        if not children:
            raise ParseError("Choice requires at least one child.")
        if default < 0 or default >= len(children):
            raise ParseError(f"Choice index {default} is out of range for {len(children)} children.")
        return Choice(default, *[_buildKdlItem(c, None, nextDepth) for c in children], style=style)

    if cmd == "Optional":
        _kdlCheckNoExtraProps(props, _PROPS_SKIP, "Optional")
        if len(args) > 1:
            raise ParseError("Optional accepts at most one positional argument ('skip' or boolean).")
        if args and "skip" in props:
            raise ParseError("Optional cannot specify both a positional argument and a 'skip' property.")
        if args:
            skip = _kdlExpectSkip(args[0], "Optional")
        elif "skip" in props:
            skip = _kdlExpectSkip(props["skip"], "Optional")
        else:
            skip = False
        if len(children) != 1:
            raise ParseError("Optional requires exactly one child.")
        return Optional(_buildKdlItem(children[0], None, nextDepth), skip=skip, style=style)

    if cmd == "Stack":
        if args:
            raise ParseError("Stack does not accept positional arguments.")
        _kdlCheckNoExtraProps(props, _PROPS_STYLE, "Stack")
        if not children:
            raise ParseError("Stack requires at least one child.")
        return Stack(*[_buildKdlItem(c, None, nextDepth) for c in children], style=style)

    if cmd == "OneOrMore":
        if args:
            raise ParseError("OneOrMore does not accept positional arguments.")
        _kdlCheckNoExtraProps(props, _PROPS_STYLE, "OneOrMore")
        if not (1 <= len(children) <= 2):
            raise ParseError("OneOrMore requires one or two children.")
        return OneOrMore(*[_buildKdlItem(c, None, nextDepth) for c in children], style=style)

    if cmd == "ZeroOrMore":
        _kdlCheckNoExtraProps(props, _PROPS_SKIP, "ZeroOrMore")
        if len(args) > 1:
            raise ParseError("ZeroOrMore accepts at most one positional argument ('skip' or boolean).")
        if args and "skip" in props:
            raise ParseError("ZeroOrMore cannot specify both a positional argument and a 'skip' property.")
        if args:
            skip = _kdlExpectSkip(args[0], "ZeroOrMore")
        elif "skip" in props:
            skip = _kdlExpectSkip(props["skip"], "ZeroOrMore")
        else:
            skip = False
        if not (1 <= len(children) <= 2):
            raise ParseError("ZeroOrMore requires one or two children.")
        built = [_buildKdlItem(c, None, nextDepth) for c in children]
        repeat = built[1] if len(built) == 2 else None
        return ZeroOrMore(built[0], repeat=repeat, skip=skip, style=style)

    if cmd == "Group":
        _kdlCheckNoExtraProps(props, _PROPS_LABEL, "Group")
        if len(args) > 1:
            raise ParseError("Group accepts at most one positional argument (label).")
        if args and "label" in props:
            raise ParseError("Group cannot specify both a positional label argument and a 'label' property.")
        if args:
            groupLabel: str | None = _kdlExpectStr(args[0], "Group label")
        elif "label" in props:
            groupLabel = _kdlExpectStr(props["label"], "Group 'label'")
        else:
            groupLabel = None
        if groupLabel is not None:
            if len(children) != 1:
                raise ParseError("Group with a label argument/property requires exactly one child.")
            return Group(_buildKdlItem(children[0], None, nextDepth), groupLabel, style=style)
        if not (1 <= len(children) <= 2):
            raise ParseError("Group requires one or two children.")
        built = [_buildKdlItem(c, None, nextDepth) for c in children]
        return Group(built[0], built[1] if len(built) == 2 else None, style=style)

    if cmd == "Start":
        if children:
            raise ParseError("Start nodes can only have Style children.")
        _kdlCheckNoExtraProps(props, _PROPS_START, "Start")
        if len(args) > 1:
            raise ParseError("Start accepts at most one positional argument (label).")
        if args and "label" in props:
            raise ParseError("Start cannot specify both a positional label argument and a 'label' property.")
        startType = _kdlExpectStr(props["type"], "Start 'type'") if "type" in props else "simple"
        if startType not in ("simple", "complex"):
            raise ParseError(f"Start type must be 'simple' or 'complex', got {startType!r}.")
        if args:
            label: str | None = _kdlExpectStr(args[0], "Start label")
        elif "label" in props:
            label = _kdlExpectStr(props["label"], "Start 'label'")
        else:
            label = None
        return Start(type=startType, label=label or None, style=style)

    if cmd == "End":
        if children:
            raise ParseError("End nodes can only have Style children.")
        _kdlCheckNoExtraProps(props, _PROPS_TYPE, "End")
        if len(args) > 1:
            raise ParseError("End accepts at most one positional argument ('simple' or 'complex').")
        if args and "type" in props:
            raise ParseError("End cannot specify both a positional type argument and a 'type' property.")
        if args:
            endType = _kdlExpectStr(args[0], "End type")
        elif "type" in props:
            endType = _kdlExpectStr(props["type"], "End 'type'")
        else:
            endType = "simple"
        if endType not in ("simple", "complex"):
            raise ParseError(f"End type must be 'simple' or 'complex', got {endType!r}.")
        return End(type=endType, style=style)

    if cmd == "Block":
        if children:
            raise ParseError("Block nodes can only have Style children.")
        if args:
            raise ParseError("Block does not accept positional arguments.")
        _kdlCheckNoExtraProps(props, _PROPS_BLOCK, "Block")
        if "needsSpace" in props and "needs-space" in props:
            raise ParseError("Block cannot specify both 'needsSpace' and 'needs-space'.")
        kwargs: dict[str, Any] = {}
        for prop in ("width", "up", "height", "down"):
            if prop in props:
                kwargs[prop] = _kdlExpectNumber(props[prop], f"Block '{prop}'")
        if "needsSpace" in props:
            kwargs["needsSpace"] = _kdlExpectBool(props["needsSpace"], "Block 'needsSpace'")
        elif "needs-space" in props:
            kwargs["needsSpace"] = _kdlExpectBool(props["needs-space"], "Block 'needs-space'")
        return Block(**kwargs, style=style)

    if cmd == "OptionalSequence":
        if args:
            raise ParseError("OptionalSequence does not accept positional arguments.")
        _kdlCheckNoExtraProps(props, _PROPS_STYLE, "OptionalSequence")
        if not children:
            raise ParseError("OptionalSequence requires at least one child.")
        return OptionalSequence(*[_buildKdlItem(c, None, nextDepth) for c in children], style=style)

    if cmd == "AlternatingSequence":
        if args:
            raise ParseError("AlternatingSequence does not accept positional arguments.")
        _kdlCheckNoExtraProps(props, _PROPS_STYLE, "AlternatingSequence")
        if len(children) != 2:
            raise ParseError("AlternatingSequence requires exactly two children.")
        return AlternatingSequence(
            _buildKdlItem(children[0], None, nextDepth),
            _buildKdlItem(children[1], None, nextDepth),
            style=style,
        )

    if cmd == "HorizontalChoice":
        if args:
            raise ParseError("HorizontalChoice does not accept positional arguments.")
        _kdlCheckNoExtraProps(props, _PROPS_STYLE, "HorizontalChoice")
        if not children:
            raise ParseError("HorizontalChoice requires at least one child.")
        return HorizontalChoice(*[_buildKdlItem(c, None, nextDepth) for c in children], style=style)

    if cmd == "MultipleChoice":
        _kdlCheckNoExtraProps(props, _PROPS_MULTI_CHOICE, "MultipleChoice")
        if "default" in props and "normal" in props:
            raise ParseError("MultipleChoice cannot specify both 'default' and 'normal'.")
        if len(args) > 2:
            raise ParseError("MultipleChoice accepts at most two positional arguments ([default] [type]).")

        posDefault: int | None = None
        posType: str | None = None
        for arg in args:
            if isinstance(arg, str):
                if posType is not None:
                    raise ParseError("MultipleChoice received multiple type arguments.")
                posType = arg
            else:
                if posDefault is not None:
                    raise ParseError("MultipleChoice received multiple index arguments.")
                posDefault = _kdlExpectInt(arg, "MultipleChoice index")

        if posDefault is not None and ("default" in props or "normal" in props):
            raise ParseError("MultipleChoice cannot specify both a positional index and 'default'/'normal'.")
        if posType is not None and "type" in props:
            raise ParseError("MultipleChoice cannot specify both a positional type and a 'type' property.")

        if posDefault is not None:
            default = posDefault
        elif "default" in props:
            default = _kdlExpectInt(props["default"], "MultipleChoice 'default'")
        elif "normal" in props:
            default = _kdlExpectInt(props["normal"], "MultipleChoice 'normal'")
        else:
            default = 0

        if posType is not None:
            mcType = posType
        elif "type" in props:
            mcType = _kdlExpectStr(props["type"], "MultipleChoice 'type'")
        else:
            mcType = "any"

        if mcType not in ("any", "all"):
            raise ParseError(f"MultipleChoice type must be 'any' or 'all', got {mcType!r}.")
        if not children:
            raise ParseError("MultipleChoice requires at least one child.")
        if default < 0 or default >= len(children):
            raise ParseError(f"MultipleChoice index {default} is out of range for {len(children)} children.")
        return MultipleChoice(default, mcType, *[_buildKdlItem(c, None, nextDepth) for c in children], style=style)

    raise ParseError(f"Unknown node '{node.name}'.")
