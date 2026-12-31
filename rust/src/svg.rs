//! SVG layout calculation and serialization for railroad diagrams.

use std::borrow::Cow;
use std::collections::BTreeMap;
use std::fmt::{self, Write as _};
use std::sync::LazyLock;

use url::Url;

use crate::ast::{Diagram, Node, clamp_block_dim};
use crate::options::{Alignment, DiagramType, MultipleChoiceType, Options, Padding};

/// Default CSS stylesheet for `svg.railroad-diagram` elements.
///
/// [`Diagram::to_standalone`] embeds a scoped form of this stylesheet inside
/// `@scope { ... }` (`:scope` for the root rule and the `svg.railroad-diagram`
/// prefix stripped from descendant rules).
pub const DEFAULT_STYLE: &str = "\
svg.railroad-diagram {
\tbackground-color: hsl(30,20%,95%);
}
svg.railroad-diagram path {
\tstroke-width: 3;
\tstroke: black;
\tfill: rgba(0,0,0,0);
}
svg.railroad-diagram text {
\tfont: bold 14px monospace;
\ttext-anchor: middle;
\twhite-space: pre;
}
svg.railroad-diagram text.diagram-text {
\tfont-size: 12px;
}
svg.railroad-diagram text.diagram-arrow {
\tfont-size: 16px;
}
svg.railroad-diagram text.label {
\ttext-anchor: start;
}
svg.railroad-diagram text.comment {
\tfont: italic 12px monospace;
}
svg.railroad-diagram g.non-terminal text {
\t/*font-style: italic;*/
}
svg.railroad-diagram rect {
\tstroke-width: 3;
\tstroke: black;
\tfill: hsl(120,100%,90%);
}
svg.railroad-diagram rect.group-box {
\tstroke: gray;
\tstroke-dasharray: 10 5;
\tfill: none;
}
svg.railroad-diagram path.diagram-text {
\tstroke-width: 3;
\tstroke: black;
\tfill: white;
\tcursor: help;
}
svg.railroad-diagram g.diagram-text:hover path.diagram-text {
\tfill: #eee;
}
";

static SCOPED_DEFAULT_STYLE: LazyLock<String> = LazyLock::new(|| {
    let scoped = DEFAULT_STYLE
        .replace("svg.railroad-diagram {", ":scope {")
        .replace("svg.railroad-diagram ", "");
    scoped.strip_suffix('\n').unwrap_or(&scoped).to_string()
});

/// Formats a numeric coordinate without trailing `.0` for integers and normalizing `-0.0` to `"0"`.
pub fn format_num(val: f64) -> String {
    if val == 0.0 {
        return "0".to_string();
    }
    if val.is_finite() && val.fract() == 0.0 && val.abs() < 9_007_199_254_740_992.0 {
        return (val as i64).to_string();
    }
    val.to_string()
}

/// Escapes an SVG attribute value (`&`, `<`, `>`, `"`) and replaces XML
/// 1.0-illegal characters with `U+FFFD`.
pub fn escape_attr(val: &str) -> String {
    let mut out = String::with_capacity(val.len());
    write_escaped_attr(val, &mut out).expect("writing to String cannot fail");
    out
}

/// Escapes SVG/HTML text content (`&`, `<`, `>`) and replaces XML 1.0-illegal
/// characters with `U+FFFD`.
pub fn escape_html(val: &str) -> String {
    let mut out = String::with_capacity(val.len());
    write_escaped_html(val, &mut out).expect("writing to String cannot fail");
    out
}

fn is_xml_char(ch: char) -> bool {
    matches!(
        ch,
        '\t' | '\n'
            | '\r'
            | '\u{20}'..='\u{D7FF}'
            | '\u{E000}'..='\u{FFFD}'
            | '\u{10000}'..='\u{10FFFF}'
    )
}

fn sanitize_xml_char(ch: char) -> char {
    if is_xml_char(ch) { ch } else { '\u{FFFD}' }
}

fn write_escaped_attr(val: &str, out: &mut impl fmt::Write) -> fmt::Result {
    for ch in val.chars() {
        match ch {
            '&' => out.write_str("&amp;")?,
            '<' => out.write_str("&lt;")?,
            '>' => out.write_str("&gt;")?,
            '"' => out.write_str("&quot;")?,
            _ => out.write_char(sanitize_xml_char(ch))?,
        }
    }
    Ok(())
}

fn write_escaped_html(val: &str, out: &mut impl fmt::Write) -> fmt::Result {
    for ch in val.chars() {
        match ch {
            '&' => out.write_str("&amp;")?,
            '<' => out.write_str("&lt;")?,
            '>' => out.write_str("&gt;")?,
            _ => out.write_char(sanitize_xml_char(ch))?,
        }
    }
    Ok(())
}

fn write_escaped_style(val: &str, out: &mut impl fmt::Write) -> fmt::Result {
    // CSS-escape `]]>` and `</` so stylesheet text cannot close the CDATA section
    // (XML / HTML5 foreign content) or a `<style>` element (HTML raw-text parsers),
    // and replace XML 1.0-illegal characters with U+FFFD.
    let needs_escape = val.contains("]]>") || val.contains("</");
    let needs_sanitize = !val.chars().all(is_xml_char);
    if !needs_escape && !needs_sanitize {
        return out.write_str(val);
    }
    let escaped = if needs_escape {
        Cow::Owned(val.replace("]]>", r"]]\>").replace("</", r"<\/"))
    } else {
        Cow::Borrowed(val)
    };
    if !needs_sanitize {
        return out.write_str(&escaped);
    }
    for ch in escaped.chars() {
        out.write_char(sanitize_xml_char(ch))?;
    }
    Ok(())
}

static HREF_BASE_A: LazyLock<Url> =
    LazyLock::new(|| Url::parse("https://a.invalid/").expect("valid static base URL"));
static HREF_BASE_B: LazyLock<Url> =
    LazyLock::new(|| Url::parse("http://b.invalid/").expect("valid static base URL"));

fn is_allowed_scheme(scheme: &str, allowed_schemes: &[String]) -> bool {
    matches!(scheme, "http" | "https")
        || allowed_schemes
            .iter()
            .any(|s| s.eq_ignore_ascii_case(scheme))
}

fn is_allowed_href(href: &str, allowed_schemes: &[String]) -> bool {
    let (Ok(a), Ok(b)) = (HREF_BASE_A.join(href), HREF_BASE_B.join(href)) else {
        return false;
    };
    // If the parsed scheme does not depend on the base, href carries an explicit scheme.
    if a.scheme() == b.scheme() {
        return is_allowed_scheme(a.scheme(), allowed_schemes);
    }
    // Otherwise href is scheme-less; allow relative URLs/fragments, but reject
    // protocol-relative URLs (//host, ///host, /\host, etc.) that supply an authority.
    a.origin() == HREF_BASE_A.origin() && b.origin() == HREF_BASE_B.origin()
}

fn escape_url(val: &str) -> String {
    // Strip leading/trailing ASCII whitespace (WHATWG Infra, a subset of what
    // URL parsers already trim, so non-ASCII whitespace like NBSP cannot be
    // stripped to expose a scheme), then percent-encode XML 1.0-illegal
    // characters and remaining XML-normalized whitespace (tab, LF, CR; all of
    // U+0000..U+001F). ASCII spaces and existing percent-escapes stay intact;
    // XML attribute escaping (&, <, >, ") stays in write_escaped_attr().
    let trimmed = val.trim_ascii();
    let mut out = String::with_capacity(trimmed.len());
    for ch in trimmed.chars() {
        match ch {
            '\0'..='\x1f' => {
                let _ = write!(out, "%{:02X}", ch as u32);
            }
            '\u{FFFE}' => out.push_str("%EF%BF%BE"),
            '\u{FFFF}' => out.push_str("%EF%BF%BF"),
            _ => out.push(ch),
        }
    }
    out
}

fn push_leaf_text(g: &mut SvgElement, mut text: SvgElement, href: Option<&str>, opts: &Options) {
    if let Some(href) = href {
        if is_allowed_href(href, &opts.allowed_schemes) {
            let mut a = SvgElement::new("a");
            a.attr("xlink:href", escape_url(href))
                .push(SvgNode::Element(text));
            g.push(SvgNode::Element(a));
            return;
        }
        text.attr("data-bad-url", href);
    }
    g.push(SvgNode::Element(text));
}

fn determine_gaps(outer: f64, inner: f64, align: Alignment) -> (f64, f64) {
    let diff = outer - inner;
    match align {
        Alignment::Left => (0.0, diff),
        Alignment::Right => (diff, 0.0),
        Alignment::Center => (diff / 2.0, diff / 2.0),
    }
}

// ---------------------------------------------------------------------------
// SVG Path builder
// ---------------------------------------------------------------------------

struct PathBuilder {
    d: String,
}

impl PathBuilder {
    fn new(x: f64, y: f64) -> Self {
        Self {
            d: format!("M{} {}", format_num(x), format_num(y)),
        }
    }

    fn m(mut self, x: f64, y: f64) -> Self {
        let _ = write!(self.d, "m{} {}", format_num(x), format_num(y));
        self
    }

    fn l(mut self, x: f64, y: f64) -> Self {
        let _ = write!(self.d, "l{} {}", format_num(x), format_num(y));
        self
    }

    fn h(mut self, val: f64) -> Self {
        let _ = write!(self.d, "h{}", format_num(val));
        self
    }

    fn right(self, val: f64) -> Self {
        self.h(val.max(0.0))
    }

    fn left(self, val: f64) -> Self {
        self.h(-val.max(0.0))
    }

    fn v(mut self, val: f64) -> Self {
        let _ = write!(self.d, "v{}", format_num(val));
        self
    }

    fn down(self, val: f64) -> Self {
        self.v(val.max(0.0))
    }

    fn up(self, val: f64) -> Self {
        self.v(-val.max(0.0))
    }

    fn arc(mut self, sweep: &str, ar: f64) -> Self {
        let mut x = ar;
        let mut y = ar;
        if sweep.starts_with('e') || sweep.ends_with('w') {
            x = -x;
        }
        if sweep.starts_with('s') || sweep.ends_with('n') {
            y = -y;
        }
        let cw = if matches!(sweep, "ne" | "es" | "sw" | "wn") {
            1
        } else {
            0
        };
        let arc_s = format_num(ar);
        let _ = write!(
            self.d,
            "a{arc_s} {arc_s} 0 0 {cw} {} {}",
            format_num(x),
            format_num(y)
        );
        self
    }

    fn arc_8(mut self, start: &str, dir: &str, ar: f64) -> Self {
        let s2 = 1.0 / 2.0_f64.sqrt() * ar;
        let s2inv = ar - s2;
        let sweep = if dir == "cw" { "1" } else { "0" };
        let (ox, oy) = match (start, dir) {
            ("n", "cw") => (s2, s2inv),
            ("ne", "cw") => (s2inv, s2),
            ("e", "cw") => (-s2inv, s2),
            ("se", "cw") => (-s2, s2inv),
            ("s", "cw") => (-s2, -s2inv),
            ("sw", "cw") => (-s2inv, -s2),
            ("w", "cw") => (s2inv, -s2),
            ("nw", "cw") => (s2, -s2inv),
            ("n", "ccw") => (-s2, s2inv),
            ("nw", "ccw") => (-s2inv, s2),
            ("w", "ccw") => (s2inv, s2),
            ("sw", "ccw") => (s2, s2inv),
            ("s", "ccw") => (s2, -s2inv),
            ("se", "ccw") => (s2inv, -s2),
            ("e", "ccw") => (-s2inv, -s2),
            ("ne", "ccw") => (-s2, -s2inv),
            _ => unreachable!("invalid arc_8 direction: {start}{dir}"),
        };
        let arc_s = format_num(ar);
        let _ = write!(
            self.d,
            "a {arc_s} {arc_s} 0 0 {sweep} {} {}",
            format_num(ox),
            format_num(oy)
        );
        self
    }

    fn into_element(self) -> SvgNode {
        let mut el = SvgElement::new("path");
        el.attr("d", self.d);
        SvgNode::Element(el)
    }
}

// ---------------------------------------------------------------------------
// SVG DOM representation
// ---------------------------------------------------------------------------

enum SvgNode {
    Element(SvgElement),
    Text(String),
    Style(String),
}

struct SvgElement {
    name: &'static str,
    attrs: BTreeMap<&'static str, String>,
    children: Vec<SvgNode>,
}

impl SvgElement {
    fn new(name: &'static str) -> Self {
        Self {
            name,
            attrs: BTreeMap::new(),
            children: Vec::new(),
        }
    }

    fn attr(&mut self, name: &'static str, val: impl Into<String>) -> &mut Self {
        self.attrs.insert(name, val.into());
        self
    }

    fn attr_num(&mut self, name: &'static str, val: f64) -> &mut Self {
        self.attrs.insert(name, format_num(val));
        self
    }

    fn push(&mut self, child: SvgNode) -> &mut Self {
        self.children.push(child);
        self
    }

    fn push_text(&mut self, text: &str) -> &mut Self {
        if !text.is_empty() {
            self.children.push(SvgNode::Text(text.to_string()));
        }
        self
    }

    fn write_svg(&self, out: &mut impl fmt::Write) -> fmt::Result {
        out.write_char('<')?;
        out.write_str(self.name)?;
        for (name, value) in &self.attrs {
            out.write_char(' ')?;
            out.write_str(name)?;
            out.write_str("=\"")?;
            write_escaped_attr(value, out)?;
            out.write_char('"')?;
        }
        if self.children.is_empty() {
            return out.write_str(" />\n");
        }
        out.write_char('>')?;
        if matches!(self.name, "g" | "svg") {
            out.write_char('\n')?;
        }
        for child in &self.children {
            match child {
                SvgNode::Element(el) => el.write_svg(out)?,
                SvgNode::Text(text) => write_escaped_html(text, out)?,
                SvgNode::Style(css) => {
                    out.write_str("<style>/* <![CDATA[ */\n@scope {\n")?;
                    write_escaped_style(css, out)?;
                    out.write_str("\n}\n/* ]]> */\n</style>\n")?;
                }
            }
        }
        writeln!(out, "</{}>", self.name)
    }
}

// ---------------------------------------------------------------------------
// Layout phase
// ---------------------------------------------------------------------------

struct LayoutNode<'a> {
    node: &'a Node,
    width: f64,
    height: f64,
    up: f64,
    down: f64,
    needs_space: bool,
    detail: LayoutDetail<'a>,
}

enum LayoutDetail<'a> {
    Leaf,
    Sequence {
        items: Vec<LayoutNode<'a>>,
    },
    Stack {
        items: Vec<LayoutNode<'a>>,
    },
    OptionalSequence {
        items: Vec<LayoutNode<'a>>,
    },
    AlternatingSequence {
        first: Box<LayoutNode<'a>>,
        second: Box<LayoutNode<'a>>,
    },
    Choice {
        default: usize,
        items: Vec<LayoutNode<'a>>,
        separators: Vec<f64>,
    },
    MultipleChoice {
        default: usize,
        kind: MultipleChoiceType,
        inner_width: f64,
        items: Vec<LayoutNode<'a>>,
    },
    HorizontalChoice {
        items: Vec<LayoutNode<'a>>,
        upper_track: f64,
        lower_track: f64,
    },
    OneOrMore {
        item: Box<LayoutNode<'a>>,
        repeat: Box<LayoutNode<'a>>,
    },
    Group {
        item: Box<LayoutNode<'a>>,
        label: Option<Box<LayoutNode<'a>>>,
        box_up: f64,
    },
}

fn horizontal_choice_item_widths(items: &[LayoutNode<'_>], ar: f64) -> Vec<f64> {
    // The upper track's entry and lower track's exit each span 2*ar horizontally,
    // while the outer baseline tracks are only ar (plus ar after a tall last item),
    // so the first and flat last items must be at least ar wide to avoid backtracking.
    let last = items.len() - 1;
    items
        .iter()
        .enumerate()
        .map(|(i, item)| {
            let w = item.width + if item.needs_space { 20.0 } else { 0.0 };
            if i == 0 || (i == last && item.height <= 0.0) {
                w.max(ar)
            } else {
                w
            }
        })
        .collect()
}

impl<'a> LayoutNode<'a> {
    fn compute(node: &'a Node, opts: &Options) -> Self {
        let ar = opts.ar;
        let vs = opts.vs;
        match node {
            Node::Terminal(t) => Self {
                node,
                width: t.text.chars().count() as f64 * opts.char_width + 20.0,
                height: 0.0,
                up: 11.0,
                down: 11.0,
                needs_space: true,
                detail: LayoutDetail::Leaf,
            },
            Node::NonTerminal(nt) => Self {
                node,
                width: nt.text.chars().count() as f64 * opts.char_width + 20.0,
                height: 0.0,
                up: 11.0,
                down: 11.0,
                needs_space: true,
                detail: LayoutDetail::Leaf,
            },
            Node::Comment(c) => Self {
                node,
                width: c.text.chars().count() as f64 * opts.comment_char_width + 10.0,
                height: 0.0,
                up: 8.0,
                down: 8.0,
                needs_space: true,
                detail: LayoutDetail::Leaf,
            },
            Node::Skip => Self {
                node,
                width: 0.0,
                height: 0.0,
                up: 0.0,
                down: 0.0,
                needs_space: false,
                detail: LayoutDetail::Leaf,
            },
            Node::Block(b) => Self {
                node,
                width: clamp_block_dim(b.width),
                height: clamp_block_dim(b.height),
                up: clamp_block_dim(b.up),
                down: clamp_block_dim(b.down),
                needs_space: b.needs_space,
                detail: LayoutDetail::Leaf,
            },
            Node::Start(s) => {
                let width = match &s.label {
                    Some(lbl) if !lbl.is_empty() => {
                        20.0_f64.max(lbl.chars().count() as f64 * opts.char_width + 10.0)
                    }
                    _ => 20.0,
                };
                Self {
                    node,
                    width,
                    height: 0.0,
                    up: 10.0,
                    down: 10.0,
                    needs_space: false,
                    detail: LayoutDetail::Leaf,
                }
            }
            Node::End(_) => Self {
                node,
                width: 20.0,
                height: 0.0,
                up: 10.0,
                down: 10.0,
                needs_space: false,
                detail: LayoutDetail::Leaf,
            },
            Node::Sequence(seq) => {
                let items: Vec<LayoutNode<'a>> = seq
                    .items()
                    .iter()
                    .map(|i| LayoutNode::compute(i, opts))
                    .collect();
                let mut width = 0.0;
                let mut up: f64 = 0.0;
                let mut height = 0.0;
                let mut down: f64 = 0.0;
                for item in &items {
                    width += item.width + if item.needs_space { 20.0 } else { 0.0 };
                    up = up.max(item.up - height);
                    height += item.height;
                    down = (down - item.height).max(item.down);
                }
                if let Some(first) = items.first()
                    && first.needs_space
                {
                    width -= 10.0;
                }
                if let Some(last) = items.last()
                    && last.needs_space
                {
                    width -= 10.0;
                }
                Self {
                    node,
                    width,
                    height,
                    up,
                    down,
                    needs_space: true,
                    detail: LayoutDetail::Sequence { items },
                }
            }
            Node::Stack(st) => {
                let items: Vec<LayoutNode<'a>> = st
                    .items()
                    .iter()
                    .map(|i| LayoutNode::compute(i, opts))
                    .collect();
                let mut width = items
                    .iter()
                    .map(|item| item.width + if item.needs_space { 20.0 } else { 0.0 })
                    .fold(f64::NEG_INFINITY, f64::max);
                if items.len() > 1 {
                    width += ar * 2.0;
                }
                let up = items[0].up;
                let down = items[items.len() - 1].down;
                let mut height = 0.0;
                let last = items.len() - 1;
                for (i, item) in items.iter().enumerate() {
                    height += item.height;
                    if i > 0 {
                        height += (ar * 2.0).max(item.up + vs);
                    }
                    if i < last {
                        height += (ar * 2.0).max(item.down + vs);
                    }
                }
                Self {
                    node,
                    width,
                    height,
                    up,
                    down,
                    needs_space: true,
                    detail: LayoutDetail::Stack { items },
                }
            }
            Node::OptionalSequence(os) => {
                let items: Vec<LayoutNode<'a>> = os
                    .items()
                    .iter()
                    .map(|i| LayoutNode::compute(i, opts))
                    .collect();
                let mut width = 0.0;
                let mut up: f64 = 0.0;
                let height: f64 = items.iter().map(|i| i.height).sum();
                let mut down = items[0].down;
                let mut height_so_far = 0.0;
                for (i, item) in items.iter().enumerate() {
                    up = up.max((ar * 2.0).max(item.up + vs) - height_so_far);
                    height_so_far += item.height;
                    if i > 0 {
                        down = (height + down).max(height_so_far + (ar * 2.0).max(item.down + vs))
                            - height;
                    }
                    let item_width = item.width + if item.needs_space { 10.0 } else { 0.0 };
                    if i == 0 {
                        width += ar + item_width.max(ar);
                    } else {
                        width += ar * 2.0 + item_width.max(ar) + ar;
                    }
                }
                Self {
                    node,
                    width,
                    height,
                    up,
                    down,
                    needs_space: false,
                    detail: LayoutDetail::OptionalSequence { items },
                }
            }
            Node::AlternatingSequence(alt) => {
                let first = LayoutNode::compute(&alt.first, opts);
                let second = LayoutNode::compute(&alt.second, opts);
                let arc_x = 1.0 / 2.0_f64.sqrt() * ar * 2.0;
                let arc_y = (1.0 - 1.0 / 2.0_f64.sqrt()) * ar * 2.0;
                let cross_y = ar.max(vs);
                let cross_x = (cross_y - arc_y) + arc_x;

                let first_out = (ar + ar)
                    .max(cross_y / 2.0 + ar + ar)
                    .max(cross_y / 2.0 + vs + first.down);
                let up = first_out + first.height + first.up;

                let second_in = (ar + ar)
                    .max(cross_y / 2.0 + ar + ar)
                    .max(cross_y / 2.0 + vs + second.up);
                let down = second_in + second.height + second.down;

                let first_width = (if first.needs_space { 20.0 } else { 0.0 }) + first.width;
                let second_width = (if second.needs_space { 20.0 } else { 0.0 }) + second.width;
                let width = 2.0 * ar + first_width.max(cross_x).max(second_width) + 2.0 * ar;

                Self {
                    node,
                    width,
                    height: 0.0,
                    up,
                    down,
                    needs_space: false,
                    detail: LayoutDetail::AlternatingSequence {
                        first: Box::new(first),
                        second: Box::new(second),
                    },
                }
            }
            Node::Choice(ch) => {
                let default = ch.default_index();
                let items: Vec<LayoutNode<'a>> = ch
                    .items()
                    .iter()
                    .map(|i| LayoutNode::compute(i, opts))
                    .collect();
                let max_width = items
                    .iter()
                    .map(|i| i.width)
                    .fold(f64::NEG_INFINITY, f64::max);
                let width = ar * 4.0 + max_width;
                let mut separators = vec![vs; items.len().saturating_sub(1)];

                let mut up = 0.0;
                for i in (0..default).rev() {
                    let arcs = if i == default - 1 { ar * 2.0 } else { ar };
                    let item = &items[i];
                    let lower_item = &items[i + 1];
                    let entry_delta = lower_item.up + vs + item.down + item.height;
                    let exit_delta = lower_item.height + lower_item.up + vs + item.down;
                    let mut separator = vs;
                    if exit_delta < arcs || entry_delta < arcs {
                        separator += (arcs - entry_delta).max(arcs - exit_delta);
                    }
                    separators[i] = separator;
                    up += lower_item.up + separator + item.down + item.height;
                }
                up += items[0].up;

                let height = items[default].height;

                let mut down = 0.0;
                for i in (default + 1)..items.len() {
                    let arcs = if i == default + 1 { ar * 2.0 } else { ar };
                    let item = &items[i];
                    let upper_item = &items[i - 1];
                    let entry_delta = upper_item.height + upper_item.down + vs + item.up;
                    let exit_delta = upper_item.down + vs + item.up + item.height;
                    let mut separator = vs;
                    if entry_delta < arcs || exit_delta < arcs {
                        separator += (arcs - entry_delta).max(arcs - exit_delta);
                    }
                    separators[i - 1] = separator;
                    down += upper_item.down + separator + item.up + item.height;
                }
                down += items[items.len() - 1].down;

                Self {
                    node,
                    width,
                    height,
                    up,
                    down,
                    needs_space: false,
                    detail: LayoutDetail::Choice {
                        default,
                        items,
                        separators,
                    },
                }
            }
            Node::MultipleChoice(mc) => {
                let default = mc.default_index();
                let items: Vec<LayoutNode<'a>> = mc
                    .items()
                    .iter()
                    .map(|i| LayoutNode::compute(i, opts))
                    .collect();
                let inner_width = items
                    .iter()
                    .map(|i| i.width)
                    .fold(f64::NEG_INFINITY, f64::max);
                let width = 30.0 + ar + inner_width + ar + 20.0;
                let mut up = items[0].up;
                let mut down = items[items.len() - 1].down;
                let height = items[default].height;
                for (i, item) in items.iter().enumerate() {
                    let minimum = if i + 1 == default || i == default + 1 {
                        10.0 + ar
                    } else {
                        ar
                    };
                    if i < default {
                        up += minimum.max(item.height + item.down + vs + items[i + 1].up);
                    } else if i > default {
                        down += minimum.max(item.up + vs + items[i - 1].down + items[i - 1].height);
                    }
                }
                down -= items[default].height;

                Self {
                    node,
                    width,
                    height,
                    up,
                    down,
                    needs_space: true,
                    detail: LayoutDetail::MultipleChoice {
                        default,
                        kind: mc.kind(),
                        inner_width,
                        items,
                    },
                }
            }
            Node::HorizontalChoice(hc) => {
                let items: Vec<LayoutNode<'a>> = hc
                    .items()
                    .iter()
                    .map(|i| LayoutNode::compute(i, opts))
                    .collect();
                let all_but_last = &items[..items.len() - 1];
                let middles = &items[1..items.len() - 1];
                let first = &items[0];
                let last = &items[items.len() - 1];

                let items_sum: f64 = horizontal_choice_item_widths(&items, ar).into_iter().sum();
                let width = ar
                    + ar * 2.0 * (items.len() - 1) as f64
                    + items_sum
                    + if last.height > 0.0 { ar } else { 0.0 }
                    + ar;
                let height = 0.0;

                let max_up_all_but_last = all_but_last
                    .iter()
                    .map(|x| x.up)
                    .fold(f64::NEG_INFINITY, f64::max);
                let upper_track = (ar * 2.0).max(vs).max(max_up_all_but_last + vs);
                let up = upper_track.max(last.up);

                let middle_max = if middles.is_empty() {
                    0.0
                } else {
                    middles
                        .iter()
                        .map(|x| x.height + (x.down + vs).max(ar * 2.0))
                        .fold(f64::NEG_INFINITY, f64::max)
                };
                let mut lower_track = (ar * 2.0)
                    .max(vs)
                    .max(middle_max)
                    .max(last.height + last.down + vs);
                if first.height < lower_track {
                    lower_track = lower_track.max(first.height + ar * 2.0);
                }
                let down = lower_track.max(first.height + first.down);

                Self {
                    node,
                    width,
                    height,
                    up,
                    down,
                    needs_space: false,
                    detail: LayoutDetail::HorizontalChoice {
                        items,
                        upper_track,
                        lower_track,
                    },
                }
            }
            Node::OneOrMore(oom) => {
                let item = LayoutNode::compute(&oom.item, opts);
                let repeat = LayoutNode::compute(&oom.repeat, opts);
                let width = item.width.max(repeat.width) + ar * 2.0;
                let height = item.height;
                let up = item.up;
                let down = (ar * 2.0).max(item.down + vs + repeat.up + repeat.height + repeat.down);
                Self {
                    node,
                    width,
                    height,
                    up,
                    down,
                    needs_space: true,
                    detail: LayoutDetail::OneOrMore {
                        item: Box::new(item),
                        repeat: Box::new(repeat),
                    },
                }
            }
            Node::Group(g) => {
                let item = LayoutNode::compute(&g.item, opts);
                let label = g.label.as_deref().map(|l| LayoutNode::compute(l, opts));
                let width = (item.width + if item.needs_space { 20.0 } else { 0.0 })
                    .max(label.as_ref().map_or(0.0, |l| l.width))
                    .max(ar * 2.0);
                let height = item.height;
                let box_up = (item.up + vs).max(ar);
                let mut up = box_up;
                if let Some(lbl) = &label {
                    up += lbl.up + lbl.height + lbl.down;
                }
                let down = (item.down + vs).max(ar);
                Self {
                    node,
                    width,
                    height,
                    up,
                    down,
                    needs_space: true,
                    detail: LayoutDetail::Group {
                        item: Box::new(item),
                        label: label.map(Box::new),
                        box_up,
                    },
                }
            }
        }
    }

    fn debug_type_name(&self) -> &'static str {
        match self.node {
            Node::Terminal(_) => "terminal",
            Node::NonTerminal(_) => "nonterminal",
            Node::Comment(_) => "comment",
            Node::Skip => "skip",
            Node::Block(_) => "block",
            Node::Start(_) => "start",
            Node::End(_) => "end",
            Node::Sequence(_) => "sequence",
            Node::Stack(_) => "stack",
            Node::OptionalSequence(_) => "optseq",
            Node::AlternatingSequence(_) => "altseq",
            Node::Choice(_) => "choice",
            Node::MultipleChoice(_) => "multiplechoice",
            Node::HorizontalChoice(_) => "horizontalchoice",
            Node::OneOrMore(_) => "oneormore",
            Node::Group(_) => "group",
        }
    }

    fn add_debug(&self, el: &mut SvgElement, opts: &Options) {
        if !opts.debug {
            return;
        }
        el.attr(
            "data-updown",
            format!(
                "{} {} {}",
                format_num(self.up),
                format_num(self.height),
                format_num(self.down)
            ),
        );
        el.attr("data-type", self.debug_type_name());
    }

    fn layout(&self, mut x: f64, mut y: f64, width: f64, opts: &Options) -> SvgNode {
        let ar = opts.ar;
        let vs = opts.vs;
        let align = opts.internal_alignment;

        let mut out = match (self.node, &self.detail) {
            (Node::Terminal(t), _) => {
                let mut g = SvgElement::new("g");
                let class = if t.class.is_empty() {
                    "terminal".to_string()
                } else {
                    format!("terminal {}", t.class)
                };
                g.attr("class", class);
                self.add_debug(&mut g, opts);

                let (left_gap, right_gap) = determine_gaps(width, self.width, align);
                g.push(PathBuilder::new(x, y).h(left_gap).into_element());
                g.push(
                    PathBuilder::new(x + left_gap + self.width, y)
                        .h(right_gap)
                        .into_element(),
                );

                let mut rect = SvgElement::new("rect");
                rect.attr_num("x", x + left_gap)
                    .attr_num("y", y - 11.0)
                    .attr_num("width", self.width)
                    .attr_num("height", self.up + self.down)
                    .attr("rx", "10")
                    .attr("ry", "10");
                g.push(SvgNode::Element(rect));

                let mut text = SvgElement::new("text");
                text.attr_num("x", x + left_gap + self.width / 2.0)
                    .attr_num("y", y + 4.0)
                    .push_text(&t.text);

                push_leaf_text(&mut g, text, t.href.as_deref(), opts);

                if let Some(title) = &t.title {
                    let mut title_el = SvgElement::new("title");
                    title_el.push_text(title);
                    g.push(SvgNode::Element(title_el));
                }
                SvgNode::Element(g)
            }

            (Node::NonTerminal(nt), _) => {
                let mut g = SvgElement::new("g");
                let class = if nt.class.is_empty() {
                    "non-terminal".to_string()
                } else {
                    format!("non-terminal {}", nt.class)
                };
                g.attr("class", class);
                self.add_debug(&mut g, opts);

                let (left_gap, right_gap) = determine_gaps(width, self.width, align);
                g.push(PathBuilder::new(x, y).h(left_gap).into_element());
                g.push(
                    PathBuilder::new(x + left_gap + self.width, y)
                        .h(right_gap)
                        .into_element(),
                );

                let mut rect = SvgElement::new("rect");
                rect.attr_num("x", x + left_gap)
                    .attr_num("y", y - 11.0)
                    .attr_num("width", self.width)
                    .attr_num("height", self.up + self.down);
                g.push(SvgNode::Element(rect));

                let mut text = SvgElement::new("text");
                text.attr_num("x", x + left_gap + self.width / 2.0)
                    .attr_num("y", y + 4.0)
                    .push_text(&nt.text);

                push_leaf_text(&mut g, text, nt.href.as_deref(), opts);

                if let Some(title) = &nt.title {
                    let mut title_el = SvgElement::new("title");
                    title_el.push_text(title);
                    g.push(SvgNode::Element(title_el));
                }
                SvgNode::Element(g)
            }

            (Node::Comment(c), _) => {
                let mut g = SvgElement::new("g");
                let class = if c.class.is_empty() {
                    "comment".to_string()
                } else {
                    format!("comment {}", c.class)
                };
                g.attr("class", class);
                self.add_debug(&mut g, opts);

                let (left_gap, right_gap) = determine_gaps(width, self.width, align);
                g.push(PathBuilder::new(x, y).h(left_gap).into_element());
                g.push(
                    PathBuilder::new(x + left_gap + self.width, y)
                        .h(right_gap)
                        .into_element(),
                );

                let mut text = SvgElement::new("text");
                text.attr_num("x", x + left_gap + self.width / 2.0)
                    .attr_num("y", y + 5.0)
                    .attr("class", "comment")
                    .push_text(&c.text);

                push_leaf_text(&mut g, text, c.href.as_deref(), opts);

                if let Some(title) = &c.title {
                    let mut title_el = SvgElement::new("title");
                    title_el.push_text(title);
                    g.push(SvgNode::Element(title_el));
                }
                SvgNode::Element(g)
            }

            (Node::Skip, _) => {
                let mut g = SvgElement::new("g");
                g.attr("class", "skip");
                self.add_debug(&mut g, opts);
                g.push(PathBuilder::new(x, y).right(width).into_element());
                SvgNode::Element(g)
            }

            (Node::Block(_), _) => {
                let mut g = SvgElement::new("g");
                g.attr("class", "block");
                self.add_debug(&mut g, opts);
                let (left_gap, right_gap) = determine_gaps(width, self.width, align);
                g.push(PathBuilder::new(x, y).h(left_gap).into_element());
                g.push(
                    PathBuilder::new(x + left_gap + self.width, y)
                        .h(right_gap)
                        .into_element(),
                );
                x += left_gap;

                let mut rect = SvgElement::new("rect");
                rect.attr_num("x", x)
                    .attr_num("y", y - self.up)
                    .attr_num("width", self.width)
                    .attr_num("height", self.up + self.height + self.down);
                g.push(SvgNode::Element(rect));
                SvgNode::Element(g)
            }

            (Node::Start(s), _) => {
                let mut g = SvgElement::new("g");
                g.attr("class", "start");
                self.add_debug(&mut g, opts);
                let path = PathBuilder::new(x, y - 10.0);
                let path = match s.diagram_type {
                    DiagramType::Complex => path.down(20.0).m(0.0, -10.0).right(self.width),
                    DiagramType::Simple => path
                        .down(20.0)
                        .m(10.0, -20.0)
                        .down(20.0)
                        .m(-10.0, -10.0)
                        .right(self.width),
                };
                g.push(path.into_element());
                if let Some(label) = &s.label
                    && !label.is_empty()
                {
                    let mut text = SvgElement::new("text");
                    text.attr_num("x", x)
                        .attr_num("y", y - 15.0)
                        .attr("style", "text-anchor:start")
                        .push_text(label);
                    g.push(SvgNode::Element(text));
                }
                SvgNode::Element(g)
            }

            (Node::End(e), _) => {
                let mut g = SvgElement::new("g");
                g.attr("class", "end");
                self.add_debug(&mut g, opts);
                let d = match e.diagram_type {
                    DiagramType::Simple => format!(
                        "M {} {} h 20 m -10 -10 v 20 m 10 -20 v 20",
                        format_num(x),
                        format_num(y)
                    ),
                    DiagramType::Complex => {
                        format!("M {} {} h 20 m 0 -10 v 20", format_num(x), format_num(y))
                    }
                };
                let mut path = SvgElement::new("path");
                path.attr("d", d);
                g.push(SvgNode::Element(path));
                SvgNode::Element(g)
            }

            (Node::Sequence(_), LayoutDetail::Sequence { items }) => {
                let mut g = SvgElement::new("g");
                g.attr("class", "sequence");
                self.add_debug(&mut g, opts);
                let (left_gap, right_gap) = determine_gaps(width, self.width, align);
                g.push(PathBuilder::new(x, y).h(left_gap).into_element());
                g.push(
                    PathBuilder::new(x + left_gap + self.width, y + self.height)
                        .h(right_gap)
                        .into_element(),
                );
                x += left_gap;
                let last = items.len().saturating_sub(1);
                for (i, item) in items.iter().enumerate() {
                    if item.needs_space && i > 0 {
                        g.push(PathBuilder::new(x, y).h(10.0).into_element());
                        x += 10.0;
                    }
                    g.push(item.layout(x, y, item.width, opts));
                    x += item.width;
                    y += item.height;
                    if item.needs_space && i < last {
                        g.push(PathBuilder::new(x, y).h(10.0).into_element());
                        x += 10.0;
                    }
                }
                SvgNode::Element(g)
            }

            (Node::Stack(_), LayoutDetail::Stack { items }) => {
                let mut g = SvgElement::new("g");
                g.attr("class", "stack");
                self.add_debug(&mut g, opts);
                let (left_gap, right_gap) = determine_gaps(width, self.width, align);
                g.push(PathBuilder::new(x, y).h(left_gap).into_element());
                x += left_gap;
                let x_initial = x;
                let inner_width = if items.len() > 1 {
                    g.push(PathBuilder::new(x, y).h(ar).into_element());
                    x += ar;
                    self.width - ar * 2.0
                } else {
                    self.width
                };
                for (i, item) in items.iter().enumerate() {
                    g.push(item.layout(x, y, inner_width, opts));
                    x += inner_width;
                    y += item.height;
                    if i != items.len() - 1 {
                        g.push(
                            PathBuilder::new(x, y)
                                .arc("ne", ar)
                                .down((item.down + vs - ar * 2.0).max(0.0))
                                .arc("es", ar)
                                .left(inner_width)
                                .arc("nw", ar)
                                .down((items[i + 1].up + vs - ar * 2.0).max(0.0))
                                .arc("ws", ar)
                                .into_element(),
                        );
                        y += (item.down + vs).max(ar * 2.0) + (items[i + 1].up + vs).max(ar * 2.0);
                        x = x_initial + ar;
                    }
                }
                if items.len() > 1 {
                    g.push(PathBuilder::new(x, y).h(ar).into_element());
                    x += ar;
                }
                g.push(PathBuilder::new(x, y).h(right_gap).into_element());
                SvgNode::Element(g)
            }

            (Node::OptionalSequence(_), LayoutDetail::OptionalSequence { items }) => {
                let mut g = SvgElement::new("g");
                g.attr("class", "optional-sequence");
                self.add_debug(&mut g, opts);
                let (left_gap, right_gap) = determine_gaps(width, self.width, align);
                g.push(PathBuilder::new(x, y).right(left_gap).into_element());
                g.push(
                    PathBuilder::new(x + left_gap + self.width, y + self.height)
                        .right(right_gap)
                        .into_element(),
                );
                x += left_gap;
                let upper_line_y = y - self.up;
                let last = items.len() - 1;
                for (i, item) in items.iter().enumerate() {
                    let item_space = if item.needs_space { 10.0 } else { 0.0 };
                    let item_width = item.width + item_space;
                    if i == 0 {
                        // Upper skip
                        g.push(
                            PathBuilder::new(x, y)
                                .arc("se", ar)
                                .up(y - upper_line_y - ar * 2.0)
                                .arc("wn", ar)
                                .right(item_width - ar)
                                .arc("ne", ar)
                                .down(y + item.height - upper_line_y - ar * 2.0)
                                .arc("ws", ar)
                                .into_element(),
                        );
                        // Straight line
                        g.push(PathBuilder::new(x, y).right(item_space + ar).into_element());
                        g.push(item.layout(x + item_space + ar, y, item.width, opts));
                        x += item_width + ar;
                        y += item.height;
                    } else if i < last {
                        // Upper skip
                        g.push(
                            PathBuilder::new(x, upper_line_y)
                                .right(ar * 2.0 + item_width.max(ar) + ar)
                                .arc("ne", ar)
                                .down(y - upper_line_y + item.height - ar * 2.0)
                                .arc("ws", ar)
                                .into_element(),
                        );
                        // Straight line
                        g.push(PathBuilder::new(x, y).right(ar * 2.0).into_element());
                        g.push(item.layout(x + ar * 2.0, y, item.width, opts));
                        g.push(
                            PathBuilder::new(x + item.width + ar * 2.0, y + item.height)
                                .right(item_space + ar)
                                .into_element(),
                        );
                        // Lower skip
                        g.push(
                            PathBuilder::new(x, y)
                                .arc("ne", ar)
                                .down(item.height + (item.down + vs).max(ar * 2.0) - ar * 2.0)
                                .arc("ws", ar)
                                .right(item_width - ar)
                                .arc("se", ar)
                                .up(item.down + vs - ar * 2.0)
                                .arc("wn", ar)
                                .into_element(),
                        );
                        x += ar * 2.0 + item_width.max(ar) + ar;
                        y += item.height;
                    } else {
                        // Straight line
                        g.push(PathBuilder::new(x, y).right(ar * 2.0).into_element());
                        g.push(item.layout(x + ar * 2.0, y, item.width, opts));
                        g.push(
                            PathBuilder::new(x + ar * 2.0 + item.width, y + item.height)
                                .right(item_space + ar)
                                .into_element(),
                        );
                        // Lower skip
                        g.push(
                            PathBuilder::new(x, y)
                                .arc("ne", ar)
                                .down(item.height + (item.down + vs).max(ar * 2.0) - ar * 2.0)
                                .arc("ws", ar)
                                .right(item_width - ar)
                                .arc("se", ar)
                                .up(item.down + vs - ar * 2.0)
                                .arc("wn", ar)
                                .into_element(),
                        );
                    }
                }
                SvgNode::Element(g)
            }

            (Node::AlternatingSequence(_), LayoutDetail::AlternatingSequence { first, second }) => {
                let mut g = SvgElement::new("g");
                g.attr("class", "alternating-sequence");
                self.add_debug(&mut g, opts);
                let (left_gap, right_gap) = determine_gaps(width, self.width, align);
                g.push(PathBuilder::new(x, y).right(left_gap).into_element());
                x += left_gap;
                g.push(
                    PathBuilder::new(x + self.width, y)
                        .right(right_gap)
                        .into_element(),
                );

                // Top
                let first_in = self.up - first.up;
                let first_out = self.up - first.up - first.height;
                g.push(
                    PathBuilder::new(x, y)
                        .arc("se", ar)
                        .up(first_in - 2.0 * ar)
                        .arc("wn", ar)
                        .into_element(),
                );
                g.push(first.layout(x + 2.0 * ar, y - first_in, self.width - 4.0 * ar, opts));
                g.push(
                    PathBuilder::new(x + self.width - 2.0 * ar, y - first_out)
                        .arc("ne", ar)
                        .down(first_out - 2.0 * ar)
                        .arc("ws", ar)
                        .into_element(),
                );

                // Bottom
                let second_in = self.down - second.down - second.height;
                let second_out = self.down - second.down;
                g.push(
                    PathBuilder::new(x, y)
                        .arc("ne", ar)
                        .down(second_in - 2.0 * ar)
                        .arc("ws", ar)
                        .into_element(),
                );
                g.push(second.layout(x + 2.0 * ar, y + second_in, self.width - 4.0 * ar, opts));
                g.push(
                    PathBuilder::new(x + self.width - 2.0 * ar, y + second_out)
                        .arc("se", ar)
                        .up(second_out - 2.0 * ar)
                        .arc("wn", ar)
                        .into_element(),
                );

                // Crossover
                let arc_x = 1.0 / 2.0_f64.sqrt() * ar * 2.0;
                let arc_y = (1.0 - 1.0 / 2.0_f64.sqrt()) * ar * 2.0;
                let cross_y = ar.max(vs);
                let cross_x = (cross_y - arc_y) + arc_x;
                let cross_bar = (self.width - 4.0 * ar - cross_x) / 2.0;
                g.push(
                    PathBuilder::new(x + ar, y - cross_y / 2.0 - ar)
                        .arc("ws", ar)
                        .right(cross_bar)
                        .arc_8("n", "cw", ar)
                        .l(cross_x - arc_x, cross_y - arc_y)
                        .arc_8("sw", "ccw", ar)
                        .right(cross_bar)
                        .arc("ne", ar)
                        .into_element(),
                );
                g.push(
                    PathBuilder::new(x + ar, y + cross_y / 2.0 + ar)
                        .arc("wn", ar)
                        .right(cross_bar)
                        .arc_8("s", "ccw", ar)
                        .l(cross_x - arc_x, -(cross_y - arc_y))
                        .arc_8("nw", "cw", ar)
                        .right(cross_bar)
                        .arc("se", ar)
                        .into_element(),
                );

                SvgNode::Element(g)
            }

            (
                Node::Choice(_),
                LayoutDetail::Choice {
                    default,
                    items,
                    separators,
                },
            ) => {
                let mut g = SvgElement::new("g");
                g.attr("class", "choice");
                self.add_debug(&mut g, opts);
                let (left_gap, right_gap) = determine_gaps(width, self.width, align);
                g.push(PathBuilder::new(x, y).h(left_gap).into_element());
                g.push(
                    PathBuilder::new(x + left_gap + self.width, y + self.height)
                        .h(right_gap)
                        .into_element(),
                );
                x += left_gap;

                let inner_width = self.width - ar * 4.0;
                let default_item = &items[*default];

                // Above
                let mut distance_from_y = 0.0;
                for i in (0..*default).rev() {
                    let item = &items[i];
                    let lower_item = &items[i + 1];
                    distance_from_y += lower_item.up + separators[i] + item.down + item.height;
                    g.push(
                        PathBuilder::new(x, y)
                            .arc("se", ar)
                            .up(distance_from_y - ar * 2.0)
                            .arc("wn", ar)
                            .into_element(),
                    );
                    g.push(item.layout(x + ar * 2.0, y - distance_from_y, inner_width, opts));
                    g.push(
                        PathBuilder::new(
                            x + ar * 2.0 + inner_width,
                            y - distance_from_y + item.height,
                        )
                        .arc("ne", ar)
                        .down(distance_from_y - item.height + default_item.height - ar * 2.0)
                        .arc("ws", ar)
                        .into_element(),
                    );
                }

                // Straight-line path
                g.push(PathBuilder::new(x, y).right(ar * 2.0).into_element());
                g.push(default_item.layout(x + ar * 2.0, y, inner_width, opts));
                g.push(
                    PathBuilder::new(x + ar * 2.0 + inner_width, y + self.height)
                        .right(ar * 2.0)
                        .into_element(),
                );

                // Below
                distance_from_y = 0.0;
                for i in (*default + 1)..items.len() {
                    let item = &items[i];
                    let upper_item = &items[i - 1];
                    distance_from_y +=
                        upper_item.height + upper_item.down + separators[i - 1] + item.up;
                    g.push(
                        PathBuilder::new(x, y)
                            .arc("ne", ar)
                            .down(distance_from_y - ar * 2.0)
                            .arc("ws", ar)
                            .into_element(),
                    );
                    g.push(item.layout(x + ar * 2.0, y + distance_from_y, inner_width, opts));
                    g.push(
                        PathBuilder::new(
                            x + ar * 2.0 + inner_width,
                            y + distance_from_y + item.height,
                        )
                        .arc("se", ar)
                        .up(distance_from_y - ar * 2.0 + item.height - default_item.height)
                        .arc("wn", ar)
                        .into_element(),
                    );
                }

                SvgNode::Element(g)
            }

            (
                Node::MultipleChoice(_),
                LayoutDetail::MultipleChoice {
                    default,
                    kind,
                    inner_width,
                    items,
                },
            ) => {
                let mut g = SvgElement::new("g");
                g.attr("class", "multiple-choice");
                self.add_debug(&mut g, opts);
                let (left_gap, right_gap) = determine_gaps(width, self.width, align);
                g.push(PathBuilder::new(x, y).h(left_gap).into_element());
                g.push(
                    PathBuilder::new(x + left_gap + self.width, y + self.height)
                        .h(right_gap)
                        .into_element(),
                );
                x += left_gap;

                let default_item = &items[*default];

                // Above (iterating from default-1 down to 0)
                let above: Vec<&LayoutNode<'a>> = items[..*default].iter().rev().collect();
                if !above.is_empty() {
                    let mut distance_from_y =
                        (10.0 + ar).max(default_item.up + vs + above[0].down + above[0].height);
                    for (i, item) in above.iter().enumerate() {
                        g.push(
                            PathBuilder::new(x + 30.0, y)
                                .up(distance_from_y - ar)
                                .arc("wn", ar)
                                .into_element(),
                        );
                        g.push(item.layout(x + 30.0 + ar, y - distance_from_y, *inner_width, opts));
                        g.push(
                            PathBuilder::new(
                                x + 30.0 + ar + *inner_width,
                                y - distance_from_y + item.height,
                            )
                            .arc("ne", ar)
                            .down(distance_from_y - item.height + default_item.height - ar - 10.0)
                            .into_element(),
                        );
                        if i + 1 < above.len() {
                            distance_from_y +=
                                ar.max(item.up + vs + above[i + 1].down + above[i + 1].height);
                        }
                    }
                }

                // Straight-line path
                g.push(PathBuilder::new(x + 30.0, y).right(ar).into_element());
                g.push(default_item.layout(x + 30.0 + ar, y, *inner_width, opts));
                g.push(
                    PathBuilder::new(x + 30.0 + ar + *inner_width, y + self.height)
                        .right(ar)
                        .into_element(),
                );

                // Below
                let below = &items[*default + 1..];
                if !below.is_empty() {
                    let mut distance_from_y =
                        (10.0 + ar).max(default_item.height + default_item.down + vs + below[0].up);
                    for (i, item) in below.iter().enumerate() {
                        g.push(
                            PathBuilder::new(x + 30.0, y)
                                .down(distance_from_y - ar)
                                .arc("ws", ar)
                                .into_element(),
                        );
                        g.push(item.layout(x + 30.0 + ar, y + distance_from_y, *inner_width, opts));
                        g.push(
                            PathBuilder::new(
                                x + 30.0 + ar + *inner_width,
                                y + distance_from_y + item.height,
                            )
                            .arc("se", ar)
                            .up(distance_from_y - ar + item.height - default_item.height - 10.0)
                            .into_element(),
                        );
                        distance_from_y += ar.max(
                            item.height + item.down + vs + below.get(i + 1).map_or(0.0, |n| n.up),
                        );
                    }
                }

                let mut text_group = SvgElement::new("g");
                text_group.attr("class", "diagram-text");

                let mut title = SvgElement::new("title");
                title.push_text(match kind {
                    MultipleChoiceType::Any => "take one or more branches, once each, in any order",
                    MultipleChoiceType::All => "take all branches, once each, in any order",
                });
                text_group.push(SvgNode::Element(title));

                let mut left_box = SvgElement::new("path");
                left_box
                    .attr(
                        "d",
                        format!(
                            "M {} {} h -26 a 4 4 0 0 0 -4 4 v 12 a 4 4 0 0 0 4 4 h 26 z",
                            format_num(x + 30.0),
                            format_num(y - 10.0)
                        ),
                    )
                    .attr("class", "diagram-text");
                text_group.push(SvgNode::Element(left_box));

                let mut label_text = SvgElement::new("text");
                label_text
                    .attr_num("x", x + 15.0)
                    .attr_num("y", y + 4.0)
                    .attr("class", "diagram-text")
                    .push_text(match kind {
                        MultipleChoiceType::Any => "1+",
                        MultipleChoiceType::All => "all",
                    });
                text_group.push(SvgNode::Element(label_text));

                let mut right_box = SvgElement::new("path");
                right_box
                    .attr(
                        "d",
                        format!(
                            "M {} {} h 16 a 4 4 0 0 1 4 4 v 12 a 4 4 0 0 1 -4 4 h -16 z",
                            format_num(x + self.width - 20.0),
                            format_num(y - 10.0)
                        ),
                    )
                    .attr("class", "diagram-text");
                text_group.push(SvgNode::Element(right_box));

                let mut repeat_arrow = SvgElement::new("path");
                repeat_arrow
                    .attr(
                        "d",
                        format!(
                            "M {} {} a 4 4 0 1 0 6 -1 m 2.75 -1 h -4 v 4 m 0 -3 h 2",
                            format_num(x + self.width - 13.0),
                            format_num(y - 2.0)
                        ),
                    )
                    .attr("style", "stroke-width: 1.75");
                text_group.push(SvgNode::Element(repeat_arrow));

                g.push(SvgNode::Element(text_group));
                SvgNode::Element(g)
            }

            (
                Node::HorizontalChoice(_),
                LayoutDetail::HorizontalChoice {
                    items,
                    upper_track,
                    lower_track,
                },
            ) => {
                let mut g = SvgElement::new("g");
                g.attr("class", "horizontal-choice");
                self.add_debug(&mut g, opts);
                let (left_gap, right_gap) = determine_gaps(width, self.width, align);
                g.push(PathBuilder::new(x, y).h(left_gap).into_element());
                g.push(
                    PathBuilder::new(x + left_gap + self.width, y + self.height)
                        .h(right_gap)
                        .into_element(),
                );
                x += left_gap;

                let last = &items[items.len() - 1];
                let item_widths = horizontal_choice_item_widths(items, ar);

                // Upper track
                let upper_span = item_widths[..items.len() - 1].iter().sum::<f64>()
                    + (items.len() - 2) as f64 * ar * 2.0
                    - ar;
                g.push(
                    PathBuilder::new(x, y)
                        .arc("se", ar)
                        .up(*upper_track - ar * 2.0)
                        .arc("wn", ar)
                        .h(upper_span)
                        .into_element(),
                );

                // Lower track
                let lower_span = item_widths[1..].iter().sum::<f64>()
                    + (items.len() - 2) as f64 * ar * 2.0
                    + if last.height > 0.0 { ar } else { 0.0 }
                    - ar;
                let lower_start = x + ar + item_widths[0] + ar * 2.0;
                g.push(
                    PathBuilder::new(lower_start, y + *lower_track)
                        .h(lower_span)
                        .arc("se", ar)
                        .v(-(*lower_track - ar * 2.0))
                        .arc("wn", ar)
                        .into_element(),
                );

                // Items
                for (i, item) in items.iter().enumerate() {
                    if i == 0 {
                        g.push(PathBuilder::new(x, y).h(ar).into_element());
                        x += ar;
                    } else {
                        g.push(
                            PathBuilder::new(x, y - *upper_track)
                                .arc("ne", ar)
                                .v(*upper_track - ar * 2.0)
                                .arc("ws", ar)
                                .into_element(),
                        );
                        x += ar * 2.0;
                    }

                    let item_width = item_widths[i];
                    g.push(item.layout(x, y, item_width, opts));
                    x += item_width;

                    if i == items.len() - 1 {
                        if item.height == 0.0 {
                            g.push(PathBuilder::new(x, y).h(ar).into_element());
                        } else {
                            g.push(
                                PathBuilder::new(x, y + item.height)
                                    .arc("se", ar)
                                    .into_element(),
                            );
                        }
                    } else if i == 0 && item.height >= *lower_track {
                        if item.height == *lower_track {
                            g.push(
                                PathBuilder::new(x, y + item.height)
                                    .h(ar * 2.0)
                                    .into_element(),
                            );
                        } else if item.height - *lower_track >= ar * 2.0 {
                            g.push(
                                PathBuilder::new(x, y + item.height)
                                    .arc("se", ar)
                                    .v(*lower_track - item.height + ar * 2.0)
                                    .arc("wn", ar)
                                    .into_element(),
                            );
                        } else {
                            g.push(
                                PathBuilder::new(x, y + item.height)
                                    .l(ar * 2.0, *lower_track - item.height)
                                    .into_element(),
                            );
                        }
                    } else {
                        g.push(
                            PathBuilder::new(x, y + item.height)
                                .arc("ne", ar)
                                .v(*lower_track - item.height - ar * 2.0)
                                .arc("ws", ar)
                                .into_element(),
                        );
                    }
                }

                SvgNode::Element(g)
            }

            (Node::OneOrMore(_), LayoutDetail::OneOrMore { item, repeat }) => {
                let mut g = SvgElement::new("g");
                g.attr("class", "one-or-more");
                self.add_debug(&mut g, opts);
                let (left_gap, right_gap) = determine_gaps(width, self.width, align);
                g.push(PathBuilder::new(x, y).h(left_gap).into_element());
                g.push(
                    PathBuilder::new(x + left_gap + self.width, y + self.height)
                        .h(right_gap)
                        .into_element(),
                );
                x += left_gap;

                // Draw item
                g.push(PathBuilder::new(x, y).right(ar).into_element());
                g.push(item.layout(x + ar, y, self.width - ar * 2.0, opts));
                g.push(
                    PathBuilder::new(x + self.width - ar, y + self.height)
                        .right(ar)
                        .into_element(),
                );

                // Draw repeat arc
                let distance_from_y = (ar * 2.0).max(item.height + item.down + vs + repeat.up);
                g.push(
                    PathBuilder::new(x + ar, y)
                        .arc("nw", ar)
                        .down(distance_from_y - ar * 2.0)
                        .arc("ws", ar)
                        .into_element(),
                );
                g.push(repeat.layout(x + ar, y + distance_from_y, self.width - ar * 2.0, opts));
                g.push(
                    PathBuilder::new(x + self.width - ar, y + distance_from_y + repeat.height)
                        .arc("se", ar)
                        .up(distance_from_y - ar * 2.0 + repeat.height - item.height)
                        .arc("en", ar)
                        .into_element(),
                );

                SvgNode::Element(g)
            }

            (
                Node::Group(_),
                LayoutDetail::Group {
                    item,
                    label,
                    box_up,
                },
            ) => {
                let mut g = SvgElement::new("g");
                g.attr("class", "group");
                self.add_debug(&mut g, opts);
                let (left_gap, right_gap) = determine_gaps(width, self.width, align);
                g.push(PathBuilder::new(x, y).h(left_gap).into_element());
                g.push(
                    PathBuilder::new(x + left_gap + self.width, y + self.height)
                        .h(right_gap)
                        .into_element(),
                );
                x += left_gap;

                let mut rect = SvgElement::new("rect");
                rect.attr_num("x", x)
                    .attr_num("y", y - *box_up)
                    .attr_num("width", self.width)
                    .attr_num("height", *box_up + self.height + self.down)
                    .attr_num("rx", ar)
                    .attr_num("ry", ar)
                    .attr("class", "group-box");
                g.push(SvgNode::Element(rect));

                g.push(item.layout(x, y, self.width, opts));
                if let Some(lbl) = label {
                    g.push(lbl.layout(x, y - (*box_up + lbl.down + lbl.height), lbl.width, opts));
                }

                SvgNode::Element(g)
            }

            _ => unreachable!("LayoutNode detail always matches Node variant"),
        };
        if opts.allow_style
            && let Some(css) = self.node.node_style()
            && !css.is_empty()
            && let SvgNode::Element(ref mut el) = out
        {
            el.push(SvgNode::Style(css.to_string()));
        }
        out
    }
}

pub(crate) fn write_diagram_svg(
    diagram: &Diagram,
    out: &mut impl fmt::Write,
    opts: &Options,
    padding: Padding,
    standalone: bool,
    css: Option<&str>,
) -> fmt::Result {
    let items: Vec<LayoutNode<'_>> = diagram
        .items()
        .iter()
        .map(|item| LayoutNode::compute(item, opts))
        .collect();

    let mut width = 0.0;
    let mut up: f64 = 0.0;
    let mut height = 0.0;
    let mut down: f64 = 0.0;

    for item in &items {
        width += item.width + if item.needs_space { 20.0 } else { 0.0 };
        up = up.max(item.up - height);
        height += item.height;
        down = (down - item.height).max(item.down);
    }
    if let Some(first) = items.first()
        && first.needs_space
    {
        width -= 10.0;
    }
    if let Some(last) = items.last()
        && last.needs_space
    {
        width -= 10.0;
    }

    let mut x = padding.left;
    let mut y = padding.top + up;
    let mut g = SvgElement::new("g");
    if opts.stroke_odd_pixel_length {
        g.attr("transform", "translate(.5 .5)");
    }

    for item in &items {
        if item.needs_space {
            g.push(PathBuilder::new(x, y).h(10.0).into_element());
            x += 10.0;
        }
        g.push(item.layout(x, y, item.width, opts));
        x += item.width;
        y += item.height;
        if item.needs_space {
            g.push(PathBuilder::new(x, y).h(10.0).into_element());
            x += 10.0;
        }
    }

    let total_width = format_num(width + padding.left + padding.right);
    let total_height = format_num(up + height + down + padding.top + padding.bottom);

    let mut svg = SvgElement::new("svg");
    svg.attr("class", opts.diagram_class.as_str())
        .attr("width", total_width.as_str())
        .attr("height", total_height.as_str())
        .attr("viewBox", format!("0 0 {total_width} {total_height}"));
    if standalone {
        svg.attr("xmlns", "http://www.w3.org/2000/svg")
            .attr("xmlns:xlink", "http://www.w3.org/1999/xlink");
        let style_css = css.unwrap_or(SCOPED_DEFAULT_STYLE.as_str());
        if !style_css.is_empty() {
            svg.push(SvgNode::Style(style_css.to_string()));
        }
    }
    svg.push(SvgNode::Element(g));
    if opts.allow_style
        && let Some(style_css) = diagram.style.as_deref()
        && !style_css.is_empty()
    {
        svg.push(SvgNode::Style(style_css.to_string()));
    }

    svg.write_svg(out)
}
