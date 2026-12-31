//! Parsers for railroad diagrams: Bikeshed's indentation DSL and KDL 2.0.

use std::fmt;
use std::str::FromStr;

use crate::ast::{
    AlternatingSequence, Block, Choice, Comment, Diagram, End, Group, HorizontalChoice,
    MultipleChoice, Node, NonTerminal, OneOrMore, OptionalSequence, Sequence, Stack, Start,
    Terminal, optional_with_skip, zero_or_more_with,
};
use crate::options::{DiagramType, MultipleChoiceType};

const MAX_DEPTH: usize = 64;

/// Input syntax selection for [`parse`].
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum Syntax {
    /// Auto-detect Bikeshed DSL vs KDL 2.0 using [`detect_syntax`].
    #[default]
    Auto,
    /// Bikeshed's significant-whitespace indentation DSL.
    Dsl,
    /// KDL 2.0 document syntax (requires the `kdl` crate feature).
    Kdl,
}

impl FromStr for Syntax {
    type Err = ParseError;

    fn from_str(s: &str) -> Result<Self, Self::Err> {
        match s.to_ascii_lowercase().as_str() {
            "auto" => Ok(Self::Auto),
            "dsl" | "bikeshed" => Ok(Self::Dsl),
            "kdl" => Ok(Self::Kdl),
            _ => Err(ParseError::new(format!(
                "Unknown syntax {s:?}; expected 'auto', 'dsl', or 'kdl'."
            ))),
        }
    }
}

/// Concrete input syntax detected by [`detect_syntax`].
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum DetectedSyntax {
    /// Bikeshed's indentation DSL.
    Dsl,
    /// KDL 2.0 syntax.
    Kdl,
}

impl DetectedSyntax {
    /// Returns `"dsl"` or `"kdl"`.
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::Dsl => "dsl",
            Self::Kdl => "kdl",
        }
    }
}

impl fmt::Display for DetectedSyntax {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(self.as_str())
    }
}

/// Error returned when a railroad diagram description cannot be parsed.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ParseError {
    message: String,
    line: Option<usize>,
}

impl ParseError {
    pub(crate) fn new(message: impl Into<String>) -> Self {
        Self {
            message: message.into(),
            line: None,
        }
    }

    pub(crate) fn with_line(message: impl Into<String>, line: usize) -> Self {
        Self {
            message: message.into(),
            line: Some(line),
        }
    }

    /// Returns the human-readable error message.
    pub fn message(&self) -> &str {
        &self.message
    }

    /// Returns the 1-based line number where the error occurred, if known.
    pub fn line(&self) -> Option<usize> {
        self.line
    }
}

impl fmt::Display for ParseError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.message)
    }
}

impl std::error::Error for ParseError {}

// ---------------------------------------------------------------------------
// Command table and syntax auto-detection
// ---------------------------------------------------------------------------

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Cmd {
    Diagram,
    ComplexDiagram,
    Sequence,
    Stack,
    OptionalSequence,
    AlternatingSequence,
    Choice,
    HorizontalChoice,
    MultipleChoice,
    Optional,
    OneOrMore,
    ZeroOrMore,
    Group,
    Terminal,
    NonTerminal,
    Comment,
    Skip,
    Start,
    End,
    Block,
    Style,
}

impl Cmd {
    const fn is_block(self) -> bool {
        matches!(
            self,
            Self::Diagram
                | Self::ComplexDiagram
                | Self::Sequence
                | Self::Stack
                | Self::OptionalSequence
                | Self::AlternatingSequence
                | Self::Choice
                | Self::HorizontalChoice
                | Self::MultipleChoice
                | Self::Optional
                | Self::OneOrMore
                | Self::ZeroOrMore
                | Self::Group
        )
    }

    const fn canonical_name(self) -> &'static str {
        match self {
            Self::Diagram => "Diagram",
            Self::ComplexDiagram => "ComplexDiagram",
            Self::Sequence => "Sequence",
            Self::Stack => "Stack",
            Self::OptionalSequence => "OptionalSequence",
            Self::AlternatingSequence => "AlternatingSequence",
            Self::Choice => "Choice",
            Self::HorizontalChoice => "HorizontalChoice",
            Self::MultipleChoice => "MultipleChoice",
            Self::Optional => "Optional",
            Self::OneOrMore => "OneOrMore",
            Self::ZeroOrMore => "ZeroOrMore",
            Self::Group => "Group",
            Self::Terminal => "Terminal",
            Self::NonTerminal => "NonTerminal",
            Self::Comment => "Comment",
            Self::Skip => "Skip",
            Self::Start => "Start",
            Self::End => "End",
            Self::Block => "Block",
            Self::Style => "Style",
        }
    }
}

fn normalize_command(name: &str) -> String {
    name.chars()
        .filter(|&c| c != '-' && c != '_')
        .flat_map(char::to_lowercase)
        .collect()
}

fn lookup_normalized(norm: &str) -> Option<Cmd> {
    match norm {
        "diagram" => Some(Cmd::Diagram),
        "complexdiagram" => Some(Cmd::ComplexDiagram),
        "and" | "seq" | "sequence" => Some(Cmd::Sequence),
        "stack" => Some(Cmd::Stack),
        "optseq" | "optionalsequence" => Some(Cmd::OptionalSequence),
        "altseq" | "alternatingsequence" => Some(Cmd::AlternatingSequence),
        "or" | "choice" => Some(Cmd::Choice),
        "hchoice" | "horizontalchoice" => Some(Cmd::HorizontalChoice),
        "mchoice" | "multiplechoice" => Some(Cmd::MultipleChoice),
        "opt" | "optional" => Some(Cmd::Optional),
        "plus" | "oneormore" => Some(Cmd::OneOrMore),
        "star" | "zeroormore" => Some(Cmd::ZeroOrMore),
        "group" => Some(Cmd::Group),
        "t" | "terminal" => Some(Cmd::Terminal),
        "n" | "nonterminal" => Some(Cmd::NonTerminal),
        "c" | "comment" => Some(Cmd::Comment),
        "s" | "skip" => Some(Cmd::Skip),
        "start" => Some(Cmd::Start),
        "end" => Some(Cmd::End),
        "block" => Some(Cmd::Block),
        "style" => Some(Cmd::Style),
        _ => None,
    }
}

fn lookup_command(name: &str) -> Option<Cmd> {
    match name {
        "Diagram" | "diagram" => Some(Cmd::Diagram),
        "ComplexDiagram" | "complex-diagram" | "complexdiagram" => Some(Cmd::ComplexDiagram),
        "And" | "and" | "Seq" | "seq" | "Sequence" | "sequence" => Some(Cmd::Sequence),
        "Stack" | "stack" => Some(Cmd::Stack),
        "OptSeq" | "opt-seq" | "optseq" | "OptionalSequence" | "optional-sequence"
        | "optionalsequence" => Some(Cmd::OptionalSequence),
        "AltSeq"
        | "alt-seq"
        | "altseq"
        | "AlternatingSequence"
        | "alternating-sequence"
        | "alternatingsequence" => Some(Cmd::AlternatingSequence),
        "Or" | "or" | "Choice" | "choice" => Some(Cmd::Choice),
        "HChoice" | "h-choice" | "hchoice" | "HorizontalChoice" | "horizontal-choice"
        | "horizontalchoice" => Some(Cmd::HorizontalChoice),
        "MChoice" | "m-choice" | "mchoice" | "MultipleChoice" | "multiple-choice"
        | "multiplechoice" => Some(Cmd::MultipleChoice),
        "Opt" | "opt" | "Optional" | "optional" => Some(Cmd::Optional),
        "Plus" | "plus" | "OneOrMore" | "one-or-more" | "oneormore" => Some(Cmd::OneOrMore),
        "Star" | "star" | "ZeroOrMore" | "zero-or-more" | "zeroormore" => Some(Cmd::ZeroOrMore),
        "Group" | "group" => Some(Cmd::Group),
        "T" | "t" | "Terminal" | "terminal" => Some(Cmd::Terminal),
        "N" | "n" | "NonTerminal" | "non-terminal" | "Non-Terminal" | "nonterminal" => {
            Some(Cmd::NonTerminal)
        }
        "C" | "c" | "Comment" | "comment" => Some(Cmd::Comment),
        "S" | "s" | "Skip" | "skip" => Some(Cmd::Skip),
        "Start" | "start" => Some(Cmd::Start),
        "End" | "end" => Some(Cmd::End),
        "Block" | "block" => Some(Cmd::Block),
        "Style" | "style" => Some(Cmd::Style),
        _ => lookup_normalized(&normalize_command(name)),
    }
}

fn is_valid_ident(s: &str) -> bool {
    let mut bytes = s.bytes();
    let Some(first) = bytes.next() else {
        return false;
    };
    first.is_ascii_alphabetic()
        && bytes.all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
}

fn matches_dsl_head(line: &str) -> bool {
    let mut chars = line.chars().peekable();
    let Some(&first) = chars.peek() else {
        return false;
    };
    if !first.is_ascii_alphabetic() {
        return false;
    }
    chars.next();
    while let Some(&c) = chars.peek() {
        if c.is_ascii_alphanumeric() || c == '_' || c == '-' {
            chars.next();
        } else {
            break;
        }
    }
    while let Some(&c) = chars.peek() {
        if c.is_whitespace() {
            chars.next();
        } else {
            break;
        }
    }
    chars.peek() == Some(&':')
}

fn matches_dsl_leaf_prelude(line: &str) -> bool {
    // Matches: ^(?:T|Terminal|N|Non-?Terminal|C|Comment|S|Skip|Start|End|Block|Style)\s+[^\s:{}"=][^:{}"=]*:(?:\s|$)
    let mut split_idx = 0;
    for (i, ch) in line.char_indices() {
        if ch.is_whitespace() {
            split_idx = i;
            break;
        }
    }
    if split_idx == 0 {
        return false;
    }
    let head = &line[..split_idx];
    let is_leaf_kw = head.eq_ignore_ascii_case("t")
        || head.eq_ignore_ascii_case("terminal")
        || head.eq_ignore_ascii_case("n")
        || head.eq_ignore_ascii_case("nonterminal")
        || head.eq_ignore_ascii_case("non-terminal")
        || head.eq_ignore_ascii_case("c")
        || head.eq_ignore_ascii_case("comment")
        || head.eq_ignore_ascii_case("s")
        || head.eq_ignore_ascii_case("skip")
        || head.eq_ignore_ascii_case("start")
        || head.eq_ignore_ascii_case("end")
        || head.eq_ignore_ascii_case("block")
        || head.eq_ignore_ascii_case("style");
    if !is_leaf_kw {
        return false;
    }

    let rest = line[split_idx..].trim_start();
    if rest.is_empty() {
        return false;
    }

    let mut chars = rest.chars();
    let Some(first) = chars.next() else {
        return false;
    };
    if first.is_whitespace() || matches!(first, ':' | '{' | '}' | '"' | '=') {
        return false;
    }

    for ch in chars.by_ref() {
        if ch == ':' {
            return match chars.next() {
                None => true,
                Some(next) => next.is_whitespace(),
            };
        }
        if matches!(ch, '{' | '}' | '"' | '=') {
            return false;
        }
    }
    false
}

/// Detects whether `source` uses Bikeshed's indentation DSL ([`DetectedSyntax::Dsl`])
/// or KDL 2.0 ([`DetectedSyntax::Kdl`]).
pub fn detect_syntax(source: &str) -> DetectedSyntax {
    let trimmed = source.trim_start();
    if trimmed.is_empty() {
        return DetectedSyntax::Dsl;
    }
    let end = trimmed.find(['\r', '\n']).unwrap_or(trimmed.len());
    let first_line = &trimmed[..end];
    let bytes = first_line.as_bytes();
    if matches!(bytes[0], b'(' | b'"' | b'#' | b'{')
        || (bytes[0] == b'/' && bytes.len() > 1 && matches!(bytes[1], b'/' | b'*' | b'-'))
    {
        return DetectedSyntax::Kdl;
    }
    if matches_dsl_head(first_line) || matches_dsl_leaf_prelude(first_line) {
        return DetectedSyntax::Dsl;
    }
    DetectedSyntax::Kdl
}

/// Parses a railroad diagram description using Bikeshed DSL, KDL 2.0, or auto-detection.
pub fn parse(source: &str, syntax: Syntax) -> Result<Diagram, ParseError> {
    let mode = match syntax {
        Syntax::Auto => detect_syntax(source),
        Syntax::Dsl => DetectedSyntax::Dsl,
        Syntax::Kdl => DetectedSyntax::Kdl,
    };
    match mode {
        DetectedSyntax::Dsl => parse_dsl(source),
        DetectedSyntax::Kdl => {
            #[cfg(feature = "kdl")]
            {
                parse_kdl(source)
            }
            #[cfg(not(feature = "kdl"))]
            {
                Err(ParseError::new(
                    "KDL syntax support requires the 'kdl' crate feature.",
                ))
            }
        }
    }
}

// ---------------------------------------------------------------------------
// Bikeshed indentation-based mini-language (DSL)
// ---------------------------------------------------------------------------

struct BlockFrame {
    cmd: Option<Cmd>, // None for synthetic root
    raw_name: String,
    prelude: String,
    children: Vec<Node>,
    styles: Vec<String>,
    line: usize,
    leaf: Option<Node>,
}

fn merge_styles(styles: &[String]) -> Option<String> {
    (!styles.is_empty()).then(|| styles.join("\n"))
}

fn parse_dsl_int(raw: &str, cmd: &str, line: usize) -> Result<isize, ParseError> {
    raw.parse::<isize>().map_err(|_| {
        ParseError::with_line(
            format!("Line {line} - {cmd} preludes must be an integer. Got:\n{raw}"),
            line,
        )
    })
}

fn parse_dsl_block_attrs(text: &str, line: usize) -> Result<Block, ParseError> {
    let mut block = Block::new();
    for token in text.split_whitespace() {
        let Some((k, v)) = token.split_once('=') else {
            return Err(ParseError::with_line(
                format!("Line {line} - Block arguments must be key=value pairs. Got:\n{token}"),
                line,
            ));
        };
        let k_norm = normalize_command(k);
        match k_norm.as_str() {
            "width" | "up" | "height" | "down" => {
                let num: f64 = v.parse().map_err(|_| {
                    ParseError::with_line(
                        format!("Line {line} - Block '{k}' must be a number. Got:\n{v}"),
                        line,
                    )
                })?;
                if !num.is_finite() {
                    return Err(ParseError::with_line(
                        format!("Line {line} - Block '{k}' must be a finite number. Got:\n{v}"),
                        line,
                    ));
                }
                match k_norm.as_str() {
                    "width" => block = block.width(num),
                    "up" => block = block.up(num),
                    "height" => block = block.height(num),
                    "down" => block = block.down(num),
                    _ => unreachable!(),
                }
            }
            "needsspace" => match v.to_ascii_lowercase().as_str() {
                "true" => block.needs_space = true,
                "false" => block.needs_space = false,
                _ => {
                    return Err(ParseError::with_line(
                        format!("Line {line} - Block '{k}' must be 'true' or 'false'. Got:\n{v}"),
                        line,
                    ));
                }
            },
            _ => {
                return Err(ParseError::with_line(
                    format!("Line {line} - Unknown Block property '{k}'."),
                    line,
                ));
            }
        }
    }
    Ok(block)
}

fn build_dsl_diagram_node(frame: BlockFrame) -> Result<Diagram, ParseError> {
    let style = merge_styles(&frame.styles);
    let mut diagram = if frame.cmd == Some(Cmd::ComplexDiagram) {
        if !frame.prelude.is_empty() {
            return Err(ParseError::with_line(
                format!(
                    "Line {} - ComplexDiagram commands cannot have preludes.",
                    frame.line
                ),
                frame.line,
            ));
        }
        Diagram::complex(frame.children)
    } else {
        match frame.prelude.as_str() {
            "" | "simple" => Diagram::new(frame.children),
            "complex" => Diagram::complex(frame.children),
            other => {
                return Err(ParseError::with_line(
                    format!(
                        "Line {} - Diagram preludes must be nothing, 'simple', or 'complex'. Got:\n{other}",
                        frame.line
                    ),
                    frame.line,
                ));
            }
        }
    };
    diagram.style = style;
    Ok(diagram)
}

fn build_dsl_leaf(
    cmd: Cmd,
    prelude: Option<&str>,
    text: &str,
    line: usize,
) -> Result<Node, ParseError> {
    match cmd {
        Cmd::Terminal => {
            let mut t = Terminal::new(text);
            if let Some(href) = prelude {
                t = t.href(href);
            }
            Ok(t.into())
        }
        Cmd::NonTerminal => {
            let mut nt = NonTerminal::new(text);
            if let Some(href) = prelude {
                nt = nt.href(href);
            }
            Ok(nt.into())
        }
        Cmd::Comment => {
            let mut c = Comment::new(text);
            if let Some(href) = prelude {
                c = c.href(href);
            }
            Ok(c.into())
        }
        Cmd::Skip => {
            if prelude.is_some() {
                return Err(ParseError::with_line(
                    format!("Line {line} - Skip commands cannot have preludes."),
                    line,
                ));
            }
            if !text.is_empty() {
                return Err(ParseError::with_line(
                    format!("Line {line} - Skip commands cannot have text."),
                    line,
                ));
            }
            Ok(Node::Skip)
        }
        Cmd::Start => {
            let diagram_type = match prelude.unwrap_or("simple") {
                "simple" => DiagramType::Simple,
                "complex" => DiagramType::Complex,
                other => {
                    return Err(ParseError::with_line(
                        format!(
                            "Line {line} - Start preludes must be nothing, 'simple', or 'complex'. Got:\n{other}"
                        ),
                        line,
                    ));
                }
            };
            let mut s = Start::with_type(diagram_type);
            if !text.is_empty() {
                s = s.label(text);
            }
            Ok(s.into())
        }
        Cmd::End => {
            if !text.is_empty() {
                return Err(ParseError::with_line(
                    format!("Line {line} - End commands cannot have text."),
                    line,
                ));
            }
            let diagram_type = match prelude.unwrap_or("simple") {
                "simple" => DiagramType::Simple,
                "complex" => DiagramType::Complex,
                other => {
                    return Err(ParseError::with_line(
                        format!(
                            "Line {line} - End preludes must be nothing, 'simple', or 'complex'. Got:\n{other}"
                        ),
                        line,
                    ));
                }
            };
            Ok(End::with_type(diagram_type).into())
        }
        Cmd::Block => {
            if prelude.is_some() {
                return Err(ParseError::with_line(
                    format!("Line {line} - Block commands cannot have preludes."),
                    line,
                ));
            }
            Ok(parse_dsl_block_attrs(text, line)?.into())
        }
        _ => Err(ParseError::with_line(
            format!("Line {line} - Unknown command '{}'.", cmd.canonical_name()),
            line,
        )),
    }
}

fn finish_dsl_block(frame: BlockFrame) -> Result<Node, ParseError> {
    let style = merge_styles(&frame.styles);
    if let Some(mut leaf) = frame.leaf {
        if let Some(css) = style {
            leaf.set_style(css);
        }
        return Ok(leaf);
    }
    let line = frame.line;
    let prelude = frame.prelude;
    let children = frame.children;

    let mut node = match frame.cmd {
        Some(Cmd::Sequence) => {
            if !prelude.is_empty() {
                return Err(ParseError::with_line(
                    format!("Line {line} - Sequence commands cannot have preludes."),
                    line,
                ));
            }
            if children.is_empty() {
                return Err(ParseError::with_line(
                    format!("Line {line} - Sequence commands need at least one child."),
                    line,
                ));
            }
            Ok(Sequence::new(children).into())
        }
        Some(Cmd::Choice) => {
            let default = if prelude.is_empty() {
                0
            } else {
                parse_dsl_int(&prelude, "Choice", line)?
            };
            if children.is_empty() {
                return Err(ParseError::with_line(
                    format!("Line {line} - Choice commands need at least one child."),
                    line,
                ));
            }
            if default < 0 || (default as usize) >= children.len() {
                return Err(ParseError::with_line(
                    format!(
                        "Line {line} - Choice index {default} is out of range for {} children.",
                        children.len()
                    ),
                    line,
                ));
            }
            Ok(Choice::new(default as usize, children).into())
        }
        Some(Cmd::Optional) => {
            if !prelude.is_empty() && prelude != "skip" {
                return Err(ParseError::with_line(
                    format!(
                        "Line {line} - Optional preludes must be nothing or 'skip'. Got:\n{prelude}"
                    ),
                    line,
                ));
            }
            if children.len() != 1 {
                return Err(ParseError::with_line(
                    format!("Line {line} - Optional commands need exactly one child."),
                    line,
                ));
            }
            let child = children.into_iter().next().unwrap();
            Ok(optional_with_skip(child, prelude == "skip").into())
        }
        Some(Cmd::Stack) => {
            if !prelude.is_empty() {
                return Err(ParseError::with_line(
                    format!("Line {line} - Stack commands cannot have preludes."),
                    line,
                ));
            }
            if children.is_empty() {
                return Err(ParseError::with_line(
                    format!("Line {line} - Stack commands need at least one child."),
                    line,
                ));
            }
            Ok(Stack::new(children).into())
        }
        Some(Cmd::OneOrMore) => {
            if !prelude.is_empty() {
                return Err(ParseError::with_line(
                    format!("Line {line} - OneOrMore commands cannot have preludes."),
                    line,
                ));
            }
            if !(1..=2).contains(&children.len()) {
                return Err(ParseError::with_line(
                    format!("Line {line} - OneOrMore commands must have one or two children."),
                    line,
                ));
            }
            let mut iter = children.into_iter();
            let item = iter.next().unwrap();
            let repeat = iter.next();
            Ok(OneOrMore::with_repeat(item, repeat).into())
        }
        Some(Cmd::ZeroOrMore) => {
            if !prelude.is_empty() && prelude != "skip" {
                return Err(ParseError::with_line(
                    format!(
                        "Line {line} - ZeroOrMore preludes must be nothing or 'skip'. Got:\n{prelude}"
                    ),
                    line,
                ));
            }
            if !(1..=2).contains(&children.len()) {
                return Err(ParseError::with_line(
                    format!("Line {line} - ZeroOrMore commands must have one or two children."),
                    line,
                ));
            }
            let mut iter = children.into_iter();
            let item = iter.next().unwrap();
            let repeat = iter.next();
            Ok(zero_or_more_with(item, repeat, prelude == "skip").into())
        }
        Some(Cmd::Group) => {
            if !prelude.is_empty() {
                if children.len() != 1 {
                    return Err(ParseError::with_line(
                        format!(
                            "Line {line} - Group commands with a label prelude need exactly one child."
                        ),
                        line,
                    ));
                }
                let item = children.into_iter().next().unwrap();
                Ok(Group::new(item).label(prelude).into())
            } else {
                if !(1..=2).contains(&children.len()) {
                    return Err(ParseError::with_line(
                        format!("Line {line} - Group commands must have one or two children."),
                        line,
                    ));
                }
                let mut iter = children.into_iter();
                let item = iter.next().unwrap();
                let mut g = Group::new(item);
                if let Some(label_node) = iter.next() {
                    g = g.label(label_node);
                }
                Ok(g.into())
            }
        }
        Some(Cmd::OptionalSequence) => {
            if !prelude.is_empty() {
                return Err(ParseError::with_line(
                    format!("Line {line} - OptionalSequence commands cannot have preludes."),
                    line,
                ));
            }
            if children.is_empty() {
                return Err(ParseError::with_line(
                    format!("Line {line} - OptionalSequence commands need at least one child."),
                    line,
                ));
            }
            Ok(OptionalSequence::new(children))
        }
        Some(Cmd::AlternatingSequence) => {
            if !prelude.is_empty() {
                return Err(ParseError::with_line(
                    format!("Line {line} - AlternatingSequence commands cannot have preludes."),
                    line,
                ));
            }
            if children.len() != 2 {
                return Err(ParseError::with_line(
                    format!(
                        "Line {line} - AlternatingSequence commands need exactly two children."
                    ),
                    line,
                ));
            }
            let mut iter = children.into_iter();
            let first = iter.next().unwrap();
            let second = iter.next().unwrap();
            Ok(AlternatingSequence::new(first, second).into())
        }
        Some(Cmd::HorizontalChoice) => {
            if !prelude.is_empty() {
                return Err(ParseError::with_line(
                    format!("Line {line} - HorizontalChoice commands cannot have preludes."),
                    line,
                ));
            }
            if children.is_empty() {
                return Err(ParseError::with_line(
                    format!("Line {line} - HorizontalChoice commands need at least one child."),
                    line,
                ));
            }
            Ok(HorizontalChoice::new(children))
        }
        Some(Cmd::MultipleChoice) => {
            let parts: Vec<&str> = prelude.split_whitespace().collect();
            let mut default = 0isize;
            let mut mc_type = MultipleChoiceType::Any;
            match parts.len() {
                0 => {}
                1 => match parts[0] {
                    "any" => mc_type = MultipleChoiceType::Any,
                    "all" => mc_type = MultipleChoiceType::All,
                    raw => default = parse_dsl_int(raw, "MultipleChoice", line)?,
                },
                2 => {
                    default = parse_dsl_int(parts[0], "MultipleChoice", line)?;
                    mc_type = match parts[1] {
                        "any" => MultipleChoiceType::Any,
                        "all" => MultipleChoiceType::All,
                        other => {
                            return Err(ParseError::with_line(
                                format!(
                                    "Line {line} - MultipleChoice type must be 'any' or 'all'. Got:\n{other}"
                                ),
                                line,
                            ));
                        }
                    };
                }
                _ => {
                    return Err(ParseError::with_line(
                        format!(
                            "Line {line} - MultipleChoice prelude must be '[index] [any|all]'. Got:\n{prelude}"
                        ),
                        line,
                    ));
                }
            }
            if children.is_empty() {
                return Err(ParseError::with_line(
                    format!("Line {line} - MultipleChoice commands need at least one child."),
                    line,
                ));
            }
            if default < 0 || (default as usize) >= children.len() {
                return Err(ParseError::with_line(
                    format!(
                        "Line {line} - MultipleChoice index {default} is out of range for {} children.",
                        children.len()
                    ),
                    line,
                ));
            }
            Ok(MultipleChoice::new(default as usize, mc_type, children).into())
        }
        _ => Err(ParseError::with_line(
            format!("Line {line} - Unknown command '{}'.", frame.raw_name),
            line,
        )),
    }?;
    if let Some(css) = style {
        node.set_style(css);
    }
    Ok(node)
}

/// Parses Bikeshed's significant-whitespace railroad diagram indentation DSL.
pub fn parse_dsl(source: &str) -> Result<Diagram, ParseError> {
    let mut initial_indent: Option<&str> = None;
    let mut indent_text: Option<&str> = None;

    let mut stack: Vec<BlockFrame> = vec![BlockFrame {
        cmd: None,
        raw_name: "Diagram".to_string(),
        prelude: String::new(),
        children: Vec::new(),
        styles: Vec::new(),
        line: 0,
        leaf: None,
    }];
    let mut has_root_diagram = false;
    let mut last_indent = 0usize;
    let mut prev_childless: Option<(Cmd, usize)> = None;

    for (idx, raw_line) in source.lines().enumerate() {
        let line_num = idx + 1;
        if raw_line.trim().is_empty() {
            continue;
        }

        let first_non_ws = raw_line
            .char_indices()
            .find(|&(_, c)| !c.is_whitespace())
            .map(|(i, _)| i)
            .unwrap_or(raw_line.len());

        let (indent, pos) = if let Some(init) = initial_indent {
            if !init.is_empty() && !raw_line.starts_with(init) {
                return Err(ParseError::with_line(
                    format!(
                        "Inconsistent indentation: line {line_num} is indented less than the first line."
                    ),
                    line_num,
                ));
            }
            let mut pos = init.len();
            if let Some(unit) = indent_text {
                let mut indent = 0usize;
                while raw_line[pos..].starts_with(unit) {
                    indent += 1;
                    pos += unit.len();
                }
                while let Some(ch) = raw_line[pos..].chars().next() {
                    if ch.is_whitespace() {
                        pos += ch.len_utf8();
                    } else {
                        break;
                    }
                }
                (indent, pos)
            } else if first_non_ws > pos {
                indent_text = Some(&raw_line[pos..first_non_ws]);
                (1, first_non_ws)
            } else {
                (0, pos)
            }
        } else {
            initial_indent = Some(&raw_line[..first_non_ws]);
            (0, first_non_ws)
        };

        if indent > last_indent + 1 {
            return Err(ParseError::with_line(
                format!(
                    "Line {line_num} jumps more than 1 indent level from the previous line:\n{}",
                    raw_line[pos..].trim()
                ),
                line_num,
            ));
        }

        if let Some((leaf_cmd, leaf_line)) = prev_childless
            && indent == last_indent + 1
        {
            return Err(ParseError::with_line(
                format!(
                    "Line {leaf_line} - {} commands cannot have children.",
                    leaf_cmd.canonical_name()
                ),
                leaf_line,
            ));
        }

        let rest = &raw_line[pos..];
        let Some(colon_rel) = rest.find(':') else {
            return Err(ParseError::with_line(
                format!(
                    "Line {line_num} doesn't contain a valid railroad-diagram command. Got:\n{}",
                    rest.trim()
                ),
                line_num,
            ));
        };

        let head = rest[..colon_rel].trim();
        if head.is_empty() {
            return Err(ParseError::with_line(
                format!(
                    "Line {line_num} doesn't contain a valid railroad-diagram command. Got:\n{}",
                    rest.trim()
                ),
                line_num,
            ));
        }

        let (raw_name, before_colon) = match head.find(char::is_whitespace) {
            Some(ws) => {
                let pre = head[ws..].trim();
                (&head[..ws], if pre.is_empty() { None } else { Some(pre) })
            }
            None => (head, None),
        };

        let Some(cmd) = lookup_command(raw_name) else {
            if is_valid_ident(raw_name) {
                return Err(ParseError::with_line(
                    format!("Line {line_num} - Unknown command '{raw_name}'."),
                    line_num,
                ));
            }
            return Err(ParseError::with_line(
                format!(
                    "Line {line_num} doesn't contain a valid railroad-diagram command. Got:\n{}",
                    rest.trim()
                ),
                line_num,
            ));
        };

        let after_colon = rest[colon_rel + 1..].trim();

        while stack.len() > indent + 1 {
            let finished = stack.pop().unwrap();
            if matches!(finished.cmd, Some(Cmd::Diagram | Cmd::ComplexDiagram)) {
                let cname = finished.cmd.unwrap().canonical_name();
                if stack.len() > 1 {
                    return Err(ParseError::with_line(
                        format!(
                            "Line {} - {cname} cannot be nested inside another command.",
                            finished.line
                        ),
                        finished.line,
                    ));
                }
                return Err(ParseError::with_line(
                    format!(
                        "Line {} - {cname} must be the sole top-level command.",
                        finished.line
                    ),
                    finished.line,
                ));
            }
            let built = finish_dsl_block(finished)?;
            stack.last_mut().unwrap().children.push(built);
        }

        if let Some(parent) = stack.last()
            && parent.leaf.is_some()
            && cmd != Cmd::Style
        {
            return Err(ParseError::with_line(
                format!(
                    "Line {} - {} commands can only have Style children.",
                    parent.line,
                    parent.cmd.unwrap().canonical_name()
                ),
                parent.line,
            ));
        }

        last_indent = indent;

        if cmd.is_block() {
            if before_colon.is_some() {
                return Err(ParseError::with_line(
                    format!(
                        "Line {line_num} doesn't match the grammar 'Command: optional-prelude'. Got:\n{}",
                        rest.trim()
                    ),
                    line_num,
                ));
            }
            if matches!(cmd, Cmd::Diagram | Cmd::ComplexDiagram) {
                let cname = cmd.canonical_name();
                if indent > 0 {
                    return Err(ParseError::with_line(
                        format!(
                            "Line {line_num} - {cname} cannot be nested inside another command."
                        ),
                        line_num,
                    ));
                }
                if !stack[0].children.is_empty() || !stack[0].styles.is_empty() {
                    return Err(ParseError::with_line(
                        format!("Line {line_num} - {cname} must be the sole top-level command."),
                        line_num,
                    ));
                }
                has_root_diagram = true;
            } else if stack.len() - usize::from(has_root_diagram) > MAX_DEPTH {
                return Err(ParseError::with_line(
                    format!("Line {line_num} - Maximum nesting depth of {MAX_DEPTH} exceeded."),
                    line_num,
                ));
            }
            stack.push(BlockFrame {
                cmd: Some(cmd),
                raw_name: raw_name.to_string(),
                prelude: after_colon.to_string(),
                children: Vec::new(),
                styles: Vec::new(),
                line: line_num,
                leaf: None,
            });
            prev_childless = None;
        } else if cmd == Cmd::Style {
            if before_colon.is_some() {
                return Err(ParseError::with_line(
                    format!("Line {line_num} - Style commands cannot have preludes."),
                    line_num,
                ));
            }
            stack
                .last_mut()
                .unwrap()
                .styles
                .push(after_colon.to_string());
            prev_childless = Some((cmd, line_num));
        } else if cmd == Cmd::Skip {
            let leaf = build_dsl_leaf(cmd, before_colon, after_colon, line_num)?;
            stack.last_mut().unwrap().children.push(leaf);
            prev_childless = Some((cmd, line_num));
        } else {
            let leaf = build_dsl_leaf(cmd, before_colon, after_colon, line_num)?;
            stack.push(BlockFrame {
                cmd: Some(cmd),
                raw_name: raw_name.to_string(),
                prelude: String::new(),
                children: Vec::new(),
                styles: Vec::new(),
                line: line_num,
                leaf: Some(leaf),
            });
            prev_childless = None;
        }
    }

    while stack.len() > 1 {
        let finished = stack.pop().unwrap();
        if matches!(finished.cmd, Some(Cmd::Diagram | Cmd::ComplexDiagram)) {
            let cname = finished.cmd.unwrap().canonical_name();
            if stack.len() > 1 {
                return Err(ParseError::with_line(
                    format!(
                        "Line {} - {cname} cannot be nested inside another command.",
                        finished.line
                    ),
                    finished.line,
                ));
            }
            if !stack[0].children.is_empty() || !stack[0].styles.is_empty() {
                return Err(ParseError::with_line(
                    format!(
                        "Line {} - {cname} must be the sole top-level command.",
                        finished.line
                    ),
                    finished.line,
                ));
            }
            return build_dsl_diagram_node(finished);
        }
        let built = finish_dsl_block(finished)?;
        stack.last_mut().unwrap().children.push(built);
    }

    let root = stack.pop().unwrap();
    let style = merge_styles(&root.styles);
    let mut diagram = Diagram::new(root.children);
    diagram.style = style;
    Ok(diagram)
}

// ---------------------------------------------------------------------------
// KDL 2.0 parser (enabled via the `kdl` Cargo feature)
// ---------------------------------------------------------------------------

#[cfg(feature = "kdl")]
mod kdl_impl {
    use kdl::{KdlDocument, KdlNode, KdlValue};

    use super::{Cmd, MAX_DEPTH, ParseError, lookup_command, merge_styles};
    use crate::ast::{
        AlternatingSequence, Block, Choice, Comment, Diagram, End, Group, HorizontalChoice,
        MultipleChoice, Node, NonTerminal, OneOrMore, OptionalSequence, Sequence, Stack, Start,
        Terminal, optional_with_skip, zero_or_more_with,
    };
    use crate::options::{DiagramType, MultipleChoiceType};

    struct Props<'a>(Vec<(&'a str, &'a KdlValue)>);

    impl<'a> Props<'a> {
        fn get(&self, key: &str) -> Option<&'a KdlValue> {
            self.0.iter().find(|(k, _)| *k == key).map(|(_, v)| *v)
        }

        fn contains(&self, key: &str) -> bool {
            self.0.iter().any(|(k, _)| *k == key)
        }

        fn is_empty(&self) -> bool {
            self.0.is_empty()
        }

        fn reject_all(&self, cmd: &str) -> Result<(), ParseError> {
            if let Some((first_key, _)) = self.0.first() {
                return Err(ParseError::new(format!(
                    "{cmd} does not accept property '{first_key}'."
                )));
            }
            Ok(())
        }

        fn check_allowed(&self, allowed: &[&str], cmd: &str) -> Result<(), ParseError> {
            for (key, _) in &self.0 {
                if !allowed.contains(key) {
                    return Err(ParseError::new(format!(
                        "{cmd} does not accept property '{key}'."
                    )));
                }
            }
            Ok(())
        }
    }

    fn node_parts<'a>(node: &'a KdlNode) -> (Vec<&'a KdlValue>, Props<'a>) {
        let mut args = Vec::new();
        let mut props: Vec<(&'a str, &'a KdlValue)> = Vec::new();
        for entry in node.entries() {
            match entry.name() {
                None => args.push(entry.value()),
                Some(name) => {
                    let key = name.value();
                    if let Some(existing) = props.iter_mut().find(|(k, _)| *k == key) {
                        existing.1 = entry.value();
                    } else {
                        props.push((key, entry.value()));
                    }
                }
            }
        }
        (args, Props(props))
    }

    fn kdl_type_name(val: &KdlValue) -> &'static str {
        match val {
            KdlValue::String(_) => "string",
            KdlValue::Integer(_) => "integer",
            KdlValue::Float(_) => "float",
            KdlValue::Bool(_) => "bool",
            KdlValue::Null => "null",
        }
    }

    fn expect_str<'a>(val: &'a KdlValue, context: &str) -> Result<&'a str, ParseError> {
        match val {
            KdlValue::String(s) => Ok(s.as_str()),
            _ => Err(ParseError::new(format!(
                "{context} must be a string, got {}.",
                kdl_type_name(val)
            ))),
        }
    }

    fn expect_int(val: &KdlValue, context: &str) -> Result<isize, ParseError> {
        match val {
            KdlValue::Integer(n) => isize::try_from(*n)
                .map_err(|_| ParseError::new(format!("{context} integer {n} is out of range."))),
            KdlValue::Float(f) if f.is_finite() && f.fract() == 0.0 => Ok(*f as isize),
            KdlValue::Bool(_) => Err(ParseError::new(format!(
                "{context} must be an integer, got bool."
            ))),
            _ => Err(ParseError::new(format!(
                "{context} must be an integer, got {val}."
            ))),
        }
    }

    fn expect_number(val: &KdlValue, context: &str) -> Result<f64, ParseError> {
        match val {
            KdlValue::Integer(n) => Ok(*n as f64),
            KdlValue::Float(f) if f.is_finite() => Ok(*f),
            KdlValue::Bool(_) => Err(ParseError::new(format!(
                "{context} must be a number, got bool."
            ))),
            _ => Err(ParseError::new(format!(
                "{context} must be a finite number, got {val}."
            ))),
        }
    }

    fn expect_bool(val: &KdlValue, context: &str) -> Result<bool, ParseError> {
        match val {
            KdlValue::Bool(b) => Ok(*b),
            _ => Err(ParseError::new(format!(
                "{context} must be a boolean, got {val}."
            ))),
        }
    }

    fn expect_skip(val: &KdlValue, cmd: &str) -> Result<bool, ParseError> {
        match val {
            KdlValue::Bool(b) => Ok(*b),
            KdlValue::String(s) if s == "skip" => Ok(true),
            _ => Err(ParseError::new(format!(
                "{cmd} skip option must be a boolean or 'skip', got {val}."
            ))),
        }
    }

    const MAX_KDL_BRACE_DEPTH: usize = 128;

    /// Naive pre-scan of `{`/`}` nesting before invoking the recursive `kdl` parser.
    ///
    /// Uses a higher limit than `MAX_DEPTH` to leave headroom for braces inside
    /// strings or comments; `build_item` still enforces `MAX_DEPTH` on the AST.
    fn check_brace_depth(source: &str) -> Result<(), ParseError> {
        let mut depth = 0usize;
        let mut line = 1usize;
        for &b in source.as_bytes() {
            match b {
                b'\n' => line += 1,
                b'{' => {
                    depth += 1;
                    if depth > MAX_KDL_BRACE_DEPTH {
                        return Err(ParseError::with_line(
                            format!(
                                "Maximum KDL brace nesting depth of {MAX_KDL_BRACE_DEPTH} exceeded."
                            ),
                            line,
                        ));
                    }
                }
                b'}' => depth = depth.saturating_sub(1),
                _ => {}
            }
        }
        Ok(())
    }

    fn parse_kdl_style(node: &KdlNode) -> Result<String, ParseError> {
        if node.children().is_some_and(|c| !c.nodes().is_empty()) {
            return Err(ParseError::new("Style nodes cannot have children."));
        }
        let (args, props) = node_parts(node);
        props.reject_all("Style")?;
        if args.len() != 1 {
            return Err(ParseError::new(
                "Style requires exactly one CSS string argument.",
            ));
        }
        Ok(expect_str(args[0], "Style css")?.to_string())
    }

    fn split_kdl_children<'a>(
        raw_children: &'a [KdlNode],
        props: &Props<'_>,
        cmd_name: &str,
    ) -> Result<(Vec<&'a KdlNode>, Option<String>), ParseError> {
        let mut children = Vec::with_capacity(raw_children.len());
        let mut styles = Vec::new();
        if let Some(v) = props.get("style") {
            styles.push(expect_str(v, &format!("{cmd_name} 'style'"))?.to_string());
        }
        for child in raw_children {
            if lookup_command(child.name().value()) == Some(Cmd::Style) {
                styles.push(parse_kdl_style(child)?);
            } else {
                children.push(child);
            }
        }
        Ok((children, merge_styles(&styles)))
    }

    fn build_children(children: &[&KdlNode], depth: usize) -> Result<Vec<Node>, ParseError> {
        children
            .iter()
            .map(|c| build_item(c, None, depth))
            .collect()
    }

    fn build_diagram_node(node: &KdlNode, cmd: Cmd) -> Result<Diagram, ParseError> {
        let (args, props) = node_parts(node);
        let raw_children = node.children().map_or(&[][..], KdlDocument::nodes);
        let (children, style) = split_kdl_children(raw_children, &props, cmd.canonical_name())?;
        let items = build_children(&children, 0)?;

        let mut diagram = if cmd == Cmd::ComplexDiagram {
            if !args.is_empty() {
                return Err(ParseError::new(
                    "ComplexDiagram does not accept positional arguments.",
                ));
            }
            props.check_allowed(&["style"], "ComplexDiagram")?;
            Diagram::complex(items)
        } else {
            props.check_allowed(&["type", "style"], "Diagram")?;
            if args.len() > 1 {
                return Err(ParseError::new(
                    "Diagram accepts at most one positional argument ('simple' or 'complex').",
                ));
            }
            if !args.is_empty() && props.contains("type") {
                return Err(ParseError::new(
                    "Diagram cannot specify both a positional type argument and a 'type' property.",
                ));
            }
            let diagram_type = if !args.is_empty() {
                expect_str(args[0], "Diagram type")?
            } else if let Some(ty) = props.get("type") {
                expect_str(ty, "Diagram 'type'")?
            } else {
                "simple"
            };

            match diagram_type {
                "simple" => Diagram::new(items),
                "complex" => Diagram::complex(items),
                other => {
                    return Err(ParseError::new(format!(
                        "Diagram type must be 'simple' or 'complex', got {other:?}."
                    )));
                }
            }
        };
        diagram.style = style;
        Ok(diagram)
    }

    fn build_leaf(
        cmd_name: &str,
        args: &[&KdlValue],
        props: &Props<'_>,
        children: &[&KdlNode],
        make: impl FnOnce(&str, Option<&str>, Option<&str>, &str) -> Node,
    ) -> Result<Node, ParseError> {
        if !children.is_empty() {
            return Err(ParseError::new(format!(
                "{cmd_name} nodes can only have Style children."
            )));
        }
        if args.len() != 1 {
            return Err(ParseError::new(format!(
                "{cmd_name} requires exactly one text argument."
            )));
        }
        let text = expect_str(args[0], &format!("{cmd_name} text"))?;
        if props.is_empty() {
            return Ok(make(text, None, None, ""));
        }
        props.check_allowed(&["href", "title", "cls", "class", "style"], cmd_name)?;
        if props.contains("cls") && props.contains("class") {
            return Err(ParseError::new(format!(
                "{cmd_name} cannot specify both 'cls' and 'class' properties."
            )));
        }
        let href = match props.get("href") {
            Some(v) => Some(expect_str(v, &format!("{cmd_name} 'href'"))?),
            None => None,
        };
        let title = match props.get("title") {
            Some(v) => Some(expect_str(v, &format!("{cmd_name} 'title'"))?),
            None => None,
        };
        let cls = match props.get("cls").or_else(|| props.get("class")) {
            Some(v) => expect_str(v, &format!("{cmd_name} 'cls'"))?,
            None => "",
        };
        Ok(make(text, href, title, cls))
    }

    fn build_item(node: &KdlNode, pre_cmd: Option<Cmd>, depth: usize) -> Result<Node, ParseError> {
        let name = node.name().value();
        let Some(cmd) = pre_cmd.or_else(|| lookup_command(name)) else {
            return Err(ParseError::new(format!("Unknown node '{name}'.")));
        };
        if matches!(cmd, Cmd::Diagram | Cmd::ComplexDiagram) {
            return Err(ParseError::new(format!(
                "{} cannot be nested inside another node.",
                cmd.canonical_name()
            )));
        }
        let next_depth = depth + 1;
        if cmd.is_block() && next_depth > MAX_DEPTH {
            return Err(ParseError::new(format!(
                "Maximum nesting depth of {MAX_DEPTH} exceeded."
            )));
        }

        let (args, props) = node_parts(node);
        let raw_children = node.children().map_or(&[][..], KdlDocument::nodes);
        if cmd == Cmd::Skip {
            if !args.is_empty() {
                return Err(ParseError::new("Skip does not accept arguments."));
            }
            props.reject_all("Skip")?;
            if !raw_children.is_empty() {
                return Err(ParseError::new("Skip nodes cannot have children."));
            }
            return Ok(Node::Skip);
        }
        let (children, style) = split_kdl_children(raw_children, &props, cmd.canonical_name())?;

        let mut built = match cmd {
            Cmd::Terminal => build_leaf(
                "Terminal",
                &args,
                &props,
                &children,
                |text, href, title, cls| {
                    let mut t = Terminal::new(text);
                    if let Some(h) = href {
                        t = t.href(h);
                    }
                    if let Some(ti) = title {
                        t = t.title(ti);
                    }
                    if !cls.is_empty() {
                        t = t.class(cls);
                    }
                    t.into()
                },
            ),
            Cmd::NonTerminal => build_leaf(
                "NonTerminal",
                &args,
                &props,
                &children,
                |text, href, title, cls| {
                    let mut nt = NonTerminal::new(text);
                    if let Some(h) = href {
                        nt = nt.href(h);
                    }
                    if let Some(ti) = title {
                        nt = nt.title(ti);
                    }
                    if !cls.is_empty() {
                        nt = nt.class(cls);
                    }
                    nt.into()
                },
            ),
            Cmd::Comment => build_leaf(
                "Comment",
                &args,
                &props,
                &children,
                |text, href, title, cls| {
                    let mut c = Comment::new(text);
                    if let Some(h) = href {
                        c = c.href(h);
                    }
                    if let Some(ti) = title {
                        c = c.title(ti);
                    }
                    if !cls.is_empty() {
                        c = c.class(cls);
                    }
                    c.into()
                },
            ),
            Cmd::Sequence => {
                if !args.is_empty() {
                    return Err(ParseError::new(
                        "Sequence does not accept positional arguments.",
                    ));
                }
                props.check_allowed(&["style"], "Sequence")?;
                if children.is_empty() {
                    return Err(ParseError::new("Sequence requires at least one child."));
                }
                Ok(Sequence::new(build_children(&children, next_depth)?).into())
            }
            Cmd::Choice => {
                props.check_allowed(&["default", "normal", "style"], "Choice")?;
                if props.contains("default") && props.contains("normal") {
                    return Err(ParseError::new(
                        "Choice cannot specify both 'default' and 'normal'.",
                    ));
                }
                if args.len() > 1 {
                    return Err(ParseError::new(
                        "Choice accepts at most one positional argument (default index).",
                    ));
                }
                if !args.is_empty() && (props.contains("default") || props.contains("normal")) {
                    return Err(ParseError::new(
                        "Choice cannot specify both a positional index and a 'default'/'normal' property.",
                    ));
                }
                let default = if !args.is_empty() {
                    expect_int(args[0], "Choice index")?
                } else if let Some(d) = props.get("default") {
                    expect_int(d, "Choice 'default'")?
                } else if let Some(n) = props.get("normal") {
                    expect_int(n, "Choice 'normal'")?
                } else {
                    0
                };
                if children.is_empty() {
                    return Err(ParseError::new("Choice requires at least one child."));
                }
                if default < 0 || (default as usize) >= children.len() {
                    return Err(ParseError::new(format!(
                        "Choice index {default} is out of range for {} children.",
                        children.len()
                    )));
                }
                Ok(Choice::new(default as usize, build_children(&children, next_depth)?).into())
            }
            Cmd::Optional => {
                props.check_allowed(&["skip", "style"], "Optional")?;
                if args.len() > 1 {
                    return Err(ParseError::new(
                        "Optional accepts at most one positional argument ('skip' or boolean).",
                    ));
                }
                if !args.is_empty() && props.contains("skip") {
                    return Err(ParseError::new(
                        "Optional cannot specify both a positional argument and a 'skip' property.",
                    ));
                }
                let skip = if !args.is_empty() {
                    expect_skip(args[0], "Optional")?
                } else if let Some(s) = props.get("skip") {
                    expect_skip(s, "Optional")?
                } else {
                    false
                };
                if children.len() != 1 {
                    return Err(ParseError::new("Optional requires exactly one child."));
                }
                Ok(optional_with_skip(build_item(children[0], None, next_depth)?, skip).into())
            }
            Cmd::Stack => {
                if !args.is_empty() {
                    return Err(ParseError::new(
                        "Stack does not accept positional arguments.",
                    ));
                }
                props.check_allowed(&["style"], "Stack")?;
                if children.is_empty() {
                    return Err(ParseError::new("Stack requires at least one child."));
                }
                Ok(Stack::new(build_children(&children, next_depth)?).into())
            }
            Cmd::OneOrMore => {
                if !args.is_empty() {
                    return Err(ParseError::new(
                        "OneOrMore does not accept positional arguments.",
                    ));
                }
                props.check_allowed(&["style"], "OneOrMore")?;
                if !(1..=2).contains(&children.len()) {
                    return Err(ParseError::new("OneOrMore requires one or two children."));
                }
                let mut built = build_children(&children, next_depth)?.into_iter();
                let item = built.next().unwrap();
                let repeat = built.next();
                Ok(OneOrMore::with_repeat(item, repeat).into())
            }
            Cmd::ZeroOrMore => {
                props.check_allowed(&["skip", "style"], "ZeroOrMore")?;
                if args.len() > 1 {
                    return Err(ParseError::new(
                        "ZeroOrMore accepts at most one positional argument ('skip' or boolean).",
                    ));
                }
                if !args.is_empty() && props.contains("skip") {
                    return Err(ParseError::new(
                        "ZeroOrMore cannot specify both a positional argument and a 'skip' property.",
                    ));
                }
                let skip = if !args.is_empty() {
                    expect_skip(args[0], "ZeroOrMore")?
                } else if let Some(s) = props.get("skip") {
                    expect_skip(s, "ZeroOrMore")?
                } else {
                    false
                };
                if !(1..=2).contains(&children.len()) {
                    return Err(ParseError::new("ZeroOrMore requires one or two children."));
                }
                let mut built = build_children(&children, next_depth)?.into_iter();
                let item = built.next().unwrap();
                let repeat = built.next();
                Ok(zero_or_more_with(item, repeat, skip).into())
            }
            Cmd::Skip => unreachable!("Skip handled above"),
            Cmd::Group => {
                props.check_allowed(&["label", "style"], "Group")?;
                if args.len() > 1 {
                    return Err(ParseError::new(
                        "Group accepts at most one positional argument (label).",
                    ));
                }
                if !args.is_empty() && props.contains("label") {
                    return Err(ParseError::new(
                        "Group cannot specify both a positional label argument and a 'label' property.",
                    ));
                }
                let group_label = if !args.is_empty() {
                    Some(expect_str(args[0], "Group label")?)
                } else if let Some(l) = props.get("label") {
                    Some(expect_str(l, "Group 'label'")?)
                } else {
                    None
                };
                if let Some(lbl) = group_label {
                    if children.len() != 1 {
                        return Err(ParseError::new(
                            "Group with a label argument/property requires exactly one child.",
                        ));
                    }
                    Ok(Group::new(build_item(children[0], None, next_depth)?)
                        .label(lbl)
                        .into())
                } else {
                    if !(1..=2).contains(&children.len()) {
                        return Err(ParseError::new("Group requires one or two children."));
                    }
                    let mut built = build_children(&children, next_depth)?.into_iter();
                    let item = built.next().unwrap();
                    let mut g = Group::new(item);
                    if let Some(lbl_node) = built.next() {
                        g = g.label(lbl_node);
                    }
                    Ok(g.into())
                }
            }
            Cmd::Diagram | Cmd::ComplexDiagram => {
                unreachable!("nested Diagram rejected above")
            }
            Cmd::Start => {
                if !children.is_empty() {
                    return Err(ParseError::new("Start nodes can only have Style children."));
                }
                props.check_allowed(&["type", "label", "style"], "Start")?;
                if args.len() > 1 {
                    return Err(ParseError::new(
                        "Start accepts at most one positional argument (label).",
                    ));
                }
                if !args.is_empty() && props.contains("label") {
                    return Err(ParseError::new(
                        "Start cannot specify both a positional label argument and a 'label' property.",
                    ));
                }
                let start_type_str = match props.get("type") {
                    Some(v) => expect_str(v, "Start 'type'")?,
                    None => "simple",
                };
                let diagram_type = match start_type_str {
                    "simple" => DiagramType::Simple,
                    "complex" => DiagramType::Complex,
                    other => {
                        return Err(ParseError::new(format!(
                            "Start type must be 'simple' or 'complex', got {other:?}."
                        )));
                    }
                };
                let label = if !args.is_empty() {
                    Some(expect_str(args[0], "Start label")?)
                } else if let Some(l) = props.get("label") {
                    Some(expect_str(l, "Start 'label'")?)
                } else {
                    None
                };
                let mut s = Start::with_type(diagram_type);
                if let Some(lbl) = label {
                    s = s.label(lbl);
                }
                Ok(s.into())
            }
            Cmd::End => {
                if !children.is_empty() {
                    return Err(ParseError::new("End nodes can only have Style children."));
                }
                props.check_allowed(&["type", "style"], "End")?;
                if args.len() > 1 {
                    return Err(ParseError::new(
                        "End accepts at most one positional argument ('simple' or 'complex').",
                    ));
                }
                if !args.is_empty() && props.contains("type") {
                    return Err(ParseError::new(
                        "End cannot specify both a positional type argument and a 'type' property.",
                    ));
                }
                let end_type_str = if !args.is_empty() {
                    expect_str(args[0], "End type")?
                } else if let Some(t) = props.get("type") {
                    expect_str(t, "End 'type'")?
                } else {
                    "simple"
                };
                let diagram_type = match end_type_str {
                    "simple" => DiagramType::Simple,
                    "complex" => DiagramType::Complex,
                    other => {
                        return Err(ParseError::new(format!(
                            "End type must be 'simple' or 'complex', got {other:?}."
                        )));
                    }
                };
                Ok(End::with_type(diagram_type).into())
            }
            Cmd::Block => {
                if !children.is_empty() {
                    return Err(ParseError::new("Block nodes can only have Style children."));
                }
                if !args.is_empty() {
                    return Err(ParseError::new(
                        "Block does not accept positional arguments.",
                    ));
                }
                props.check_allowed(
                    &[
                        "width",
                        "up",
                        "height",
                        "down",
                        "needsSpace",
                        "needs-space",
                        "style",
                    ],
                    "Block",
                )?;
                if props.contains("needsSpace") && props.contains("needs-space") {
                    return Err(ParseError::new(
                        "Block cannot specify both 'needsSpace' and 'needs-space'.",
                    ));
                }
                let mut block = Block::new();
                if let Some(v) = props.get("width") {
                    block = block.width(expect_number(v, "Block 'width'")?);
                }
                if let Some(v) = props.get("up") {
                    block = block.up(expect_number(v, "Block 'up'")?);
                }
                if let Some(v) = props.get("height") {
                    block = block.height(expect_number(v, "Block 'height'")?);
                }
                if let Some(v) = props.get("down") {
                    block = block.down(expect_number(v, "Block 'down'")?);
                }
                if let Some(v) = props.get("needsSpace") {
                    block.needs_space = expect_bool(v, "Block 'needsSpace'")?;
                } else if let Some(v) = props.get("needs-space") {
                    block.needs_space = expect_bool(v, "Block 'needs-space'")?;
                }
                Ok(block.into())
            }
            Cmd::Style => unreachable!("Style nodes are extracted by the enclosing node"),
            Cmd::OptionalSequence => {
                if !args.is_empty() {
                    return Err(ParseError::new(
                        "OptionalSequence does not accept positional arguments.",
                    ));
                }
                props.check_allowed(&["style"], "OptionalSequence")?;
                if children.is_empty() {
                    return Err(ParseError::new(
                        "OptionalSequence requires at least one child.",
                    ));
                }
                Ok(OptionalSequence::new(build_children(
                    &children, next_depth,
                )?))
            }
            Cmd::AlternatingSequence => {
                if !args.is_empty() {
                    return Err(ParseError::new(
                        "AlternatingSequence does not accept positional arguments.",
                    ));
                }
                props.check_allowed(&["style"], "AlternatingSequence")?;
                if children.len() != 2 {
                    return Err(ParseError::new(
                        "AlternatingSequence requires exactly two children.",
                    ));
                }
                Ok(AlternatingSequence::new(
                    build_item(children[0], None, next_depth)?,
                    build_item(children[1], None, next_depth)?,
                )
                .into())
            }
            Cmd::HorizontalChoice => {
                if !args.is_empty() {
                    return Err(ParseError::new(
                        "HorizontalChoice does not accept positional arguments.",
                    ));
                }
                props.check_allowed(&["style"], "HorizontalChoice")?;
                if children.is_empty() {
                    return Err(ParseError::new(
                        "HorizontalChoice requires at least one child.",
                    ));
                }
                Ok(HorizontalChoice::new(build_children(
                    &children, next_depth,
                )?))
            }
            Cmd::MultipleChoice => {
                props.check_allowed(&["default", "normal", "type", "style"], "MultipleChoice")?;
                if props.contains("default") && props.contains("normal") {
                    return Err(ParseError::new(
                        "MultipleChoice cannot specify both 'default' and 'normal'.",
                    ));
                }
                if args.len() > 2 {
                    return Err(ParseError::new(
                        "MultipleChoice accepts at most two positional arguments ([default] [type]).",
                    ));
                }
                let mut pos_default: Option<isize> = None;
                let mut pos_type: Option<&str> = None;
                for arg in &args {
                    if let KdlValue::String(s) = arg {
                        if pos_type.is_some() {
                            return Err(ParseError::new(
                                "MultipleChoice received multiple type arguments.",
                            ));
                        }
                        pos_type = Some(s.as_str());
                    } else {
                        if pos_default.is_some() {
                            return Err(ParseError::new(
                                "MultipleChoice received multiple index arguments.",
                            ));
                        }
                        pos_default = Some(expect_int(arg, "MultipleChoice index")?);
                    }
                }
                if pos_default.is_some() && (props.contains("default") || props.contains("normal"))
                {
                    return Err(ParseError::new(
                        "MultipleChoice cannot specify both a positional index and 'default'/'normal'.",
                    ));
                }
                if pos_type.is_some() && props.contains("type") {
                    return Err(ParseError::new(
                        "MultipleChoice cannot specify both a positional type and a 'type' property.",
                    ));
                }
                let default = if let Some(d) = pos_default {
                    d
                } else if let Some(d) = props.get("default") {
                    expect_int(d, "MultipleChoice 'default'")?
                } else if let Some(n) = props.get("normal") {
                    expect_int(n, "MultipleChoice 'normal'")?
                } else {
                    0
                };
                let mc_type_str = if let Some(t) = pos_type {
                    t
                } else if let Some(t) = props.get("type") {
                    expect_str(t, "MultipleChoice 'type'")?
                } else {
                    "any"
                };
                let mc_type = match mc_type_str {
                    "any" => MultipleChoiceType::Any,
                    "all" => MultipleChoiceType::All,
                    other => {
                        return Err(ParseError::new(format!(
                            "MultipleChoice type must be 'any' or 'all', got {other:?}."
                        )));
                    }
                };
                if children.is_empty() {
                    return Err(ParseError::new(
                        "MultipleChoice requires at least one child.",
                    ));
                }
                if default < 0 || (default as usize) >= children.len() {
                    return Err(ParseError::new(format!(
                        "MultipleChoice index {default} is out of range for {} children.",
                        children.len()
                    )));
                }
                Ok(MultipleChoice::new(
                    default as usize,
                    mc_type,
                    build_children(&children, next_depth)?,
                )
                .into())
            }
        }?;
        if let Some(css) = style {
            built.set_style(css);
        }
        Ok(built)
    }

    pub(super) fn parse_kdl_inner(source: &str) -> Result<Diagram, ParseError> {
        check_brace_depth(source)?;
        let doc = KdlDocument::parse_v2(source).map_err(|err| {
            let line = err.diagnostics.first().map(|diag| {
                let offset = diag.span.offset().min(source.len());
                source[..offset].bytes().filter(|&b| b == b'\n').count() + 1
            });
            match line {
                Some(l) => ParseError::with_line(format!("Invalid KDL: {err}"), l),
                None => ParseError::new(format!("Invalid KDL: {err}")),
            }
        })?;

        let nodes = doc.nodes();
        if nodes.is_empty() {
            return Ok(Diagram::new(std::iter::empty::<Node>()));
        }

        if nodes.len() == 1
            && let Some(cmd @ (Cmd::Diagram | Cmd::ComplexDiagram)) =
                lookup_command(nodes[0].name().value())
        {
            return build_diagram_node(&nodes[0], cmd);
        }

        let mut items = Vec::with_capacity(nodes.len());
        let mut styles = Vec::new();
        for node in nodes {
            let cmd = lookup_command(node.name().value());
            if let Some(c @ (Cmd::Diagram | Cmd::ComplexDiagram)) = cmd {
                return Err(ParseError::new(format!(
                    "{} must be the sole top-level node.",
                    c.canonical_name()
                )));
            }
            if cmd == Some(Cmd::Style) {
                styles.push(parse_kdl_style(node)?);
            } else {
                items.push(build_item(node, cmd, 0)?);
            }
        }
        let mut diagram = Diagram::new(items);
        diagram.style = merge_styles(&styles);
        Ok(diagram)
    }
}

/// Parses a KDL 2.0 railroad diagram description.
#[cfg(feature = "kdl")]
pub fn parse_kdl(source: &str) -> Result<Diagram, ParseError> {
    kdl_impl::parse_kdl_inner(source)
}
