from __future__ import annotations

import copy
import io
import math as Math
from collections.abc import Callable, Generator
from collections.abc import Sequence as Seq
from typing import Any, Literal

from .options import Options, RailroadOptions
from .text import TextDiagram

type Node = str | DiagramItem
type WriterF = Callable[[str], Any]
type WalkerF = Callable[[DiagramItem], Any]
type AttrsT = dict[str, Any]
type SkipArg = bool | Literal["skip"]

def formatNum(val: float) -> str:
    if isinstance(val, int):
        return str(val)
    if Math.isfinite(val) and val.is_integer():
        return str(int(val))
    return str(val)


def escapeAttr(val: str | float) -> str:
    if isinstance(val, str):
        return (
            val.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
        )
    return formatNum(val)


def escapeHtml(val: str) -> str:
    return val.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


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


def doubleenumerate[T](seq: Seq[T]) -> Generator[tuple[int, int, T], None, None]:
    length = len(seq)
    for i, item in enumerate(seq):
        yield i, i - length, item


_DEBUG_TYPE_NAMES: dict[str, str] = {
    "OptionalSequence": "optseq",
    "AlternatingSequence": "altseq",
}


def addDebug(el: DiagramItem, options: RailroadOptions | None = None) -> None:
    opts = Options if options is None else options
    if not opts.DEBUG:
        el.attrs.pop("data-updown", None)
        el.attrs.pop("data-type", None)
        return
    el.attrs["data-updown"] = f"{formatNum(el.up)} {formatNum(el.height)} {formatNum(el.down)}"
    cls_name = type(el).__name__
    el.attrs["data-type"] = _DEBUG_TYPE_NAMES.get(cls_name, cls_name.lower())


class DiagramItem:
    def __init__(self, name: str, attrs: AttrsT | None = None, text: Node | None = None) -> None:
        self.name = name
        # up = distance it projects above the entry line
        self.up: float = 0
        # height = distance between the entry/exit lines
        self.height: float = 0
        # down = distance it projects below the exit line
        self.down: float = 0
        # width = distance between the entry/exit lines horizontally
        self.width: float = 0
        # Whether the item is okay with being snug against another item or not
        self.needsSpace = False

        # DiagramItems pull double duty as SVG elements.
        self.attrs: AttrsT = attrs or {}
        # Subclasses store their meaningful children as .item or .items;
        # .children instead stores their formatted SVG nodes.
        self.children: list[Node | Path | Style] = [text] if text else []

    def _measure(self, opts: RailroadOptions) -> None:
        pass

    def format(
        self, x: float, y: float, width: float, options: RailroadOptions | None = None
    ) -> DiagramItem:
        raise NotImplementedError  # Virtual

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        raise NotImplementedError("Virtual")

    def textDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        return self.toTextDiagram(options)

    def writeText(self, write: WriterF, options: RailroadOptions | None = None) -> None:
        write(self.toText(options))

    def toText(self, options: RailroadOptions | None = None) -> str:
        opts = Options if options is None else options
        output = str(self.toTextDiagram(opts))
        if opts.ESCAPE_HTML:
            output = (
                output.replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace('"', "&quot;")
                .replace("'", "&apos;")
            )
        return output

    def addTo(self, parent: DiagramItem) -> DiagramItem:
        parent.children.append(self)
        return self

    def writeSvg(self, write: WriterF) -> None:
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
            if isinstance(child, DiagramItem | Path | Style):
                child.writeSvg(write)
            else:
                write(escapeHtml(child))
        write(f"</{self.name}>\n")

    def walk(self, cb: WalkerF) -> None:
        cb(self)

    def __repr__(self) -> str:
        return f"DiagramItem({self.name}, {self.attrs}, {self.children})"


class DiagramMultiContainer(DiagramItem):
    def __init__(
        self,
        name: str,
        items: Seq[Node],
        attrs: AttrsT | None = None,
        text: str | None = None,
    ) -> None:
        DiagramItem.__init__(self, name, attrs, text)
        self.items: list[DiagramItem] = [wrapString(item) for item in items]

    def format(
        self, x: float, y: float, width: float, options: RailroadOptions | None = None
    ) -> DiagramItem:
        raise NotImplementedError  # Virtual

    def walk(self, cb: WalkerF) -> None:
        cb(self)
        for item in self.items:
            item.walk(cb)

    def __repr__(self) -> str:
        return f"DiagramMultiContainer({self.name}, {self.items}. {self.attrs}, {self.children})"


class Path:
    def __init__(self, x: float, y: float, options: RailroadOptions | None = None):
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

    def addTo(self, parent: DiagramItem) -> Path:
        parent.children.append(self)
        return self

    def writeSvg(self, write: WriterF) -> None:
        write("<path")
        for name, value in sorted(self.attrs.items()):
            write(f' {name}="{escapeAttr(value)}"')
        write(" />\n")

    def format(self) -> Path:
        self.attrs["d"] += "h.5"
        return self

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        return TextDiagram(0, 0, [])

    def textDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        return self.toTextDiagram(options)

    def __repr__(self) -> str:
        return f"Path({repr(self.x)}, {repr(self.y)})"


def wrapString(value: Node) -> DiagramItem:
    return value if isinstance(value, DiagramItem) else Terminal(value)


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


class Style(DiagramItem):
    def __init__(self, css: str) -> None:
        DiagramItem.__init__(self, "style")
        self.css = css

    def __repr__(self) -> str:
        return f"Style({repr(self.css)})"

    def format(
        self,
        x: float = 0,
        y: float = 0,
        width: float = 0,
        options: RailroadOptions | None = None,
    ) -> Style:
        return self

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        return TextDiagram(0, 0, [])

    def writeSvg(self, write: WriterF) -> None:
        # Write included stylesheet as CDATA. See https://developer.mozilla.org/en-US/docs/Web/SVG/Element/style
        cdata = f"/* <![CDATA[ */\n{self.css}\n/* ]]> */\n"
        write(f"<style>{cdata}</style>\n")


class Diagram(DiagramMultiContainer):
    def __init__(self, *items: Node, type: str = "simple") -> None:
        if type not in ("simple", "complex"):
            raise ValueError(f"Diagram type must be 'simple' or 'complex', got {type!r}.")
        DiagramMultiContainer.__init__(
            self,
            "svg",
            list(items),
            {
                "class": Options.DIAGRAM_CLASS,
            },
        )
        self.type = type
        if not self.items or not isinstance(self.items[0], Start):
            self.items.insert(0, Start(self.type))
        if not self.items or not isinstance(self.items[-1], End):
            self.items.append(End(self.type))
        self._computeMetrics()
        self.formatted = False
        self._padding: tuple[float, float | None, float | None, float | None] | None = None

    def _computeMetrics(self) -> None:
        self.up = 0
        self.down = 0
        self.height = 0
        self.width = 0
        for item in self.items:
            if isinstance(item, Style):
                continue
            self.width += item.width + (20 if item.needsSpace else 0)
            self.up = max(self.up, item.up - self.height)
            self.height += item.height
            self.down = max(self.down - item.height, item.down)
        if self.items[0].needsSpace:
            self.width -= 10
        if self.items[-1].needsSpace:
            self.width -= 10

    def _measure(self, opts: RailroadOptions) -> None:
        self.attrs["class"] = opts.DIAGRAM_CLASS
        for item in self.items:
            item._measure(opts)
        self._computeMetrics()

    def __repr__(self) -> str:
        items = ", ".join(map(repr, self.items[1:-1]))
        pieces = [] if not items else [items]
        if self.type != "simple":
            pieces.append(f"type={repr(self.type)}")
        return f'Diagram({", ".join(pieces)})'

    def __str__(self) -> str:
        return self.toSvg()

    def format(  # type: ignore[override]
        self,
        paddingTop: float = 20,
        paddingRight: float | None = None,
        paddingBottom: float | None = None,
        paddingLeft: float | None = None,
        *,
        options: RailroadOptions | None = None,
    ) -> Diagram:
        opts = Options if options is None else options
        if options is not None:
            self._measure(opts)
        self._padding = (paddingTop, paddingRight, paddingBottom, paddingLeft)
        self.children = []
        if paddingRight is None:
            paddingRight = paddingTop
        if paddingBottom is None:
            paddingBottom = paddingTop
        if paddingLeft is None:
            paddingLeft = paddingRight
        x = paddingLeft
        y = paddingTop + self.up
        g = DiagramItem("g")
        if opts.STROKE_ODD_PIXEL_LENGTH:
            g.attrs["transform"] = "translate(.5 .5)"
        for item in self.items:
            if item.needsSpace:
                Path(x, y, opts).h(10).addTo(g)
                x += 10
            item.format(x, y, item.width, opts).addTo(g)
            x += item.width
            y += item.height
            if item.needsSpace:
                Path(x, y, opts).h(10).addTo(g)
                x += 10
        self.attrs["width"] = formatNum(self.width + paddingLeft + paddingRight)
        self.attrs["height"] = formatNum(self.up + self.height + self.down + paddingTop + paddingBottom)
        self.attrs["viewBox"] = f"0 0 {self.attrs['width']} {self.attrs['height']}"
        g.addTo(self)
        self.formatted = True
        return self

    def _prepareForSvg(self, options: RailroadOptions | None) -> Diagram:
        if options is not None:
            target = copy.deepcopy(self)
            padding = self._padding if self._padding is not None else (20, None, None, None)
            target.format(*padding, options=options)
            return target
        if not self.formatted:
            self.format()
        return self

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        opts = Options if options is None else options
        (separator,) = TextDiagram._getParts(["separator"])
        diagramTD = self.items[0].toTextDiagram(opts)
        for item in self.items[1:]:
            if isinstance(item, Style):
                continue
            itemTD = item.toTextDiagram(opts)
            if item.needsSpace:
                itemTD = itemTD.expand(1, 1, 0, 0)
            diagramTD = diagramTD.appendRight(itemTD, separator)
        return diagramTD

    def writeSvg(self, write: WriterF, options: RailroadOptions | None = None) -> None:
        target = self._prepareForSvg(options)
        DiagramItem.writeSvg(target, write)

    def toSvg(self, options: RailroadOptions | None = None) -> str:
        buf = io.StringIO()
        self.writeSvg(buf.write, options=options)
        return buf.getvalue()

    def writeStandalone(
        self,
        write: WriterF,
        css: str | None = None,
        options: RailroadOptions | None = None,
    ) -> None:
        target = self._prepareForSvg(options)
        if css is None:
            css = DEFAULT_STYLE
        if css:
            Style(css).addTo(target)
        target.attrs["xmlns"] = "http://www.w3.org/2000/svg"
        target.attrs["xmlns:xlink"] = "http://www.w3.org/1999/xlink"
        DiagramItem.writeSvg(target, write)
        if css:
            target.children.pop()
        del target.attrs["xmlns"]
        del target.attrs["xmlns:xlink"]

    def toStandalone(
        self, css: str | None = None, options: RailroadOptions | None = None
    ) -> str:
        buf = io.StringIO()
        self.writeStandalone(buf.write, css=css, options=options)
        return buf.getvalue()


class ComplexDiagram(Diagram):
    def __init__(self, *items: Node) -> None:
        super().__init__(*items, type="complex")

    def __repr__(self) -> str:
        items = ", ".join(map(repr, self.items[1:-1]))
        return f"ComplexDiagram({items})"


class Sequence(DiagramMultiContainer):
    def __init__(self, *items: Node) -> None:
        DiagramMultiContainer.__init__(self, "g", items, {"class": "sequence"})
        self.needsSpace = True
        self._computeMetrics(Options)

    def _computeMetrics(self, opts: RailroadOptions) -> None:
        self.up = 0
        self.down = 0
        self.height = 0
        self.width = 0
        for item in self.items:
            self.width += item.width + (20 if item.needsSpace else 0)
            self.up = max(self.up, item.up - self.height)
            self.height += item.height
            self.down = max(self.down - item.height, item.down)
        if self.items:
            if self.items[0].needsSpace:
                self.width -= 10
            if self.items[-1].needsSpace:
                self.width -= 10
        addDebug(self, opts)

    def _measure(self, opts: RailroadOptions) -> None:
        for item in self.items:
            item._measure(opts)
        self._computeMetrics(opts)

    def __repr__(self) -> str:
        items = ", ".join(repr(item) for item in self.items)
        return f"Sequence({items})"

    def format(
        self, x: float, y: float, width: float, options: RailroadOptions | None = None
    ) -> Sequence:
        opts = Options if options is None else options
        self.children = []
        leftGap, rightGap = determineGaps(width, self.width, opts)
        Path(x, y, opts).h(leftGap).addTo(self)
        Path(x + leftGap + self.width, y + self.height, opts).h(rightGap).addTo(self)
        x += leftGap
        for i, item in enumerate(self.items):
            if item.needsSpace and i > 0:
                Path(x, y, opts).h(10).addTo(self)
                x += 10
            item.format(x, y, item.width, opts).addTo(self)
            x += item.width
            y += item.height
            if item.needsSpace and i < len(self.items) - 1:
                Path(x, y, opts).h(10).addTo(self)
                x += 10
        return self

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        opts = Options if options is None else options
        (separator,) = TextDiagram._getParts(["separator"])
        diagramTD = TextDiagram(0, 0, [""])
        for item in self.items:
            itemTD = item.toTextDiagram(opts)
            if item.needsSpace:
                itemTD = itemTD.expand(1, 1, 0, 0)
            diagramTD = diagramTD.appendRight(itemTD, separator)
        return diagramTD


class Stack(DiagramMultiContainer):
    def __init__(self, *items: Node) -> None:
        if not items:
            raise ValueError("Stack() must have at least one child.")
        DiagramMultiContainer.__init__(self, "g", items, {"class": "stack"})
        self.needsSpace = True
        self._computeMetrics(Options)

    def _computeMetrics(self, opts: RailroadOptions) -> None:
        self.width = max(
            item.width + (20 if item.needsSpace else 0) for item in self.items
        )
        # pretty sure that space calc is totes wrong
        if len(self.items) > 1:
            self.width += opts.AR * 2
        self.up = self.items[0].up
        self.down = self.items[-1].down
        self.height = 0
        last = len(self.items) - 1
        for i, item in enumerate(self.items):
            self.height += item.height
            if i > 0:
                self.height += max(opts.AR * 2, item.up + opts.VS)
            if i < last:
                self.height += max(opts.AR * 2, item.down + opts.VS)
        addDebug(self, opts)

    def _measure(self, opts: RailroadOptions) -> None:
        for item in self.items:
            item._measure(opts)
        self._computeMetrics(opts)

    def __repr__(self) -> str:
        items = ", ".join(repr(item) for item in self.items)
        return f"Stack({items})"

    def format(
        self, x: float, y: float, width: float, options: RailroadOptions | None = None
    ) -> Stack:
        opts = Options if options is None else options
        self.children = []
        leftGap, rightGap = determineGaps(width, self.width, opts)
        Path(x, y, opts).h(leftGap).addTo(self)
        x += leftGap
        xInitial = x
        if len(self.items) > 1:
            Path(x, y, opts).h(opts.AR).addTo(self)
            x += opts.AR
            innerWidth = self.width - opts.AR * 2
        else:
            innerWidth = self.width
        for i, item in enumerate(self.items):
            item.format(x, y, innerWidth, opts).addTo(self)
            x += innerWidth
            y += item.height
            if i != len(self.items) - 1:
                (
                    Path(x, y, opts)
                    .arc("ne")
                    .down(max(0, item.down + opts.VS - opts.AR * 2))
                    .arc("es")
                    .left(innerWidth)
                    .arc("nw")
                    .down(max(0, self.items[i + 1].up + opts.VS - opts.AR * 2))
                    .arc("ws")
                    .addTo(self)
                )
                y += max(item.down + opts.VS, opts.AR * 2) + max(
                    self.items[i + 1].up + opts.VS, opts.AR * 2
                )
                x = xInitial + opts.AR
        if len(self.items) > 1:
            Path(x, y, opts).h(opts.AR).addTo(self)
            x += opts.AR
        Path(x, y, opts).h(rightGap).addTo(self)
        return self

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        opts = Options if options is None else options
        corner_bot_left, corner_bot_right, corner_top_left, corner_top_right, line, line_vertical = TextDiagram._getParts(["corner_bot_left", "corner_bot_right", "corner_top_left", "corner_top_right", "line", "line_vertical"])

        # Format all the child items, so we can know the maximum width.
        itemTDs = []
        for item in self.items:
            itemTDs.append(item.toTextDiagram(opts))
        maxWidth = max([itemTD.width for itemTD in itemTDs])

        leftLines = []
        rightLines = []
        separatorTD = TextDiagram(0, 0, [line * maxWidth])
        diagramTD: TextDiagram | None = None  # Top item will replace it.

        for itemNum, itemTD in enumerate(itemTDs):
            if itemNum == 0:
                # The top item enters directly from its left.
                leftLines += [line * 2]
                leftLines += [" " * 2] * (itemTD.height - itemTD.entry - 1)
            else:
                # All items below the top enter from a snake-line from the previous item's exit.
                # Here, we resume that line, already having descended from above on the right.
                assert diagramTD is not None
                diagramTD = diagramTD.appendBelow(separatorTD, [], options=opts)
                leftLines += [corner_top_left + line]
                leftLines += [line_vertical + " "] * (itemTD.entry)
                leftLines += [corner_bot_left + line]
                leftLines += [" " * 2] * (itemTD.height - itemTD.entry - 1)
                rightLines += [" " * 2] * (itemTD.exit)
            if itemNum < len(itemTDs) - 1:
                # All items above the bottom exit via a snake-line to the next item's entry.
                # Here, we start that line on the right.
                rightLines += [line + corner_top_right]
                rightLines += [" " + line_vertical] * (itemTD.height - itemTD.exit - 1)
                rightLines += [line + corner_bot_right]
            else:
                # The bottom item exits directly to its right.
                rightLines += [line * 2]
            leftPad, rightPad = TextDiagram._gaps(maxWidth, itemTD.width, options=opts)
            itemTD = itemTD.expand(leftPad, rightPad, 0, 0)
            if itemNum == 0:
                diagramTD = itemTD
            else:
                assert diagramTD is not None
                diagramTD = diagramTD.appendBelow(itemTD, [], options=opts)

        assert diagramTD is not None
        leftTD = TextDiagram(0, 0, leftLines)
        diagramTD = leftTD.appendRight(diagramTD, "")
        rightTD = TextDiagram(0, len(rightLines) - 1, rightLines)
        diagramTD = diagramTD.appendRight(rightTD, "")
        return diagramTD


class OptionalSequence(DiagramMultiContainer):
    def __new__(cls, *items: Node) -> Any:
        if not items:
            raise ValueError("OptionalSequence() must have at least one child.")
        if len(items) == 1:
            return Sequence(*items)
        else:
            return super().__new__(cls)

    def __init__(self, *items: Node):
        DiagramMultiContainer.__init__(self, "g", items, {"class": "optional-sequence"})
        self.needsSpace = False
        self._computeMetrics(Options)

    def _computeMetrics(self, opts: RailroadOptions) -> None:
        self.width = 0
        self.up = 0
        self.height = sum(item.height for item in self.items)
        self.down = self.items[0].down
        heightSoFar: float = 0
        for i, item in enumerate(self.items):
            self.up = max(self.up, max(opts.AR * 2, item.up + opts.VS) - heightSoFar)
            heightSoFar += item.height
            if i > 0:
                self.down = (
                    max(
                        self.height + self.down,
                        heightSoFar + max(opts.AR * 2, item.down + opts.VS),
                    )
                    - self.height
                )
            itemWidth = item.width + (10 if item.needsSpace else 0)
            if i == 0:
                self.width += opts.AR + max(itemWidth, opts.AR)
            else:
                self.width += opts.AR * 2 + max(itemWidth, opts.AR) + opts.AR
        addDebug(self, opts)

    def _measure(self, opts: RailroadOptions) -> None:
        for item in self.items:
            item._measure(opts)
        self._computeMetrics(opts)

    def __repr__(self) -> str:
        items = ", ".join(repr(item) for item in self.items)
        return f"OptionalSequence({items})"

    def format(
        self, x: float, y: float, width: float, options: RailroadOptions | None = None
    ) -> OptionalSequence:
        opts = Options if options is None else options
        self.children = []
        leftGap, rightGap = determineGaps(width, self.width, opts)
        Path(x, y, opts).right(leftGap).addTo(self)
        Path(x + leftGap + self.width, y + self.height, opts).right(rightGap).addTo(self)
        x += leftGap
        upperLineY = y - self.up
        last = len(self.items) - 1
        for i, item in enumerate(self.items):
            itemSpace = 10 if item.needsSpace else 0
            itemWidth = item.width + itemSpace
            if i == 0:
                # Upper skip
                (
                    Path(x, y, opts)
                    .arc("se")
                    .up(y - upperLineY - opts.AR * 2)
                    .arc("wn")
                    .right(itemWidth - opts.AR)
                    .arc("ne")
                    .down(y + item.height - upperLineY - opts.AR * 2)
                    .arc("ws")
                    .addTo(self)
                )
                # Straight line
                (Path(x, y, opts).right(itemSpace + opts.AR).addTo(self))
                item.format(x + itemSpace + opts.AR, y, item.width, opts).addTo(self)
                x += itemWidth + opts.AR
                y += item.height
            elif i < last:
                # Upper skip
                (
                    Path(x, upperLineY, opts)
                    .right(opts.AR * 2 + max(itemWidth, opts.AR) + opts.AR)
                    .arc("ne")
                    .down(y - upperLineY + item.height - opts.AR * 2)
                    .arc("ws")
                    .addTo(self)
                )
                # Straight line
                (Path(x, y, opts).right(opts.AR * 2).addTo(self))
                item.format(x + opts.AR * 2, y, item.width, opts).addTo(self)
                (
                    Path(x + item.width + opts.AR * 2, y + item.height, opts)
                    .right(itemSpace + opts.AR)
                    .addTo(self)
                )
                # Lower skip
                (
                    Path(x, y, opts)
                    .arc("ne")
                    .down(item.height + max(item.down + opts.VS, opts.AR * 2) - opts.AR * 2)
                    .arc("ws")
                    .right(itemWidth - opts.AR)
                    .arc("se")
                    .up(item.down + opts.VS - opts.AR * 2)
                    .arc("wn")
                    .addTo(self)
                )
                x += opts.AR * 2 + max(itemWidth, opts.AR) + opts.AR
                y += item.height
            else:
                # Straight line
                (Path(x, y, opts).right(opts.AR * 2).addTo(self))
                item.format(x + opts.AR * 2, y, item.width, opts).addTo(self)
                (
                    Path(x + opts.AR * 2 + item.width, y + item.height, opts)
                    .right(itemSpace + opts.AR)
                    .addTo(self)
                )
                # Lower skip
                (
                    Path(x, y, opts)
                    .arc("ne")
                    .down(item.height + max(item.down + opts.VS, opts.AR * 2) - opts.AR * 2)
                    .arc("ws")
                    .right(itemWidth - opts.AR)
                    .arc("se")
                    .up(item.down + opts.VS - opts.AR * 2)
                    .arc("wn")
                    .addTo(self)
                )
        return self

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        opts = Options if options is None else options
        line, line_vertical, roundcorner_bot_left, roundcorner_bot_right, roundcorner_top_left, roundcorner_top_right = TextDiagram._getParts(["line", "line_vertical", "roundcorner_bot_left", "roundcorner_bot_right", "roundcorner_top_left", "roundcorner_top_right"])

        # Format all the child items, so we can know the maximum entry.
        itemTDs = []
        for item in self.items:
            itemTDs.append(item.toTextDiagram(opts))
        # diagramEntry: distance from top to lowest entry, aka distance from top to diagram entry, aka final diagram entry and exit.
        diagramEntry = max([itemTD.entry for itemTD in itemTDs])
        # SOILHeight: distance from top to lowest entry before rightmost item, aka distance from skip-over-items line to rightmost entry, aka SOIL height.
        SOILHeight = max([itemTD.entry for itemTD in itemTDs[:-1]])
        # topToSOIL: distance from top to skip-over-items line.
        topToSOIL = diagramEntry - SOILHeight

        # The diagram starts with a line from its entry up to the skip-over-items line:
        lines = [" " * 2] * topToSOIL
        lines += [roundcorner_top_left + line]
        lines += [line_vertical + " "] * SOILHeight
        lines += [roundcorner_bot_right + line]
        diagramTD = TextDiagram(len(lines) - 1, len(lines) - 1, lines)
        for itemNum, itemTD in enumerate(itemTDs):
            if itemNum > 0:
                # All items except the leftmost start with a line from their entry down to their skip-under-item line,
                # with a joining-line across at the skip-over-items line:
                lines = []
                lines += [" " * 2] * topToSOIL
                lines += [line * 2]
                lines += [" " * 2] * (diagramTD.exit - topToSOIL - 1)
                lines += [line + roundcorner_top_right]
                lines += [" " + line_vertical] * (itemTD.height - itemTD.entry - 1)
                lines += [" " + roundcorner_bot_left]
                skipDownTD = TextDiagram(diagramTD.exit, diagramTD.exit, lines)
                diagramTD = diagramTD.appendRight(skipDownTD, "")
                # All items except the leftmost next have a line from skip-over-items line down to their entry,
                # with joining-lines at their entry and at their skip-under-item line:
                lines = []
                lines += [" " * 2] * topToSOIL
                # All such items except the rightmost also have a continuation of the skip-over-items line:
                lineToNextItem = line if itemNum < len(itemTDs) - 1 else " "
                lines += [line + roundcorner_top_right + lineToNextItem]
                lines += [" " + line_vertical + " "] * (diagramTD.exit - topToSOIL - 1)
                lines += [line + roundcorner_bot_left + line]
                lines += [" " * 3] * (itemTD.height - itemTD.entry - 1)
                lines += [line * 3]
                entryTD = TextDiagram(diagramTD.exit, diagramTD.exit, lines)
                diagramTD = diagramTD.appendRight(entryTD, "")
            partTD = TextDiagram(0, 0, [])
            if itemNum < len(itemTDs) - 1:
                # All items except the rightmost have a segment of the skip-over-items line at the top,
                # followed by enough blank lines to push their entry down to the previous item's exit:
                lines = []
                lines += [line * itemTD.width]
                lines += [" " * itemTD.width] * (SOILHeight - itemTD.entry)
                SOILSegment = TextDiagram(0, 0, lines)
                partTD = partTD.appendBelow(SOILSegment, [], options=opts)
            partTD = partTD.appendBelow(itemTD, [], moveEntry=True, moveExit=True, options=opts)
            if itemNum > 0:
                # All items except the leftmost have their skip-under-item line at the bottom.
                SUILSegment = TextDiagram(0, 0, [line * itemTD.width])
                partTD = partTD.appendBelow(SUILSegment, [], options=opts)
            diagramTD = diagramTD.appendRight(partTD, "")
            if itemNum > 0:
                # All items except the leftmost have a line from their skip-under-item line to their exit:
                lines = []
                lines += [" " * 2] * topToSOIL
                # All such items except the rightmost also have a joining-line across at the skip-over-items line:
                skipOverChar = line if itemNum < len(itemTDs) - 1 else " "
                lines += [skipOverChar * 2]
                lines += [" " * 2] * (diagramTD.exit - topToSOIL - 1)
                lines += [line + roundcorner_top_left]
                lines += [" " + line_vertical] * (partTD.height - partTD.exit - 2)
                lines += [line + roundcorner_bot_right]
                skipUpTD = TextDiagram(diagramTD.exit, diagramTD.exit, lines)
                diagramTD = diagramTD.appendRight(skipUpTD, "")
        return diagramTD


class AlternatingSequence(DiagramMultiContainer):
    def __new__(cls, *items: Node) -> Any:
        if len(items) == 1:
            return Sequence(*items)
        if len(items) == 2:
            return super().__new__(cls)
        raise ValueError(
            f"AlternatingSequence() must have one or two children, got {len(items)}."
        )

    def __init__(self, *items: Node):
        DiagramMultiContainer.__init__(self, "g", items, {"class": "alternating-sequence"})
        self.needsSpace = False
        self._computeMetrics(Options)

    def _computeMetrics(self, opts: RailroadOptions) -> None:
        arc = opts.AR
        vert = opts.VS
        first = self.items[0]
        second = self.items[1]

        arcX = 1 / Math.sqrt(2) * arc * 2
        arcY = (1 - 1 / Math.sqrt(2)) * arc * 2
        crossY = max(arc, vert)
        crossX = (crossY - arcY) + arcX

        firstOut = max(
            arc + arc, crossY / 2 + arc + arc, crossY / 2 + vert + first.down
        )
        self.up = firstOut + first.height + first.up

        secondIn = max(arc + arc, crossY / 2 + arc + arc, crossY / 2 + vert + second.up)
        self.down = secondIn + second.height + second.down

        self.height = 0

        firstWidth = (20 if first.needsSpace else 0) + first.width
        secondWidth = (20 if second.needsSpace else 0) + second.width
        self.width = 2 * arc + max(firstWidth, crossX, secondWidth) + 2 * arc
        addDebug(self, opts)

    def _measure(self, opts: RailroadOptions) -> None:
        for item in self.items:
            item._measure(opts)
        self._computeMetrics(opts)

    def __repr__(self) -> str:
        items = ", ".join(repr(item) for item in self.items)
        return f"AlternatingSequence({items})"

    def format(
        self, x: float, y: float, width: float, options: RailroadOptions | None = None
    ) -> AlternatingSequence:
        opts = Options if options is None else options
        self.children = []
        arc = opts.AR
        gaps = determineGaps(width, self.width, opts)
        Path(x, y, opts).right(gaps[0]).addTo(self)
        x += gaps[0]
        Path(x + self.width, y, opts).right(gaps[1]).addTo(self)
        # bounding box
        # Path(x+gaps[0], y).up(self.up).right(self.width).down(self.up+self.down).left(self.width).up(self.down).addTo(self)
        first = self.items[0]
        second = self.items[1]

        # top
        firstIn = self.up - first.up
        firstOut = self.up - first.up - first.height
        Path(x, y, opts).arc("se").up(firstIn - 2 * arc).arc("wn").addTo(self)
        first.format(x + 2 * arc, y - firstIn, self.width - 4 * arc, opts).addTo(self)
        Path(x + self.width - 2 * arc, y - firstOut, opts).arc("ne").down(
            firstOut - 2 * arc
        ).arc("ws").addTo(self)

        # bottom
        secondIn = self.down - second.down - second.height
        secondOut = self.down - second.down
        Path(x, y, opts).arc("ne").down(secondIn - 2 * arc).arc("ws").addTo(self)
        second.format(x + 2 * arc, y + secondIn, self.width - 4 * arc, opts).addTo(self)
        Path(x + self.width - 2 * arc, y + secondOut, opts).arc("se").up(
            secondOut - 2 * arc
        ).arc("wn").addTo(self)

        # crossover
        arcX = 1 / Math.sqrt(2) * arc * 2
        arcY = (1 - 1 / Math.sqrt(2)) * arc * 2
        crossY = max(arc, opts.VS)
        crossX = (crossY - arcY) + arcX
        crossBar = (self.width - 4 * arc - crossX) / 2
        (
            Path(x + arc, y - crossY / 2 - arc, opts)
            .arc("ws")
            .right(crossBar)
            .arc_8("n", "cw")
            .l(crossX - arcX, crossY - arcY)
            .arc_8("sw", "ccw")
            .right(crossBar)
            .arc("ne")
            .addTo(self)
        )
        (
            Path(x + arc, y + crossY / 2 + arc, opts)
            .arc("wn")
            .right(crossBar)
            .arc_8("s", "ccw")
            .l(crossX - arcX, -(crossY - arcY))
            .arc_8("nw", "cw")
            .right(crossBar)
            .arc("se")
            .addTo(self)
        )

        return self

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        opts = Options if options is None else options
        cross_diag, corner_bot_left, corner_bot_right, corner_top_left, corner_top_right, line, line_vertical, tee_left, tee_right = TextDiagram._getParts(["cross_diag", "roundcorner_bot_left", "roundcorner_bot_right", "roundcorner_top_left", "roundcorner_top_right", "line", "line_vertical", "tee_left", "tee_right"])

        firstTD = self.items[0].toTextDiagram(opts)
        secondTD = self.items[1].toTextDiagram(opts)
        maxWidth = max(3, TextDiagram._maxWidth(firstTD, secondTD))
        leftLines: list[str] = []
        rightLines: list[str] = []
        separator: list[str] = []
        leftGap, rightGap = TextDiagram._gaps(maxWidth, firstTD.width, options=opts)
        diagramTD = firstTD.expand(leftGap, rightGap, 0, 0)
        leftLines += [" " * 2] * (diagramTD.entry)
        leftLines += [corner_top_left + line]
        leftLines += [line_vertical + " "] * (diagramTD.height - diagramTD.entry - 1)
        leftLines += [corner_bot_left + line]
        rightLines += [" " * 2] * (diagramTD.exit)
        rightLines += [line + corner_top_right]
        rightLines += [" " + line_vertical] * (diagramTD.height - diagramTD.exit - 1)
        rightLines += [line + corner_bot_right]

        leftSepWidth, rightSepWidth = TextDiagram._gaps(maxWidth, 3, "center")
        separator += [(line * leftSepWidth) + corner_top_right + " " + corner_top_left + (line * rightSepWidth)]
        separator += [(" " * leftSepWidth) + " " + cross_diag + " " + (" " * rightSepWidth)]
        separator += [(line * leftSepWidth) + corner_bot_right + " " + corner_bot_left + (line * rightSepWidth)]
        leftLines += [" " * 2]
        rightLines += [" " * 2]

        leftGap, rightGap = TextDiagram._gaps(maxWidth, secondTD.width, options=opts)
        secondTD = secondTD.expand(leftGap, rightGap, 0, 0)
        diagramTD = diagramTD.appendBelow(secondTD, separator, moveEntry=True, moveExit=True, options=opts)
        leftLines += [corner_top_left + line]
        leftLines += [line_vertical + " "] * secondTD.entry
        leftLines += [corner_bot_left + line]
        rightLines += [line + corner_top_right]
        rightLines += [" " + line_vertical] * secondTD.exit
        rightLines += [line + corner_bot_right]

        diagramTD = diagramTD.alter(entry=firstTD.height + (len(separator) // 2), exit=firstTD.height + (len(separator) // 2))
        leftTD = TextDiagram(firstTD.height + (len(separator) // 2), firstTD.height + (len(separator) // 2), leftLines)
        rightTD = TextDiagram(firstTD.height + (len(separator) // 2), firstTD.height + (len(separator) // 2), rightLines)
        diagramTD = leftTD.appendRight(diagramTD, "").appendRight(rightTD, "")
        diagramTD = TextDiagram(1, 1, [corner_top_left, tee_left, corner_bot_left]).appendRight(diagramTD, "").appendRight(TextDiagram(1, 1, [corner_top_right, tee_right, corner_bot_right]), "")
        return diagramTD


class Choice(DiagramMultiContainer):
    def __init__(self, default: int, *items: Node) -> None:
        if not isinstance(default, int) or isinstance(default, bool):
            raise TypeError("The first argument of Choice() must be an integer.")
        if default < 0 or default >= len(items):
            raise IndexError("The first argument of Choice() must be an index for one of the items.")
        DiagramMultiContainer.__init__(self, "g", items, {"class": "choice"})
        self.normal = default
        self._computeMetrics(Options)

    def _computeMetrics(self, opts: RailroadOptions) -> None:
        default = self.normal
        self.width = opts.AR * 4 + max(item.width for item in self.items)

        # The size of the vertical separation between an item
        # and the following item.
        # The calcs are non-trivial and need to be done both here
        # and in .format(), so no reason to do it twice.
        self.separators: list[float] = [opts.VS] * (len(self.items) - 1)

        # If the entry or exit lines would be too close together
        # to accommodate the arcs,
        # bump up the vertical separation to compensate.
        self.up = 0
        for i in range(default - 1, -1, -1):
            arcs = opts.AR * 2 if i == default - 1 else opts.AR

            item = self.items[i]
            lowerItem = self.items[i + 1]

            entryDelta = lowerItem.up + opts.VS + item.down + item.height
            exitDelta = lowerItem.height + lowerItem.up + opts.VS + item.down

            separator = opts.VS
            if exitDelta < arcs or entryDelta < arcs:
                separator += max(arcs - entryDelta, arcs - exitDelta)
            self.separators[i] = separator
            self.up += lowerItem.up + separator + item.down + item.height
        self.up += self.items[0].up

        self.height = self.items[default].height

        self.down = 0
        for i in range(default + 1, len(self.items)):
            arcs = opts.AR * 2 if i == default + 1 else opts.AR

            item = self.items[i]
            upperItem = self.items[i - 1]

            entryDelta = upperItem.height + upperItem.down + opts.VS + item.up
            exitDelta = upperItem.down + opts.VS + item.up + item.height

            separator = opts.VS
            if entryDelta < arcs or exitDelta < arcs:
                separator += max(arcs - entryDelta, arcs - exitDelta)
            self.separators[i - 1] = separator
            self.down += upperItem.down + separator + item.up + item.height
        self.down += self.items[-1].down
        addDebug(self, opts)

    def _measure(self, opts: RailroadOptions) -> None:
        for item in self.items:
            item._measure(opts)
        self._computeMetrics(opts)

    def __repr__(self) -> str:
        items = ", ".join(repr(item) for item in self.items)
        return f"Choice({self.normal}, {items})"

    @property
    def default(self) -> int:
        return self.normal

    @default.setter
    def default(self, value: int) -> None:
        self.normal = value

    def format(
        self, x: float, y: float, width: float, options: RailroadOptions | None = None
    ) -> Choice:
        opts = Options if options is None else options
        self.children = []
        leftGap, rightGap = determineGaps(width, self.width, opts)

        # Hook up the two sides if self is narrower than its stated width.
        Path(x, y, opts).h(leftGap).addTo(self)
        Path(x + leftGap + self.width, y + self.height, opts).h(rightGap).addTo(self)
        x += leftGap

        innerWidth = self.width - opts.AR * 4
        default = self.items[self.default]

        # Do the elements that curve above
        distanceFromY: float = 0
        for i in range(self.default - 1, -1, -1):
            item = self.items[i]
            lowerItem = self.items[i + 1]
            distanceFromY += lowerItem.up + self.separators[i] + item.down + item.height
            Path(x, y, opts).arc("se").up(distanceFromY - opts.AR * 2).arc("wn").addTo(self)
            item.format(x + opts.AR * 2, y - distanceFromY, innerWidth, opts).addTo(self)
            Path(x + opts.AR * 2 + innerWidth, y - distanceFromY + item.height, opts).arc(
                "ne"
            ).down(distanceFromY - item.height + default.height - opts.AR * 2).arc(
                "ws"
            ).addTo(
                self
            )

        # Do the straight-line path.
        Path(x, y, opts).right(opts.AR * 2).addTo(self)
        self.items[self.default].format(x + opts.AR * 2, y, innerWidth, opts).addTo(self)
        Path(x + opts.AR * 2 + innerWidth, y + self.height, opts).right(opts.AR * 2).addTo(self)

        # Do the elements that curve below
        distanceFromY = 0
        for i in range(self.default + 1, len(self.items)):
            item = self.items[i]
            upperItem = self.items[i - 1]
            distanceFromY += upperItem.height + upperItem.down + self.separators[i - 1] + item.up
            Path(x, y, opts).arc("ne").down(distanceFromY - opts.AR * 2).arc("ws").addTo(self)
            item.format(x + opts.AR * 2, y + distanceFromY, innerWidth, opts).addTo(self)
            Path(x + opts.AR * 2 + innerWidth, y + distanceFromY + item.height, opts).arc("se").up(
                distanceFromY - opts.AR * 2 + item.height - default.height
            ).arc("wn").addTo(self)

        return self

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        opts = Options if options is None else options
        cross, line, line_vertical, roundcorner_bot_left, roundcorner_bot_right, roundcorner_top_left, roundcorner_top_right = TextDiagram._getParts(["cross", "line", "line_vertical", "roundcorner_bot_left", "roundcorner_bot_right", "roundcorner_top_left", "roundcorner_top_right"])
        # Format all the child items, so we can know the maximum width.
        itemTDs = []
        for item in self.items:
            itemTDs.append(item.toTextDiagram(opts).expand(1, 1, 0, 0))
        max_item_width = max([i.width for i in itemTDs])
        diagramTD = TextDiagram(0, 0, [])
        # Format the choice collection.
        for itemNum, itemTD in enumerate(itemTDs):
            leftPad, rightPad = TextDiagram._gaps(max_item_width, itemTD.width, options=opts)
            itemTD = itemTD.expand(leftPad, rightPad, 0, 0)
            hasSeparator = True
            leftLines = [line_vertical] * itemTD.height
            rightLines = [line_vertical] * itemTD.height
            moveEntry = False
            moveExit = False
            if itemNum <= self.default:
                # Item above the line: round off the entry/exit lines upwards.
                leftLines[itemTD.entry] = roundcorner_top_left
                rightLines[itemTD.exit] = roundcorner_top_right
                if itemNum == 0:
                    # First item and above the line: also remove ascenders above the item's entry and exit, suppress the separator above it.
                    hasSeparator = False
                    for i in range(0, itemTD.entry):
                        leftLines[i] = " "
                    for i in range(0, itemTD.exit):
                        rightLines[i] = " "
            if itemNum >= self.default:
                # Item below the line: round off the entry/exit lines downwards.
                leftLines[itemTD.entry] = roundcorner_bot_left
                rightLines[itemTD.exit] = roundcorner_bot_right
                if itemNum == 0:
                    # First item and below the line: also suppress the separator above it.
                    hasSeparator = False
                if itemNum == (len(self.items) - 1):
                    # Last item and below the line: also remove descenders below the item's entry and exit
                    for i in range(itemTD.entry + 1, itemTD.height):
                        leftLines[i] = " "
                    for i in range(itemTD.exit + 1, itemTD.height):
                        rightLines[i] = " "
            if itemNum == self.default:
                # Item on the line: entry/exit are horizontal, and sets the outer entry/exit.
                leftLines[itemTD.entry] = cross
                rightLines[itemTD.exit] = cross
                moveEntry = True
                moveExit = True
                if itemNum == 0 and itemNum == (len(self.items) - 1):
                    # Only item and on the line: set entry/exit for straight through.
                    leftLines[itemTD.entry] = line
                    rightLines[itemTD.exit] = line
                elif itemNum == 0:
                    # First item and on the line: set entry/exit for no ascenders.
                    leftLines[itemTD.entry] = roundcorner_top_right
                    rightLines[itemTD.exit] = roundcorner_top_left
                elif itemNum == (len(self.items) - 1):
                    # Last item and on the line: set entry/exit for no descenders.
                    leftLines[itemTD.entry] = roundcorner_bot_right
                    rightLines[itemTD.exit] = roundcorner_bot_left
            leftJointTD = TextDiagram(itemTD.entry, itemTD.entry, leftLines)
            rightJointTD = TextDiagram(itemTD.exit, itemTD.exit, rightLines)
            itemTD = leftJointTD.appendRight(itemTD, "").appendRight(rightJointTD, "")
            separator = [line_vertical + (" " * (TextDiagram._maxWidth(diagramTD, itemTD) - 2)) + line_vertical] if hasSeparator else []
            diagramTD = diagramTD.appendBelow(itemTD, separator, moveEntry=moveEntry, moveExit=moveExit, options=opts)
        return diagramTD


class MultipleChoice(DiagramMultiContainer):
    def __init__(self, default: int, type: str, *items: Node) -> None:
        if not isinstance(default, int) or isinstance(default, bool):
            raise TypeError("The first argument of MultipleChoice() must be an integer.")
        if default < 0 or default >= len(items):
            raise IndexError("The first argument of MultipleChoice() must be an index for one of the items.")
        if type not in ("any", "all"):
            raise ValueError("The second argument of MultipleChoice() must be 'any' or 'all'.")
        DiagramMultiContainer.__init__(self, "g", items, {"class": "multiple-choice"})
        self.normal = default
        self.type = type
        self.needsSpace = True
        self._computeMetrics(Options)

    def _computeMetrics(self, opts: RailroadOptions) -> None:
        default = self.normal
        self.innerWidth = max(item.width for item in self.items)
        self.width = 30 + opts.AR + self.innerWidth + opts.AR + 20
        self.up = self.items[0].up
        self.down = self.items[-1].down
        self.height = self.items[default].height
        for i, item in enumerate(self.items):
            minimum = 10 + opts.AR if i in [default - 1, default + 1] else opts.AR
            if i < default:
                self.up += max(
                    minimum, item.height + item.down + opts.VS + self.items[i + 1].up
                )
            elif i == default:
                continue
            else:
                self.down += max(
                    minimum,
                    item.up + opts.VS + self.items[i - 1].down + self.items[i - 1].height,
                )
        self.down -= self.items[default].height  # already counted in self.height
        addDebug(self, opts)

    def _measure(self, opts: RailroadOptions) -> None:
        for item in self.items:
            item._measure(opts)
        self._computeMetrics(opts)

    def __repr__(self) -> str:
        items = ", ".join(repr(item) for item in self.items)
        return f"MultipleChoice({repr(self.default)}, {repr(self.type)}, {items})"

    def format(
        self, x: float, y: float, width: float, options: RailroadOptions | None = None
    ) -> MultipleChoice:
        opts = Options if options is None else options
        self.children = []
        leftGap, rightGap = determineGaps(width, self.width, opts)

        # Hook up the two sides if self is narrower than its stated width.
        Path(x, y, opts).h(leftGap).addTo(self)
        Path(x + leftGap + self.width, y + self.height, opts).h(rightGap).addTo(self)
        x += leftGap

        default = self.items[self.default]

        # Do the elements that curve above
        above = self.items[: self.default][::-1]
        if above:
            distanceFromY = max(
                10 + opts.AR, default.up + opts.VS + above[0].down + above[0].height
            )
        for i, ni, item in doubleenumerate(above):
            (Path(x + 30, y, opts).up(distanceFromY - opts.AR).arc("wn").addTo(self))
            item.format(x + 30 + opts.AR, y - distanceFromY, self.innerWidth, opts).addTo(self)
            (
                Path(x + 30 + opts.AR + self.innerWidth, y - distanceFromY + item.height, opts)
                .arc("ne")
                .down(distanceFromY - item.height + default.height - opts.AR - 10)
                .addTo(self)
            )
            if ni < -1:
                distanceFromY += max(
                    opts.AR, item.up + opts.VS + above[i + 1].down + above[i + 1].height
                )

        # Do the straight-line path.
        Path(x + 30, y, opts).right(opts.AR).addTo(self)
        self.items[self.default].format(x + 30 + opts.AR, y, self.innerWidth, opts).addTo(self)
        Path(x + 30 + opts.AR + self.innerWidth, y + self.height, opts).right(opts.AR).addTo(self)

        # Do the elements that curve below
        below = self.items[self.default + 1 :]
        if below:
            distanceFromY = max(
                10 + opts.AR, default.height + default.down + opts.VS + below[0].up
            )
        for i, item in enumerate(below):
            (Path(x + 30, y, opts).down(distanceFromY - opts.AR).arc("ws").addTo(self))
            item.format(x + 30 + opts.AR, y + distanceFromY, self.innerWidth, opts).addTo(self)
            (
                Path(x + 30 + opts.AR + self.innerWidth, y + distanceFromY + item.height, opts)
                .arc("se")
                .up(distanceFromY - opts.AR + item.height - default.height - 10)
                .addTo(self)
            )
            distanceFromY += max(
                opts.AR,
                item.height
                + item.down
                + opts.VS
                + (below[i + 1].up if i + 1 < len(below) else 0),
            )
        text = DiagramItem("g", attrs={"class": "diagram-text"}).addTo(self)
        DiagramItem(
            "title",
            text="take one or more branches, once each, in any order"
            if self.type == "any"
            else "take all branches, once each, in any order",
        ).addTo(text)
        DiagramItem(
            "path",
            attrs={
                "d": f"M {formatNum(x + 30)} {formatNum(y - 10)} h -26 a 4 4 0 0 0 -4 4 v 12 a 4 4 0 0 0 4 4 h 26 z",
                "class": "diagram-text",
            },
        ).addTo(text)
        DiagramItem(
            "text",
            text="1+" if self.type == "any" else "all",
            attrs={"x": x + 15, "y": y + 4, "class": "diagram-text"},
        ).addTo(text)
        DiagramItem(
            "path",
            attrs={
                "d": f"M {formatNum(x + self.width - 20)} {formatNum(y - 10)} h 16 a 4 4 0 0 1 4 4 v 12 a 4 4 0 0 1 -4 4 h -16 z",
                "class": "diagram-text",
            },
        ).addTo(text)
        DiagramItem(
            "path",
            attrs={
                "d": f"M {formatNum(x + self.width - 13)} {formatNum(y - 2)} a 4 4 0 1 0 6 -1 m 2.75 -1 h -4 v 4 m 0 -3 h 2",
                "style": "stroke-width: 1.75",
            },
        ).addTo(text)
        return self

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        (multi_repeat,) = TextDiagram._getParts(["multi_repeat"])
        anyAll = TextDiagram.rect("1+" if self.type == "any" else "all")
        diagramTD = Choice.toTextDiagram(self, options)  # type: ignore[arg-type]
        repeatTD = TextDiagram.rect(multi_repeat)
        diagramTD = anyAll.appendRight(diagramTD, "")
        diagramTD = diagramTD.appendRight(repeatTD, "")
        return diagramTD

    @property
    def default(self) -> int:
        return self.normal

    @default.setter
    def default(self, value: int) -> None:
        self.normal = value


class HorizontalChoice(DiagramMultiContainer):
    def __new__(cls, *items: Node) -> Any:
        if not items:
            raise ValueError("HorizontalChoice() must have at least one child.")
        if len(items) == 1:
            return Sequence(*items)
        else:
            return super().__new__(cls)

    def __init__(self, *items: Node):
        DiagramMultiContainer.__init__(self, "g", items, {"class": "horizontal-choice"})
        self.needsSpace = False
        self._computeMetrics(Options)

    def _computeMetrics(self, opts: RailroadOptions) -> None:
        allButLast = self.items[:-1]
        middles = self.items[1:-1]
        first = self.items[0]
        last = self.items[-1]

        self.width = (
            opts.AR  # starting track
            + opts.AR * 2 * (len(self.items) - 1)  # inbetween tracks
            + sum(x.width + (20 if x.needsSpace else 0) for x in self.items)  # items
            + (opts.AR if last.height > 0 else 0)  # needs space to curve up
            + opts.AR
        )  # ending track

        # Always exits at entrance height
        self.height = 0

        # All but the last have a track running above them
        self._upperTrack = max(opts.AR * 2, opts.VS, max(x.up for x in allButLast) + opts.VS)
        self.up = max(self._upperTrack, last.up)

        # All but the first have a track running below them
        # Last either straight-lines or curves up, so has different calculation
        self._lowerTrack = max(
            opts.VS,
            max(x.height + max(x.down + opts.VS, opts.AR * 2) for x in middles) if middles else 0,
            last.height + last.down + opts.VS,
        )
        if first.height < self._lowerTrack:
            # Make sure there's at least 2*AR room between first exit and lower track
            self._lowerTrack = max(self._lowerTrack, first.height + opts.AR * 2)
        self.down = max(self._lowerTrack, first.height + first.down)

        addDebug(self, opts)

    def _measure(self, opts: RailroadOptions) -> None:
        for item in self.items:
            item._measure(opts)
        self._computeMetrics(opts)

    def format(
        self, x: float, y: float, width: float, options: RailroadOptions | None = None
    ) -> HorizontalChoice:
        opts = Options if options is None else options
        self.children = []
        # Hook up the two sides if self is narrower than its stated width.
        leftGap, rightGap = determineGaps(width, self.width, opts)
        Path(x, y, opts).h(leftGap).addTo(self)
        Path(x + leftGap + self.width, y + self.height, opts).h(rightGap).addTo(self)
        x += leftGap

        first = self.items[0]
        last = self.items[-1]

        # upper track
        upperSpan = (
            sum(x.width + (20 if x.needsSpace else 0) for x in self.items[:-1])
            + (len(self.items) - 2) * opts.AR * 2
            - opts.AR
        )
        (
            Path(x, y, opts)
            .arc("se")
            .up(self._upperTrack - opts.AR * 2)
            .arc("wn")
            .h(upperSpan)
            .addTo(self)
        )

        # lower track
        lowerSpan = (
            sum(x.width + (20 if x.needsSpace else 0) for x in self.items[1:])
            + (len(self.items) - 2) * opts.AR * 2
            + (opts.AR if last.height > 0 else 0)
            - opts.AR
        )
        lowerStart = x + opts.AR + first.width + (20 if first.needsSpace else 0) + opts.AR * 2
        (
            Path(lowerStart, y + self._lowerTrack, opts)
            .h(lowerSpan)
            .arc("se")
            .up(self._lowerTrack - opts.AR * 2)
            .arc("wn")
            .addTo(self)
        )

        # Items
        for [i, item] in enumerate(self.items):
            # input track
            if i == 0:
                (Path(x, y, opts).h(opts.AR).addTo(self))
                x += opts.AR
            else:
                (
                    Path(x, y - self._upperTrack, opts)
                    .arc("ne")
                    .v(self._upperTrack - opts.AR * 2)
                    .arc("ws")
                    .addTo(self)
                )
                x += opts.AR * 2

            # item
            itemWidth = item.width + (20 if item.needsSpace else 0)
            item.format(x, y, itemWidth, opts).addTo(self)
            x += itemWidth

            # output track
            if i == len(self.items) - 1:
                if item.height == 0:
                    (Path(x, y, opts).h(opts.AR).addTo(self))
                else:
                    (Path(x, y + item.height, opts).arc("se").addTo(self))
            elif i == 0 and item.height > self._lowerTrack:
                # Needs to arc up to meet the lower track, not down.
                if item.height - self._lowerTrack >= opts.AR * 2:
                    (
                        Path(x, y + item.height, opts)
                        .arc("se")
                        .v(self._lowerTrack - item.height + opts.AR * 2)
                        .arc("wn")
                        .addTo(self)
                    )
                else:
                    # Not enough space to fit two arcs
                    # so just bail and draw a straight line for now.
                    (
                        Path(x, y + item.height, opts)
                        .l(opts.AR * 2, self._lowerTrack - item.height)
                        .addTo(self)
                    )
            else:
                (
                    Path(x, y + item.height, opts)
                    .arc("ne")
                    .v(self._lowerTrack - item.height - opts.AR * 2)
                    .arc("ws")
                    .addTo(self)
                )
        return self

    def __repr__(self) -> str:
        items = ", ".join(repr(item) for item in self.items)
        return f"HorizontalChoice({items})"

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        opts = Options if options is None else options
        line, line_vertical, roundcorner_bot_left, roundcorner_bot_right, roundcorner_top_left, roundcorner_top_right = TextDiagram._getParts(["line", "line_vertical", "roundcorner_bot_left", "roundcorner_bot_right", "roundcorner_top_left", "roundcorner_top_right"])

        # Format all the child items, so we can know the maximum entry, exit, and height.
        itemTDs = []
        for item in self.items:
            itemTDs.append(item.toTextDiagram(opts))
        # diagramEntry: distance from top to lowest entry, aka distance from top to diagram entry, aka final diagram entry and exit.
        diagramEntry = max([itemTD.entry for itemTD in itemTDs])
        # SOILToBaseline: distance from top to lowest entry before rightmost item, aka distance from skip-over-items line to rightmost entry, aka SOIL height.
        SOILToBaseline = max([itemTD.entry for itemTD in itemTDs[:-1]])
        # topToSOIL: distance from top to skip-over-items line.
        topToSOIL = diagramEntry - SOILToBaseline
        # baselineToSUIL: distance from lowest entry or exit after leftmost item to bottom, aka distance from entry to skip-under-items line, aka SUIL height.
        baselineToSUIL = max([itemTD.height - min(itemTD.entry, itemTD.exit) for itemTD in itemTDs[1:]]) - 1

        # The diagram starts with a line from its entry up to skip-over-items line:
        lines = [" " * 2] * topToSOIL
        lines += [roundcorner_top_left + line]
        lines += [line_vertical + " "] * SOILToBaseline
        lines += [roundcorner_bot_right + line]
        diagramTD = TextDiagram(len(lines) - 1, len(lines) - 1, lines)
        for itemNum, itemTD in enumerate(itemTDs):
            if itemNum > 0:
                # All items except the leftmost start with a line from the skip-over-items line down to their entry,
                # with a joining-line across at the skip-under-items line:
                lines = []
                lines += [" " * 2] * topToSOIL
                # All such items except the rightmost also have a continuation of the skip-over-items line:
                lineToNextItem = " " if itemNum == len(itemTDs) - 1 else line
                lines += [roundcorner_top_right + lineToNextItem]
                lines += [line_vertical + " "] * SOILToBaseline
                lines += [roundcorner_bot_left + line]
                lines += [" " * 2] * baselineToSUIL
                lines += [line * 2]
                entryTD = TextDiagram(diagramTD.exit, diagramTD.exit, lines)
                diagramTD = diagramTD.appendRight(entryTD, "")
            partTD = TextDiagram(0, 0, [])
            if itemNum < len(itemTDs) - 1:
                # All items except the rightmost start with a segment of the skip-over-items line at the top.
                # followed by enough blank lines to push their entry down to the previous item's exit:
                lines = []
                lines += [line * itemTD.width]
                lines += [" " * itemTD.width] * (SOILToBaseline - itemTD.entry)
                SOILSegment = TextDiagram(0, 0, lines)
                partTD = partTD.appendBelow(SOILSegment, [], options=opts)
            partTD = partTD.appendBelow(itemTD, [], moveEntry=True, moveExit=True, options=opts)
            if itemNum > 0:
                # All items except the leftmost end with enough blank lines to pad down to the skip-under-items
                # line, followed by a segment of the skip-under-items line:
                lines = []
                lines += [" " * itemTD.width] * (baselineToSUIL - (itemTD.height - itemTD.entry) + 1)
                lines += [line * itemTD.width]
                SUILSegment = TextDiagram(0, 0, lines)
                partTD = partTD.appendBelow(SUILSegment, [], options=opts)
            diagramTD = diagramTD.appendRight(partTD, "")
            if itemNum < len(itemTDs) - 1:
                # All items except the rightmost have a line from their exit down to the skip-under-items line,
                # with a joining-line across at the skip-over-items line:
                lines = []
                lines += [" " * 2] * topToSOIL
                lines += [line * 2]
                lines += [" " * 2] * (diagramTD.exit - topToSOIL - 1)
                lines += [line + roundcorner_top_right]
                lines += [" " + line_vertical] * (baselineToSUIL - (diagramTD.exit - diagramTD.entry))
                # All such items except the leftmost also have are continuing of the skip-under-items line from the previous item:
                lineFromPrevItem = line if itemNum > 0 else " "
                lines += [lineFromPrevItem + roundcorner_bot_left]
                entry = diagramEntry + 1 + (diagramTD.exit - diagramTD.entry)
                exitTD = TextDiagram(entry, diagramEntry + 1, lines)
                diagramTD = diagramTD.appendRight(exitTD, "")
            else:
                # The rightmost item has a line from the skip-under-items line and from its exit up to the diagram exit:
                lines = []
                lineFromExit = " " if diagramTD.exit != diagramTD.entry else line
                lines += [lineFromExit + roundcorner_top_left]
                lines += [" " + line_vertical] * (diagramTD.exit - diagramTD.entry - 1)
                if diagramTD.exit != diagramTD.entry:
                    lines += [line + roundcorner_bot_right]
                lines += [" " + line_vertical] * (baselineToSUIL - (diagramTD.exit - diagramTD.entry))
                lines += [line + roundcorner_bot_right]
                exitTD = TextDiagram(diagramTD.exit - diagramTD.entry, 0, lines)
                diagramTD = diagramTD.appendRight(exitTD, "")
        return diagramTD


def Optional(item: Node, skip: SkipArg = False) -> Choice:
    if skip is False:
        return Choice(1, Skip(), item)
    if skip is True or skip == "skip":
        return Choice(0, Skip(), item)
    raise ValueError(f"Unknown value for Optional()'s 'skip' argument: {skip!r}")


class OneOrMore(DiagramItem):
    def __init__(self, item: Node, repeat: Node | None = None) -> None:
        DiagramItem.__init__(self, "g", {"class": "one-or-more"})
        self.item = wrapString(item)
        repeat = repeat or Skip()
        self.rep = wrapString(repeat)
        self.needsSpace = True
        self._computeMetrics(Options)

    def _computeMetrics(self, opts: RailroadOptions) -> None:
        self.width = max(self.item.width, self.rep.width) + opts.AR * 2
        self.height = self.item.height
        self.up = self.item.up
        self.down = max(
            opts.AR * 2, self.item.down + opts.VS + self.rep.up + self.rep.height + self.rep.down
        )
        addDebug(self, opts)

    def _measure(self, opts: RailroadOptions) -> None:
        self.item._measure(opts)
        self.rep._measure(opts)
        self._computeMetrics(opts)

    def format(
        self, x: float, y: float, width: float, options: RailroadOptions | None = None
    ) -> OneOrMore:
        opts = Options if options is None else options
        self.children = []
        leftGap, rightGap = determineGaps(width, self.width, opts)

        # Hook up the two sides if self is narrower than its stated width.
        Path(x, y, opts).h(leftGap).addTo(self)
        Path(x + leftGap + self.width, y + self.height, opts).h(rightGap).addTo(self)
        x += leftGap

        # Draw item
        Path(x, y, opts).right(opts.AR).addTo(self)
        self.item.format(x + opts.AR, y, self.width - opts.AR * 2, opts).addTo(self)
        Path(x + self.width - opts.AR, y + self.height, opts).right(opts.AR).addTo(self)

        # Draw repeat arc
        distanceFromY = max(
            opts.AR * 2, self.item.height + self.item.down + opts.VS + self.rep.up
        )
        Path(x + opts.AR, y, opts).arc("nw").down(distanceFromY - opts.AR * 2).arc("ws").addTo(self)
        self.rep.format(x + opts.AR, y + distanceFromY, self.width - opts.AR * 2, opts).addTo(self)
        Path(x + self.width - opts.AR, y + distanceFromY + self.rep.height, opts).arc("se").up(
            distanceFromY - opts.AR * 2 + self.rep.height - self.item.height
        ).arc("en").addTo(self)

        return self

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        opts = Options if options is None else options
        line, repeat_top_left, repeat_left, repeat_bot_left, repeat_top_right, repeat_right, repeat_bot_right = TextDiagram._getParts(["line", "repeat_top_left", "repeat_left", "repeat_bot_left", "repeat_top_right", "repeat_right", "repeat_bot_right"])
        # Format the item and then format the repeat and append it to the bottom.
        itemTD = self.item.toTextDiagram(opts)
        repeatTD = self.rep.toTextDiagram(opts)
        itemAndRepeatTD = itemTD.appendBelow(repeatTD, [], options=opts)
        # Build the left side of the repeat line and append the combined item and repeat to its right.
        leftLines: list[str] = []
        leftLines += [repeat_top_left + line]
        leftLines += [repeat_left + " "] * ((itemTD.height - itemTD.entry) + repeatTD.entry - 1)
        leftLines += [repeat_bot_left + line]
        leftTD = TextDiagram(0, 0, leftLines)
        leftTD = leftTD.appendRight(itemAndRepeatTD, "")
        # Build the right side of the repeat line and append it to the combined left side, item, and repeat's right.
        rightLines: list[str] = []
        rightLines += [line + repeat_top_right]
        rightLines += [" " + repeat_right] * ((itemTD.height - itemTD.exit) + repeatTD.exit - 1)
        rightLines += [line + repeat_bot_right]
        rightTD = TextDiagram(0, 0, rightLines)
        diagramTD = leftTD.appendRight(rightTD, "")
        return diagramTD

    def walk(self, cb: WalkerF) -> None:
        cb(self)
        self.item.walk(cb)
        self.rep.walk(cb)

    def __repr__(self) -> str:
        return f"OneOrMore({repr(self.item)}, repeat={repr(self.rep)})"


def ZeroOrMore(item: Node, repeat: Node | None = None, skip: SkipArg = False) -> Choice:
    return Optional(OneOrMore(item, repeat), skip)


class Group(DiagramItem):
    def __init__(self, item: Node, label: Node | None = None) -> None:
        DiagramItem.__init__(self, "g", {"class": "group"})
        self.item = wrapString(item)
        self.label: DiagramItem | None
        if isinstance(label, DiagramItem):
            self.label = label
        elif label:
            self.label = Comment(label)
        else:
            self.label = None

        self.needsSpace = True
        self._computeMetrics(Options)

    def _computeMetrics(self, opts: RailroadOptions) -> None:
        self.width = max(
            self.item.width + (20 if self.item.needsSpace else 0),
            self.label.width if self.label else 0,
            opts.AR * 2,
        )
        self.height = self.item.height
        self.boxUp = max(self.item.up + opts.VS, opts.AR)
        self.up = self.boxUp
        if self.label:
            self.up += self.label.up + self.label.height + self.label.down
        self.down = max(self.item.down + opts.VS, opts.AR)
        addDebug(self, opts)

    def _measure(self, opts: RailroadOptions) -> None:
        self.item._measure(opts)
        if self.label:
            self.label._measure(opts)
        self._computeMetrics(opts)

    def format(
        self, x: float, y: float, width: float, options: RailroadOptions | None = None
    ) -> Group:
        opts = Options if options is None else options
        self.children = []
        leftGap, rightGap = determineGaps(width, self.width, opts)
        Path(x, y, opts).h(leftGap).addTo(self)
        Path(x + leftGap + self.width, y + self.height, opts).h(rightGap).addTo(self)
        x += leftGap

        DiagramItem(
            "rect",
            {
                "x": x,
                "y": y - self.boxUp,
                "width": self.width,
                "height": self.boxUp + self.height + self.down,
                "rx": opts.AR,
                "ry": opts.AR,
                "class": "group-box",
            },
        ).addTo(self)

        self.item.format(x, y, self.width, opts).addTo(self)
        if self.label:
            self.label.format(
                x,
                y - (self.boxUp + self.label.down + self.label.height),
                self.label.width,
                opts,
            ).addTo(self)

        return self

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        opts = Options if options is None else options
        diagramTD = TextDiagram.roundrect(self.item.toTextDiagram(opts), dashed=True)
        if self.label:
            labelTD = self.label.toTextDiagram(opts)
            if labelTD.width < diagramTD.width:
                leftGap, rightGap = TextDiagram._gaps(diagramTD.width, labelTD.width, options=opts)
                labelTD = labelTD.alter(
                    lines=TextDiagram._encloseLines(
                        labelTD.lines,
                        [" " * leftGap] * labelTD.height,
                        [" " * rightGap] * labelTD.height,
                    )
                )
            elif diagramTD.width < labelTD.width:
                diagramTD = diagramTD.expandWidth(labelTD.width, options=opts)
            diagramTD = labelTD.appendBelow(diagramTD, [], moveEntry=True, moveExit=True, options=opts).expand(0, 0, 1, 0)
        return diagramTD

    def walk(self, cb: WalkerF) -> None:
        cb(self)
        self.item.walk(cb)
        if self.label:
            self.label.walk(cb)

    def __repr__(self) -> str:
        return f"Group({repr(self.item)}, label={repr(self.label)})"


class Start(DiagramItem):
    def __init__(self, type: str = "simple", label: str | None = None) -> None:
        if type not in ("simple", "complex"):
            raise ValueError(f"Start type must be 'simple' or 'complex', got {type!r}.")
        DiagramItem.__init__(self, "g", {"class": "start"})
        self.up = 10
        self.down = 10
        self.type = type
        self.label = label
        self._measure(Options)

    def _measure(self, opts: RailroadOptions) -> None:
        if self.label:
            self.width = max(20, len(self.label) * opts.CHAR_WIDTH + 10)
        else:
            self.width = 20
        addDebug(self, opts)

    def format(
        self, x: float, y: float, width: float, options: RailroadOptions | None = None
    ) -> Start:
        opts = Options if options is None else options
        self.children = []
        path = Path(x, y - 10, opts)
        if self.type == "complex":
            path.down(20).m(0, -10).right(self.width).addTo(self)
        else:
            path.down(20).m(10, -20).down(20).m(-10, -10).right(self.width).addTo(self)
        if self.label:
            DiagramItem(
                "text",
                attrs={"x": x, "y": y - 15, "style": "text-anchor:start"},
                text=self.label,
            ).addTo(self)
        return self

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        cross, line, tee_right = TextDiagram._getParts(["cross", "line", "tee_right"])
        start = tee_right + cross + line if self.type == "simple" else tee_right + line
        labelTD = TextDiagram(0, 0, [])
        if self.label:
            width = max(len(start), len(self.label))
            labelTD = TextDiagram(0, 0, [TextDiagram._padR(self.label, width, " ")])
            start = TextDiagram._padR(start, width, line)
        startTD = TextDiagram(0, 0, [start])
        return labelTD.appendBelow(startTD, [], moveEntry=True, moveExit=True, options=options)

    def __repr__(self) -> str:
        return f"Start(type={repr(self.type)}, label={repr(self.label)})"


class End(DiagramItem):
    def __init__(self, type: str = "simple") -> None:
        if type not in ("simple", "complex"):
            raise ValueError(f"End type must be 'simple' or 'complex', got {type!r}.")
        DiagramItem.__init__(self, "path", {"class": "end"})
        self.width = 20
        self.up = 10
        self.down = 10
        self.type = type
        self._measure(Options)

    def _measure(self, opts: RailroadOptions) -> None:
        addDebug(self, opts)

    def format(
        self, x: float, y: float, width: float, options: RailroadOptions | None = None
    ) -> End:
        if self.type == "simple":
            self.attrs["d"] = f"M {formatNum(x)} {formatNum(y)} h 20 m -10 -10 v 20 m 10 -20 v 20"
        elif self.type == "complex":
            self.attrs["d"] = f"M {formatNum(x)} {formatNum(y)} h 20 m 0 -10 v 20"
        return self

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        cross, line, tee_left = TextDiagram._getParts(["cross", "line", "tee_left"])
        end = line + cross + tee_left if self.type == "simple" else line + tee_left
        return TextDiagram(0, 0, [end])

    def __repr__(self) -> str:
        return f"End(type={repr(self.type)})"


class Terminal(DiagramItem):
    def __init__(
        self, text: str, href: str | None = None, title: str | None = None, cls: str = ""
    ) -> None:
        DiagramItem.__init__(self, "g", {"class": f"terminal {cls}".strip()})
        self.text = text
        self.href = href
        self.title = title
        self.cls = cls
        self.up = 11
        self.down = 11
        self.needsSpace = True
        self._measure(Options)

    def _measure(self, opts: RailroadOptions) -> None:
        self.width = len(self.text) * opts.CHAR_WIDTH + 20
        addDebug(self, opts)

    def __repr__(self) -> str:
        return f"Terminal({repr(self.text)}, href={repr(self.href)}, title={repr(self.title)}, cls={repr(self.cls)})"

    def format(
        self, x: float, y: float, width: float, options: RailroadOptions | None = None
    ) -> Terminal:
        opts = Options if options is None else options
        self.children = []
        leftGap, rightGap = determineGaps(width, self.width, opts)

        # Hook up the two sides if self is narrower than its stated width.
        Path(x, y, opts).h(leftGap).addTo(self)
        Path(x + leftGap + self.width, y, opts).h(rightGap).addTo(self)

        DiagramItem(
            "rect",
            {
                "x": x + leftGap,
                "y": y - 11,
                "width": self.width,
                "height": self.up + self.down,
                "rx": 10,
                "ry": 10,
            },
        ).addTo(self)
        text = DiagramItem(
            "text", {"x": x + leftGap + self.width / 2, "y": y + 4}, self.text
        )
        if self.href is not None:
            DiagramItem("a", {"xlink:href": self.href}, text).addTo(self)
        else:
            text.addTo(self)
        if self.title is not None:
            DiagramItem("title", {}, self.title).addTo(self)
        return self

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        # Note: href, title, and cls are ignored for text diagrams.
        return TextDiagram.roundrect(self.text)


class NonTerminal(DiagramItem):
    def __init__(
        self, text: str, href: str | None = None, title: str | None = None, cls: str = ""
    ) -> None:
        DiagramItem.__init__(self, "g", {"class": f"non-terminal {cls}".strip()})
        self.text = text
        self.href = href
        self.title = title
        self.cls = cls
        self.up = 11
        self.down = 11
        self.needsSpace = True
        self._measure(Options)

    def _measure(self, opts: RailroadOptions) -> None:
        self.width = len(self.text) * opts.CHAR_WIDTH + 20
        addDebug(self, opts)

    def __repr__(self) -> str:
        return f"NonTerminal({repr(self.text)}, href={repr(self.href)}, title={repr(self.title)}, cls={repr(self.cls)})"

    def format(
        self, x: float, y: float, width: float, options: RailroadOptions | None = None
    ) -> NonTerminal:
        opts = Options if options is None else options
        self.children = []
        leftGap, rightGap = determineGaps(width, self.width, opts)

        # Hook up the two sides if self is narrower than its stated width.
        Path(x, y, opts).h(leftGap).addTo(self)
        Path(x + leftGap + self.width, y, opts).h(rightGap).addTo(self)

        DiagramItem(
            "rect",
            {
                "x": x + leftGap,
                "y": y - 11,
                "width": self.width,
                "height": self.up + self.down,
            },
        ).addTo(self)
        text = DiagramItem(
            "text", {"x": x + leftGap + self.width / 2, "y": y + 4}, self.text
        )
        if self.href is not None:
            DiagramItem("a", {"xlink:href": self.href}, text).addTo(self)
        else:
            text.addTo(self)
        if self.title is not None:
            DiagramItem("title", {}, self.title).addTo(self)
        return self

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        # Note: href, title, and cls are ignored for text diagrams.
        return TextDiagram.rect(self.text)


class Comment(DiagramItem):
    def __init__(
        self, text: str, href: str | None = None, title: str | None = None, cls: str = ""
    ) -> None:
        DiagramItem.__init__(self, "g", {"class": f"comment {cls}".strip()})
        self.text = text
        self.href = href
        self.title = title
        self.cls = cls
        self.up = 8
        self.down = 8
        self.needsSpace = True
        self._measure(Options)

    def _measure(self, opts: RailroadOptions) -> None:
        self.width = len(self.text) * opts.COMMENT_CHAR_WIDTH + 10
        addDebug(self, opts)

    def __repr__(self) -> str:
        return f"Comment({repr(self.text)}, href={repr(self.href)}, title={repr(self.title)}, cls={repr(self.cls)})"

    def format(
        self, x: float, y: float, width: float, options: RailroadOptions | None = None
    ) -> Comment:
        opts = Options if options is None else options
        self.children = []
        leftGap, rightGap = determineGaps(width, self.width, opts)

        # Hook up the two sides if self is narrower than its stated width.
        Path(x, y, opts).h(leftGap).addTo(self)
        Path(x + leftGap + self.width, y, opts).h(rightGap).addTo(self)

        text = DiagramItem(
            "text",
            {"x": x + leftGap + self.width / 2, "y": y + 5, "class": "comment"},
            self.text,
        )
        if self.href is not None:
            DiagramItem("a", {"xlink:href": self.href}, text).addTo(self)
        else:
            text.addTo(self)
        if self.title is not None:
            DiagramItem("title", {}, self.title).addTo(self)
        return self

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        # Note: href, title, and cls are ignored for text diagrams.
        return TextDiagram(0, 0, [self.text])


class Skip(DiagramItem):
    def __init__(self) -> None:
        DiagramItem.__init__(self, "g", {"class": "skip"})
        self.width = 0
        self.up = 0
        self.down = 0
        self._measure(Options)

    def _measure(self, opts: RailroadOptions) -> None:
        addDebug(self, opts)

    def format(
        self, x: float, y: float, width: float, options: RailroadOptions | None = None
    ) -> Skip:
        opts = Options if options is None else options
        self.children = []
        Path(x, y, opts).right(width).addTo(self)
        return self

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        (line,) = TextDiagram._getParts(["line"])
        return TextDiagram(0, 0, [line])

    def __repr__(self) -> str:
        return "Skip()"


class Block(DiagramItem):
    def __init__(
        self,
        width: float = 50,
        up: float = 15,
        height: float = 25,
        down: float = 15,
        needsSpace: bool = True,
    ) -> None:
        DiagramItem.__init__(self, "g", {"class": "block"})
        self.width = width
        self.height = height
        self.up = up
        self.down = down
        self.needsSpace = needsSpace
        self._measure(Options)

    def _measure(self, opts: RailroadOptions) -> None:
        addDebug(self, opts)

    def format(
        self, x: float, y: float, width: float, options: RailroadOptions | None = None
    ) -> Block:
        opts = Options if options is None else options
        self.children = []
        leftGap, rightGap = determineGaps(width, self.width, opts)
        Path(x, y, opts).h(leftGap).addTo(self)
        Path(x + leftGap + self.width, y, opts).h(rightGap).addTo(self)
        x += leftGap

        DiagramItem(
            "rect",
            {
                "x": x,
                "y": y - self.up,
                "width": self.width,
                "height": self.up + self.height + self.down,
            },
        ).addTo(self)
        return self

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        return TextDiagram.rect("")

    def __repr__(self) -> str:
        return (
            f"Block(width={self.width!r}, up={self.up!r}, height={self.height!r}, "
            f"down={self.down!r}, needsSpace={self.needsSpace!r})"
        )
