//! Diagram AST nodes, constructors, validation, and tree traversal.

use std::fmt;

use crate::options::{DiagramType, MultipleChoiceType, Options, Padding};
use crate::svg;
use crate::text::TextDiagram;

/// Error returned when constructing a diagram container with invalid arguments
/// or when rendering exceeds a configured limit.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct DiagramError {
    message: String,
}

impl DiagramError {
    pub(crate) fn new(message: impl Into<String>) -> Self {
        Self {
            message: message.into(),
        }
    }

    /// Returns the human-readable error message.
    pub fn message(&self) -> &str {
        &self.message
    }
}

impl fmt::Display for DiagramError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.message)
    }
}

impl std::error::Error for DiagramError {}

/// A complete railroad diagram (a top-level container with [`Start`] and [`End`] markers).
#[derive(Debug, Clone, PartialEq)]
pub struct Diagram {
    diagram_type: DiagramType,
    items: Vec<Node>,
    /// Optional inline CSS emitted directly under the root `<svg>` (after `<g>`)
    /// when non-empty and [`Options::allow_style`] is `true`, wrapped in a
    /// prelude-less `@scope { ... }` rule (ignored in text diagrams).
    pub style: Option<String>,
}

impl Diagram {
    /// Creates a `"simple"` railroad diagram from the given items.
    ///
    /// Automatically prepends a [`Start`] and appends an [`End`] if not already present.
    pub fn new<I, N>(items: I) -> Self
    where
        I: IntoIterator<Item = N>,
        N: Into<Node>,
    {
        Self::with_type(DiagramType::Simple, items)
    }

    /// Creates a `"complex"` railroad diagram (JSON.org container-style start/end markers).
    pub fn complex<I, N>(items: I) -> Self
    where
        I: IntoIterator<Item = N>,
        N: Into<Node>,
    {
        Self::with_type(DiagramType::Complex, items)
    }

    /// Creates a railroad diagram with an explicit [`DiagramType`].
    pub fn with_type<I, N>(diagram_type: DiagramType, items: I) -> Self
    where
        I: IntoIterator<Item = N>,
        N: Into<Node>,
    {
        let mut items: Vec<Node> = items.into_iter().map(Into::into).collect();
        if !matches!(items.first(), Some(Node::Start(_))) {
            items.insert(0, Node::Start(Start::with_type(diagram_type)));
        }
        if !matches!(items.last(), Some(Node::End(_))) {
            items.push(Node::End(End::with_type(diagram_type)));
        }
        Self {
            diagram_type,
            items,
            style: None,
        }
    }

    /// Sets inline CSS emitted directly under the root `<svg>` (after `<g>`)
    /// when non-empty and [`Options::allow_style`] is `true`, wrapped in a
    /// prelude-less `@scope { ... }` rule (ignored in text diagrams).
    pub fn style(mut self, css: impl Into<String>) -> Self {
        self.style = Some(css.into());
        self
    }

    /// Returns the diagram's [`DiagramType`].
    pub fn diagram_type(&self) -> DiagramType {
        self.diagram_type
    }

    /// Returns the top-level items (including the leading [`Start`] and trailing [`End`]).
    pub fn items(&self) -> &[Node] {
        &self.items
    }

    /// Walks all nodes in the diagram in pre-order depth-first order.
    pub fn walk(&self, mut cb: impl FnMut(&Node)) {
        for item in &self.items {
            item.walk_inner(&mut cb);
        }
    }

    /// Renders this diagram as an embeddable HTML SVG fragment using default [`Options`] and [`Padding`].
    pub fn to_svg(&self) -> String {
        self.to_svg_with(&Options::default(), Padding::default())
    }

    /// Renders this diagram as an embeddable HTML SVG fragment with custom [`Options`] and [`Padding`].
    pub fn to_svg_with(&self, options: &Options, padding: impl Into<Padding>) -> String {
        let mut out = String::new();
        self.write_svg_with(&mut out, options, padding)
            .expect("writing to String cannot fail");
        out
    }

    /// Writes this diagram as an embeddable HTML SVG fragment into `writer`.
    pub fn write_svg(&self, writer: &mut impl fmt::Write) -> fmt::Result {
        self.write_svg_with(writer, &Options::default(), Padding::default())
    }

    /// Writes this diagram as an embeddable HTML SVG fragment into `writer` with custom options.
    pub fn write_svg_with(
        &self,
        writer: &mut impl fmt::Write,
        options: &Options,
        padding: impl Into<Padding>,
    ) -> fmt::Result {
        svg::write_diagram_svg(self, writer, options, padding.into(), false, None)
    }

    /// Renders this diagram as a standalone SVG document with `DEFAULT_STYLE` embedded.
    pub fn to_standalone(&self) -> String {
        self.to_standalone_with(None, &Options::default(), Padding::default())
    }

    /// Renders this diagram as a standalone SVG document.
    ///
    /// When emitted, the standalone `<style>` is placed as the first child of
    /// the root `<svg>` and wrapped in a prelude-less `@scope { ... }` rule,
    /// regardless of [`Options::allow_style`].
    ///
    /// - `css = None` embeds [`DEFAULT_STYLE`](crate::DEFAULT_STYLE) rewritten
    ///   for `@scope` (`:scope` for the root rule, `svg.railroad-diagram`
    ///   prefix dropped from descendants).
    /// - `css = Some("")` omits the standalone `<style>` altogether.
    /// - `css = Some(custom)` embeds `custom` inside `@scope { ... }` (use
    ///   `:scope` to match the root `<svg>`).
    pub fn to_standalone_with(
        &self,
        css: Option<&str>,
        options: &Options,
        padding: impl Into<Padding>,
    ) -> String {
        let mut out = String::new();
        self.write_standalone_with(&mut out, css, options, padding)
            .expect("writing to String cannot fail");
        out
    }

    /// Writes this diagram as a standalone SVG document with `DEFAULT_STYLE` into `writer`.
    pub fn write_standalone(&self, writer: &mut impl fmt::Write) -> fmt::Result {
        self.write_standalone_with(writer, None, &Options::default(), Padding::default())
    }

    /// Writes this diagram as a standalone SVG document into `writer` with custom CSS and options.
    pub fn write_standalone_with(
        &self,
        writer: &mut impl fmt::Write,
        css: Option<&str>,
        options: &Options,
        padding: impl Into<Padding>,
    ) -> fmt::Result {
        svg::write_diagram_svg(self, writer, options, padding.into(), true, css)
    }

    /// Renders this diagram as a [`TextDiagram`] using default [`Options`].
    ///
    /// Does not enforce [`Options::max_text_cells`], so callers can inspect
    /// [`TextDiagram::width`] and [`TextDiagram::height`] before materializing lines.
    pub fn to_text_diagram(&self) -> TextDiagram {
        self.to_text_diagram_with(&Options::default())
    }

    /// Renders this diagram as a [`TextDiagram`] using custom [`Options`].
    ///
    /// Does not enforce [`Options::max_text_cells`], so callers can inspect
    /// [`TextDiagram::width`] and [`TextDiagram::height`] before materializing lines.
    pub fn to_text_diagram_with(&self, options: &Options) -> TextDiagram {
        crate::text::diagram_to_text_diagram(self, options)
    }

    /// Renders this diagram as a Unicode text string using default [`Options`],
    /// returning an error if `width * height` exceeds [`Options::max_text_cells`].
    pub fn try_to_text(&self) -> Result<String, DiagramError> {
        self.try_to_text_with(&Options::default())
    }

    /// Renders this diagram as a text string using custom [`Options`],
    /// returning an error if `width * height` exceeds [`Options::max_text_cells`].
    pub fn try_to_text_with(&self, options: &Options) -> Result<String, DiagramError> {
        crate::text::format_text_output(&self.to_text_diagram_with(options), options)
    }

    /// Renders this diagram as a Unicode text string using default [`Options`].
    ///
    /// # Panics
    ///
    /// Panics if `width * height` exceeds [`Options::max_text_cells`]. Use
    /// [`Self::try_to_text`] for a fallible alternative.
    pub fn to_text(&self) -> String {
        self.to_text_with(&Options::default())
    }

    /// Renders this diagram as a text string using custom [`Options`].
    ///
    /// # Panics
    ///
    /// Panics if `width * height` exceeds [`Options::max_text_cells`]. Use
    /// [`Self::try_to_text_with`] for a fallible alternative.
    pub fn to_text_with(&self, options: &Options) -> String {
        self.try_to_text_with(options)
            .unwrap_or_else(|e| panic!("{e}"))
    }

    /// Writes this diagram as a text string into `writer`.
    ///
    /// Returns `Err(fmt::Error)` if `width * height` exceeds
    /// [`Options::max_text_cells`]; use [`Self::try_to_text`] for the detailed
    /// [`DiagramError`].
    pub fn write_text(&self, writer: &mut impl fmt::Write) -> fmt::Result {
        self.write_text_with(writer, &Options::default())
    }

    /// Writes this diagram as a text string into `writer` with custom [`Options`].
    ///
    /// Returns `Err(fmt::Error)` if `width * height` exceeds
    /// [`Options::max_text_cells`]; use [`Self::try_to_text_with`] for the
    /// detailed [`DiagramError`].
    pub fn write_text_with(&self, writer: &mut impl fmt::Write, options: &Options) -> fmt::Result {
        let text = self.try_to_text_with(options).map_err(|_| fmt::Error)?;
        writer.write_str(&text)
    }
}

/// Formats the diagram as an embeddable SVG fragment (matching Python `str(d)` and JS `"" + d`).
impl fmt::Display for Diagram {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        self.write_svg(f)
    }
}

/// A single component inside a railroad diagram.
#[derive(Debug, Clone, PartialEq)]
pub enum Node {
    Terminal(Terminal),
    NonTerminal(NonTerminal),
    Comment(Comment),
    Skip,
    Block(Block),
    Start(Start),
    End(End),
    Sequence(Sequence),
    Stack(Stack),
    OptionalSequence(OptionalSequence),
    AlternatingSequence(AlternatingSequence),
    Choice(Choice),
    MultipleChoice(MultipleChoice),
    HorizontalChoice(HorizontalChoice),
    OneOrMore(OneOrMore),
    Group(Group),
}

impl Node {
    /// Walks this node and all of its descendants in pre-order depth-first order.
    pub fn walk(&self, mut cb: impl FnMut(&Node)) {
        self.walk_inner(&mut cb);
    }

    pub(crate) fn walk_inner(&self, cb: &mut impl FnMut(&Node)) {
        cb(self);
        match self {
            Node::Terminal(_)
            | Node::NonTerminal(_)
            | Node::Comment(_)
            | Node::Skip
            | Node::Block(_)
            | Node::Start(_)
            | Node::End(_) => {}
            Node::Sequence(s) => {
                for item in &s.items {
                    item.walk_inner(cb);
                }
            }
            Node::Stack(s) => {
                for item in &s.items {
                    item.walk_inner(cb);
                }
            }
            Node::OptionalSequence(s) => {
                for item in &s.items {
                    item.walk_inner(cb);
                }
            }
            Node::AlternatingSequence(s) => {
                s.first.walk_inner(cb);
                s.second.walk_inner(cb);
            }
            Node::Choice(c) => {
                for item in &c.items {
                    item.walk_inner(cb);
                }
            }
            Node::MultipleChoice(mc) => {
                for item in &mc.items {
                    item.walk_inner(cb);
                }
            }
            Node::HorizontalChoice(hc) => {
                for item in &hc.items {
                    item.walk_inner(cb);
                }
            }
            Node::OneOrMore(oom) => {
                oom.item.walk_inner(cb);
                oom.repeat.walk_inner(cb);
            }
            Node::Group(g) => {
                g.item.walk_inner(cb);
                if let Some(label) = &g.label {
                    label.walk_inner(cb);
                }
            }
        }
    }

    /// Sets inline CSS scoped to this node's `<g>` (see [`Options::allow_style`]).
    ///
    /// This is a no-op on [`Node::Skip`], which cannot be styled.
    pub fn style(mut self, css: impl Into<String>) -> Self {
        self.set_style(css.into());
        self
    }

    pub(crate) fn node_style(&self) -> Option<&str> {
        match self {
            Node::Terminal(t) => t.style.as_deref(),
            Node::NonTerminal(nt) => nt.style.as_deref(),
            Node::Comment(c) => c.style.as_deref(),
            Node::Skip => None,
            Node::Block(b) => b.style.as_deref(),
            Node::Start(s) => s.style.as_deref(),
            Node::End(e) => e.style.as_deref(),
            Node::Sequence(s) => s.style.as_deref(),
            Node::Stack(s) => s.style.as_deref(),
            Node::OptionalSequence(s) => s.style.as_deref(),
            Node::AlternatingSequence(s) => s.style.as_deref(),
            Node::Choice(c) => c.style.as_deref(),
            Node::MultipleChoice(mc) => mc.style.as_deref(),
            Node::HorizontalChoice(hc) => hc.style.as_deref(),
            Node::OneOrMore(oom) => oom.style.as_deref(),
            Node::Group(g) => g.style.as_deref(),
        }
    }

    pub(crate) fn set_style(&mut self, css: String) {
        match self {
            Node::Terminal(t) => t.style = Some(css),
            Node::NonTerminal(nt) => nt.style = Some(css),
            Node::Comment(c) => c.style = Some(css),
            Node::Skip => {}
            Node::Block(b) => b.style = Some(css),
            Node::Start(s) => s.style = Some(css),
            Node::End(e) => e.style = Some(css),
            Node::Sequence(s) => s.style = Some(css),
            Node::Stack(s) => s.style = Some(css),
            Node::OptionalSequence(s) => s.style = Some(css),
            Node::AlternatingSequence(s) => s.style = Some(css),
            Node::Choice(c) => c.style = Some(css),
            Node::MultipleChoice(mc) => mc.style = Some(css),
            Node::HorizontalChoice(hc) => hc.style = Some(css),
            Node::OneOrMore(oom) => oom.style = Some(css),
            Node::Group(g) => g.style = Some(css),
        }
    }

    /// Renders this sub-component as a [`TextDiagram`] using default [`Options`].
    ///
    /// Does not enforce [`Options::max_text_cells`], so callers can inspect
    /// [`TextDiagram::width`] and [`TextDiagram::height`] before materializing lines.
    pub fn to_text_diagram(&self) -> TextDiagram {
        self.to_text_diagram_with(&Options::default())
    }

    /// Renders this sub-component as a [`TextDiagram`] using custom [`Options`].
    ///
    /// Does not enforce [`Options::max_text_cells`], so callers can inspect
    /// [`TextDiagram::width`] and [`TextDiagram::height`] before materializing lines.
    pub fn to_text_diagram_with(&self, options: &Options) -> TextDiagram {
        crate::text::node_to_text_diagram(self, options)
    }

    /// Renders this sub-component as a text string using default [`Options`],
    /// returning an error if `width * height` exceeds [`Options::max_text_cells`].
    pub fn try_to_text(&self) -> Result<String, DiagramError> {
        self.try_to_text_with(&Options::default())
    }

    /// Renders this sub-component as a text string using custom [`Options`],
    /// returning an error if `width * height` exceeds [`Options::max_text_cells`].
    pub fn try_to_text_with(&self, options: &Options) -> Result<String, DiagramError> {
        crate::text::format_text_output(&self.to_text_diagram_with(options), options)
    }

    /// Renders this sub-component as a text string using default [`Options`].
    ///
    /// # Panics
    ///
    /// Panics if `width * height` exceeds [`Options::max_text_cells`]. Use
    /// [`Self::try_to_text`] for a fallible alternative.
    pub fn to_text(&self) -> String {
        self.to_text_with(&Options::default())
    }

    /// Renders this sub-component as a text string using custom [`Options`].
    ///
    /// # Panics
    ///
    /// Panics if `width * height` exceeds [`Options::max_text_cells`]. Use
    /// [`Self::try_to_text_with`] for a fallible alternative.
    pub fn to_text_with(&self, options: &Options) -> String {
        self.try_to_text_with(options)
            .unwrap_or_else(|e| panic!("{e}"))
    }

    /// Writes this sub-component as a text string into `writer`.
    ///
    /// Returns `Err(fmt::Error)` if `width * height` exceeds
    /// [`Options::max_text_cells`]; use [`Self::try_to_text`] for the detailed
    /// [`DiagramError`].
    pub fn write_text(&self, writer: &mut impl fmt::Write) -> fmt::Result {
        self.write_text_with(writer, &Options::default())
    }

    /// Writes this sub-component as a text string into `writer` with custom [`Options`].
    ///
    /// Returns `Err(fmt::Error)` if `width * height` exceeds
    /// [`Options::max_text_cells`]; use [`Self::try_to_text_with`] for the
    /// detailed [`DiagramError`].
    pub fn write_text_with(&self, writer: &mut impl fmt::Write, options: &Options) -> fmt::Result {
        let text = self.try_to_text_with(options).map_err(|_| fmt::Error)?;
        writer.write_str(&text)
    }
}

/// Bare string slices convert into [`Terminal`] nodes (matching Python and JS).
impl From<&str> for Node {
    fn from(text: &str) -> Self {
        Node::Terminal(Terminal::new(text))
    }
}

/// Owned strings convert into [`Terminal`] nodes (matching Python and JS).
impl From<String> for Node {
    fn from(text: String) -> Self {
        Node::Terminal(Terminal::new(text))
    }
}

// ---------------------------------------------------------------------------
// Leaf nodes
// ---------------------------------------------------------------------------

/// A literal terminal symbol (rendered as a rounded rectangle).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Terminal {
    pub text: String,
    pub href: Option<String>,
    pub title: Option<String>,
    pub class: String,
    /// Optional inline CSS scoped to this node's `<g>` when non-empty and
    /// [`Options::allow_style`] is `true` (ignored in text diagrams).
    pub style: Option<String>,
}

impl Terminal {
    pub fn new(text: impl Into<String>) -> Self {
        Self {
            text: text.into(),
            href: None,
            title: None,
            class: String::new(),
            style: None,
        }
    }

    pub fn href(mut self, href: impl Into<String>) -> Self {
        self.href = Some(href.into());
        self
    }

    pub fn title(mut self, title: impl Into<String>) -> Self {
        self.title = Some(title.into());
        self
    }

    pub fn class(mut self, class: impl Into<String>) -> Self {
        self.class = class.into();
        self
    }

    /// Sets inline CSS scoped to this node's `<g>` (see [`Options::allow_style`]).
    pub fn style(mut self, css: impl Into<String>) -> Self {
        self.style = Some(css.into());
        self
    }
}

impl From<Terminal> for Node {
    fn from(val: Terminal) -> Self {
        Node::Terminal(val)
    }
}

/// A non-terminal symbol / grammar production reference (rendered as a sharp rectangle).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct NonTerminal {
    pub text: String,
    pub href: Option<String>,
    pub title: Option<String>,
    pub class: String,
    /// Optional inline CSS scoped to this node's `<g>` when non-empty and
    /// [`Options::allow_style`] is `true` (ignored in text diagrams).
    pub style: Option<String>,
}

impl NonTerminal {
    pub fn new(text: impl Into<String>) -> Self {
        Self {
            text: text.into(),
            href: None,
            title: None,
            class: String::new(),
            style: None,
        }
    }

    pub fn href(mut self, href: impl Into<String>) -> Self {
        self.href = Some(href.into());
        self
    }

    pub fn title(mut self, title: impl Into<String>) -> Self {
        self.title = Some(title.into());
        self
    }

    pub fn class(mut self, class: impl Into<String>) -> Self {
        self.class = class.into();
        self
    }

    /// Sets inline CSS scoped to this node's `<g>` (see [`Options::allow_style`]).
    pub fn style(mut self, css: impl Into<String>) -> Self {
        self.style = Some(css.into());
        self
    }
}

impl From<NonTerminal> for Node {
    fn from(val: NonTerminal) -> Self {
        Node::NonTerminal(val)
    }
}

/// A comment node (rendered as italic text without a surrounding box).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Comment {
    pub text: String,
    pub href: Option<String>,
    pub title: Option<String>,
    pub class: String,
    /// Optional inline CSS scoped to this node's `<g>` when non-empty and
    /// [`Options::allow_style`] is `true` (ignored in text diagrams).
    pub style: Option<String>,
}

impl Comment {
    pub fn new(text: impl Into<String>) -> Self {
        Self {
            text: text.into(),
            href: None,
            title: None,
            class: String::new(),
            style: None,
        }
    }

    pub fn href(mut self, href: impl Into<String>) -> Self {
        self.href = Some(href.into());
        self
    }

    pub fn title(mut self, title: impl Into<String>) -> Self {
        self.title = Some(title.into());
        self
    }

    pub fn class(mut self, class: impl Into<String>) -> Self {
        self.class = class.into();
        self
    }

    /// Sets inline CSS scoped to this node's `<g>` (see [`Options::allow_style`]).
    pub fn style(mut self, css: impl Into<String>) -> Self {
        self.style = Some(css.into());
        self
    }
}

impl From<Comment> for Node {
    fn from(val: Comment) -> Self {
        Node::Comment(val)
    }
}

/// An empty track segment.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub struct Skip;

impl Skip {
    pub const fn new() -> Self {
        Self
    }
}

impl From<Skip> for Node {
    fn from(_: Skip) -> Self {
        Node::Skip
    }
}

const MAX_BLOCK_DIM: f64 = 10_000.0;

pub(crate) fn clamp_block_dim(val: f64) -> f64 {
    if val > 0.0 {
        val.min(MAX_BLOCK_DIM)
    } else {
        0.0
    }
}

/// A generic rectangular placeholder block (useful for layout testing or custom components).
///
/// Each dimension (`width`, `up`, `height`, `down`) is clamped to `0.0..=10_000.0`
/// (with `NaN` and `-0.0` mapped to `0.0`) by the builder methods and again during
/// SVG layout, so directly constructed or mutated fields are also bounded.
#[derive(Debug, Clone, PartialEq)]
pub struct Block {
    pub width: f64,
    pub up: f64,
    pub height: f64,
    pub down: f64,
    pub needs_space: bool,
    /// Optional inline CSS scoped to this node's `<g>` when non-empty and
    /// [`Options::allow_style`] is `true` (ignored in text diagrams).
    pub style: Option<String>,
}

impl Default for Block {
    fn default() -> Self {
        Self {
            width: 50.0,
            up: 15.0,
            height: 25.0,
            down: 15.0,
            needs_space: true,
            style: None,
        }
    }
}

impl Block {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn width(mut self, width: f64) -> Self {
        self.width = clamp_block_dim(width);
        self
    }

    pub fn up(mut self, up: f64) -> Self {
        self.up = clamp_block_dim(up);
        self
    }

    pub fn height(mut self, height: f64) -> Self {
        self.height = clamp_block_dim(height);
        self
    }

    pub fn down(mut self, down: f64) -> Self {
        self.down = clamp_block_dim(down);
        self
    }

    pub fn needs_space(mut self, needs_space: bool) -> Self {
        self.needs_space = needs_space;
        self
    }

    /// Sets inline CSS scoped to this node's `<g>` (see [`Options::allow_style`]).
    pub fn style(mut self, css: impl Into<String>) -> Self {
        self.style = Some(css.into());
        self
    }
}

impl From<Block> for Node {
    fn from(val: Block) -> Self {
        Node::Block(val)
    }
}

/// The start marker of a diagram, optionally carrying a label.
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct Start {
    pub diagram_type: DiagramType,
    pub label: Option<String>,
    /// Optional inline CSS scoped to this node's `<g>` when non-empty and
    /// [`Options::allow_style`] is `true` (ignored in text diagrams).
    pub style: Option<String>,
}

impl Start {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn simple() -> Self {
        Self::with_type(DiagramType::Simple)
    }

    pub fn complex() -> Self {
        Self::with_type(DiagramType::Complex)
    }

    pub fn with_type(diagram_type: DiagramType) -> Self {
        Self {
            diagram_type,
            label: None,
            style: None,
        }
    }

    pub fn diagram_type(mut self, diagram_type: DiagramType) -> Self {
        self.diagram_type = diagram_type;
        self
    }

    /// Sets an optional label displayed above the start marker.
    ///
    /// An empty string is treated as no label (matching Python and JS).
    pub fn label(mut self, label: impl Into<String>) -> Self {
        let s = label.into();
        self.label = if s.is_empty() { None } else { Some(s) };
        self
    }

    /// Sets inline CSS scoped to this node's `<g>` (see [`Options::allow_style`]).
    pub fn style(mut self, css: impl Into<String>) -> Self {
        self.style = Some(css.into());
        self
    }
}

impl From<Start> for Node {
    fn from(val: Start) -> Self {
        Node::Start(val)
    }
}

/// The end marker of a diagram.
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct End {
    pub diagram_type: DiagramType,
    /// Optional inline CSS scoped to this node's `<g>` when non-empty and
    /// [`Options::allow_style`] is `true` (ignored in text diagrams).
    pub style: Option<String>,
}

impl End {
    pub const fn new() -> Self {
        Self {
            diagram_type: DiagramType::Simple,
            style: None,
        }
    }

    pub const fn simple() -> Self {
        Self::with_type(DiagramType::Simple)
    }

    pub const fn complex() -> Self {
        Self::with_type(DiagramType::Complex)
    }

    pub const fn with_type(diagram_type: DiagramType) -> Self {
        Self {
            diagram_type,
            style: None,
        }
    }

    pub const fn diagram_type(mut self, diagram_type: DiagramType) -> Self {
        self.diagram_type = diagram_type;
        self
    }

    /// Sets inline CSS scoped to this node's `<g>` (see [`Options::allow_style`]).
    pub fn style(mut self, css: impl Into<String>) -> Self {
        self.style = Some(css.into());
        self
    }
}

impl From<End> for Node {
    fn from(val: End) -> Self {
        Node::End(val)
    }
}

// ---------------------------------------------------------------------------
// Container nodes
// ---------------------------------------------------------------------------

/// Horizontal concatenation of child items.
#[derive(Debug, Clone, PartialEq, Default)]
pub struct Sequence {
    pub items: Vec<Node>,
    /// Optional inline CSS scoped to this container's `<g>` when non-empty and
    /// [`Options::allow_style`] is `true` (ignored in text diagrams).
    pub style: Option<String>,
}

impl Sequence {
    pub fn new<I, N>(items: I) -> Self
    where
        I: IntoIterator<Item = N>,
        N: Into<Node>,
    {
        Self {
            items: items.into_iter().map(Into::into).collect(),
            style: None,
        }
    }

    /// Sets inline CSS scoped to this container's `<g>` (see [`Options::allow_style`]).
    pub fn style(mut self, css: impl Into<String>) -> Self {
        self.style = Some(css.into());
        self
    }

    pub fn items(&self) -> &[Node] {
        &self.items
    }
}

impl From<Sequence> for Node {
    fn from(val: Sequence) -> Self {
        Node::Sequence(val)
    }
}

/// Vertical concatenation of child items (like [`Sequence`], stacked vertically).
#[derive(Debug, Clone, PartialEq)]
pub struct Stack {
    items: Vec<Node>,
    /// Optional inline CSS scoped to this container's `<g>` when non-empty and
    /// [`Options::allow_style`] is `true` (ignored in text diagrams).
    pub style: Option<String>,
}

impl Stack {
    /// Creates a `Stack`, returning an error if `items` is empty.
    pub fn try_new<I, N>(items: I) -> Result<Self, DiagramError>
    where
        I: IntoIterator<Item = N>,
        N: Into<Node>,
    {
        let items: Vec<Node> = items.into_iter().map(Into::into).collect();
        if items.is_empty() {
            return Err(DiagramError::new("Stack() must have at least one child."));
        }
        Ok(Self { items, style: None })
    }

    /// Creates a `Stack`. Panics if `items` is empty; use [`Stack::try_new`] for fallible construction.
    pub fn new<I, N>(items: I) -> Self
    where
        I: IntoIterator<Item = N>,
        N: Into<Node>,
    {
        Self::try_new(items).expect("invalid Stack")
    }

    /// Sets inline CSS scoped to this container's `<g>` (see [`Options::allow_style`]).
    pub fn style(mut self, css: impl Into<String>) -> Self {
        self.style = Some(css.into());
        self
    }

    pub fn items(&self) -> &[Node] {
        &self.items
    }
}

impl From<Stack> for Node {
    fn from(val: Stack) -> Self {
        Node::Stack(val)
    }
}

/// A sequence where each item is individually optional, but at least one must be taken.
#[derive(Debug, Clone, PartialEq)]
pub struct OptionalSequence {
    items: Vec<Node>,
    /// Optional inline CSS scoped to this container's `<g>` when non-empty and
    /// [`Options::allow_style`] is `true` (ignored in text diagrams).
    pub style: Option<String>,
}

impl OptionalSequence {
    /// Creates an `OptionalSequence` node (falling back to [`Sequence`] for 1 child).
    ///
    /// Returns an error if `items` is empty.
    pub fn try_new<I, N>(items: I) -> Result<Node, DiagramError>
    where
        I: IntoIterator<Item = N>,
        N: Into<Node>,
    {
        let items: Vec<Node> = items.into_iter().map(Into::into).collect();
        if items.is_empty() {
            return Err(DiagramError::new(
                "OptionalSequence() must have at least one child.",
            ));
        }
        if items.len() == 1 {
            return Ok(Node::Sequence(Sequence { items, style: None }));
        }
        Ok(Node::OptionalSequence(Self { items, style: None }))
    }

    /// Creates an `OptionalSequence` node (falling back to [`Sequence`] for 1 child).
    ///
    /// Panics if `items` is empty; use [`OptionalSequence::try_new`] for fallible construction.
    #[allow(clippy::new_ret_no_self)]
    pub fn new<I, N>(items: I) -> Node
    where
        I: IntoIterator<Item = N>,
        N: Into<Node>,
    {
        Self::try_new(items).expect("invalid OptionalSequence")
    }

    /// Sets inline CSS scoped to this container's `<g>` (see [`Options::allow_style`]).
    pub fn style(mut self, css: impl Into<String>) -> Self {
        self.style = Some(css.into());
        self
    }

    pub fn items(&self) -> &[Node] {
        &self.items
    }
}

impl From<OptionalSequence> for Node {
    fn from(val: OptionalSequence) -> Self {
        Node::OptionalSequence(val)
    }
}

/// Alternating repetition between two items, starting and ending with either.
#[derive(Debug, Clone, PartialEq)]
pub struct AlternatingSequence {
    pub first: Box<Node>,
    pub second: Box<Node>,
    /// Optional inline CSS scoped to this container's `<g>` when non-empty and
    /// [`Options::allow_style`] is `true` (ignored in text diagrams).
    pub style: Option<String>,
}

impl AlternatingSequence {
    /// Creates an `AlternatingSequence` from two items.
    pub fn new(first: impl Into<Node>, second: impl Into<Node>) -> Self {
        Self {
            first: Box::new(first.into()),
            second: Box::new(second.into()),
            style: None,
        }
    }

    /// Sets inline CSS scoped to this container's `<g>` (see [`Options::allow_style`]).
    pub fn style(mut self, css: impl Into<String>) -> Self {
        self.style = Some(css.into());
        self
    }

    /// Creates an `AlternatingSequence` from 1 or 2 items (falling back to [`Sequence`] for 1 item).
    ///
    /// Returns an error if `items` does not have 1 or 2 elements.
    pub fn try_from_items<I, N>(items: I) -> Result<Node, DiagramError>
    where
        I: IntoIterator<Item = N>,
        N: Into<Node>,
    {
        let mut iter = items.into_iter().map(Into::into);
        let Some(first) = iter.next() else {
            return Err(DiagramError::new(
                "AlternatingSequence() must have one or two children, got 0.",
            ));
        };
        let Some(second) = iter.next() else {
            return Ok(Node::Sequence(Sequence {
                items: vec![first],
                style: None,
            }));
        };
        let extra = iter.count();
        if extra > 0 {
            return Err(DiagramError::new(format!(
                "AlternatingSequence() must have one or two children, got {}.",
                2 + extra
            )));
        }
        Ok(Node::AlternatingSequence(Self::new(first, second)))
    }
}

impl From<AlternatingSequence> for Node {
    fn from(val: AlternatingSequence) -> Self {
        Node::AlternatingSequence(val)
    }
}

/// Vertical alternation (like `|` in a regex), with a straight-line `default` branch.
#[derive(Debug, Clone, PartialEq)]
pub struct Choice {
    default: usize,
    items: Vec<Node>,
    /// Optional inline CSS scoped to this container's `<g>` when non-empty and
    /// [`Options::allow_style`] is `true` (ignored in text diagrams).
    pub style: Option<String>,
}

impl Choice {
    /// Creates a `Choice`, returning an error if `default >= items.len()`.
    pub fn try_new<I, N>(default: usize, items: I) -> Result<Self, DiagramError>
    where
        I: IntoIterator<Item = N>,
        N: Into<Node>,
    {
        let items: Vec<Node> = items.into_iter().map(Into::into).collect();
        if default >= items.len() {
            return Err(DiagramError::new(
                "The first argument of Choice() must be an index for one of the items.",
            ));
        }
        Ok(Self {
            default,
            items,
            style: None,
        })
    }

    /// Creates a `Choice`. Panics if `default >= items.len()`; use [`Choice::try_new`] for fallible construction.
    pub fn new<I, N>(default: usize, items: I) -> Self
    where
        I: IntoIterator<Item = N>,
        N: Into<Node>,
    {
        Self::try_new(default, items).expect("invalid Choice")
    }

    /// Sets inline CSS scoped to this container's `<g>` (see [`Options::allow_style`]).
    pub fn style(mut self, css: impl Into<String>) -> Self {
        self.style = Some(css.into());
        self
    }

    /// Returns the index of the straight-line ("normal" / "default") branch.
    pub fn default_index(&self) -> usize {
        self.default
    }

    /// Alias for [`Choice::default_index`], matching JS/Python's `.normal`.
    pub fn normal(&self) -> usize {
        self.default
    }

    pub fn items(&self) -> &[Node] {
        &self.items
    }
}

impl From<Choice> for Node {
    fn from(val: Choice) -> Self {
        Node::Choice(val)
    }
}

/// Multi-branch choice (like CSS `||` (`Any`) or `&&` (`All`)).
#[derive(Debug, Clone, PartialEq)]
pub struct MultipleChoice {
    default: usize,
    kind: MultipleChoiceType,
    items: Vec<Node>,
    /// Optional inline CSS scoped to this container's `<g>` when non-empty and
    /// [`Options::allow_style`] is `true` (ignored in text diagrams).
    pub style: Option<String>,
}

impl MultipleChoice {
    /// Creates a `MultipleChoice`, returning an error if `default >= items.len()`.
    pub fn try_new<I, N>(
        default: usize,
        kind: MultipleChoiceType,
        items: I,
    ) -> Result<Self, DiagramError>
    where
        I: IntoIterator<Item = N>,
        N: Into<Node>,
    {
        let items: Vec<Node> = items.into_iter().map(Into::into).collect();
        if default >= items.len() {
            return Err(DiagramError::new(
                "The first argument of MultipleChoice() must be an index for one of the items.",
            ));
        }
        Ok(Self {
            default,
            kind,
            items,
            style: None,
        })
    }

    /// Creates a `MultipleChoice`. Panics if `default >= items.len()`; use [`MultipleChoice::try_new`] for fallible construction.
    pub fn new<I, N>(default: usize, kind: MultipleChoiceType, items: I) -> Self
    where
        I: IntoIterator<Item = N>,
        N: Into<Node>,
    {
        Self::try_new(default, kind, items).expect("invalid MultipleChoice")
    }

    /// Sets inline CSS scoped to this container's `<g>` (see [`Options::allow_style`]).
    pub fn style(mut self, css: impl Into<String>) -> Self {
        self.style = Some(css.into());
        self
    }

    pub fn default_index(&self) -> usize {
        self.default
    }

    pub fn normal(&self) -> usize {
        self.default
    }

    pub fn kind(&self) -> MultipleChoiceType {
        self.kind
    }

    pub fn items(&self) -> &[Node] {
        &self.items
    }
}

impl From<MultipleChoice> for Node {
    fn from(val: MultipleChoice) -> Self {
        Node::MultipleChoice(val)
    }
}

/// Horizontal alternation (like [`Choice`], laid out horizontally).
#[derive(Debug, Clone, PartialEq)]
pub struct HorizontalChoice {
    items: Vec<Node>,
    /// Optional inline CSS scoped to this container's `<g>` when non-empty and
    /// [`Options::allow_style`] is `true` (ignored in text diagrams).
    pub style: Option<String>,
}

impl HorizontalChoice {
    /// Creates a `HorizontalChoice` node (falling back to [`Sequence`] for 1 child).
    ///
    /// Returns an error if `items` is empty.
    pub fn try_new<I, N>(items: I) -> Result<Node, DiagramError>
    where
        I: IntoIterator<Item = N>,
        N: Into<Node>,
    {
        let items: Vec<Node> = items.into_iter().map(Into::into).collect();
        if items.is_empty() {
            return Err(DiagramError::new(
                "HorizontalChoice() must have at least one child.",
            ));
        }
        if items.len() == 1 {
            return Ok(Node::Sequence(Sequence { items, style: None }));
        }
        Ok(Node::HorizontalChoice(Self { items, style: None }))
    }

    /// Creates a `HorizontalChoice` node (falling back to [`Sequence`] for 1 child).
    ///
    /// Panics if `items` is empty; use [`HorizontalChoice::try_new`] for fallible construction.
    #[allow(clippy::new_ret_no_self)]
    pub fn new<I, N>(items: I) -> Node
    where
        I: IntoIterator<Item = N>,
        N: Into<Node>,
    {
        Self::try_new(items).expect("invalid HorizontalChoice")
    }

    /// Sets inline CSS scoped to this container's `<g>` (see [`Options::allow_style`]).
    pub fn style(mut self, css: impl Into<String>) -> Self {
        self.style = Some(css.into());
        self
    }

    pub fn items(&self) -> &[Node] {
        &self.items
    }
}

impl From<HorizontalChoice> for Node {
    fn from(val: HorizontalChoice) -> Self {
        Node::HorizontalChoice(val)
    }
}

/// One or more repetitions (like `+` in a regex), with an optional separator on the repeat path.
#[derive(Debug, Clone, PartialEq)]
pub struct OneOrMore {
    pub item: Box<Node>,
    pub repeat: Box<Node>,
    /// Optional inline CSS scoped to this container's `<g>` when non-empty and
    /// [`Options::allow_style`] is `true` (ignored in text diagrams).
    pub style: Option<String>,
}

impl OneOrMore {
    /// Creates a `OneOrMore` repeating `item` with an empty ([`Skip`]) repeat track.
    pub fn new(item: impl Into<Node>) -> Self {
        Self {
            item: Box::new(item.into()),
            repeat: Box::new(Node::Skip),
            style: None,
        }
    }

    /// Sets the separator node placed along the repeat track.
    pub fn repeat(mut self, repeat: impl Into<Node>) -> Self {
        self.repeat = Box::new(repeat.into());
        self
    }

    /// Sets inline CSS scoped to this container's `<g>` (see [`Options::allow_style`]).
    pub fn style(mut self, css: impl Into<String>) -> Self {
        self.style = Some(css.into());
        self
    }

    /// Creates a `OneOrMore` with an optional separator node.
    pub fn with_repeat(item: impl Into<Node>, repeat: Option<Node>) -> Self {
        Self {
            item: Box::new(item.into()),
            repeat: Box::new(repeat.unwrap_or(Node::Skip)),
            style: None,
        }
    }
}

impl From<OneOrMore> for Node {
    fn from(val: OneOrMore) -> Self {
        Node::OneOrMore(val)
    }
}

/// Conversion trait for [`Group`] labels.
///
/// Non-empty strings are wrapped in a [`Comment`] (matching Python and JS), empty strings
/// produce no label, and any [`Node`] (e.g., a [`Comment`] with an `href`) is used directly.
pub trait IntoGroupLabel {
    fn into_group_label(self) -> Option<Node>;
}

impl IntoGroupLabel for &str {
    fn into_group_label(self) -> Option<Node> {
        if self.is_empty() {
            None
        } else {
            Some(Node::Comment(Comment::new(self)))
        }
    }
}

impl IntoGroupLabel for String {
    fn into_group_label(self) -> Option<Node> {
        if self.is_empty() {
            None
        } else {
            Some(Node::Comment(Comment::new(self)))
        }
    }
}

impl IntoGroupLabel for Comment {
    fn into_group_label(self) -> Option<Node> {
        Some(Node::Comment(self))
    }
}

impl IntoGroupLabel for Node {
    fn into_group_label(self) -> Option<Node> {
        Some(self)
    }
}

impl<T: IntoGroupLabel> IntoGroupLabel for Option<T> {
    fn into_group_label(self) -> Option<Node> {
        self.and_then(IntoGroupLabel::into_group_label)
    }
}

/// Highlights a child node with a dashed outline and an optional label.
#[derive(Debug, Clone, PartialEq)]
pub struct Group {
    pub item: Box<Node>,
    pub label: Option<Box<Node>>,
    /// Optional inline CSS scoped to this container's `<g>` when non-empty and
    /// [`Options::allow_style`] is `true` (ignored in text diagrams).
    pub style: Option<String>,
}

impl Group {
    /// Creates an unlabeled `Group` around `item`.
    pub fn new(item: impl Into<Node>) -> Self {
        Self {
            item: Box::new(item.into()),
            label: None,
            style: None,
        }
    }

    /// Attaches a label to this group.
    ///
    /// Passing a string wraps it in a [`Comment`] (or clears the label if empty).
    /// Passing a [`Node`] (or [`Comment`]) uses it directly.
    pub fn label(mut self, label: impl IntoGroupLabel) -> Self {
        self.label = label.into_group_label().map(Box::new);
        self
    }

    /// Sets inline CSS scoped to this container's `<g>` (see [`Options::allow_style`]).
    pub fn style(mut self, css: impl Into<String>) -> Self {
        self.style = Some(css.into());
        self
    }
}

impl From<Group> for Node {
    fn from(val: Group) -> Self {
        Node::Group(val)
    }
}

// ---------------------------------------------------------------------------
// Ergonomic free-function constructors
// ---------------------------------------------------------------------------

/// Creates a `"simple"` [`Diagram`].
pub fn diagram<I, N>(items: I) -> Diagram
where
    I: IntoIterator<Item = N>,
    N: Into<Node>,
{
    Diagram::new(items)
}

/// Creates a `"complex"` [`Diagram`].
pub fn complex_diagram<I, N>(items: I) -> Diagram
where
    I: IntoIterator<Item = N>,
    N: Into<Node>,
{
    Diagram::complex(items)
}

/// Creates a [`Terminal`].
pub fn terminal(text: impl Into<String>) -> Terminal {
    Terminal::new(text)
}

/// Creates a [`NonTerminal`].
pub fn non_terminal(text: impl Into<String>) -> NonTerminal {
    NonTerminal::new(text)
}

/// Creates a [`Comment`].
pub fn comment(text: impl Into<String>) -> Comment {
    Comment::new(text)
}

/// Creates a [`Skip`] node.
pub const fn skip() -> Node {
    Node::Skip
}

/// Creates a default [`Block`].
pub fn block() -> Block {
    Block::new()
}

/// Creates a default `"simple"` [`Start`].
pub fn start() -> Start {
    Start::new()
}

/// Creates a default `"simple"` [`End`].
pub const fn end() -> End {
    End::new()
}

/// Creates a [`Sequence`].
pub fn sequence<I, N>(items: I) -> Sequence
where
    I: IntoIterator<Item = N>,
    N: Into<Node>,
{
    Sequence::new(items)
}

/// Creates a [`Stack`]. Panics if `items` is empty.
pub fn stack<I, N>(items: I) -> Stack
where
    I: IntoIterator<Item = N>,
    N: Into<Node>,
{
    Stack::new(items)
}

/// Creates an [`OptionalSequence`] node (or [`Sequence`] for 1 item). Panics if `items` is empty.
pub fn optional_sequence<I, N>(items: I) -> Node
where
    I: IntoIterator<Item = N>,
    N: Into<Node>,
{
    OptionalSequence::new(items)
}

/// Creates an [`AlternatingSequence`].
pub fn alternating_sequence(
    first: impl Into<Node>,
    second: impl Into<Node>,
) -> AlternatingSequence {
    AlternatingSequence::new(first, second)
}

/// Creates a [`Choice`]. Panics if `default >= items.len()`.
pub fn choice<I, N>(default: usize, items: I) -> Choice
where
    I: IntoIterator<Item = N>,
    N: Into<Node>,
{
    Choice::new(default, items)
}

/// Creates a [`MultipleChoice`]. Panics if `default >= items.len()`.
pub fn multiple_choice<I, N>(default: usize, kind: MultipleChoiceType, items: I) -> MultipleChoice
where
    I: IntoIterator<Item = N>,
    N: Into<Node>,
{
    MultipleChoice::new(default, kind, items)
}

/// Creates a [`HorizontalChoice`] node (or [`Sequence`] for 1 item). Panics if `items` is empty.
pub fn horizontal_choice<I, N>(items: I) -> Node
where
    I: IntoIterator<Item = N>,
    N: Into<Node>,
{
    HorizontalChoice::new(items)
}

/// Shorthand for `Choice::new(1, [Skip, item])` (like `?` in a regex).
pub fn optional(item: impl Into<Node>) -> Choice {
    optional_with_skip(item, false)
}

/// Shorthand for `Choice::new(0, [Skip, item])` (straight-line path skips the item).
pub fn optional_skip(item: impl Into<Node>) -> Choice {
    optional_with_skip(item, true)
}

/// Creates an optional node with explicit `skip` straight-line flag.
pub fn optional_with_skip(item: impl Into<Node>, skip: bool) -> Choice {
    let default = usize::from(!skip);
    Choice {
        default,
        items: vec![Node::Skip, item.into()],
        style: None,
    }
}

/// Creates a [`OneOrMore`] (like `+` in a regex). Chain `.repeat(...)` to add a repeat separator.
pub fn one_or_more(item: impl Into<Node>) -> OneOrMore {
    OneOrMore::new(item)
}

/// Shorthand for `optional(one_or_more(item))` (like `*` in a regex).
pub fn zero_or_more(item: impl Into<Node>) -> Choice {
    zero_or_more_with(item, None, false)
}

/// Shorthand for `optional_with_skip(OneOrMore::with_repeat(item, repeat), skip)`.
pub fn zero_or_more_with(item: impl Into<Node>, repeat: Option<Node>, skip: bool) -> Choice {
    optional_with_skip(OneOrMore::with_repeat(item, repeat), skip)
}

/// Creates a [`Group`]. Chain `.label(...)` to add a label.
pub fn group(item: impl Into<Node>) -> Group {
    Group::new(item)
}
