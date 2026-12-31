from __future__ import annotations

from collections.abc import Callable
from collections.abc import Sequence as Seq
from typing import TYPE_CHECKING, Any, Literal

from .options import Options, RailroadOptions, _validateMaxTextCells
from .text import TextDiagram

if TYPE_CHECKING:
    from .svg import SvgElement

type Node = str | DiagramItem
type WriterF = Callable[[str], Any]
type WalkerF = Callable[[DiagramItem], Any]
type SkipArg = bool | Literal["skip"]


def wrapString(value: Node) -> DiagramItem:
    return value if isinstance(value, DiagramItem) else Terminal(value)


def _needsSpace(node: DiagramItem) -> bool:
    if isinstance(node, Block):
        return node.needsSpace
    return isinstance(
        node,
        Sequence
        | Stack
        | MultipleChoice
        | OneOrMore
        | Group
        | Terminal
        | NonTerminal
        | Comment,
    )


class DiagramItem:
    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        raise NotImplementedError("Virtual")

    def writeText(self, write: WriterF, options: RailroadOptions | None = None) -> None:
        write(self.toText(options))

    def toText(self, options: RailroadOptions | None = None) -> str:
        opts = Options if options is None else options
        limit = _validateMaxTextCells(opts.MAX_TEXT_CELLS)
        outputTD = self.toTextDiagram(opts)
        if limit is not None:
            cells = outputTD.width * outputTD.height
            if cells > limit:
                raise ValueError(
                    f"Text diagram size ({outputTD.width}x{outputTD.height} = {cells} cells) "
                    f"exceeds MAX_TEXT_CELLS ({limit})."
                )
        output = str(outputTD)
        if opts.ESCAPE_HTML:
            output = (
                output.replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace('"', "&quot;")
                .replace("'", "&apos;")
            )
        return output

    def walk(self, cb: WalkerF) -> None:
        cb(self)


def _validateStyle(style: str | None) -> str | None:
    if style is not None and not isinstance(style, str):
        raise TypeError(f"style must be a string or None, got {type(style).__name__}.")
    return style


def _reprArgs(pieces: list[str], style: str | None) -> str:
    if style is not None:
        pieces.append(f"style={style!r}")
    return ", ".join(pieces)


class DiagramMultiContainer(DiagramItem):
    def __init__(self, items: Seq[Node], *, style: str | None = None) -> None:
        self.items: list[DiagramItem] = [wrapString(item) for item in items]
        self.style: str | None = _validateStyle(style)

    def walk(self, cb: WalkerF) -> None:
        cb(self)
        for item in self.items:
            item.walk(cb)


class Diagram(DiagramMultiContainer):
    def __init__(self, *items: Node, type: str = "simple", style: str | None = None) -> None:
        if type not in ("simple", "complex"):
            raise ValueError(f"Diagram type must be 'simple' or 'complex', got {type!r}.")
        DiagramMultiContainer.__init__(self, list(items), style=style)
        self.type = type
        if not self.items or not isinstance(self.items[0], Start):
            self.items.insert(0, Start(self.type))
        if not self.items or not isinstance(self.items[-1], End):
            self.items.append(End(self.type))

    def __repr__(self) -> str:
        items = ", ".join(map(repr, self.items[1:-1]))
        pieces = [] if not items else [items]
        if self.type != "simple":
            pieces.append(f"type={repr(self.type)}")
        return f"Diagram({_reprArgs(pieces, self.style)})"

    def __str__(self) -> str:
        return self.toSvg()

    def format(
        self,
        paddingTop: float = 20,
        paddingRight: float | None = None,
        paddingBottom: float | None = None,
        paddingLeft: float | None = None,
        *,
        options: RailroadOptions | None = None,
    ) -> SvgElement:
        from .svg import renderSvg

        return renderSvg(self, paddingTop, paddingRight, paddingBottom, paddingLeft, options=options)

    def writeSvg(self, write: WriterF, options: RailroadOptions | None = None) -> None:
        self.format(options=options).writeSvg(write)

    def toSvg(self, options: RailroadOptions | None = None) -> str:
        return self.format(options=options).toSvg()

    def writeStandalone(
        self,
        write: WriterF,
        css: str | None = None,
        options: RailroadOptions | None = None,
    ) -> None:
        self.format(options=options).writeStandalone(write, css=css)

    def toStandalone(
        self, css: str | None = None, options: RailroadOptions | None = None
    ) -> str:
        return self.format(options=options).toStandalone(css=css)

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        opts = Options if options is None else options
        (separator,) = TextDiagram._getParts(["separator"], options=opts)
        diagramTD = self.items[0].toTextDiagram(opts)
        for item in self.items[1:]:
            itemTD = item.toTextDiagram(opts)
            if _needsSpace(item):
                itemTD = itemTD.expand(1, 1, 0, 0, options=opts)
            diagramTD = diagramTD.appendRight(itemTD, separator)
        return diagramTD


class ComplexDiagram(Diagram):
    def __init__(self, *items: Node, style: str | None = None) -> None:
        super().__init__(*items, type="complex", style=style)

    def __repr__(self) -> str:
        args = _reprArgs([repr(item) for item in self.items[1:-1]], self.style)
        return f"ComplexDiagram({args})"


class Sequence(DiagramMultiContainer):
    def __init__(self, *items: Node, style: str | None = None) -> None:
        DiagramMultiContainer.__init__(self, items, style=style)

    def __repr__(self) -> str:
        args = _reprArgs([repr(item) for item in self.items], self.style)
        return f"Sequence({args})"

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        opts = Options if options is None else options
        (separator,) = TextDiagram._getParts(["separator"], options=opts)
        diagramTD = TextDiagram(0, 0, [""])
        for item in self.items:
            itemTD = item.toTextDiagram(opts)
            if _needsSpace(item):
                itemTD = itemTD.expand(1, 1, 0, 0, options=opts)
            diagramTD = diagramTD.appendRight(itemTD, separator)
        return diagramTD


class Stack(DiagramMultiContainer):
    def __init__(self, *items: Node, style: str | None = None) -> None:
        if not items:
            raise ValueError("Stack() must have at least one child.")
        DiagramMultiContainer.__init__(self, items, style=style)

    def __repr__(self) -> str:
        args = _reprArgs([repr(item) for item in self.items], self.style)
        return f"Stack({args})"

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        opts = Options if options is None else options
        corner_bot_left, corner_bot_right, corner_top_left, corner_top_right, line, line_vertical = TextDiagram._getParts(["corner_bot_left", "corner_bot_right", "corner_top_left", "corner_top_right", "line", "line_vertical"], options=opts)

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
            itemTD = itemTD.expand(leftPad, rightPad, 0, 0, options=opts)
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
    def __new__(cls, *items: Node, style: str | None = None) -> Any:
        if not items:
            raise ValueError("OptionalSequence() must have at least one child.")
        if len(items) == 1:
            return Sequence(*items, style=style)
        return super().__new__(cls)

    def __init__(self, *items: Node, style: str | None = None) -> None:
        DiagramMultiContainer.__init__(self, items, style=style)

    def __repr__(self) -> str:
        args = _reprArgs([repr(item) for item in self.items], self.style)
        return f"OptionalSequence({args})"

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        opts = Options if options is None else options
        line, line_vertical, roundcorner_bot_left, roundcorner_bot_right, roundcorner_top_left, roundcorner_top_right = TextDiagram._getParts(["line", "line_vertical", "roundcorner_bot_left", "roundcorner_bot_right", "roundcorner_top_left", "roundcorner_top_right"], options=opts)

        # Format all the child items, so we can know the maximum entry.
        itemTDs = []
        for item in self.items:
            itemTDs.append(item.toTextDiagram(opts))
        # SOILHeight: rows between the skip-over-items line and the entry baseline,
        # accounting for how far earlier items lower the exit line.
        # If the rightmost item rises above the skip-over-items line, appendRight pads the top.
        SOILHeight = 0
        exitDrop = 0
        for itemTD in itemTDs[:-1]:
            SOILHeight = max(SOILHeight, itemTD.entry - exitDrop)
            exitDrop += itemTD.exit - itemTD.entry

        # The diagram starts with a line from its entry up to the skip-over-items line:
        diagramTD = TextDiagram._fromRuns(
            SOILHeight + 1,
            SOILHeight + 1,
            2,
            [
                (roundcorner_top_left + line, 1),
                (line_vertical + " ", SOILHeight),
                (roundcorner_bot_right + line, 1),
            ],
        )
        for itemNum, itemTD in enumerate(itemTDs):
            if itemNum > 0:
                # All items except the leftmost start with a line from their entry down to their skip-under-item line,
                # with a joining-line across at the skip-over-items line:
                skipDownTD = TextDiagram._fromRuns(
                    diagramTD.exit,
                    diagramTD.exit,
                    2,
                    [
                        (line * 2, 1),
                        (" " * 2, diagramTD.exit - 1),
                        (line + roundcorner_top_right, 1),
                        (" " + line_vertical, itemTD.height - itemTD.entry - 1),
                        (" " + roundcorner_bot_left, 1),
                    ],
                )
                diagramTD = diagramTD.appendRight(skipDownTD, "")
                # All items except the leftmost next have a line from skip-over-items line down to their entry,
                # with joining-lines at their entry and at their skip-under-item line:
                # All such items except the rightmost also have a continuation of the skip-over-items line:
                lineToNextItem = line if itemNum < len(itemTDs) - 1 else " "
                entryTD = TextDiagram._fromRuns(
                    diagramTD.exit,
                    diagramTD.exit,
                    3,
                    [
                        (line + roundcorner_top_right + lineToNextItem, 1),
                        (" " + line_vertical + " ", diagramTD.exit - 1),
                        (line + roundcorner_bot_left + line, 1),
                        (" " * 3, itemTD.height - itemTD.entry - 1),
                        (line * 3, 1),
                    ],
                )
                diagramTD = diagramTD.appendRight(entryTD, "")
            partTD = TextDiagram(0, 0, [])
            if itemNum < len(itemTDs) - 1:
                # All items except the rightmost have a segment of the skip-over-items line at the top,
                # followed by enough blank lines to push their entry down to the previous item's exit:
                gap = max(0, diagramTD.exit - 1 - itemTD.entry)
                SOILSegment = TextDiagram(0, 0, [line * itemTD.width]).expand(0, 0, 0, gap, options=opts)
                partTD = partTD.appendBelow(SOILSegment, [], options=opts)
            partTD = partTD.appendBelow(itemTD, [], moveEntry=True, moveExit=True, options=opts)
            if itemNum > 0:
                # All items except the leftmost have their skip-under-item line at the bottom.
                SUILSegment = TextDiagram(0, 0, [line * itemTD.width])
                partTD = partTD.appendBelow(SUILSegment, [], options=opts)
            diagramTD = diagramTD.appendRight(partTD, "")
            if itemNum > 0:
                # All items except the leftmost have a line from their skip-under-item line to their exit:
                # All such items except the rightmost also have a joining-line across at the skip-over-items line:
                skipOverChar = line if itemNum < len(itemTDs) - 1 else " "
                skipUpTD = TextDiagram._fromRuns(
                    diagramTD.exit,
                    diagramTD.exit,
                    2,
                    [
                        (skipOverChar * 2, 1),
                        (" " * 2, diagramTD.exit - 1),
                        (line + roundcorner_top_left, 1),
                        (" " + line_vertical, partTD.height - partTD.exit - 2),
                        (line + roundcorner_bot_right, 1),
                    ],
                )
                diagramTD = diagramTD.appendRight(skipUpTD, "")
        return diagramTD


class AlternatingSequence(DiagramMultiContainer):
    def __new__(cls, *items: Node, style: str | None = None) -> Any:
        if len(items) == 1:
            return Sequence(*items, style=style)
        if len(items) == 2:
            return super().__new__(cls)
        raise ValueError(
            f"AlternatingSequence() must have one or two children, got {len(items)}."
        )

    def __init__(self, *items: Node, style: str | None = None) -> None:
        DiagramMultiContainer.__init__(self, items, style=style)

    def __repr__(self) -> str:
        args = _reprArgs([repr(item) for item in self.items], self.style)
        return f"AlternatingSequence({args})"

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        opts = Options if options is None else options
        cross_diag, corner_bot_left, corner_bot_right, corner_top_left, corner_top_right, line, line_vertical, tee_left, tee_right = TextDiagram._getParts(["cross_diag", "roundcorner_bot_left", "roundcorner_bot_right", "roundcorner_top_left", "roundcorner_top_right", "line", "line_vertical", "tee_left", "tee_right"], options=opts)

        firstTD = self.items[0].toTextDiagram(opts)
        secondTD = self.items[1].toTextDiagram(opts)
        maxWidth = max(3, TextDiagram._maxWidth(firstTD, secondTD))
        leftLines: list[str] = []
        rightLines: list[str] = []
        separator: list[str] = []
        leftGap, rightGap = TextDiagram._gaps(maxWidth, firstTD.width, options=opts)
        diagramTD = firstTD.expand(leftGap, rightGap, 0, 0, options=opts)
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
        secondTD = secondTD.expand(leftGap, rightGap, 0, 0, options=opts)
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
    def __init__(self, default: int, *items: Node, style: str | None = None) -> None:
        if not isinstance(default, int) or isinstance(default, bool):
            raise TypeError("The first argument of Choice() must be an integer.")
        if default < 0 or default >= len(items):
            raise IndexError("The first argument of Choice() must be an index for one of the items.")
        DiagramMultiContainer.__init__(self, items, style=style)
        self.normal = default

    @property
    def default(self) -> int:
        return self.normal

    @default.setter
    def default(self, value: int) -> None:
        self.normal = value

    def __repr__(self) -> str:
        args = _reprArgs([str(self.normal), *(repr(item) for item in self.items)], self.style)
        return f"Choice({args})"

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        opts = Options if options is None else options
        cross, line, line_vertical, roundcorner_bot_left, roundcorner_bot_right, roundcorner_top_left, roundcorner_top_right = TextDiagram._getParts(["cross", "line", "line_vertical", "roundcorner_bot_left", "roundcorner_bot_right", "roundcorner_top_left", "roundcorner_top_right"], options=opts)
        # Format all the child items, so we can know the maximum width.
        itemTDs = []
        for item in self.items:
            itemTDs.append(item.toTextDiagram(opts).expand(1, 1, 0, 0, options=opts))
        max_item_width = max([i.width for i in itemTDs])
        separatorTD = TextDiagram(0, 0, [line_vertical + (" " * max_item_width) + line_vertical])
        diagramTD = TextDiagram(0, 0, [])
        # Format the choice collection.
        for itemNum, itemTD in enumerate(itemTDs):
            leftPad, rightPad = TextDiagram._gaps(max_item_width, itemTD.width, options=opts)
            itemTD = itemTD.expand(leftPad, rightPad, 0, 0, options=opts)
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
            if hasSeparator:
                diagramTD = diagramTD.appendBelow(separatorTD, [], options=opts)
            diagramTD = diagramTD.appendBelow(itemTD, [], moveEntry=moveEntry, moveExit=moveExit, options=opts)
        return diagramTD


class MultipleChoice(DiagramMultiContainer):
    def __init__(self, default: int, type: str, *items: Node, style: str | None = None) -> None:
        if not isinstance(default, int) or isinstance(default, bool):
            raise TypeError("The first argument of MultipleChoice() must be an integer.")
        if default < 0 or default >= len(items):
            raise IndexError("The first argument of MultipleChoice() must be an index for one of the items.")
        if type not in ("any", "all"):
            raise ValueError("The second argument of MultipleChoice must be 'any' or 'all'.")
        DiagramMultiContainer.__init__(self, items, style=style)
        self.normal = default
        self.type = type

    @property
    def default(self) -> int:
        return self.normal

    @default.setter
    def default(self, value: int) -> None:
        self.normal = value

    def __repr__(self) -> str:
        args = _reprArgs([repr(self.default), repr(self.type), *(repr(item) for item in self.items)], self.style)
        return f"MultipleChoice({args})"

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        (multi_repeat,) = TextDiagram._getParts(["multi_repeat"], options=options)
        anyAll = TextDiagram.rect("1+" if self.type == "any" else "all", options=options)
        diagramTD = Choice.toTextDiagram(self, options)  # type: ignore[arg-type]
        repeatTD = TextDiagram.rect(multi_repeat, options=options)
        diagramTD = anyAll.appendRight(diagramTD, "")
        diagramTD = diagramTD.appendRight(repeatTD, "")
        return diagramTD


class HorizontalChoice(DiagramMultiContainer):
    def __new__(cls, *items: Node, style: str | None = None) -> Any:
        if not items:
            raise ValueError("HorizontalChoice() must have at least one child.")
        if len(items) == 1:
            return Sequence(*items, style=style)
        return super().__new__(cls)

    def __init__(self, *items: Node, style: str | None = None) -> None:
        DiagramMultiContainer.__init__(self, items, style=style)

    def __repr__(self) -> str:
        args = _reprArgs([repr(item) for item in self.items], self.style)
        return f"HorizontalChoice({args})"

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        opts = Options if options is None else options
        line, line_vertical, roundcorner_bot_left, roundcorner_bot_right, roundcorner_top_left, roundcorner_top_right = TextDiagram._getParts(["line", "line_vertical", "roundcorner_bot_left", "roundcorner_bot_right", "roundcorner_top_left", "roundcorner_top_right"], options=opts)

        # Format all the child items, so we can know the maximum entry, exit, and height.
        itemTDs = []
        for item in self.items:
            itemTDs.append(item.toTextDiagram(opts))
        # SOILToBaseline: rows between the skip-over-items line and the entry baseline.
        # If the rightmost item rises above the skip-over-items line, appendRight pads the top.
        SOILToBaseline = max([itemTD.entry for itemTD in itemTDs[:-1]])
        # baselineToSUIL: distance from lowest entry or exit after leftmost item to bottom, aka distance from entry to skip-under-items line, aka SUIL height.
        baselineToSUIL = max([itemTD.height - min(itemTD.entry, itemTD.exit) for itemTD in itemTDs[1:]]) - 1

        # The diagram starts with a line from its entry up to skip-over-items line:
        diagramTD = TextDiagram._fromRuns(
            SOILToBaseline + 1,
            SOILToBaseline + 1,
            2,
            [
                (roundcorner_top_left + line, 1),
                (line_vertical + " ", SOILToBaseline),
                (roundcorner_bot_right + line, 1),
            ],
        )
        for itemNum, itemTD in enumerate(itemTDs):
            if itemNum > 0:
                # All items except the leftmost start with a line from the skip-over-items line down to their entry,
                # with a joining-line across at the skip-under-items line:
                # All such items except the rightmost also have a continuation of the skip-over-items line:
                lineToNextItem = " " if itemNum == len(itemTDs) - 1 else line
                entryTD = TextDiagram._fromRuns(
                    diagramTD.exit,
                    diagramTD.exit,
                    2,
                    [
                        (roundcorner_top_right + lineToNextItem, 1),
                        (line_vertical + " ", SOILToBaseline),
                        (roundcorner_bot_left + line, 1),
                        (" " * 2, baselineToSUIL),
                        (line * 2, 1),
                    ],
                )
                diagramTD = diagramTD.appendRight(entryTD, "")
            partTD = TextDiagram(0, 0, [])
            if itemNum < len(itemTDs) - 1:
                # All items except the rightmost start with a segment of the skip-over-items line at the top.
                # followed by enough blank lines to push their entry down to the previous item's exit:
                gap = max(0, SOILToBaseline - itemTD.entry)
                SOILSegment = TextDiagram(0, 0, [line * itemTD.width]).expand(0, 0, 0, gap, options=opts)
                partTD = partTD.appendBelow(SOILSegment, [], options=opts)
            partTD = partTD.appendBelow(itemTD, [], moveEntry=True, moveExit=True, options=opts)
            if itemNum > 0:
                # All items except the leftmost end with enough blank lines to pad down to the skip-under-items
                # line, followed by a segment of the skip-under-items line:
                gap = max(0, baselineToSUIL - (itemTD.height - itemTD.entry) + 1)
                SUILSegment = TextDiagram(0, 0, [line * itemTD.width]).expand(0, 0, gap, 0, options=opts)
                partTD = partTD.appendBelow(SUILSegment, [], options=opts)
            diagramTD = diagramTD.appendRight(partTD, "")
            if itemNum < len(itemTDs) - 1:
                # All items except the rightmost have a line from their exit to the skip-under-items line,
                # with a joining-line across at the skip-over-items line.
                # The leftmost item's exit can sit at or below the skip-under-items line.
                SUILLine = diagramTD.entry + baselineToSUIL + 1
                # All such items except the leftmost also have a continuation of the skip-under-items line from the previous item:
                lineFromPrevItem = line if itemNum > 0 else " "
                runs: list[tuple[str, int]] = [(line * 2, 1)]
                if diagramTD.exit < SUILLine:
                    runs += [
                        (" " * 2, diagramTD.exit - 1),
                        (line + roundcorner_top_right, 1),
                        (" " + line_vertical, SUILLine - diagramTD.exit - 1),
                        (lineFromPrevItem + roundcorner_bot_left, 1),
                    ]
                elif diagramTD.exit == SUILLine:
                    runs += [
                        (" " * 2, diagramTD.exit - 1),
                        (line * 2, 1),
                    ]
                else:
                    runs += [
                        (" " * 2, SUILLine - 1),
                        (lineFromPrevItem + roundcorner_top_left, 1),
                        (" " + line_vertical, diagramTD.exit - SUILLine - 1),
                        (line + roundcorner_bot_right, 1),
                    ]
                exitTD = TextDiagram._fromRuns(diagramTD.exit, diagramTD.entry, 2, runs)
                diagramTD = diagramTD.appendRight(exitTD, "")
            else:
                # The rightmost item has a line from the skip-under-items line and from its exit up to the diagram exit:
                lineFromExit = " " if diagramTD.exit != diagramTD.entry else line
                exitTD = TextDiagram._fromRuns(
                    diagramTD.exit - diagramTD.entry,
                    0,
                    2,
                    [
                        (lineFromExit + roundcorner_top_left, 1),
                        (" " + line_vertical, diagramTD.exit - diagramTD.entry - 1),
                        (line + roundcorner_bot_right, 1 if diagramTD.exit != diagramTD.entry else 0),
                        (" " + line_vertical, baselineToSUIL - (diagramTD.exit - diagramTD.entry)),
                        (line + roundcorner_bot_right, 1),
                    ],
                )
                diagramTD = diagramTD.appendRight(exitTD, "")
        return diagramTD


def Optional(item: Node, skip: SkipArg = False, *, style: str | None = None) -> Choice:
    if skip is False:
        return Choice(1, Skip(), item, style=style)
    if skip is True or skip == "skip":
        return Choice(0, Skip(), item, style=style)
    raise ValueError(f"Unknown value for Optional()'s 'skip' argument: {skip!r}")


class OneOrMore(DiagramItem):
    def __init__(self, item: Node, repeat: Node | None = None, *, style: str | None = None) -> None:
        self.item = wrapString(item)
        self.rep = wrapString(repeat or Skip())
        self.style: str | None = _validateStyle(style)

    def walk(self, cb: WalkerF) -> None:
        cb(self)
        self.item.walk(cb)
        self.rep.walk(cb)

    def __repr__(self) -> str:
        args = _reprArgs([repr(self.item), f"repeat={repr(self.rep)}"], self.style)
        return f"OneOrMore({args})"

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        opts = Options if options is None else options
        line, repeat_top_left, repeat_left, repeat_bot_left, repeat_top_right, repeat_right, repeat_bot_right = TextDiagram._getParts(["line", "repeat_top_left", "repeat_left", "repeat_bot_left", "repeat_top_right", "repeat_right", "repeat_bot_right"], options=opts)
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


def ZeroOrMore(item: Node, repeat: Node | None = None, skip: SkipArg = False, *, style: str | None = None) -> Choice:
    return Optional(OneOrMore(item, repeat), skip, style=style)


class Group(DiagramItem):
    def __init__(self, item: Node, label: Node | None = None, *, style: str | None = None) -> None:
        self.item = wrapString(item)
        self.label: DiagramItem | None
        if isinstance(label, DiagramItem):
            self.label = label
        elif label:
            self.label = Comment(label)
        else:
            self.label = None
        self.style: str | None = _validateStyle(style)

    def walk(self, cb: WalkerF) -> None:
        cb(self)
        self.item.walk(cb)
        if self.label:
            self.label.walk(cb)

    def __repr__(self) -> str:
        args = _reprArgs([repr(self.item), f"label={repr(self.label)}"], self.style)
        return f"Group({args})"

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        opts = Options if options is None else options
        diagramTD = TextDiagram.roundrect(self.item.toTextDiagram(opts), dashed=True, options=opts)
        if self.label:
            labelTD = self.label.toTextDiagram(opts)
            if labelTD.width < diagramTD.width:
                leftGap, rightGap = TextDiagram._gaps(diagramTD.width, labelTD.width, options=opts)
                labelTD = labelTD._padHorizontal(leftGap, rightGap)
            elif diagramTD.width < labelTD.width:
                diagramTD = diagramTD.expandWidth(labelTD.width, options=opts)
            diagramTD = labelTD.appendBelow(diagramTD, [], moveEntry=True, moveExit=True, options=opts).expand(0, 0, 1, 0)
        return diagramTD


class Start(DiagramItem):
    def __init__(self, type: str = "simple", label: str | None = None, *, style: str | None = None) -> None:
        if type not in ("simple", "complex"):
            raise ValueError(f"Start type must be 'simple' or 'complex', got {type!r}.")
        self.type = type
        self.label = label
        self.style: str | None = _validateStyle(style)

    def __repr__(self) -> str:
        args = _reprArgs([f"type={repr(self.type)}", f"label={repr(self.label)}"], self.style)
        return f"Start({args})"

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        cross, line, tee_right = TextDiagram._getParts(["cross", "line", "tee_right"], options=options)
        start = tee_right + cross + line if self.type == "simple" else tee_right + line
        labelTD = TextDiagram(0, 0, [])
        if self.label:
            width = max(len(start), len(self.label))
            labelTD = TextDiagram(0, 0, [TextDiagram._padR(self.label, width, " ")])
            start = TextDiagram._padR(start, width, line)
        startTD = TextDiagram(0, 0, [start])
        return labelTD.appendBelow(startTD, [], moveEntry=True, moveExit=True, options=options)


class End(DiagramItem):
    def __init__(self, type: str = "simple", *, style: str | None = None) -> None:
        if type not in ("simple", "complex"):
            raise ValueError(f"End type must be 'simple' or 'complex', got {type!r}.")
        self.type = type
        self.style: str | None = _validateStyle(style)

    def __repr__(self) -> str:
        args = _reprArgs([f"type={repr(self.type)}"], self.style)
        return f"End({args})"

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        cross, line, tee_left = TextDiagram._getParts(["cross", "line", "tee_left"], options=options)
        end = line + cross + tee_left if self.type == "simple" else line + tee_left
        return TextDiagram(0, 0, [end])


class Terminal(DiagramItem):
    def __init__(
        self,
        text: str,
        href: str | None = None,
        title: str | None = None,
        cls: str = "",
        *,
        style: str | None = None,
    ) -> None:
        self.text = text
        self.href = href
        self.title = str(title) if title is not None else None
        self.cls = cls
        self.style: str | None = _validateStyle(style)

    def __repr__(self) -> str:
        args = _reprArgs(
            [repr(self.text), f"href={repr(self.href)}", f"title={repr(self.title)}", f"cls={repr(self.cls)}"],
            self.style,
        )
        return f"Terminal({args})"

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        # Note: href, title, cls, and style are ignored for text diagrams.
        return TextDiagram.roundrect(self.text, options=options)


class NonTerminal(DiagramItem):
    def __init__(
        self,
        text: str,
        href: str | None = None,
        title: str | None = None,
        cls: str = "",
        *,
        style: str | None = None,
    ) -> None:
        self.text = text
        self.href = href
        self.title = str(title) if title is not None else None
        self.cls = cls
        self.style: str | None = _validateStyle(style)

    def __repr__(self) -> str:
        args = _reprArgs(
            [repr(self.text), f"href={repr(self.href)}", f"title={repr(self.title)}", f"cls={repr(self.cls)}"],
            self.style,
        )
        return f"NonTerminal({args})"

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        # Note: href, title, cls, and style are ignored for text diagrams.
        return TextDiagram.rect(self.text, options=options)


class Comment(DiagramItem):
    def __init__(
        self,
        text: str,
        href: str | None = None,
        title: str | None = None,
        cls: str = "",
        *,
        style: str | None = None,
    ) -> None:
        self.text = text
        self.href = href
        self.title = str(title) if title is not None else None
        self.cls = cls
        self.style: str | None = _validateStyle(style)

    def __repr__(self) -> str:
        args = _reprArgs(
            [repr(self.text), f"href={repr(self.href)}", f"title={repr(self.title)}", f"cls={repr(self.cls)}"],
            self.style,
        )
        return f"Comment({args})"

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        # Note: href, title, cls, and style are ignored for text diagrams.
        return TextDiagram(0, 0, [self.text])


class Skip(DiagramItem):
    def __repr__(self) -> str:
        return "Skip()"

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        (line,) = TextDiagram._getParts(["line"], options=options)
        return TextDiagram(0, 0, [line])


_MAX_BLOCK_DIM = 10_000


def _clampBlockDim(val: float) -> float:
    if val > 0:
        return _MAX_BLOCK_DIM if val >= _MAX_BLOCK_DIM else val
    return 0


class Block(DiagramItem):
    def __init__(
        self,
        width: float = 50,
        up: float = 15,
        height: float = 25,
        down: float = 15,
        needsSpace: bool = True,
        *,
        style: str | None = None,
    ) -> None:
        self.width = _clampBlockDim(width)
        self.height = _clampBlockDim(height)
        self.up = _clampBlockDim(up)
        self.down = _clampBlockDim(down)
        self.needsSpace = needsSpace
        self.style: str | None = _validateStyle(style)

    def __repr__(self) -> str:
        args = _reprArgs(
            [
                f"width={self.width!r}",
                f"up={self.up!r}",
                f"height={self.height!r}",
                f"down={self.down!r}",
                f"needsSpace={self.needsSpace!r}",
            ],
            self.style,
        )
        return f"Block({args})"

    def toTextDiagram(self, options: RailroadOptions | None = None) -> TextDiagram:
        return TextDiagram.rect("", options=options)
