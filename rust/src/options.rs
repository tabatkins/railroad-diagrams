//! Configuration options, padding, and character sets for rendering railroad diagrams.

/// Horizontal alignment of narrower items inside wider containers.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum Alignment {
    /// Center narrower items (default).
    #[default]
    Center,
    /// Align narrower items to the left.
    Left,
    /// Align narrower items to the right.
    Right,
}

/// Start/end connector shape style for a diagram.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum DiagramType {
    /// Simple "leaf" diagram style (double vertical bars on start/end).
    #[default]
    Simple,
    /// Complex "container" diagram style (single vertical bar on start/end).
    Complex,
}

/// Branch selection semantics for [`MultipleChoice`](crate::MultipleChoice).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum MultipleChoiceType {
    /// Take one or more branches, once each, in any order (`1+`).
    #[default]
    Any,
    /// Take all branches, once each, in any order (`all`).
    All,
}

/// Outer padding around a formatted SVG diagram, interpreted like CSS `padding`.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Padding {
    pub top: f64,
    pub right: f64,
    pub bottom: f64,
    pub left: f64,
}

impl Padding {
    /// Uniform padding on all four sides.
    pub const fn uniform(all: f64) -> Self {
        Self {
            top: all,
            right: all,
            bottom: all,
            left: all,
        }
    }

    /// Vertical (`top`/`bottom`) and horizontal (`right`/`left`) padding.
    pub const fn vh(vertical: f64, horizontal: f64) -> Self {
        Self {
            top: vertical,
            right: horizontal,
            bottom: vertical,
            left: horizontal,
        }
    }

    /// Top, horizontal (`right`/`left`), and bottom padding.
    pub const fn trb(top: f64, horizontal: f64, bottom: f64) -> Self {
        Self {
            top,
            right: horizontal,
            bottom,
            left: horizontal,
        }
    }

    /// Individual padding values for top, right, bottom, and left sides.
    pub const fn trbl(top: f64, right: f64, bottom: f64, left: f64) -> Self {
        Self {
            top,
            right,
            bottom,
            left,
        }
    }
}

impl Default for Padding {
    fn default() -> Self {
        Self::uniform(20.0)
    }
}

impl From<f64> for Padding {
    fn from(all: f64) -> Self {
        Self::uniform(all)
    }
}

impl From<(f64, f64)> for Padding {
    fn from((v, h): (f64, f64)) -> Self {
        Self::vh(v, h)
    }
}

impl From<(f64, f64, f64)> for Padding {
    fn from((t, h, b): (f64, f64, f64)) -> Self {
        Self::trb(t, h, b)
    }
}

impl From<(f64, f64, f64, f64)> for Padding {
    fn from((t, r, b, l): (f64, f64, f64, f64)) -> Self {
        Self::trbl(t, r, b, l)
    }
}

/// Box-drawing characters used when rendering text diagrams.
///
/// Every part is a single Unicode scalar value. Use [`TextParts::UNICODE`] (the default)
/// or [`TextParts::ASCII`], or copy one and override individual fields.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct TextParts {
    pub cross_diag: char,
    pub corner_bot_left: char,
    pub corner_bot_right: char,
    pub corner_top_left: char,
    pub corner_top_right: char,
    pub cross: char,
    pub left: char,
    pub line: char,
    pub line_vertical: char,
    pub multi_repeat: char,
    pub rect_bot: char,
    pub rect_bot_dashed: char,
    pub rect_bot_left: char,
    pub rect_bot_right: char,
    pub rect_left: char,
    pub rect_left_dashed: char,
    pub rect_right: char,
    pub rect_right_dashed: char,
    pub rect_top: char,
    pub rect_top_dashed: char,
    pub rect_top_left: char,
    pub rect_top_right: char,
    pub repeat_bot_left: char,
    pub repeat_bot_right: char,
    pub repeat_left: char,
    pub repeat_right: char,
    pub repeat_top_left: char,
    pub repeat_top_right: char,
    pub right: char,
    pub roundcorner_bot_left: char,
    pub roundcorner_bot_right: char,
    pub roundcorner_top_left: char,
    pub roundcorner_top_right: char,
    pub roundrect_bot: char,
    pub roundrect_bot_dashed: char,
    pub roundrect_bot_left: char,
    pub roundrect_bot_right: char,
    pub roundrect_left: char,
    pub roundrect_left_dashed: char,
    pub roundrect_right: char,
    pub roundrect_right_dashed: char,
    pub roundrect_top: char,
    pub roundrect_top_dashed: char,
    pub roundrect_top_left: char,
    pub roundrect_top_right: char,
    pub separator: char,
    pub tee_left: char,
    pub tee_right: char,
}

impl TextParts {
    /// Unicode 25xx box-drawing character set (default).
    pub const UNICODE: Self = Self {
        cross_diag: '\u{2573}',
        corner_bot_left: '\u{2514}',
        corner_bot_right: '\u{2518}',
        corner_top_left: '\u{250c}',
        corner_top_right: '\u{2510}',
        cross: '\u{253c}',
        left: '\u{2502}',
        line: '\u{2500}',
        line_vertical: '\u{2502}',
        multi_repeat: '\u{21ba}',
        rect_bot: '\u{2500}',
        rect_bot_dashed: '\u{2504}',
        rect_bot_left: '\u{2514}',
        rect_bot_right: '\u{2518}',
        rect_left: '\u{2502}',
        rect_left_dashed: '\u{2506}',
        rect_right: '\u{2502}',
        rect_right_dashed: '\u{2506}',
        rect_top: '\u{2500}',
        rect_top_dashed: '\u{2504}',
        rect_top_left: '\u{250c}',
        rect_top_right: '\u{2510}',
        repeat_bot_left: '\u{2570}',
        repeat_bot_right: '\u{256f}',
        repeat_left: '\u{2502}',
        repeat_right: '\u{2502}',
        repeat_top_left: '\u{256d}',
        repeat_top_right: '\u{256e}',
        right: '\u{2502}',
        roundcorner_bot_left: '\u{2570}',
        roundcorner_bot_right: '\u{256f}',
        roundcorner_top_left: '\u{256d}',
        roundcorner_top_right: '\u{256e}',
        roundrect_bot: '\u{2500}',
        roundrect_bot_dashed: '\u{2504}',
        roundrect_bot_left: '\u{2570}',
        roundrect_bot_right: '\u{256f}',
        roundrect_left: '\u{2502}',
        roundrect_left_dashed: '\u{2506}',
        roundrect_right: '\u{2502}',
        roundrect_right_dashed: '\u{2506}',
        roundrect_top: '\u{2500}',
        roundrect_top_dashed: '\u{2504}',
        roundrect_top_left: '\u{256d}',
        roundrect_top_right: '\u{256e}',
        separator: '\u{2500}',
        tee_left: '\u{2524}',
        tee_right: '\u{251c}',
    };

    /// Pure ASCII box-drawing character set.
    pub const ASCII: Self = Self {
        cross_diag: 'X',
        corner_bot_left: '\\',
        corner_bot_right: '/',
        corner_top_left: '/',
        corner_top_right: '\\',
        cross: '+',
        left: '|',
        line: '-',
        line_vertical: '|',
        multi_repeat: '&',
        rect_bot: '-',
        rect_bot_dashed: '-',
        rect_bot_left: '+',
        rect_bot_right: '+',
        rect_left: '|',
        rect_left_dashed: '|',
        rect_right: '|',
        rect_right_dashed: '|',
        rect_top: '-',
        rect_top_dashed: '-',
        rect_top_left: '+',
        rect_top_right: '+',
        repeat_bot_left: '\\',
        repeat_bot_right: '/',
        repeat_left: '|',
        repeat_right: '|',
        repeat_top_left: '/',
        repeat_top_right: '\\',
        right: '|',
        roundcorner_bot_left: '\\',
        roundcorner_bot_right: '/',
        roundcorner_top_left: '/',
        roundcorner_top_right: '\\',
        roundrect_bot: '-',
        roundrect_bot_dashed: '-',
        roundrect_bot_left: '\\',
        roundrect_bot_right: '/',
        roundrect_left: '|',
        roundrect_left_dashed: '|',
        roundrect_right: '|',
        roundrect_right_dashed: '|',
        roundrect_top: '-',
        roundrect_top_dashed: '-',
        roundrect_top_left: '/',
        roundrect_top_right: '\\',
        separator: '-',
        tee_left: '|',
        tee_right: '|',
    };
}

impl Default for TextParts {
    fn default() -> Self {
        Self::UNICODE
    }
}

/// Display and layout options for SVG and text diagram rendering.
#[derive(Debug, Clone, PartialEq)]
pub struct Options {
    /// If `true`, writes `data-updown` and `data-type` attributes to SVG elements.
    pub debug: bool,
    /// Minimum vertical separation between items, in CSS px (default `8.0`).
    pub vs: f64,
    /// Radius of arcs in branching containers, in CSS px (default `10.0`).
    pub ar: f64,
    /// CSS class set on the root `<svg>` element (default `"railroad-diagram"`).
    pub diagram_class: String,
    /// Whether to apply `transform="translate(.5 .5)"` for crisp odd-pixel strokes (default `true`).
    pub stroke_odd_pixel_length: bool,
    /// Horizontal alignment of narrower items inside containers (default [`Alignment::Center`]).
    pub internal_alignment: Alignment,
    /// Approximate width of monospace characters in `Terminal`/`NonTerminal`/`Start` (default `8.5`).
    pub char_width: f64,
    /// Approximate width of monospace characters in `Comment` (default `7.0`).
    pub comment_char_width: f64,
    /// If `true`, HTML-escapes `&`, `<`, `>`, `"`, `'` in text diagram output (default `true`).
    pub escape_html: bool,
    /// Box-drawing characters used for text diagrams (default [`TextParts::UNICODE`]).
    pub text_parts: TextParts,
    /// Additional URL schemes allowed in node `href` attributes, matched
    /// case-insensitively without a trailing `:` (default empty). `http` and
    /// `https` are always allowed, along with relative URLs and fragments;
    /// protocol-relative URLs (`//host`), unparseable URLs, and disallowed
    /// schemes omit the `<a>` wrapper and set `data-bad-url` on the `<text>`
    /// element (with XML 1.0-illegal characters replaced by `U+FFFD`).
    pub allowed_schemes: Vec<String>,
    /// If `true`, emits inline `<style>` elements for non-empty node
    /// `style` strings (including those parsed from DSL/KDL `Style` nodes and
    /// KDL `style` properties) in SVG output, wrapped in a prelude-less
    /// `@scope { ... }` rule (default `false`). Does not affect the stylesheet
    /// embedded by
    /// [`Diagram::to_standalone`](crate::Diagram::to_standalone) /
    /// [`Diagram::to_standalone_with`](crate::Diagram::to_standalone_with).
    /// Note that `@scope` is not a security boundary: untrusted CSS can close
    /// the rule to style a host document or trigger external `url()` fetches,
    /// so only enable this for trusted diagrams.
    pub allow_style: bool,
    /// Maximum number of character cells (`width * height`, counted before
    /// newlines and HTML escaping) allowed when rendering text output via
    /// [`Diagram::to_text`](crate::Diagram::to_text),
    /// [`Diagram::try_to_text`](crate::Diagram::try_to_text),
    /// [`Diagram::write_text`](crate::Diagram::write_text), and their `*_with`
    /// and [`Node`](crate::Node) counterparts (default `Some(1_000_000)`).
    /// Set to `None` to disable the limit. Does not restrict
    /// [`Diagram::to_text_diagram`](crate::Diagram::to_text_diagram),
    /// [`Node::to_text_diagram`](crate::Node::to_text_diagram), or
    /// [`TextDiagram`](crate::TextDiagram) primitives, so callers can inspect
    /// `width()` and `height()` before materializing lines. Ignored for SVG.
    pub max_text_cells: Option<usize>,
}

impl Default for Options {
    fn default() -> Self {
        Self {
            debug: false,
            vs: 8.0,
            ar: 10.0,
            diagram_class: "railroad-diagram".to_string(),
            stroke_odd_pixel_length: true,
            internal_alignment: Alignment::Center,
            char_width: 8.5,
            comment_char_width: 7.0,
            escape_html: true,
            text_parts: TextParts::UNICODE,
            allowed_schemes: Vec::new(),
            allow_style: false,
            max_text_cells: Some(1_000_000),
        }
    }
}

impl Options {
    /// Returns default options configured for Unicode text diagrams.
    pub fn unicode() -> Self {
        Self::default()
    }

    /// Returns default options configured for pure ASCII text diagrams.
    pub fn ascii() -> Self {
        Self {
            text_parts: TextParts::ASCII,
            ..Self::default()
        }
    }

    pub fn with_debug(mut self, debug: bool) -> Self {
        self.debug = debug;
        self
    }

    pub fn with_vs(mut self, vs: f64) -> Self {
        self.vs = vs;
        self
    }

    pub fn with_ar(mut self, ar: f64) -> Self {
        self.ar = ar;
        self
    }

    pub fn with_diagram_class(mut self, class: impl Into<String>) -> Self {
        self.diagram_class = class.into();
        self
    }

    pub fn with_stroke_odd_pixel_length(mut self, odd: bool) -> Self {
        self.stroke_odd_pixel_length = odd;
        self
    }

    pub fn with_internal_alignment(mut self, alignment: Alignment) -> Self {
        self.internal_alignment = alignment;
        self
    }

    pub fn with_char_width(mut self, width: f64) -> Self {
        self.char_width = width;
        self
    }

    pub fn with_comment_char_width(mut self, width: f64) -> Self {
        self.comment_char_width = width;
        self
    }

    pub fn with_escape_html(mut self, escape: bool) -> Self {
        self.escape_html = escape;
        self
    }

    pub fn with_text_parts(mut self, parts: TextParts) -> Self {
        self.text_parts = parts;
        self
    }

    pub fn with_allowed_schemes<I, S>(mut self, schemes: I) -> Self
    where
        I: IntoIterator<Item = S>,
        S: Into<String>,
    {
        self.allowed_schemes = schemes
            .into_iter()
            .map(|s| s.into().to_ascii_lowercase())
            .collect();
        self
    }

    pub fn with_allow_style(mut self, allow: bool) -> Self {
        self.allow_style = allow;
        self
    }

    pub fn with_max_text_cells(mut self, max: Option<usize>) -> Self {
        self.max_text_cells = max;
        self
    }

    pub fn with_unicode(mut self) -> Self {
        self.text_parts = TextParts::UNICODE;
        self
    }

    pub fn with_ascii(mut self) -> Self {
        self.text_parts = TextParts::ASCII;
        self
    }
}
