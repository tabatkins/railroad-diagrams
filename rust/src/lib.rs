//! Railroad-diagram generator (Rust port).
//!
//! Generate SVG and Unicode/ASCII text railroad syntax diagrams (like on
//! [JSON.org](https://www.json.org)), either programmatically or by parsing
//! Bikeshed's indentation DSL or [KDL 2.0](https://kdl.dev/).
//!
//! # Constructing Diagrams Programmatically
//!
//! ```
//! use railroad_diagrams::*;
//!
//! let d = diagram(nodes![
//!     "foo",
//!     choice(0, ["bar", "baz"]),
//! ]);
//!
//! let svg = d.to_svg();
//! let standalone = d.to_standalone();
//! let unicode_text = d.to_text();
//! let ascii_text = d.to_text_with(&Options::ascii());
//! assert!(svg.starts_with("<svg "));
//! assert!(standalone.contains("xmlns=\"http://www.w3.org/2000/svg\""));
//! assert!(unicode_text.contains("bar"));
//! assert!(ascii_text.contains("bar"));
//! ```
//!
//! # Parsing Text Syntaxes
//!
//! Both Bikeshed's indentation DSL and KDL 2.0 (enabled by default via the `kdl` feature)
//! can be parsed via [`parse`], [`parse_dsl`], and [`parse_kdl`]:
//!
//! ```
//! use railroad_diagrams::{Syntax, parse};
//!
//! let d = parse("Choice: 0\n\tT: bar\n\tT: baz\n", Syntax::Auto).unwrap();
//! assert!(d.to_svg().contains("bar"));
//! ```

/// Builds a heterogeneous list of [`Node`] values by converting each item with `Node::from`.
///
/// Useful when passing mixed node types (such as bare string literals, [`NonTerminal`],
/// [`Choice`], etc.) to container constructors like [`diagram`], [`sequence`], or [`choice`]:
///
/// ```
/// use railroad_diagrams::*;
///
/// let d = diagram(nodes!["foo", non_terminal("bar"), choice(0, ["a", "b"])]);
/// assert!(d.to_svg().contains("bar"));
/// ```
#[macro_export]
macro_rules! nodes {
    () => {
        ::core::iter::empty::<$crate::Node>()
    };
    ($($item:expr),+ $(,)?) => {
        [$($crate::Node::from($item)),+]
    };
}

mod ast;
mod options;
mod parser;
mod svg;
mod text;

pub use crate::ast::{
    AlternatingSequence, Block, Choice, Comment, Diagram, DiagramError, End, Group,
    HorizontalChoice, IntoGroupLabel, MultipleChoice, Node, NonTerminal, OneOrMore,
    OptionalSequence, Sequence, Skip, Stack, Start, Style, Terminal, alternating_sequence, block,
    choice, comment, complex_diagram, diagram, end, group, horizontal_choice, multiple_choice,
    non_terminal, one_or_more, optional, optional_sequence, optional_skip, optional_with_skip,
    sequence, skip, stack, start, style, terminal, zero_or_more, zero_or_more_with,
};
pub use crate::options::{Alignment, DiagramType, MultipleChoiceType, Options, Padding, TextParts};
#[cfg(feature = "kdl")]
pub use crate::parser::parse_kdl;
pub use crate::parser::{DetectedSyntax, ParseError, Syntax, detect_syntax, parse, parse_dsl};
pub use crate::svg::{DEFAULT_STYLE, escape_attr, escape_html, format_num};
pub use crate::text::{RectItem, TextDiagram};
