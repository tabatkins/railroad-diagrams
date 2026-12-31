from __future__ import annotations

from dataclasses import dataclass, field

# Note: All drawing sequences below must be single characters.
PARTS_UNICODE: dict[str, str] = {
    "cross_diag": "\u2573",
    "corner_bot_left": "\u2514",
    "corner_bot_right": "\u2518",
    "corner_top_left": "\u250c",
    "corner_top_right": "\u2510",
    "cross": "\u253c",
    "left": "\u2502",
    "line": "\u2500",
    "line_vertical": "\u2502",
    "multi_repeat": "\u21ba",
    "rect_bot": "\u2500",
    "rect_bot_dashed": "\u2504",
    "rect_bot_left": "\u2514",
    "rect_bot_right": "\u2518",
    "rect_left": "\u2502",
    "rect_left_dashed": "\u2506",
    "rect_right": "\u2502",
    "rect_right_dashed": "\u2506",
    "rect_top": "\u2500",
    "rect_top_dashed": "\u2504",
    "rect_top_left": "\u250c",
    "rect_top_right": "\u2510",
    "repeat_bot_left": "\u2570",
    "repeat_bot_right": "\u256f",
    "repeat_left": "\u2502",
    "repeat_right": "\u2502",
    "repeat_top_left": "\u256d",
    "repeat_top_right": "\u256e",
    "right": "\u2502",
    "roundcorner_bot_left": "\u2570",
    "roundcorner_bot_right": "\u256f",
    "roundcorner_top_left": "\u256d",
    "roundcorner_top_right": "\u256e",
    "roundrect_bot": "\u2500",
    "roundrect_bot_dashed": "\u2504",
    "roundrect_bot_left": "\u2570",
    "roundrect_bot_right": "\u256f",
    "roundrect_left": "\u2502",
    "roundrect_left_dashed": "\u2506",
    "roundrect_right": "\u2502",
    "roundrect_right_dashed": "\u2506",
    "roundrect_top": "\u2500",
    "roundrect_top_dashed": "\u2504",
    "roundrect_top_left": "\u256d",
    "roundrect_top_right": "\u256e",
    "separator": "\u2500",
    "tee_left": "\u2524",
    "tee_right": "\u251c",
}

PARTS_ASCII: dict[str, str] = {
    "cross_diag": "X",
    "corner_bot_left": "\\",
    "corner_bot_right": "/",
    "corner_top_left": "/",
    "corner_top_right": "\\",
    "cross": "+",
    "left": "|",
    "line": "-",
    "line_vertical": "|",
    "multi_repeat": "&",
    "rect_bot": "-",
    "rect_bot_dashed": "-",
    "rect_bot_left": "+",
    "rect_bot_right": "+",
    "rect_left": "|",
    "rect_left_dashed": "|",
    "rect_right": "|",
    "rect_right_dashed": "|",
    "rect_top_dashed": "-",
    "rect_top": "-",
    "rect_top_left": "+",
    "rect_top_right": "+",
    "repeat_bot_left": "\\",
    "repeat_bot_right": "/",
    "repeat_left": "|",
    "repeat_right": "|",
    "repeat_top_left": "/",
    "repeat_top_right": "\\",
    "right": "|",
    "roundcorner_bot_left": "\\",
    "roundcorner_bot_right": "/",
    "roundcorner_top_left": "/",
    "roundcorner_top_right": "\\",
    "roundrect_bot": "-",
    "roundrect_bot_dashed": "-",
    "roundrect_bot_left": "\\",
    "roundrect_bot_right": "/",
    "roundrect_left": "|",
    "roundrect_left_dashed": "|",
    "roundrect_right": "|",
    "roundrect_right_dashed": "|",
    "roundrect_top": "-",
    "roundrect_top_dashed": "-",
    "roundrect_top_left": "/",
    "roundrect_top_right": "\\",
    "separator": "-",
    "tee_left": "|",
    "tee_right": "|",
}


def _validateMaxTextCells(value: int | None) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"MAX_TEXT_CELLS must be a non-negative int or None, got {type(value).__name__}.")
    if value < 0:
        raise ValueError(f"MAX_TEXT_CELLS must be non-negative, got {value}.")
    return value


@dataclass
class RailroadOptions:
    """Display and layout options for SVG and text diagram rendering."""

    DEBUG: bool = False  # if true, writes some debug information into attributes
    VS: float = 8  # minimum vertical separation between things. For a 3px stroke, must be at least 4
    AR: float = 10  # radius of arcs
    DIAGRAM_CLASS: str = "railroad-diagram"  # class to put on the root <svg>
    STROKE_ODD_PIXEL_LENGTH: bool = True  # is the stroke width an odd (1px, 3px, etc) pixel length?
    INTERNAL_ALIGNMENT: str = "center"  # how to align items when they have extra space. left/right/center
    CHAR_WIDTH: float = 8.5  # width of each monospace character. play until you find the right value for your font
    COMMENT_CHAR_WIDTH: float = 7  # comments are in smaller text by default
    ESCAPE_HTML: bool = True  # Should writeText()/toText() produce HTML-escaped text, or raw?
    TEXT_PARTS: dict[str, str] = field(default_factory=lambda: dict(PARTS_UNICODE))
    ALLOWED_SCHEMES: set[str] = field(default_factory=set)  # Extra allowed href schemes (http/https always allowed)
    ALLOW_STYLE: bool = False  # if true, emits inline <style> elements for node style CSS (wrapped in @scope)
    MAX_TEXT_CELLS: int | None = 1_000_000  # max width * height cells for toText()/writeText(), or None for no cap

    def __post_init__(self) -> None:
        self.TEXT_PARTS = dict(self.TEXT_PARTS)
        for name, value in self.TEXT_PARTS.items():
            if len(value) != 1:
                raise ValueError(f"Text part {name} must be 1 character, got {value!r}")
        if isinstance(self.ALLOWED_SCHEMES, str):
            raise TypeError("ALLOWED_SCHEMES must be an iterable of scheme strings, not a str.")
        self.ALLOWED_SCHEMES = {s.lower() if s.isascii() else s for s in self.ALLOWED_SCHEMES}
        self.MAX_TEXT_CELLS = _validateMaxTextCells(self.MAX_TEXT_CELLS)


Options = RailroadOptions()
