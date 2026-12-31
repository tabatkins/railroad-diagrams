from __future__ import annotations

import io
import math as Math
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from . import diagram as ast
from .options import Options, RailroadOptions
from .text import TextDiagram

type WriterF = Callable[[str], Any]
type AttrsT = dict[str, Any]
type SvgChild = SvgElement | Path | str

DEFAULT_STYLE = """\
svg.railroad-diagram {
\tbackground-color: hsl(30,20%,95%);
}
svg.railroad-diagram path {
\tstroke-width: 3;
\tstroke: black;
\tfill: rgba(0,0,0,0);
}
svg.railroad-diagram text {
\tfont: bold 14px monospace;
\ttext-anchor: middle;
\twhite-space: pre;
}
svg.railroad-diagram text.diagram-text {
\tfont-size: 12px;
}
svg.railroad-diagram text.diagram-arrow {
\tfont-size: 16px;
}
svg.railroad-diagram text.label {
\ttext-anchor: start;
}
svg.railroad-diagram text.comment {
\tfont: italic 12px monospace;
}
svg.railroad-diagram g.non-terminal text {
\t/*font-style: italic;*/
}
svg.railroad-diagram rect {
\tstroke-width: 3;
\tstroke: black;
\tfill: hsl(120,100%,90%);
}
svg.railroad-diagram rect.group-box {
\tstroke: gray;
\tstroke-dasharray: 10 5;
\tfill: none;
}
svg.railroad-diagram path.diagram-text {
\tstroke-width: 3;
\tstroke: black;
\tfill: white;
\tcursor: help;
}
svg.railroad-diagram g.diagram-text:hover path.diagram-text {
\tfill: #eee;
}
"""

_SCOPED_DEFAULT_STYLE = (
    DEFAULT_STYLE.replace("svg.railroad-diagram {", ":scope {").replace("svg.railroad-diagram ", "").removesuffix("\n")
)

_DEBUG_TYPE_NAMES: dict[str, str] = {
    "OptionalSequence": "optseq",
    "AlternatingSequence": "altseq",
}


def formatNum(val: float) -> str:
    if isinstance(val, int):
        return str(val)
    if Math.isfinite(val) and val.is_integer():
        return str(int(val))
    return str(val)


_XML_ILLEGAL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def _sanitizeXmlText(val: str) -> str:
    return _XML_ILLEGAL_RE.sub("\ufffd", val)


def escapeAttr(val: str | float) -> str:
    if isinstance(val, str):
        return (
            _sanitizeXmlText(val).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
        )
    return formatNum(val)


def escapeHtml(val: str) -> str:
    return _sanitizeXmlText(val).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _escapeStyle(val: str) -> str:
    # CSS-escape `]]>` and `</` so stylesheet text cannot close the CDATA section
    # (XML / HTML5 foreign content) or a `<style>` element (HTML raw-text parsers),
    # and replace XML 1.0-illegal characters with U+FFFD.
    return _sanitizeXmlText(val).replace("]]>", r"]]\>").replace("</", r"<\/")


_C0_CONTROL_OR_SPACE = "".join(chr(c) for c in range(0x21))
_ASCII_TAB_OR_NEWLINE = str.maketrans("", "", "\t\r\n")


def _isAllowedScheme(scheme: str, allowedSchemes: Iterable[str]) -> bool:
    if scheme in ("http", "https"):
        return True
    if isinstance(allowedSchemes, str):
        raise TypeError("ALLOWED_SCHEMES must be an iterable of scheme strings, not a str.")
    return any(s.isascii() and s.lower() == scheme for s in allowedSchemes)


def _isAllowedHref(href: str, allowedSchemes: Iterable[str]) -> bool:
    try:
        parsed = urlsplit(href)
        _ = parsed.port
    except ValueError:
        return False
    if parsed.scheme:
        return _isAllowedScheme(parsed.scheme, allowedSchemes)
    if parsed.netloc:
        return False
    # urllib.parse follows RFC 3986 and leaves netloc empty for `//`, `///host`,
    # `/\host`, `\/host`, and `\\host`, whereas browsers (WHATWG URL) treat any
    # leading pair of `/` or `\` (after stripping leading C0 controls/space and
    # ASCII tab/LF/CR) as a protocol-relative authority on http(s) bases.
    cleaned = href.lstrip(_C0_CONTROL_OR_SPACE).translate(_ASCII_TAB_OR_NEWLINE)
    return not (len(cleaned) >= 2 and cleaned[0] in "/\\" and cleaned[1] in "/\\")


def _escapeUrl(val: str) -> str:
    # Strip leading/trailing ASCII whitespace (WHATWG Infra, a subset of what
    # URL parsers already trim, so non-ASCII whitespace like NBSP cannot be
    # stripped to expose a scheme), then percent-encode XML 1.0-illegal
    # characters and remaining XML-normalized whitespace (tab, LF, CR; all of
    # U+0000..U+001F). ASCII spaces and existing percent-escapes stay intact;
    # XML attribute escaping (&, <, >, ") stays in escapeAttr().
    out: list[str] = []
    for ch in val.strip("\t\n\x0c\r "):
        cp = ord(ch)
        if cp < 0x20:
            out.append(f"%{cp:02X}")
        elif 0xD800 <= cp <= 0xDFFF:
            out.append("%EF%BF%BD")
        elif cp == 0xFFFE:
            out.append("%EF%BF%BE")
        elif cp == 0xFFFF:
            out.append("%EF%BF%BF")
        else:
            out.append(ch)
    return "".join(out)


def _addLeafText(el: SvgElement, text: SvgElement, href: str | None, opts: RailroadOptions) -> None:
    if href is not None:
        if _isAllowedHref(href, opts.ALLOWED_SCHEMES):
            link = SvgElement("a", {"xlink:href": _escapeUrl(href)}).addTo(el)
            text.addTo(link)
            return
        text.attrs["data-bad-url"] = _sanitizeXmlText(href)
    text.addTo(el)


def determineGaps(
    outer: float, inner: float, options: RailroadOptions | None = None
) -> tuple[float, float]:
    opts = Options if options is None else options
    diff = outer - inner
    if opts.INTERNAL_ALIGNMENT == "left":
        return 0, diff
    elif opts.INTERNAL_ALIGNMENT == "right":
        return diff, 0
    else:
        return diff / 2, diff / 2


class SvgElement:
    """Lightweight SVG element node produced by laying out a diagram AST."""

    def __init__(
        self,
        name: str,
        attrs: AttrsT | None = None,
        text: str | None = None,
        *,
        _raw: bool = False,
    ) -> None:
        self.name = name
        self.attrs: AttrsT = dict(attrs) if attrs else {}
        self.children: list[SvgChild] = [str(text)] if text is not None and text != "" else []
        self._raw = _raw

    @classmethod
    def _rawStyle(cls, css: str) -> SvgElement:
        return cls("style", text=f"@scope {{\n{css}\n}}", _raw=True)

    def addTo(self, parent: SvgElement) -> SvgElement:
        parent.children.append(self)
        return self

    def writeSvg(self, write: WriterF) -> None:
        if self._raw:
            body = _escapeStyle("".join(str(child) for child in self.children))
            write(f"<{self.name}>/* <![CDATA[ */\n{body}\n/* ]]> */\n</{self.name}>\n")
            return
        write(f"<{self.name}")
        for name, value in sorted(self.attrs.items()):
            write(f' {name}="{escapeAttr(value)}"')
        if not self.children:
            write(" />\n")
            return
        write(">")
        if self.name in ("g", "svg"):
            write("\n")
        for child in self.children:
            if isinstance(child, SvgElement | Path):
                child.writeSvg(write)
            else:
                write(escapeHtml(str(child)))
        write(f"</{self.name}>\n")

    def toSvg(self) -> str:
        buf = io.StringIO()
        self.writeSvg(buf.write)
        return buf.getvalue()

    def writeStandalone(self, write: WriterF, css: str | None = None) -> None:
        style_css = _SCOPED_DEFAULT_STYLE if css is None else css
        attrs = {
            **self.attrs,
            "xmlns": "http://www.w3.org/2000/svg",
            "xmlns:xlink": "http://www.w3.org/1999/xlink",
        }
        el = SvgElement(self.name, attrs)
        el.children = [SvgElement._rawStyle(style_css), *self.children] if style_css else list(self.children)
        el.writeSvg(write)

    def toStandalone(self, css: str | None = None) -> str:
        buf = io.StringIO()
        self.writeStandalone(buf.write, css=css)
        return buf.getvalue()

    def __str__(self) -> str:
        return self.toSvg()

    def __repr__(self) -> str:
        return f"SvgElement({self.name!r}, {self.attrs!r}, {self.children!r})"


class Path:
    def __init__(self, x: float, y: float, options: RailroadOptions | None = None) -> None:
        self.x = x
        self.y = y
        self._options = options
        self.attrs = {"d": f"M{formatNum(x)} {formatNum(y)}"}

    def m(self, x: float, y: float) -> Path:
        self.attrs["d"] += f"m{formatNum(x)} {formatNum(y)}"
        return self

    def l(self, x: float, y: float) -> Path:
        self.attrs["d"] += f"l{formatNum(x)} {formatNum(y)}"
        return self

    def h(self, val: float) -> Path:
        self.attrs["d"] += f"h{formatNum(val)}"
        return self

    def right(self, val: float) -> Path:
        return self.h(max(0, val))

    def left(self, val: float) -> Path:
        return self.h(-max(0, val))

    def v(self, val: float) -> Path:
        self.attrs["d"] += f"v{formatNum(val)}"
        return self

    def down(self, val: float) -> Path:
        return self.v(max(0, val))

    def up(self, val: float) -> Path:
        return self.v(-max(0, val))

    def arc_8(self, start: str, dir: str) -> Path:
        # 1/8 of a circle
        arc = (Options if self._options is None else self._options).AR
        s2 = 1 / Math.sqrt(2) * arc
        s2inv = arc - s2
        sweep = "1" if dir == "cw" else "0"
        arc_s = formatNum(arc)
        path = f"a {arc_s} {arc_s} 0 0 {sweep} "
        sd = start + dir
        offset: list[float]
        if sd == "ncw":
            offset = [s2, s2inv]
        elif sd == "necw":
            offset = [s2inv, s2]
        elif sd == "ecw":
            offset = [-s2inv, s2]
        elif sd == "secw":
            offset = [-s2, s2inv]
        elif sd == "scw":
            offset = [-s2, -s2inv]
        elif sd == "swcw":
            offset = [-s2inv, -s2]
        elif sd == "wcw":
            offset = [s2inv, -s2]
        elif sd == "nwcw":
            offset = [s2, -s2inv]
        elif sd == "nccw":
            offset = [-s2, s2inv]
        elif sd == "nwccw":
            offset = [-s2inv, s2]
        elif sd == "wccw":
            offset = [s2inv, s2]
        elif sd == "swccw":
            offset = [s2, s2inv]
        elif sd == "sccw":
            offset = [s2, -s2inv]
        elif sd == "seccw":
            offset = [s2inv, -s2]
        elif sd == "eccw":
            offset = [-s2inv, -s2]
        elif sd == "neccw":
            offset = [-s2, -s2inv]
        else:
            raise ValueError(f"Unknown arc_8 direction: {sd!r}")

        path += " ".join(formatNum(x) for x in offset)
        self.attrs["d"] += path
        return self

    def arc(self, sweep: str) -> Path:
        ar = (Options if self._options is None else self._options).AR
        x = ar
        y = ar
        if sweep[0] == "e" or sweep[1] == "w":
            x *= -1
        if sweep[0] == "s" or sweep[1] == "n":
            y *= -1
        cw = 1 if sweep in ("ne", "es", "sw", "wn") else 0
        arc_s = formatNum(ar)
        self.attrs["d"] += f"a{arc_s} {arc_s} 0 0 {cw} {formatNum(x)} {formatNum(y)}"
        return self

    def addTo(self, parent: SvgElement) -> Path:
        parent.children.append(self)
        return self

    def writeSvg(self, write: WriterF) -> None:
        write("<path")
        for name, value in sorted(self.attrs.items()):
            write(f' {name}="{escapeAttr(value)}"')
        write(" />\n")

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        return TextDiagram(0, 0, [])

    def __repr__(self) -> str:
        return f"Path({self.x!r}, {self.y!r})"


@dataclass
class _LayoutNode:
    node: ast.DiagramItem
    width: float
    height: float
    up: float
    down: float
    needsSpace: bool
    items: list[_LayoutNode] = field(default_factory=list)
    separators: list[float] = field(default_factory=list)
    innerWidth: float = 0
    upperTrack: float = 0
    lowerTrack: float = 0
    item: _LayoutNode | None = None
    rep: _LayoutNode | None = None
    label: _LayoutNode | None = None
    boxUp: float = 0


def _addDebug(el: SvgElement, layout: _LayoutNode, opts: RailroadOptions) -> None:
    if not opts.DEBUG:
        return
    el.attrs["data-updown"] = f"{formatNum(layout.up)} {formatNum(layout.height)} {formatNum(layout.down)}"
    cls_name = type(layout.node).__name__
    el.attrs["data-type"] = _DEBUG_TYPE_NAMES.get(cls_name, cls_name.lower())


def _addStyle(el: SvgElement, style: str | None, opts: RailroadOptions) -> None:
    if opts.ALLOW_STYLE and style:
        SvgElement._rawStyle(style).addTo(el)


def _horizontalChoiceItemWidths(items: list[_LayoutNode], ar: float) -> list[float]:
    # The upper track's entry and lower track's exit each span 2*ar horizontally,
    # while the outer baseline tracks are only ar (plus ar after a tall last item),
    # so the first and flat last items must be at least ar wide to avoid backtracking.
    last = len(items) - 1
    widths: list[float] = []
    for i, item in enumerate(items):
        w = item.width + (20 if item.needsSpace else 0)
        if i == 0 or (i == last and item.height <= 0):
            w = max(ar, w)
        widths.append(w)
    return widths


def _measureNode(node: ast.DiagramItem, opts: RailroadOptions) -> _LayoutNode:
    ar = opts.AR
    vs = opts.VS
    if isinstance(node, ast.Sequence):
        items = [_measureNode(item, opts) for item in node.items]
        up: float = 0
        down: float = 0
        height: float = 0
        width: float = 0
        for item in items:
            width += item.width + (20 if item.needsSpace else 0)
            up = max(up, item.up - height)
            height += item.height
            down = max(down - item.height, item.down)
        if items:
            if items[0].needsSpace:
                width -= 10
            if items[-1].needsSpace:
                width -= 10
        return _LayoutNode(node=node, width=width, height=height, up=up, down=down, needsSpace=True, items=items)
    if isinstance(node, ast.Stack):
        items = [_measureNode(item, opts) for item in node.items]
        width = max(item.width + (20 if item.needsSpace else 0) for item in items)
        if len(items) > 1:
            width += ar * 2
        up = items[0].up
        down = items[-1].down
        height = 0
        last = len(items) - 1
        for i, item in enumerate(items):
            height += item.height
            if i > 0:
                height += max(ar * 2, item.up + vs)
            if i < last:
                height += max(ar * 2, item.down + vs)
        return _LayoutNode(node=node, width=width, height=height, up=up, down=down, needsSpace=True, items=items)
    if isinstance(node, ast.OptionalSequence):
        items = [_measureNode(item, opts) for item in node.items]
        width = 0
        up = 0
        height = sum(item.height for item in items)
        down = items[0].down
        heightSoFar: float = 0
        for i, item in enumerate(items):
            up = max(up, max(ar * 2, item.up + vs) - heightSoFar)
            heightSoFar += item.height
            if i > 0:
                down = max(height + down, heightSoFar + max(ar * 2, item.down + vs)) - height
            itemWidth = item.width + (10 if item.needsSpace else 0)
            if i == 0:
                width += ar + max(itemWidth, ar)
            else:
                width += ar * 2 + max(itemWidth, ar) + ar
        return _LayoutNode(node=node, width=width, height=height, up=up, down=down, needsSpace=False, items=items)
    if isinstance(node, ast.AlternatingSequence):
        first = _measureNode(node.items[0], opts)
        second = _measureNode(node.items[1], opts)
        arcX = 1 / Math.sqrt(2) * ar * 2
        arcY = (1 - 1 / Math.sqrt(2)) * ar * 2
        crossY = max(ar, vs)
        crossX = (crossY - arcY) + arcX
        firstOut = max(ar + ar, crossY / 2 + ar + ar, crossY / 2 + vs + first.down)
        up = firstOut + first.height + first.up
        secondIn = max(ar + ar, crossY / 2 + ar + ar, crossY / 2 + vs + second.up)
        down = secondIn + second.height + second.down
        firstWidth = (20 if first.needsSpace else 0) + first.width
        secondWidth = (20 if second.needsSpace else 0) + second.width
        width = 2 * ar + max(firstWidth, crossX, secondWidth) + 2 * ar
        return _LayoutNode(
            node=node, width=width, height=0, up=up, down=down, needsSpace=False, items=[first, second]
        )
    if isinstance(node, ast.Choice):
        items = [_measureNode(item, opts) for item in node.items]
        default = node.normal
        width = max(item.width for item in items) + ar * 4
        separators: list[float] = [vs] * (len(items) - 1)
        up = 0
        for i in range(default - 1, -1, -1):
            arcs = ar * 2 if i == default - 1 else ar
            item = items[i]
            lowerItem = items[i + 1]
            entryDelta = lowerItem.up + vs + item.down + item.height
            exitDelta = lowerItem.height + lowerItem.up + vs + item.down
            separator = vs
            if exitDelta < arcs or entryDelta < arcs:
                separator += max(arcs - entryDelta, arcs - exitDelta)
            separators[i] = separator
            up += lowerItem.up + separator + item.down + item.height
        up += items[0].up
        height = items[default].height
        down = 0
        for i in range(default + 1, len(items)):
            arcs = ar * 2 if i == default + 1 else ar
            item = items[i]
            upperItem = items[i - 1]
            entryDelta = upperItem.height + upperItem.down + vs + item.up
            exitDelta = upperItem.down + vs + item.up + item.height
            separator = vs
            if entryDelta < arcs or exitDelta < arcs:
                separator += max(arcs - entryDelta, arcs - exitDelta)
            separators[i - 1] = separator
            down += upperItem.down + separator + item.up + item.height
        down += items[-1].down
        return _LayoutNode(
            node=node,
            width=width,
            height=height,
            up=up,
            down=down,
            needsSpace=False,
            items=items,
            separators=separators,
        )
    if isinstance(node, ast.MultipleChoice):
        items = [_measureNode(item, opts) for item in node.items]
        default = node.normal
        innerWidth = max(item.width for item in items)
        width = 30 + ar + innerWidth + ar + 20
        up = items[0].up
        down = items[-1].down
        height = items[default].height
        for i, item in enumerate(items):
            minimum = 10 + ar if i in (default - 1, default + 1) else ar
            if i < default:
                up += max(minimum, item.height + item.down + vs + items[i + 1].up)
            elif i > default:
                down += max(minimum, item.up + vs + items[i - 1].down + items[i - 1].height)
        down -= items[default].height
        return _LayoutNode(
            node=node,
            width=width,
            height=height,
            up=up,
            down=down,
            needsSpace=True,
            items=items,
            innerWidth=innerWidth,
        )
    if isinstance(node, ast.HorizontalChoice):
        items = [_measureNode(item, opts) for item in node.items]
        allButLast = items[:-1]
        middles = items[1:-1]
        first = items[0]
        lastItem = items[-1]
        itemWidths = _horizontalChoiceItemWidths(items, ar)
        width = ar + ar * 2 * (len(items) - 1) + sum(itemWidths) + (ar if lastItem.height > 0 else 0) + ar
        upperTrack = max(ar * 2, vs, max(item.up for item in allButLast) + vs)
        up = max(upperTrack, lastItem.up)
        middleTrack = max(
            (item.height + max(item.down + vs, ar * 2) for item in middles),
            default=0,
        )
        lowerTrack = max(ar * 2, vs, middleTrack, lastItem.height + lastItem.down + vs)
        if first.height < lowerTrack:
            lowerTrack = max(lowerTrack, first.height + ar * 2)
        down = max(lowerTrack, first.height + first.down)
        return _LayoutNode(
            node=node,
            width=width,
            height=0,
            up=up,
            down=down,
            needsSpace=False,
            items=items,
            upperTrack=upperTrack,
            lowerTrack=lowerTrack,
        )
    if isinstance(node, ast.OneOrMore):
        item = _measureNode(node.item, opts)
        rep = _measureNode(node.rep, opts)
        width = max(item.width, rep.width) + ar * 2
        down = max(ar * 2, item.down + vs + rep.up + rep.height + rep.down)
        return _LayoutNode(
            node=node, width=width, height=item.height, up=item.up, down=down, needsSpace=True, item=item, rep=rep
        )
    if isinstance(node, ast.Group):
        item = _measureNode(node.item, opts)
        label = _measureNode(node.label, opts) if node.label is not None else None
        width = max(item.width + (20 if item.needsSpace else 0), label.width if label else 0, ar * 2)
        boxUp = max(item.up + vs, ar)
        up = boxUp + label.up + label.height + label.down if label else boxUp
        down = max(item.down + vs, ar)
        return _LayoutNode(
            node=node,
            width=width,
            height=item.height,
            up=up,
            down=down,
            needsSpace=True,
            item=item,
            label=label,
            boxUp=boxUp,
        )
    if isinstance(node, ast.Start):
        width = max(20, len(node.label) * opts.CHAR_WIDTH + 10) if node.label else 20
        return _LayoutNode(node=node, width=width, height=0, up=10, down=10, needsSpace=False)
    if isinstance(node, ast.End):
        return _LayoutNode(node=node, width=20, height=0, up=10, down=10, needsSpace=False)
    if isinstance(node, ast.Terminal | ast.NonTerminal):
        width = len(node.text) * opts.CHAR_WIDTH + 20
        return _LayoutNode(node=node, width=width, height=0, up=11, down=11, needsSpace=True)
    if isinstance(node, ast.Comment):
        width = len(node.text) * opts.COMMENT_CHAR_WIDTH + 10
        return _LayoutNode(node=node, width=width, height=0, up=8, down=8, needsSpace=True)
    if isinstance(node, ast.Skip):
        return _LayoutNode(node=node, width=0, height=0, up=0, down=0, needsSpace=False)
    if isinstance(node, ast.Block):
        return _LayoutNode(
            node=node,
            width=ast._clampBlockDim(node.width),
            height=ast._clampBlockDim(node.height),
            up=ast._clampBlockDim(node.up),
            down=ast._clampBlockDim(node.down),
            needsSpace=node.needsSpace,
        )
    raise TypeError(f"Unknown diagram item: {node!r}")


def _layoutInto(parent: SvgElement, m: _LayoutNode, x: float, y: float, width: float, opts: RailroadOptions) -> None:
    node = m.node
    ar = opts.AR
    vs = opts.VS
    if isinstance(node, ast.Sequence):
        el = SvgElement("g", {"class": "sequence"})
        _addDebug(el, m, opts)
        leftGap, rightGap = determineGaps(width, m.width, opts)
        Path(x, y, opts).h(leftGap).addTo(el)
        Path(x + leftGap + m.width, y + m.height, opts).h(rightGap).addTo(el)
        x += leftGap
        for i, item in enumerate(m.items):
            if item.needsSpace and i > 0:
                Path(x, y, opts).h(10).addTo(el)
                x += 10
            _layoutInto(el, item, x, y, item.width, opts)
            x += item.width
            y += item.height
            if item.needsSpace and i < len(m.items) - 1:
                Path(x, y, opts).h(10).addTo(el)
                x += 10
        _addStyle(el, node.style, opts)
        el.addTo(parent)
        return
    if isinstance(node, ast.Stack):
        el = SvgElement("g", {"class": "stack"})
        _addDebug(el, m, opts)
        leftGap, rightGap = determineGaps(width, m.width, opts)
        Path(x, y, opts).h(leftGap).addTo(el)
        x += leftGap
        xInitial = x
        if len(m.items) > 1:
            Path(x, y, opts).h(ar).addTo(el)
            x += ar
        innerWidth = m.width - (ar * 2 if len(m.items) > 1 else 0)
        for i, item in enumerate(m.items):
            _layoutInto(el, item, x, y, innerWidth, opts)
            x += innerWidth
            y += item.height
            if i != len(m.items) - 1:
                (
                    Path(x, y, opts)
                    .arc("ne")
                    .down(max(0, item.down + vs - ar * 2))
                    .arc("es")
                    .left(innerWidth)
                    .arc("nw")
                    .down(max(0, m.items[i + 1].up + vs - ar * 2))
                    .arc("ws")
                    .addTo(el)
                )
                y += max(item.down + vs, ar * 2) + max(m.items[i + 1].up + vs, ar * 2)
                x = xInitial + ar
        if len(m.items) > 1:
            Path(x, y, opts).h(ar).addTo(el)
            x += ar
        Path(x, y, opts).h(rightGap).addTo(el)
        _addStyle(el, node.style, opts)
        el.addTo(parent)
        return
    if isinstance(node, ast.OptionalSequence):
        el = SvgElement("g", {"class": "optional-sequence"})
        _addDebug(el, m, opts)
        leftGap, rightGap = determineGaps(width, m.width, opts)
        Path(x, y, opts).right(leftGap).addTo(el)
        Path(x + leftGap + m.width, y + m.height, opts).right(rightGap).addTo(el)
        x += leftGap
        upperLineY = y - m.up
        last = len(m.items) - 1
        for i, item in enumerate(m.items):
            itemSpace = 10 if item.needsSpace else 0
            itemWidth = item.width + itemSpace
            if i == 0:
                (
                    Path(x, y, opts)
                    .arc("se")
                    .up(y - upperLineY - ar * 2)
                    .arc("wn")
                    .right(itemWidth - ar)
                    .arc("ne")
                    .down(y + item.height - upperLineY - ar * 2)
                    .arc("ws")
                    .addTo(el)
                )
                Path(x, y, opts).right(itemSpace + ar).addTo(el)
                _layoutInto(el, item, x + itemSpace + ar, y, item.width, opts)
                x += itemWidth + ar
                y += item.height
            elif i < last:
                (
                    Path(x, upperLineY, opts)
                    .right(ar * 2 + max(itemWidth, ar) + ar)
                    .arc("ne")
                    .down(y - upperLineY + item.height - ar * 2)
                    .arc("ws")
                    .addTo(el)
                )
                Path(x, y, opts).right(ar * 2).addTo(el)
                _layoutInto(el, item, x + ar * 2, y, item.width, opts)
                Path(x + item.width + ar * 2, y + item.height, opts).right(itemSpace + ar).addTo(el)
                (
                    Path(x, y, opts)
                    .arc("ne")
                    .down(item.height + max(item.down + vs, ar * 2) - ar * 2)
                    .arc("ws")
                    .right(itemWidth - ar)
                    .arc("se")
                    .up(item.down + vs - ar * 2)
                    .arc("wn")
                    .addTo(el)
                )
                x += ar * 2 + max(itemWidth, ar) + ar
                y += item.height
            else:
                Path(x, y, opts).right(ar * 2).addTo(el)
                _layoutInto(el, item, x + ar * 2, y, item.width, opts)
                Path(x + ar * 2 + item.width, y + item.height, opts).right(itemSpace + ar).addTo(el)
                (
                    Path(x, y, opts)
                    .arc("ne")
                    .down(item.height + max(item.down + vs, ar * 2) - ar * 2)
                    .arc("ws")
                    .right(itemWidth - ar)
                    .arc("se")
                    .up(item.down + vs - ar * 2)
                    .arc("wn")
                    .addTo(el)
                )
        _addStyle(el, node.style, opts)
        el.addTo(parent)
        return
    if isinstance(node, ast.AlternatingSequence):
        el = SvgElement("g", {"class": "alternating-sequence"})
        _addDebug(el, m, opts)
        leftGap, rightGap = determineGaps(width, m.width, opts)
        Path(x, y, opts).right(leftGap).addTo(el)
        x += leftGap
        Path(x + m.width, y, opts).right(rightGap).addTo(el)
        first, second = m.items

        firstIn = m.up - first.up
        firstOut = m.up - first.up - first.height
        Path(x, y, opts).arc("se").up(firstIn - 2 * ar).arc("wn").addTo(el)
        _layoutInto(el, first, x + 2 * ar, y - firstIn, m.width - 4 * ar, opts)
        Path(x + m.width - 2 * ar, y - firstOut, opts).arc("ne").down(firstOut - 2 * ar).arc("ws").addTo(el)

        secondIn = m.down - second.down - second.height
        secondOut = m.down - second.down
        Path(x, y, opts).arc("ne").down(secondIn - 2 * ar).arc("ws").addTo(el)
        _layoutInto(el, second, x + 2 * ar, y + secondIn, m.width - 4 * ar, opts)
        Path(x + m.width - 2 * ar, y + secondOut, opts).arc("se").up(secondOut - 2 * ar).arc("wn").addTo(el)

        arcX = 1 / Math.sqrt(2) * ar * 2
        arcY = (1 - 1 / Math.sqrt(2)) * ar * 2
        crossY = max(ar, vs)
        crossX = (crossY - arcY) + arcX
        crossBar = (m.width - 4 * ar - crossX) / 2
        (
            Path(x + ar, y - crossY / 2 - ar, opts)
            .arc("ws")
            .right(crossBar)
            .arc_8("n", "cw")
            .l(crossX - arcX, crossY - arcY)
            .arc_8("sw", "ccw")
            .right(crossBar)
            .arc("ne")
            .addTo(el)
        )
        (
            Path(x + ar, y + crossY / 2 + ar, opts)
            .arc("wn")
            .right(crossBar)
            .arc_8("s", "ccw")
            .l(crossX - arcX, -(crossY - arcY))
            .arc_8("nw", "cw")
            .right(crossBar)
            .arc("se")
            .addTo(el)
        )
        _addStyle(el, node.style, opts)
        el.addTo(parent)
        return
    if isinstance(node, ast.Choice):
        el = SvgElement("g", {"class": "choice"})
        _addDebug(el, m, opts)
        leftGap, rightGap = determineGaps(width, m.width, opts)
        Path(x, y, opts).h(leftGap).addTo(el)
        Path(x + leftGap + m.width, y + m.height, opts).h(rightGap).addTo(el)
        x += leftGap
        innerWidth = m.width - ar * 4
        default = node.normal

        distanceFromY: float = 0
        for i in range(default - 1, -1, -1):
            item = m.items[i]
            lowerItem = m.items[i + 1]
            distanceFromY += lowerItem.up + m.separators[i] + item.down + item.height
            Path(x, y, opts).arc("se").up(distanceFromY - ar * 2).arc("wn").addTo(el)
            _layoutInto(el, item, x + ar * 2, y - distanceFromY, innerWidth, opts)
            (
                Path(x + ar * 2 + innerWidth, y - distanceFromY + item.height, opts)
                .arc("ne")
                .down(distanceFromY - item.height + m.height - ar * 2)
                .arc("ws")
                .addTo(el)
            )

        Path(x, y, opts).right(ar * 2).addTo(el)
        _layoutInto(el, m.items[default], x + ar * 2, y, innerWidth, opts)
        Path(x + ar * 2 + innerWidth, y + m.height, opts).right(ar * 2).addTo(el)

        distanceFromY = 0
        for i in range(default + 1, len(m.items)):
            item = m.items[i]
            upperItem = m.items[i - 1]
            distanceFromY += upperItem.height + upperItem.down + m.separators[i - 1] + item.up
            Path(x, y, opts).arc("ne").down(distanceFromY - ar * 2).arc("ws").addTo(el)
            _layoutInto(el, item, x + ar * 2, y + distanceFromY, innerWidth, opts)
            (
                Path(x + ar * 2 + innerWidth, y + distanceFromY + item.height, opts)
                .arc("se")
                .up(distanceFromY - ar * 2 + item.height - m.height)
                .arc("wn")
                .addTo(el)
            )
        _addStyle(el, node.style, opts)
        el.addTo(parent)
        return
    if isinstance(node, ast.MultipleChoice):
        el = SvgElement("g", {"class": "multiple-choice"})
        _addDebug(el, m, opts)
        leftGap, rightGap = determineGaps(width, m.width, opts)
        Path(x, y, opts).right(leftGap).addTo(el)
        Path(x + leftGap + m.width, y + m.height, opts).right(rightGap).addTo(el)
        x += leftGap
        default = node.normal
        normal = m.items[default]

        distanceFromY = 0
        for i in range(default - 1, -1, -1):
            item = m.items[i]
            if i == default - 1:
                distanceFromY = max(10 + ar, normal.up + vs + item.down + item.height)
            Path(x + 30, y, opts).up(distanceFromY - ar).arc("wn").addTo(el)
            _layoutInto(el, item, x + 30 + ar, y - distanceFromY, m.innerWidth, opts)
            (
                Path(x + 30 + ar + m.innerWidth, y - distanceFromY + item.height, opts)
                .arc("ne")
                .down(distanceFromY - item.height + m.height - ar - 10)
                .addTo(el)
            )
            if i != 0:
                distanceFromY += max(ar, item.up + vs + m.items[i - 1].down + m.items[i - 1].height)

        Path(x + 30, y, opts).right(ar).addTo(el)
        _layoutInto(el, normal, x + 30 + ar, y, m.innerWidth, opts)
        Path(x + 30 + ar + m.innerWidth, y + m.height, opts).right(ar).addTo(el)

        for i in range(default + 1, len(m.items)):
            item = m.items[i]
            if i == default + 1:
                distanceFromY = max(10 + ar, normal.height + normal.down + vs + item.up)
            Path(x + 30, y, opts).down(distanceFromY - ar).arc("ws").addTo(el)
            _layoutInto(el, item, x + 30 + ar, y + distanceFromY, m.innerWidth, opts)
            (
                Path(x + 30 + ar + m.innerWidth, y + distanceFromY + item.height, opts)
                .arc("se")
                .up(distanceFromY - ar + item.height - normal.height - 10)
                .addTo(el)
            )
            if i != len(m.items) - 1:
                distanceFromY += max(ar, item.height + item.down + vs + m.items[i + 1].up)

        text = SvgElement("g", {"class": "diagram-text"}).addTo(el)
        SvgElement(
            "title",
            text=(
                "take one or more branches, once each, in any order"
                if node.type == "any"
                else "take all branches, once each, in any order"
            ),
        ).addTo(text)
        SvgElement(
            "path",
            {
                "d": f"M {formatNum(x + 30)} {formatNum(y - 10)} h -26 a 4 4 0 0 0 -4 4 v 12 a 4 4 0 0 0 4 4 h 26 z",
                "class": "diagram-text",
            },
        ).addTo(text)
        SvgElement(
            "text",
            {"x": x + 15, "y": y + 4, "class": "diagram-text"},
            text="1+" if node.type == "any" else "all",
        ).addTo(text)
        SvgElement(
            "path",
            {
                "d": f"M {formatNum(x + m.width - 20)} {formatNum(y - 10)} h 16 a 4 4 0 0 1 4 4 v 12 a 4 4 0 0 1 -4 4 h -16 z",
                "class": "diagram-text",
            },
        ).addTo(text)
        SvgElement(
            "path",
            {
                "d": f"M {formatNum(x + m.width - 13)} {formatNum(y - 2)} a 4 4 0 1 0 6 -1 m 2.75 -1 h -4 v 4 m 0 -3 h 2",
                "style": "stroke-width: 1.75",
            },
        ).addTo(text)
        _addStyle(el, node.style, opts)
        el.addTo(parent)
        return
    if isinstance(node, ast.HorizontalChoice):
        el = SvgElement("g", {"class": "horizontal-choice"})
        _addDebug(el, m, opts)
        leftGap, rightGap = determineGaps(width, m.width, opts)
        Path(x, y, opts).h(leftGap).addTo(el)
        Path(x + leftGap + m.width, y + m.height, opts).h(rightGap).addTo(el)
        x += leftGap
        lastItem = m.items[-1]
        itemWidths = _horizontalChoiceItemWidths(m.items, ar)

        upperSpan = sum(itemWidths[:-1]) + (len(m.items) - 2) * ar * 2 - ar
        Path(x, y, opts).arc("se").v(-(m.upperTrack - ar * 2)).arc("wn").h(upperSpan).addTo(el)

        lowerSpan = sum(itemWidths[1:]) + (len(m.items) - 2) * ar * 2 + (ar if lastItem.height > 0 else 0) - ar
        lowerStart = x + ar + itemWidths[0] + ar * 2
        Path(lowerStart, y + m.lowerTrack, opts).h(lowerSpan).arc("se").v(-(m.lowerTrack - ar * 2)).arc("wn").addTo(el)

        for i, item in enumerate(m.items):
            if i == 0:
                Path(x, y, opts).h(ar).addTo(el)
                x += ar
            else:
                Path(x, y - m.upperTrack, opts).arc("ne").v(m.upperTrack - ar * 2).arc("ws").addTo(el)
                x += ar * 2
            itemWidth = itemWidths[i]
            _layoutInto(el, item, x, y, itemWidth, opts)
            x += itemWidth
            if i == len(m.items) - 1:
                if item.height == 0:
                    Path(x, y, opts).h(ar).addTo(el)
                else:
                    Path(x, y + item.height, opts).arc("se").addTo(el)
            elif i == 0 and item.height >= m.lowerTrack:
                if item.height == m.lowerTrack:
                    Path(x, y + item.height, opts).h(ar * 2).addTo(el)
                elif item.height - m.lowerTrack >= ar * 2:
                    (
                        Path(x, y + item.height, opts)
                        .arc("se")
                        .v(m.lowerTrack - item.height + ar * 2)
                        .arc("wn")
                        .addTo(el)
                    )
                else:
                    Path(x, y + item.height, opts).l(ar * 2, m.lowerTrack - item.height).addTo(el)
            else:
                Path(x, y + item.height, opts).arc("ne").v(m.lowerTrack - item.height - ar * 2).arc("ws").addTo(el)
        _addStyle(el, node.style, opts)
        el.addTo(parent)
        return
    if isinstance(node, ast.OneOrMore):
        assert m.item is not None and m.rep is not None
        el = SvgElement("g", {"class": "one-or-more"})
        _addDebug(el, m, opts)
        leftGap, rightGap = determineGaps(width, m.width, opts)
        Path(x, y, opts).h(leftGap).addTo(el)
        Path(x + leftGap + m.width, y + m.height, opts).h(rightGap).addTo(el)
        x += leftGap

        Path(x, y, opts).right(ar).addTo(el)
        _layoutInto(el, m.item, x + ar, y, m.width - ar * 2, opts)
        Path(x + m.width - ar, y + m.height, opts).right(ar).addTo(el)

        distanceFromY = max(ar * 2, m.item.height + m.item.down + vs + m.rep.up)
        Path(x + ar, y, opts).arc("nw").down(distanceFromY - ar * 2).arc("ws").addTo(el)
        _layoutInto(el, m.rep, x + ar, y + distanceFromY, m.width - ar * 2, opts)
        (
            Path(x + m.width - ar, y + distanceFromY + m.rep.height, opts)
            .arc("se")
            .up(distanceFromY - ar * 2 + m.rep.height - m.item.height)
            .arc("en")
            .addTo(el)
        )
        _addStyle(el, node.style, opts)
        el.addTo(parent)
        return
    if isinstance(node, ast.Group):
        assert m.item is not None
        el = SvgElement("g", {"class": "group"})
        _addDebug(el, m, opts)
        leftGap, rightGap = determineGaps(width, m.width, opts)
        Path(x, y, opts).h(leftGap).addTo(el)
        Path(x + leftGap + m.width, y + m.height, opts).h(rightGap).addTo(el)
        x += leftGap
        SvgElement(
            "rect",
            {
                "x": x,
                "y": y - m.boxUp,
                "width": m.width,
                "height": m.boxUp + m.height + m.down,
                "rx": ar,
                "ry": ar,
                "class": "group-box",
            },
        ).addTo(el)
        _layoutInto(el, m.item, x, y, m.width, opts)
        if m.label is not None:
            _layoutInto(el, m.label, x, y - (m.boxUp + m.label.down + m.label.height), m.label.width, opts)
        _addStyle(el, node.style, opts)
        el.addTo(parent)
        return
    if isinstance(node, ast.Start):
        el = SvgElement("g", {"class": "start"})
        _addDebug(el, m, opts)
        path = Path(x, y - 10, opts)
        if node.type == "complex":
            path.down(20).m(0, -10).right(m.width).addTo(el)
        else:
            path.down(20).m(10, -20).down(20).m(-10, -10).right(m.width).addTo(el)
        if node.label:
            SvgElement("text", {"x": x, "y": y - 15, "style": "text-anchor:start"}, text=node.label).addTo(el)
        _addStyle(el, node.style, opts)
        el.addTo(parent)
        return
    if isinstance(node, ast.End):
        el = SvgElement("g", {"class": "end"})
        _addDebug(el, m, opts)
        d = (
            f"M {formatNum(x)} {formatNum(y)} h 20 m 0 -10 v 20"
            if node.type == "complex"
            else f"M {formatNum(x)} {formatNum(y)} h 20 m -10 -10 v 20 m 10 -20 v 20"
        )
        SvgElement("path", {"d": d}).addTo(el)
        _addStyle(el, node.style, opts)
        el.addTo(parent)
        return
    if isinstance(node, ast.Terminal):
        el = SvgElement("g", {"class": f"terminal {node.cls}" if node.cls else "terminal"})
        _addDebug(el, m, opts)
        leftGap, rightGap = determineGaps(width, m.width, opts)
        Path(x, y, opts).h(leftGap).addTo(el)
        Path(x + leftGap + m.width, y, opts).h(rightGap).addTo(el)
        x += leftGap
        SvgElement("rect", {"x": x, "y": y - 11, "width": m.width, "height": m.up + m.down, "rx": 10, "ry": 10}).addTo(
            el
        )
        text = SvgElement("text", {"x": x + m.width / 2, "y": y + 4}, text=node.text)
        _addLeafText(el, text, node.href, opts)
        if node.title is not None:
            SvgElement("title", text=node.title).addTo(el)
        _addStyle(el, node.style, opts)
        el.addTo(parent)
        return
    if isinstance(node, ast.NonTerminal):
        el = SvgElement("g", {"class": f"non-terminal {node.cls}" if node.cls else "non-terminal"})
        _addDebug(el, m, opts)
        leftGap, rightGap = determineGaps(width, m.width, opts)
        Path(x, y, opts).h(leftGap).addTo(el)
        Path(x + leftGap + m.width, y, opts).h(rightGap).addTo(el)
        x += leftGap
        SvgElement("rect", {"x": x, "y": y - 11, "width": m.width, "height": m.up + m.down}).addTo(el)
        text = SvgElement("text", {"x": x + m.width / 2, "y": y + 4}, text=node.text)
        _addLeafText(el, text, node.href, opts)
        if node.title is not None:
            SvgElement("title", text=node.title).addTo(el)
        _addStyle(el, node.style, opts)
        el.addTo(parent)
        return
    if isinstance(node, ast.Comment):
        el = SvgElement("g", {"class": f"comment {node.cls}" if node.cls else "comment"})
        _addDebug(el, m, opts)
        leftGap, rightGap = determineGaps(width, m.width, opts)
        Path(x, y, opts).h(leftGap).addTo(el)
        Path(x + leftGap + m.width, y + m.height, opts).h(rightGap).addTo(el)
        x += leftGap
        text = SvgElement("text", {"x": x + m.width / 2, "y": y + 5, "class": "comment"}, text=node.text)
        _addLeafText(el, text, node.href, opts)
        if node.title is not None:
            SvgElement("title", text=node.title).addTo(el)
        _addStyle(el, node.style, opts)
        el.addTo(parent)
        return
    if isinstance(node, ast.Skip):
        el = SvgElement("g", {"class": "skip"})
        _addDebug(el, m, opts)
        Path(x, y, opts).right(width).addTo(el)
        el.addTo(parent)
        return
    if isinstance(node, ast.Block):
        el = SvgElement("g", {"class": "block"})
        _addDebug(el, m, opts)
        leftGap, rightGap = determineGaps(width, m.width, opts)
        Path(x, y, opts).h(leftGap).addTo(el)
        Path(x + leftGap + m.width, y, opts).h(rightGap).addTo(el)
        x += leftGap
        SvgElement("rect", {"x": x, "y": y - m.up, "width": m.width, "height": m.up + m.height + m.down}).addTo(el)
        _addStyle(el, node.style, opts)
        el.addTo(parent)
        return
    raise TypeError(f"Unknown diagram item: {node!r}")


def renderSvg(
    diagram: ast.Diagram,
    paddingTop: float = 20,
    paddingRight: float | None = None,
    paddingBottom: float | None = None,
    paddingLeft: float | None = None,
    options: RailroadOptions | None = None,
) -> SvgElement:
    opts = Options if options is None else options
    items = [_measureNode(item, opts) for item in diagram.items]
    up: float = 0
    down: float = 0
    height: float = 0
    width: float = 0
    for item in items:
        width += item.width + (20 if item.needsSpace else 0)
        up = max(up, item.up - height)
        height += item.height
        down = max(down - item.height, item.down)
    if items and items[0].needsSpace:
        width -= 10
    if items and items[-1].needsSpace:
        width -= 10

    pr = paddingTop if paddingRight is None else paddingRight
    pb = paddingTop if paddingBottom is None else paddingBottom
    pl = pr if paddingLeft is None else paddingLeft
    x = pl
    y = paddingTop + up
    g = SvgElement("g", {"transform": "translate(.5 .5)"} if opts.STROKE_ODD_PIXEL_LENGTH else None)
    for item in items:
        if item.needsSpace:
            Path(x, y, opts).h(10).addTo(g)
            x += 10
        _layoutInto(g, item, x, y, item.width, opts)
        x += item.width
        y += item.height
        if item.needsSpace:
            Path(x, y, opts).h(10).addTo(g)
            x += 10

    totalWidth = formatNum(width + pl + pr)
    totalHeight = formatNum(up + height + down + paddingTop + pb)
    svg = SvgElement(
        "svg",
        {
            "class": opts.DIAGRAM_CLASS,
            "width": totalWidth,
            "height": totalHeight,
            "viewBox": f"0 0 {totalWidth} {totalHeight}",
        },
    )
    g.addTo(svg)
    _addStyle(svg, diagram.style, opts)
    return svg
