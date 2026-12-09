from __future__ import annotations

from .options import Options, RailroadOptions


class TextDiagram:
    # Characters to use in drawing diagrams.  See setFormatting(), PARTS_ASCII, and PARTS_UNICODE.
    parts: dict[str, str]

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
        line = self.parts["line"]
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

    def expand(self, left: int, right: int, top: int, bottom: int) -> TextDiagram:
        """
        Create and return a new TextDiagram by expanding this instance's data by the specified amount in the specified directions.
        """
        if left < 0 or right < 0 or top < 0 or bottom < 0:
            raise ValueError("Expansion values cannot be negative")
        if left + right + top + bottom == 0:
            return self.copy()
        line = self.parts["line"]
        newLines = []
        newLines += [(" " * (self.width + left + right))] * top
        for i in range(0, self.height):
            leftExpansion = line if i == self.entry else " "
            rightExpansion = line if i == self.exit else " "
            newLines += [(leftExpansion * left) + self.lines[i] + (rightExpansion * right)]
        newLines += [(" " * (self.width + left + right))] * bottom
        return self.__class__(self.entry + top, self.exit + top, newLines)

    @classmethod
    def rect(cls, item: str | TextDiagram, dashed: bool = False) -> TextDiagram:
        """
        Create and return a new TextDiagram for a rectangular box.
        """
        return cls._rectish("rect", item, dashed=dashed)

    @classmethod
    def roundrect(cls, item: str | TextDiagram, dashed: bool = False) -> TextDiagram:
        """
        Create and return a new TextDiagram for a rectangular box with rounded corners.
        """
        return cls._rectish("roundrect", item, dashed=dashed)

    @classmethod
    def setFormatting(
        cls,
        characters: dict[str, str] | None = None,
        defaults: dict[str, str] | None = None,
    ) -> None:
        """
        Set the characters to use for drawing text diagrams.
        """
        if characters is not None:
            cls.parts = {}
            if defaults is not None:
                cls.parts.update(defaults)
            cls.parts.update(characters)
        for name, value in cls.parts.items():
            if len(value) != 1:
                raise ValueError(f"Text part {name} must be 1 character, got {value!r}")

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

    @classmethod
    def _getParts(cls, partNames: list[str]) -> list[str]:
        """
        Return a list of text diagram drawing characters for the specified character names.
        """
        return [cls.parts[name] for name in partNames]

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
    def _rectish(cls, rect_type: str, data: str | TextDiagram, dashed: bool = False) -> TextDiagram:
        """
        Create and return a new TextDiagram for a rectangular box surrounding the specified TextDiagram, using the
        specified set of drawing characters (i.e., "rect" or "roundrect"), and possibly using dashed lines.
        """
        lineType = "_dashed" if dashed else ""
        topLeft, ctrLeft, botLeft, topRight, ctrRight, botRight, topHoriz, botHoriz, line, cross = cls._getParts([f"{rect_type}_top_left", f"{rect_type}_left{lineType}", f"{rect_type}_bot_left", f"{rect_type}_top_right", f"{rect_type}_right{lineType}", f"{rect_type}_bot_right", f"{rect_type}_top{lineType}", f"{rect_type}_bot{lineType}", "line", "cross"])
        itemWasFormatted = isinstance(data, TextDiagram)
        itemTD = data if isinstance(data, TextDiagram) else TextDiagram(0, 0, [data])
        # Create the rectangle and enclose the item in it.
        lines: list[str] = []
        lines += [(topHoriz * (itemTD.width + 2))]
        if itemWasFormatted:
            lines += itemTD.expand(1, 1, 0, 0).lines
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

    # Note:  All the drawing sequences below MUST be single characters.  setFormatting() checks this.

    # Unicode 25xx box drawing characters, plus a few others.
    PARTS_UNICODE = {
        "cross_diag"             : "\u2573",
        "corner_bot_left"        : "\u2514",
        "corner_bot_right"       : "\u2518",
        "corner_top_left"        : "\u250c",
        "corner_top_right"       : "\u2510",
        "cross"                  : "\u253c",
        "left"                   : "\u2502",
        "line"                   : "\u2500",
        "line_vertical"          : "\u2502",
        "multi_repeat"           : "\u21ba",
        "rect_bot"               : "\u2500",
        "rect_bot_dashed"        : "\u2504",
        "rect_bot_left"          : "\u2514",
        "rect_bot_right"         : "\u2518",
        "rect_left"              : "\u2502",
        "rect_left_dashed"       : "\u2506",
        "rect_right"             : "\u2502",
        "rect_right_dashed"      : "\u2506",
        "rect_top"               : "\u2500",
        "rect_top_dashed"        : "\u2504",
        "rect_top_left"          : "\u250c",
        "rect_top_right"         : "\u2510",
        "repeat_bot_left"        : "\u2570",
        "repeat_bot_right"       : "\u256f",
        "repeat_left"            : "\u2502",
        "repeat_right"           : "\u2502",
        "repeat_top_left"        : "\u256d",
        "repeat_top_right"       : "\u256e",
        "right"                  : "\u2502",
        "roundcorner_bot_left"   : "\u2570",
        "roundcorner_bot_right"  : "\u256f",
        "roundcorner_top_left"   : "\u256d",
        "roundcorner_top_right"  : "\u256e",
        "roundrect_bot"          : "\u2500",
        "roundrect_bot_dashed"   : "\u2504",
        "roundrect_bot_left"     : "\u2570",
        "roundrect_bot_right"    : "\u256f",
        "roundrect_left"         : "\u2502",
        "roundrect_left_dashed"  : "\u2506",
        "roundrect_right"        : "\u2502",
        "roundrect_right_dashed" : "\u2506",
        "roundrect_top"          : "\u2500",
        "roundrect_top_dashed"   : "\u2504",
        "roundrect_top_left"     : "\u256d",
        "roundrect_top_right"    : "\u256e",
        "separator"              : "\u2500",
        "tee_left"               : "\u2524",
        "tee_right"              : "\u251c",
    }

    # Plain old ASCII characters.
    PARTS_ASCII = {
        "cross_diag"             : "X",
        "corner_bot_left"        : "\\",
        "corner_bot_right"       : "/",
        "corner_top_left"        : "/",
        "corner_top_right"       : "\\",
        "cross"                  : "+",
        "left"                   : "|",
        "line"                   : "-",
        "line_vertical"          : "|",
        "multi_repeat"           : "&",
        "rect_bot"               : "-",
        "rect_bot_dashed"        : "-",
        "rect_bot_left"          : "+",
        "rect_bot_right"         : "+",
        "rect_left"              : "|",
        "rect_left_dashed"       : "|",
        "rect_right"             : "|",
        "rect_right_dashed"      : "|",
        "rect_top_dashed"        : "-",
        "rect_top"               : "-",
        "rect_top_left"          : "+",
        "rect_top_right"         : "+",
        "repeat_bot_left"        : "\\",
        "repeat_bot_right"       : "/",
        "repeat_left"            : "|",
        "repeat_right"           : "|",
        "repeat_top_left"        : "/",
        "repeat_top_right"       : "\\",
        "right"                  : "|",
        "roundcorner_bot_left"   : "\\",
        "roundcorner_bot_right"  : "/",
        "roundcorner_top_left"   : "/",
        "roundcorner_top_right"  : "\\",
        "roundrect_bot"          : "-",
        "roundrect_bot_dashed"   : "-",
        "roundrect_bot_left"     : "\\",
        "roundrect_bot_right"    : "/",
        "roundrect_left"         : "|",
        "roundrect_left_dashed"  : "|",
        "roundrect_right"        : "|",
        "roundrect_right_dashed" : "|",
        "roundrect_top"          : "-",
        "roundrect_top_dashed"   : "-",
        "roundrect_top_left"     : "/",
        "roundrect_top_right"    : "\\",
        "separator"              : "-",
        "tee_left"               : "|",
        "tee_right"              : "|",
    }


# Default to Unicode box characters, they're much prettier than raw ASCII.
TextDiagram.setFormatting(TextDiagram.PARTS_UNICODE)
