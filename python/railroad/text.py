from __future__ import annotations

from .options import PARTS_ASCII, PARTS_UNICODE, Options, RailroadOptions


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
        # lines[]: The visual data of this diagram-part.  Each line must be the same length.
        self.lines: list[str] = lines.copy()
        # width: The width of this diagram-part, in character cells.
        self.width: int = len(lines[0]) if len(lines) > 0 else 0
        assert entry <= len(lines), f"Entry is not within diagram vertically:\n{self._dump(False)}"
        assert exit <= len(lines), f"Exit is not within diagram vertically:\n{self._dump(False)}"
        for i in range(0, len(lines)):
            assert len(lines[0]) == len(lines[i]), f"Diagram data is not rectangular:\n{self._dump(False)}"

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
        newLines = self.lines if lines is None else lines
        return self.__class__(newEntry, newExit, newLines.copy())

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
        item1 = self.expandWidth(newWidth, options=options)
        item2 = item.expandWidth(newWidth, options=options)
        paddedBetween = [TextDiagram._padR(line, newWidth, " ") for line in linesBetween]
        newLines = [*item1.lines, *paddedBetween, *item2.lines]
        newEntry = self.height + len(linesBetween) + item.entry if moveEntry else self.entry
        newExit = self.height + len(linesBetween) + item.exit if moveExit else self.exit
        return self.__class__(newEntry, newExit, newLines)

    def appendRight(self, item: TextDiagram, charsBetween: str) -> TextDiagram:
        """
        Create and return a new TextDiagram by appending the specified TextDiagram to the right of this instance's data,
        aligning the left-hand exit and the right-hand entry points.  The charsBetween are inserted between the left-exit
        and right-entry, and equivalent spaces on all other lines.
        """
        joinLine = max(self.exit, item.entry)
        newHeight = max(self.height - self.exit, item.height - item.entry) + joinLine
        leftTopAdd = joinLine - self.exit
        leftBotAdd = newHeight - self.height - leftTopAdd
        rightTopAdd = joinLine - item.entry
        rightBotAdd = newHeight - item.height - rightTopAdd
        left = self.expand(0, 0, leftTopAdd, leftBotAdd)
        right = item.expand(0, 0, rightTopAdd, rightBotAdd)
        newLines = []
        for i in range(0, newHeight):
            sep = " " * len(charsBetween) if i != joinLine else charsBetween
            newLines += [(left.lines[i] + sep + right.lines[i])]
        newEntry = self.entry + leftTopAdd
        newExit = item.exit + rightTopAdd
        return self.__class__(newEntry, newExit, newLines)

    def expandWidth(self, newWidth: int, *, options: RailroadOptions | None = None) -> TextDiagram:
        if newWidth < self.width:
            raise ValueError(
                f"Cannot expandWidth() to a smaller width (changing {self.width} to {newWidth})"
            )
        if newWidth == self.width:
            return self.copy()
        leftGap, rightGap = TextDiagram._gaps(newWidth, self.width, options=options)
        (line,) = TextDiagram._getParts(["line"], options=options)
        lefts = []
        rights = []
        for i in range(self.height):
            leftChar = line if self.entry == i else " "
            rightChar = line if self.exit == i else " "
            lefts.append(leftChar * leftGap)
            rights.append(rightChar * rightGap)
        return self.alter(lines=TextDiagram._encloseLines(self.lines, lefts, rights))

    def expandHeight(self, newHeight: int) -> TextDiagram:
        if newHeight < self.height:
            raise ValueError(
                f"Cannot expandHeight() to a smaller height (changing {self.height} to {newHeight})"
            )
        if newHeight == self.height:
            return self.copy()
        topGap, bottomGap = TextDiagram._gaps(newHeight, self.height, "center")
        blank = " " * self.width
        newLines = [blank] * topGap + self.lines + [blank] * bottomGap
        return self.__class__(self.entry + topGap, self.exit + topGap, newLines)

    def center(self, width: int, pad: str) -> TextDiagram:
        """
        Create and return a new TextDiagram by centering the data of this instance within a new, equal or larger width.
        """
        if width < self.width:
            raise ValueError("Cannot center into smaller width")
        if width == self.width:
            return self.copy()
        leftGap, rightGap = TextDiagram._gaps(width, self.width, "center")
        left = [pad * leftGap] * self.height
        right = [pad * rightGap] * self.height
        return self.alter(lines=TextDiagram._encloseLines(self.lines, left, right))

    def copy(self) -> TextDiagram:
        """
        Create and return a new TextDiagram by copying this instance's data.
        """
        return self.__class__(self.entry, self.exit, self.lines.copy())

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
        (line,) = TextDiagram._getParts(["line"], options=options)
        newLines = []
        newLines += [(" " * (self.width + left + right))] * top
        for i in range(0, self.height):
            leftExpansion = line if i == self.entry else " "
            rightExpansion = line if i == self.exit else " "
            newLines += [(leftExpansion * left) + self.lines[i] + (rightExpansion * right)]
        newLines += [(" " * (self.width + left + right))] * bottom
        return self.__class__(self.entry + top, self.exit + top, newLines)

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
        itemWasFormatted = isinstance(data, TextDiagram)
        itemTD = data if isinstance(data, TextDiagram) else TextDiagram(0, 0, [data])
        # Create the rectangle and enclose the item in it.
        lines: list[str] = []
        lines += [(topHoriz * (itemTD.width + 2))]
        if itemWasFormatted:
            lines += itemTD.expand(1, 1, 0, 0, options=options).lines
        else:
            for i in range(0, len(itemTD.lines)):
                lines += [(" " + itemTD.lines[i] + " ")]
        lines += [(botHoriz * (itemTD.width + 2))]
        entry = itemTD.entry + 1
        exit = itemTD.exit + 1
        leftMaxWidth = cls._maxWidth(topLeft, ctrLeft, botLeft)
        lefts = [cls._padR(ctrLeft, leftMaxWidth, " ")] * len(lines)
        lefts[0] = cls._padR(topLeft, leftMaxWidth, topHoriz)
        lefts[-1] = cls._padR(botLeft, leftMaxWidth, botHoriz)
        if itemWasFormatted:
            lefts[entry] = cross
        rightMaxWidth = cls._maxWidth(topRight, ctrRight, botRight)
        rights = [cls._padL(ctrRight, rightMaxWidth, " ")] * len(lines)
        rights[0] = cls._padL(topRight, rightMaxWidth, topHoriz)
        rights[-1] = cls._padL(botRight, rightMaxWidth, botHoriz)
        if itemWasFormatted:
            rights[exit] = cross
        # Build the entry and exit perimeter.
        lines = TextDiagram._encloseLines(lines, lefts, rights)
        lefts = [" "] * len(lines)
        lefts[entry] = line
        rights = [" "] * len(lines)
        rights[exit] = line
        lines = TextDiagram._encloseLines(lines, lefts, rights)
        return cls(entry, exit, lines)

    def __repr__(self) -> str:
        return f"TextDiagram({self.entry}, {self.exit}, {self.lines})"
