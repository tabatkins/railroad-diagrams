from __future__ import annotations

from dataclasses import dataclass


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


Options = RailroadOptions()
