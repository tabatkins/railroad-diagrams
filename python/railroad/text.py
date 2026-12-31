from __future__ import annotations

from typing import Literal, Self

from .options import PARTS_ASCII, PARTS_UNICODE, Options, RailroadOptions

type _PlacedNode = tuple[int, int, _TextNode]
type _TextNode = (
    tuple[Literal["L"], list[str]] | tuple[Literal["F"], str, int, int] | tuple[Literal["C"], list[_PlacedNode]]
)

_EMPTY_NODE: _TextNode = ("L", [])


def _composeNodes(children: list[_PlacedNode]) -> _TextNode:
    if not children:
        return _EMPTY_NODE
    if len(children) == 1 and children[0][0] == 0 and children[0][1] == 0:
        return children[0][2]
    return ("C", children)


class TextDiagram:
    PARTS_UNICODE: dict[str, str] = PARTS_UNICODE
    PARTS_ASCII: dict[str, str] = PARTS_ASCII

    def __init__(self, entry: int, exit: int, lines: list[str]) -> None:
        # entry: The entry line for this diagram-part.
        self.entry: int = entry
        # exit: The exit line for this diagram-part.
        self.exit: int = exit
        # height: The height of this diagram-part, in lines.
        self.height: int = len(lines)
        # width: The width of this diagram-part, in character cells.
        self.width: int = len(lines[0]) if len(lines) > 0 else 0
        copied = lines.copy()
        self._node: _TextNode = _EMPTY_NODE
        # Populate _lines during validation so _dump() can display invalid inputs.
        self._lines: list[str] | None = copied
        assert entry <= len(copied), f"Entry is not within diagram vertically:\n{self._dump(False)}"
        assert exit <= len(copied), f"Exit is not within diagram vertically:\n{self._dump(False)}"
        for i in range(0, len(copied)):
            assert len(copied[0]) == len(copied[i]), f"Diagram data is not rectangular:\n{self._dump(False)}"
        self._node = ("L", copied) if self.height > 0 and self.width > 0 else _EMPTY_NODE
        self._lines = None

    @classmethod
    def _fromNode(cls, entry: int, exit: int, width: int, height: int, node: _TextNode) -> Self:
        td = cls.__new__(cls)
        td.entry = entry
        td.exit = exit
        td.height = height
        td.width = width if height > 0 else 0
        td._node = node if height > 0 and width > 0 else _EMPTY_NODE
        td._lines = None
        assert entry <= height, f"Entry is not within diagram vertically:\n{td._dump(False)}"
        assert exit <= height, f"Exit is not within diagram vertically:\n{td._dump(False)}"
        return td

    @classmethod
    def _fromRuns(cls, entry: int, exit: int, width: int, runs: list[tuple[str, int]]) -> Self:
        children: list[_PlacedNode] = []
        y = 0
        for text, count in runs:
            if count <= 0:
                continue
            assert len(text) == width, f"Run width {len(text)} does not match expected width {width}: {text!r}"
            if text.strip(" "):
                children.append((0, y, ("F", text, 1, count)))
            y += count
        return cls._fromNode(entry, exit, width, y, _composeNodes(children))

    def _asNode(self) -> _TextNode:
        if self._lines is not None:
            return ("L", self._lines.copy())
        return self._node

    @property
    def lines(self) -> list[str]:
        """The visual data of this diagram-part, materialized lazily on first access."""
        if self._lines is None:
            self._lines = self._renderLines()
            self._node = _EMPTY_NODE
        return self._lines

    @lines.setter
    def lines(self, value: list[str]) -> None:
        self._lines = value
        self._node = _EMPTY_NODE

    def _renderLines(self) -> list[str]:
        height = self.height
        if height == 0:
            return []
        width = self.width
        if width == 0:
            return [""] * height
        node = self._node
        if node[0] == "L" and len(node[1]) == height and len(node[1][0]) == width:
            return node[1].copy()
        # Every composite places disjoint children in left-to-right order per row,
        # so an iterative pre-order walk appends spans in strictly increasing x order.
        rows: list[list[tuple[int, str, int]]] = [[] for _ in range(height)]
        stack: list[_PlacedNode] = [(0, 0, node)]
        while stack:
            ox, oy, cur = stack.pop()
            if cur[0] == "L":
                for dy, line in enumerate(cur[1]):
                    if line:
                        rows[oy + dy].append((ox, line, 1))
            elif cur[0] == "F":
                _, unit, count, fillHeight = cur
                span = (ox, unit, count)
                for dy in range(fillHeight):
                    rows[oy + dy].append(span)
            else:
                children = cur[1]
                for i in range(len(children) - 1, -1, -1):
                    cx, cy, child = children[i]
                    stack.append((ox + cx, oy + cy, child))
        blank: str | None = None
        out: list[str] = []
        for spans in rows:
            if not spans:
                if blank is None:
                    blank = " " * width
                out.append(blank)
                continue
            parts: list[str] = []
            cursor = 0
            for x, text, repeat in spans:
                if x > cursor:
                    parts.append(" " * (x - cursor))
                chunk = text if repeat == 1 else text * repeat
                parts.append(chunk)
                cursor = x + len(chunk)
            if cursor < width:
                parts.append(" " * (width - cursor))
            out.append("".join(parts))
        return out

    def __str__(self) -> str:
        return "\n".join(self.lines) + "\n"

    def alter(
        self,
        entry: int | None = None,
        exit: int | None = None,
        lines: list[str] | None = None,
    ) -> TextDiagram:
        """
        Create and return a new TextDiagram based on this instance, with the specified changes.
        """
        newEntry = self.entry if entry is None else entry
        newExit = self.exit if exit is None else exit
        if lines is not None:
            return self.__class__(newEntry, newExit, lines.copy())
        return self._fromNode(newEntry, newExit, self.width, self.height, self._asNode())

    def appendBelow(
        self,
        item: TextDiagram,
        linesBetween: list[str],
        moveEntry: bool = False,
        moveExit: bool = False,
        *,
        options: RailroadOptions | None = None,
    ) -> TextDiagram:
        """
        Create and return a new TextDiagram by appending the specified lines below this instance's data,
        and then appending the specified TextDiagram below those lines, possibly setting the resulting
        TextDiagram's entry and or exit indices to those of the appended item.
        """
        newWidth = max(self.width, item.width)
        item1 = self if self.width == newWidth else self.expandWidth(newWidth, options=options)
        item2 = item if item.width == newWidth else item.expandWidth(newWidth, options=options)
        children: list[_PlacedNode] = []
        if item1.height > 0 and item1.width > 0:
            children.append((0, 0, item1._asNode()))
        for i, between in enumerate(linesBetween):
            if len(between) > newWidth:
                TextDiagram._padR(between, newWidth, " ")
            if between:
                children.append((0, self.height + i, ("L", [between])))
        item2Top = self.height + len(linesBetween)
        if item2.height > 0 and item2.width > 0:
            children.append((0, item2Top, item2._asNode()))
        newHeight = item2Top + item.height
        newEntry = item2Top + item.entry if moveEntry else self.entry
        newExit = item2Top + item.exit if moveExit else self.exit
        return self._fromNode(newEntry, newExit, newWidth, newHeight, _composeNodes(children))

    def appendRight(self, item: TextDiagram, charsBetween: str) -> TextDiagram:
        """
        Create and return a new TextDiagram by appending the specified TextDiagram to the right of this instance's data,
        aligning the left-hand exit and the right-hand entry points.  The charsBetween are inserted between the left-exit
        and right-entry, and equivalent spaces on all other lines.
        """
        joinLine = max(self.exit, item.entry)
        newHeight = max(self.height - self.exit, item.height - item.entry) + joinLine
        leftTopAdd = joinLine - self.exit
        rightTopAdd = joinLine - item.entry
        sepLen = len(charsBetween)
        children: list[_PlacedNode] = []
        if self.height > 0 and self.width > 0:
            children.append((0, leftTopAdd, self._asNode()))
        if sepLen > 0 and 0 <= joinLine < newHeight:
            children.append((self.width, joinLine, ("L", [charsBetween])))
        if item.height > 0 and item.width > 0:
            children.append((self.width + sepLen, rightTopAdd, item._asNode()))
        newEntry = self.entry + leftTopAdd
        newExit = item.exit + rightTopAdd
        return self._fromNode(newEntry, newExit, self.width + sepLen + item.width, newHeight, _composeNodes(children))

    def expandWidth(self, newWidth: int, *, options: RailroadOptions | None = None) -> TextDiagram:
        if newWidth < self.width:
            raise ValueError(
                f"Cannot expandWidth() to a smaller width (changing {self.width} to {newWidth})"
            )
        if newWidth == self.width:
            return self.copy()
        leftGap, rightGap = TextDiagram._gaps(newWidth, self.width, options=options)
        return self.expand(leftGap, rightGap, 0, 0, options=options)

    def expandHeight(self, newHeight: int) -> TextDiagram:
        if newHeight < self.height:
            raise ValueError(
                f"Cannot expandHeight() to a smaller height (changing {self.height} to {newHeight})"
            )
        if newHeight == self.height:
            return self.copy()
        topGap, _ = TextDiagram._gaps(newHeight, self.height, "center")
        children: list[_PlacedNode] = [(0, topGap, self._asNode())] if self.height > 0 and self.width > 0 else []
        return self._fromNode(self.entry + topGap, self.exit + topGap, self.width, newHeight, _composeNodes(children))

    def center(self, width: int, pad: str) -> TextDiagram:
        """
        Create and return a new TextDiagram by centering the data of this instance within a new, equal or larger width.
        """
        if width < self.width:
            raise ValueError("Cannot center into smaller width")
        if width == self.width:
            return self.copy()
        leftGap, rightGap = TextDiagram._gaps(width, self.width, "center")
        if self.height == 0:
            return self._fromNode(self.entry, self.exit, 0, 0, _EMPTY_NODE)
        leftWidth = leftGap * len(pad)
        rightWidth = rightGap * len(pad)
        children: list[_PlacedNode] = []
        if leftWidth > 0 and pad != " ":
            children.append((0, 0, ("F", pad, leftGap, self.height)))
        if self.width > 0:
            children.append((leftWidth, 0, self._asNode()))
        if rightWidth > 0 and pad != " ":
            children.append((leftWidth + self.width, 0, ("F", pad, rightGap, self.height)))
        return self._fromNode(
            self.entry, self.exit, leftWidth + self.width + rightWidth, self.height, _composeNodes(children)
        )

    def _padHorizontal(self, left: int, right: int) -> TextDiagram:
        if self.height == 0:
            return self._fromNode(self.entry, self.exit, 0, 0, _EMPTY_NODE)
        children: list[_PlacedNode] = [(left, 0, self._asNode())] if self.width > 0 else []
        return self._fromNode(self.entry, self.exit, left + self.width + right, self.height, _composeNodes(children))

    def copy(self) -> TextDiagram:
        """
        Create and return a new TextDiagram by copying this instance's data.
        """
        return self._fromNode(self.entry, self.exit, self.width, self.height, self._asNode())

    def expand(
        self, left: int, right: int, top: int, bottom: int, *, options: RailroadOptions | None = None
    ) -> TextDiagram:
        """
        Create and return a new TextDiagram by expanding this instance's data by the specified amount in the specified directions.
        """
        if left < 0 or right < 0 or top < 0 or bottom < 0:
            raise ValueError("Expansion values cannot be negative")
        if left + right + top + bottom == 0:
            return self.copy()
        newHeight = top + self.height + bottom
        newWidth = self.width + left + right
        children: list[_PlacedNode] = []
        line = TextDiagram._getParts(["line"], options=options)[0] if (left > 0 or right > 0) else " "
        if left > 0 and 0 <= self.entry < self.height and line != " ":
            children.append((0, top + self.entry, ("F", line, left, 1)))
        if self.height > 0 and self.width > 0:
            children.append((left, top, self._asNode()))
        if right > 0 and 0 <= self.exit < self.height and line != " ":
            children.append((left + self.width, top + self.exit, ("F", line, right, 1)))
        return self._fromNode(self.entry + top, self.exit + top, newWidth, newHeight, _composeNodes(children))

    @classmethod
    def rect(
        cls, item: str | TextDiagram, dashed: bool = False, *, options: RailroadOptions | None = None
    ) -> TextDiagram:
        """
        Create and return a new TextDiagram for a rectangular box.
        """
        return cls._rectish("rect", item, dashed=dashed, options=options)

    @classmethod
    def roundrect(
        cls, item: str | TextDiagram, dashed: bool = False, *, options: RailroadOptions | None = None
    ) -> TextDiagram:
        """
        Create and return a new TextDiagram for a rectangular box with rounded corners.
        """
        return cls._rectish("roundrect", item, dashed=dashed, options=options)

    def _dump(self, show: bool = True) -> str:
        """
        Dump out the data of this instance for debugging, either displaying or returning it.
        DO NOT use this for actual work, only for debugging or in assertion output.
        """
        result = f"height={self.height}; len(lines)={len(self.lines)}"
        if self.entry > len(self.lines):
            result += f"; entry outside diagram: entry={self.entry}"
        if self.exit > len(self.lines):
            result += f"; exit outside diagram: exit={self.exit}"
        for y in range(0, max(len(self.lines), self.entry + 1, self.exit + 1)):
            result = result + f"\n[{y:03}]"
            if y < len(self.lines):
                result = result + f" '{self.lines[y]}' len={len(self.lines[y])}"
            if y == self.entry and y == self.exit:
                result += " <- entry, exit"
            elif y == self.entry:
                result += " <- entry"
            elif y == self.exit:
                result += " <- exit"
        if show:
            print(result)
        return result

    @classmethod
    def _encloseLines(cls, lines: list[str], lefts: list[str], rights: list[str]) -> list[str]:
        """
        Join the lefts, lines, and rights arrays together, line-by-line, and return the result.
        """
        if len(lines) != len(lefts) or len(lines) != len(rights):
            raise ValueError("All arguments must be the same length")
        return [lefts[i] + lines[i] + rights[i] for i in range(len(lines))]

    @staticmethod
    def _gaps(
        outerWidth: int,
        innerWidth: int,
        alignment: str | None = None,
        *,
        options: RailroadOptions | None = None,
    ) -> tuple[int, int]:
        """
        Return the left and right pad spacing based on the alignment configuration setting.
        """
        diff = outerWidth - innerWidth
        if diff < 0:
            raise ValueError(f"Larger innerWidth ({innerWidth}) than outerWidth ({outerWidth})")
        opts = Options if options is None else options
        align = opts.INTERNAL_ALIGNMENT if alignment is None else alignment
        if align == "left":
            return 0, diff
        elif align == "right":
            return diff, 0
        else:
            left = diff // 2
            right = diff - left
            return left, right

    @staticmethod
    def _getParts(partNames: list[str], *, options: RailroadOptions | None = None) -> list[str]:
        """
        Return a list of text diagram drawing characters for the specified character names.
        """
        parts = (Options if options is None else options).TEXT_PARTS
        return [parts[name] for name in partNames]

    @staticmethod
    def _maxWidth(*args: int | str | list[str] | TextDiagram) -> int:
        """
        Return the maximum width of all of the arguments.
        """
        maxWidth = 0
        for arg in args:
            if isinstance(arg, TextDiagram):
                width = arg.width
            elif isinstance(arg, list):
                width = max((len(e) for e in arg), default=0)
            elif isinstance(arg, int):
                width = len(str(arg))
            else:
                width = len(arg)
            if width > maxWidth:
                maxWidth = width
        return maxWidth

    @staticmethod
    def _padL(string: str, width: int, pad: str) -> str:
        """
        Pad the specified string on the left to the specified width with the specified pad string and return the result.
        """
        gap = width - len(string)
        if gap < 0 or gap % len(pad) != 0:
            raise ValueError(f"Gap {gap} must be a non-negative multiple of pad string {pad!r}")
        return (pad * (gap // len(pad))) + string

    @staticmethod
    def _padR(string: str, width: int, pad: str) -> str:
        """
        Pad the specified string on the right to the specified width with the specified pad string and return the result.
        """
        gap = width - len(string)
        if gap < 0 or gap % len(pad) != 0:
            raise ValueError(f"Gap {gap} must be a non-negative multiple of pad string {pad!r}")
        return string + (pad * (gap // len(pad)))

    @classmethod
    def _rectish(
        cls,
        rect_type: str,
        data: str | TextDiagram,
        dashed: bool = False,
        *,
        options: RailroadOptions | None = None,
    ) -> TextDiagram:
        """
        Create and return a new TextDiagram for a rectangular box surrounding the specified TextDiagram, using the
        specified set of drawing characters (i.e., "rect" or "roundrect"), and possibly using dashed lines.
        """
        lineType = "_dashed" if dashed else ""
        topLeft, ctrLeft, botLeft, topRight, ctrRight, botRight, topHoriz, botHoriz, line, cross = cls._getParts([f"{rect_type}_top_left", f"{rect_type}_left{lineType}", f"{rect_type}_bot_left", f"{rect_type}_top_right", f"{rect_type}_right{lineType}", f"{rect_type}_bot_right", f"{rect_type}_top{lineType}", f"{rect_type}_bot{lineType}", "line", "cross"], options=options)
        leftMaxWidth = cls._maxWidth(topLeft, ctrLeft, botLeft)
        rightMaxWidth = cls._maxWidth(topRight, ctrRight, botRight)
        leftTop = cls._padR(topLeft, leftMaxWidth, topHoriz)
        leftMid = cls._padR(ctrLeft, leftMaxWidth, " ")
        leftBot = cls._padR(botLeft, leftMaxWidth, botHoriz)
        rightTop = cls._padL(topRight, rightMaxWidth, topHoriz)
        rightMid = cls._padL(ctrRight, rightMaxWidth, " ")
        rightBot = cls._padL(botRight, rightMaxWidth, botHoriz)
        if not isinstance(data, TextDiagram):
            innerWidth = len(data) + 2
            return cls(
                1,
                1,
                [
                    " " + leftTop + (topHoriz * innerWidth) + rightTop + " ",
                    line + leftMid + " " + data + " " + rightMid + line,
                    " " + leftBot + (botHoriz * innerWidth) + rightBot + " ",
                ],
            )
        innerWidth = data.width + 2
        newHeight = data.height + 2
        entry = data.entry + 1
        exit = data.exit + 1
        innerX = 1 + leftMaxWidth
        rightX = innerX + innerWidth
        children: list[_PlacedNode] = [(1, 0, ("L", [leftTop]))]
        if entry > 1:
            children.append((1, 1, ("F", leftMid, 1, entry - 1)))
        children.append((0, entry, ("L", [line + cross])))
        if entry < newHeight - 1:
            if newHeight - 2 > entry:
                children.append((1, entry + 1, ("F", leftMid, 1, newHeight - 2 - entry)))
            children.append((1, newHeight - 1, ("L", [leftBot])))
        children.append((innerX, 0, ("F", topHoriz, innerWidth, 1)))
        if data.height > 0:
            inner = data.expand(1, 1, 0, 0, options=options)
            children.append((innerX, 1, inner._asNode()))
        children.append((innerX, newHeight - 1, ("F", botHoriz, innerWidth, 1)))
        children.append((rightX, 0, ("L", [rightTop])))
        if exit > 1:
            children.append((rightX, 1, ("F", rightMid, 1, exit - 1)))
        children.append((rightX, exit, ("L", [cross + line])))
        if exit < newHeight - 1:
            if newHeight - 2 > exit:
                children.append((rightX, exit + 1, ("F", rightMid, 1, newHeight - 2 - exit)))
            children.append((rightX, newHeight - 1, ("L", [rightBot])))
        return cls._fromNode(entry, exit, rightX + rightMaxWidth + 1, newHeight, ("C", children))

    def __repr__(self) -> str:
        return f"TextDiagram({self.entry}, {self.exit}, {self.lines})"
