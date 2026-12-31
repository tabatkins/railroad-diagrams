//! Unicode and ASCII box-drawing text diagram layout and rendering.

use std::fmt;
use std::sync::{Arc, OnceLock};

use crate::ast::{Diagram, DiagramError, Node};
use crate::options::{Alignment, DiagramType, MultipleChoiceType, Options, TextParts};

fn char_len(s: &str) -> usize {
    s.chars().count()
}

fn repeat_char(ch: char, count: usize) -> String {
    std::iter::repeat_n(ch, count).collect()
}

fn push_n<T: Clone>(vec: &mut Vec<T>, item: T, count: isize) {
    if count > 0 {
        vec.extend(std::iter::repeat_n(item, count as usize));
    }
}

fn gaps(outer: usize, inner: usize, align: Alignment) -> Result<(usize, usize), DiagramError> {
    if inner > outer {
        return Err(DiagramError::new(format!(
            "Larger inner width ({inner}) than outer width ({outer})"
        )));
    }
    let diff = outer - inner;
    Ok(match align {
        Alignment::Left => (0, diff),
        Alignment::Right => (diff, 0),
        Alignment::Center => {
            let left = diff / 2;
            (left, diff - left)
        }
    })
}

fn pad_r_char(s: &str, width: usize, pad: char) -> String {
    let len = char_len(s);
    if len >= width {
        return s.to_string();
    }
    let mut out = String::with_capacity(s.len() + (width - len) * pad.len_utf8());
    out.push_str(s);
    out.extend(std::iter::repeat_n(pad, width - len));
    out
}

fn pad_l_str(s: &str, width: usize, pad: &str) -> Result<String, DiagramError> {
    let slen = char_len(s);
    let plen = char_len(pad);
    if slen > width || plen == 0 || !(width - slen).is_multiple_of(plen) {
        return Err(DiagramError::new(format!(
            "Gap {} must be a non-negative multiple of pad string {pad:?}",
            width as isize - slen as isize
        )));
    }
    let repeats = (width - slen) / plen;
    let mut out = String::with_capacity(pad.len() * repeats + s.len());
    for _ in 0..repeats {
        out.push_str(pad);
    }
    out.push_str(s);
    Ok(out)
}

fn pad_r_str(s: &str, width: usize, pad: &str) -> Result<String, DiagramError> {
    let slen = char_len(s);
    let plen = char_len(pad);
    if slen > width || plen == 0 || !(width - slen).is_multiple_of(plen) {
        return Err(DiagramError::new(format!(
            "Gap {} must be a non-negative multiple of pad string {pad:?}",
            width as isize - slen as isize
        )));
    }
    let repeats = (width - slen) / plen;
    let mut out = String::with_capacity(s.len() + pad.len() * repeats);
    out.push_str(s);
    for _ in 0..repeats {
        out.push_str(pad);
    }
    Ok(out)
}

/// Content wrapped inside [`TextDiagram::rect`] or [`TextDiagram::roundrect`].
pub enum RectItem<'a> {
    Text(&'a str),
    Diagram(&'a TextDiagram),
}

impl<'a> From<&'a str> for RectItem<'a> {
    fn from(s: &'a str) -> Self {
        Self::Text(s)
    }
}

impl<'a> From<&'a String> for RectItem<'a> {
    fn from(s: &'a String) -> Self {
        Self::Text(s.as_str())
    }
}

impl<'a> From<&'a TextDiagram> for RectItem<'a> {
    fn from(td: &'a TextDiagram) -> Self {
        Self::Diagram(td)
    }
}

struct PlacedNode {
    x: usize,
    y: usize,
    node: Arc<TextNode>,
}

enum TextNode {
    Lines {
        lines: Vec<String>,
        width: usize,
    },
    Fill {
        ch: char,
        width: usize,
        height: usize,
    },
    Composite(Vec<PlacedNode>),
}

impl Drop for TextNode {
    fn drop(&mut self) {
        // Drop chains iteratively so wide containers built with repeated
        // append_below/append_right calls cannot overflow the call stack.
        let TextNode::Composite(children) = self else {
            return;
        };
        if children.is_empty() {
            return;
        }
        let mut stack: Vec<Arc<TextNode>> = std::mem::take(children)
            .into_iter()
            .map(|c| c.node)
            .collect();
        while let Some(arc) = stack.pop() {
            if let Some(mut inner) = Arc::into_inner(arc)
                && let TextNode::Composite(ref mut grand) = inner
            {
                for child in std::mem::take(grand) {
                    stack.push(child.node);
                }
            }
        }
    }
}

fn empty_node() -> Arc<TextNode> {
    static EMPTY: OnceLock<Arc<TextNode>> = OnceLock::new();
    Arc::clone(EMPTY.get_or_init(|| {
        Arc::new(TextNode::Lines {
            lines: Vec::new(),
            width: 0,
        })
    }))
}

fn line_node(line: String, width: usize) -> Arc<TextNode> {
    Arc::new(TextNode::Lines {
        lines: vec![line],
        width,
    })
}

fn fill_node(ch: char, width: usize, height: usize) -> Arc<TextNode> {
    Arc::new(TextNode::Fill { ch, width, height })
}

fn compose_nodes(mut children: Vec<PlacedNode>) -> Arc<TextNode> {
    if children.is_empty() {
        return empty_node();
    }
    if children.len() == 1 && children[0].x == 0 && children[0].y == 0 {
        return children.pop().unwrap().node;
    }
    Arc::new(TextNode::Composite(children))
}

#[derive(Clone, Copy)]
enum RowSpan<'a> {
    Str(&'a str, usize),
    Fill(char, usize),
}

/// A rectangular grid of character cells with tracked `entry` and `exit` rows.
pub struct TextDiagram {
    entry: usize,
    exit: usize,
    height: usize,
    width: usize,
    node: Arc<TextNode>,
    lines: OnceLock<Arc<Vec<String>>>,
}

impl Clone for TextDiagram {
    fn clone(&self) -> Self {
        Self {
            entry: self.entry,
            exit: self.exit,
            height: self.height,
            width: self.width,
            node: Arc::clone(&self.node),
            lines: self.lines.clone(),
        }
    }
}

impl PartialEq for TextDiagram {
    fn eq(&self, other: &Self) -> bool {
        self.entry == other.entry
            && self.exit == other.exit
            && self.height == other.height
            && self.width == other.width
            && self.lines() == other.lines()
    }
}

impl Eq for TextDiagram {}

impl fmt::Debug for TextDiagram {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("TextDiagram")
            .field("entry", &self.entry)
            .field("exit", &self.exit)
            .field("height", &self.height)
            .field("width", &self.width)
            .field("lines", &self.lines())
            .finish()
    }
}

impl TextDiagram {
    /// Creates a new `TextDiagram`, validating bounds and rectangularity.
    pub fn try_new(entry: usize, exit: usize, lines: Vec<String>) -> Result<Self, DiagramError> {
        let height = lines.len();
        let width = lines.first().map_or(0, |l| char_len(l));
        if entry > height {
            return Err(DiagramError::new(format!(
                "Entry ({entry}) is not within diagram vertically (height={height})"
            )));
        }
        if exit > height {
            return Err(DiagramError::new(format!(
                "Exit ({exit}) is not within diagram vertically (height={height})"
            )));
        }
        for line in &lines {
            if char_len(line) != width {
                return Err(DiagramError::new("Diagram data is not rectangular"));
            }
        }
        let node = if height > 0 && width > 0 {
            Arc::new(TextNode::Lines { lines, width })
        } else {
            empty_node()
        };
        Ok(Self {
            entry,
            exit,
            height,
            width,
            node,
            lines: OnceLock::new(),
        })
    }

    fn from_node(
        entry: usize,
        exit: usize,
        width: usize,
        height: usize,
        node: Arc<TextNode>,
    ) -> Self {
        debug_assert!(entry <= height);
        debug_assert!(exit <= height);
        let width = if height > 0 { width } else { 0 };
        let node = if height > 0 && width > 0 {
            node
        } else {
            empty_node()
        };
        Self {
            entry,
            exit,
            height,
            width,
            node,
            lines: OnceLock::new(),
        }
    }

    fn from_runs(entry: usize, exit: usize, width: usize, runs: &[(&str, isize)]) -> Self {
        let mut children = Vec::new();
        let mut y = 0usize;
        for &(text, count) in runs {
            if count <= 0 {
                continue;
            }
            debug_assert_eq!(char_len(text), width);
            let count = count as usize;
            if count == 1 {
                if text.bytes().any(|b| b != b' ') {
                    children.push(PlacedNode {
                        x: 0,
                        y,
                        node: line_node(text.to_string(), width),
                    });
                }
            } else {
                for (dx, ch) in text.chars().enumerate() {
                    if ch != ' ' {
                        children.push(PlacedNode {
                            x: dx,
                            y,
                            node: fill_node(ch, 1, count),
                        });
                    }
                }
            }
            y += count;
        }
        Self::from_node(entry, exit, width, y, compose_nodes(children))
    }

    fn render_lines(&self) -> Vec<String> {
        let height = self.height;
        if height == 0 {
            return Vec::new();
        }
        let width = self.width;
        if width == 0 {
            return vec![String::new(); height];
        }
        // Every composite places disjoint children in left-to-right order per row,
        // so an iterative pre-order walk appends spans in strictly increasing x order.
        let mut rows: Vec<Vec<(usize, RowSpan<'_>)>> = vec![Vec::new(); height];
        let mut stack: Vec<(usize, usize, &TextNode)> = vec![(0, 0, self.node.as_ref())];
        while let Some((ox, oy, cur)) = stack.pop() {
            match cur {
                TextNode::Lines { lines, width: w } => {
                    if *w > 0 {
                        for (dy, line) in lines.iter().enumerate() {
                            rows[oy + dy].push((ox, RowSpan::Str(line.as_str(), *w)));
                        }
                    }
                }
                TextNode::Fill {
                    ch,
                    width: w,
                    height: h,
                } => {
                    let span = (ox, RowSpan::Fill(*ch, *w));
                    for row in &mut rows[oy..oy + *h] {
                        row.push(span);
                    }
                }
                TextNode::Composite(children) => {
                    for child in children.iter().rev() {
                        stack.push((ox + child.x, oy + child.y, child.node.as_ref()));
                    }
                }
            }
        }
        let mut out = Vec::with_capacity(height);
        for spans in rows {
            if spans.is_empty() {
                out.push(repeat_char(' ', width));
                continue;
            }
            let mut byte_len = width;
            for &(_, span) in &spans {
                match span {
                    RowSpan::Str(s, w) => byte_len += s.len() - w,
                    RowSpan::Fill(ch, w) => byte_len += (ch.len_utf8() - 1) * w,
                }
            }
            let mut line = String::with_capacity(byte_len);
            let mut cursor = 0;
            for (x, span) in spans {
                debug_assert!(x >= cursor, "overlapping or unsorted TextDiagram span");
                if x > cursor {
                    line.extend(std::iter::repeat_n(' ', x - cursor));
                }
                match span {
                    RowSpan::Str(s, w) => {
                        line.push_str(s);
                        cursor = x + w;
                    }
                    RowSpan::Fill(ch, w) => {
                        line.extend(std::iter::repeat_n(ch, w));
                        cursor = x + w;
                    }
                }
            }
            debug_assert!(cursor <= width, "TextDiagram span exceeds width");
            if cursor < width {
                line.extend(std::iter::repeat_n(' ', width - cursor));
            }
            out.push(line);
        }
        out
    }

    /// Creates a new `TextDiagram`. Panics if bounds or rectangularity fail.
    pub fn new(entry: usize, exit: usize, lines: Vec<String>) -> Self {
        Self::try_new(entry, exit, lines).expect("invalid TextDiagram")
    }

    /// Row index where the track enters on the left.
    pub fn entry(&self) -> usize {
        self.entry
    }

    /// Row index where the track exits on the right.
    pub fn exit(&self) -> usize {
        self.exit
    }

    /// Height in lines.
    pub fn height(&self) -> usize {
        self.height
    }

    /// Width in character cells.
    pub fn width(&self) -> usize {
        self.width
    }

    /// The lines of this diagram.
    pub fn lines(&self) -> &[String] {
        if self.height == 0 {
            return &[];
        }
        if let TextNode::Lines { lines, width } = self.node.as_ref()
            && lines.len() == self.height
            && *width == self.width
        {
            return lines.as_slice();
        }
        self.lines
            .get_or_init(|| Arc::new(self.render_lines()))
            .as_slice()
    }

    /// Returns a new `TextDiagram` replacing any specified fields.
    pub fn alter(
        &self,
        entry: Option<usize>,
        exit: Option<usize>,
        lines: Option<Vec<String>>,
    ) -> Result<Self, DiagramError> {
        let new_entry = entry.unwrap_or(self.entry);
        let new_exit = exit.unwrap_or(self.exit);
        if let Some(lines) = lines {
            return Self::try_new(new_entry, new_exit, lines);
        }
        if new_entry > self.height {
            return Err(DiagramError::new(format!(
                "Entry ({new_entry}) is not within diagram vertically (height={})",
                self.height
            )));
        }
        if new_exit > self.height {
            return Err(DiagramError::new(format!(
                "Exit ({new_exit}) is not within diagram vertically (height={})",
                self.height
            )));
        }
        Ok(Self {
            entry: new_entry,
            exit: new_exit,
            height: self.height,
            width: self.width,
            node: Arc::clone(&self.node),
            lines: self.lines.clone(),
        })
    }

    /// Appends `lines_between` and `item` below this diagram.
    pub fn append_below(
        &self,
        item: &Self,
        lines_between: &[String],
        move_entry: bool,
        move_exit: bool,
        opts: &Options,
    ) -> Self {
        let item2_top = self.height + lines_between.len();
        let new_height = item2_top + item.height;
        let new_entry = if move_entry {
            item2_top + item.entry
        } else {
            self.entry
        };
        let new_exit = if move_exit {
            item2_top + item.exit
        } else {
            self.exit
        };
        if self.height == 0 && item.height == 0 && !lines_between.is_empty() {
            return Self::new(new_entry, new_exit, lines_between.to_vec());
        }
        let new_width = self.width.max(item.width);
        let mut children = Vec::with_capacity(2 + lines_between.len());
        if self.height > 0 && new_width > 0 {
            let node = if self.width == new_width {
                Arc::clone(&self.node)
            } else {
                self.expand_width(new_width, opts)
                    .expect("new_width >= self.width")
                    .node
            };
            children.push(PlacedNode { x: 0, y: 0, node });
        }
        for (i, line) in lines_between.iter().enumerate() {
            let w = char_len(line);
            assert!(
                w <= new_width,
                "invalid TextDiagram: Diagram data is not rectangular"
            );
            if w > 0 {
                children.push(PlacedNode {
                    x: 0,
                    y: self.height + i,
                    node: line_node(line.clone(), w),
                });
            }
        }
        if item.height > 0 && new_width > 0 {
            let node = if item.width == new_width {
                Arc::clone(&item.node)
            } else {
                item.expand_width(new_width, opts)
                    .expect("new_width >= item.width")
                    .node
            };
            children.push(PlacedNode {
                x: 0,
                y: item2_top,
                node,
            });
        }
        Self::from_node(
            new_entry,
            new_exit,
            new_width,
            new_height,
            compose_nodes(children),
        )
    }

    /// Appends `item` to the right of this diagram, aligning `self.exit` with `item.entry`.
    pub fn append_right(&self, item: &Self, chars_between: &str, _opts: &Options) -> Self {
        let join_line = self.exit.max(item.entry);
        let new_height = (self.height - self.exit).max(item.height - item.entry) + join_line;
        let left_top_add = join_line - self.exit;
        let right_top_add = join_line - item.entry;
        let sep_len = char_len(chars_between);
        let mut children = Vec::with_capacity(3);
        if self.height > 0 && self.width > 0 {
            children.push(PlacedNode {
                x: 0,
                y: left_top_add,
                node: Arc::clone(&self.node),
            });
        }
        if sep_len > 0 && join_line < new_height {
            children.push(PlacedNode {
                x: self.width,
                y: join_line,
                node: line_node(chars_between.to_string(), sep_len),
            });
        }
        if item.height > 0 && item.width > 0 {
            children.push(PlacedNode {
                x: self.width + sep_len,
                y: right_top_add,
                node: Arc::clone(&item.node),
            });
        }
        let new_entry = self.entry + left_top_add;
        let new_exit = item.exit + right_top_add;
        Self::from_node(
            new_entry,
            new_exit,
            self.width + sep_len + item.width,
            new_height,
            compose_nodes(children),
        )
    }

    /// Widens the diagram to `new_width`, extending entry/exit tracks with `opts.text_parts.line`.
    pub fn expand_width(&self, new_width: usize, opts: &Options) -> Result<Self, DiagramError> {
        if new_width < self.width {
            return Err(DiagramError::new(format!(
                "Cannot expand_width() to a smaller width (changing {} to {new_width})",
                self.width
            )));
        }
        if new_width == self.width {
            return Ok(self.clone());
        }
        let (left_gap, right_gap) = gaps(new_width, self.width, opts.internal_alignment)?;
        Ok(self.expand(left_gap, right_gap, 0, 0, opts))
    }

    /// Increases the diagram height to `new_height`, centering vertically with blank lines.
    pub fn expand_height(&self, new_height: usize) -> Result<Self, DiagramError> {
        if new_height < self.height {
            return Err(DiagramError::new(format!(
                "Cannot expand_height() to a smaller height (changing {} to {new_height})",
                self.height
            )));
        }
        if new_height == self.height {
            return Ok(self.clone());
        }
        let (top_gap, _) = gaps(new_height, self.height, Alignment::Center)?;
        let node = if self.height > 0 && self.width > 0 {
            compose_nodes(vec![PlacedNode {
                x: 0,
                y: top_gap,
                node: Arc::clone(&self.node),
            }])
        } else {
            empty_node()
        };
        Ok(Self::from_node(
            self.entry + top_gap,
            self.exit + top_gap,
            self.width,
            new_height,
            node,
        ))
    }

    /// Centers this diagram horizontally within `width` using `pad` characters.
    pub fn center(&self, width: usize, pad: char) -> Result<Self, DiagramError> {
        if width < self.width {
            return Err(DiagramError::new("Cannot center into smaller width"));
        }
        if width == self.width {
            return Ok(self.clone());
        }
        let (left_gap, right_gap) = gaps(width, self.width, Alignment::Center)?;
        if self.height == 0 {
            return Ok(Self::from_node(self.entry, self.exit, 0, 0, empty_node()));
        }
        let mut children = Vec::with_capacity(3);
        if left_gap > 0 && pad != ' ' {
            children.push(PlacedNode {
                x: 0,
                y: 0,
                node: fill_node(pad, left_gap, self.height),
            });
        }
        if self.width > 0 {
            children.push(PlacedNode {
                x: left_gap,
                y: 0,
                node: Arc::clone(&self.node),
            });
        }
        if right_gap > 0 && pad != ' ' {
            children.push(PlacedNode {
                x: left_gap + self.width,
                y: 0,
                node: fill_node(pad, right_gap, self.height),
            });
        }
        Ok(Self::from_node(
            self.entry,
            self.exit,
            width,
            self.height,
            compose_nodes(children),
        ))
    }

    fn pad_horizontal(&self, left: usize, right: usize) -> Self {
        if self.height == 0 {
            return Self::from_node(self.entry, self.exit, 0, 0, empty_node());
        }
        let node = if self.width > 0 {
            compose_nodes(vec![PlacedNode {
                x: left,
                y: 0,
                node: Arc::clone(&self.node),
            }])
        } else {
            empty_node()
        };
        Self::from_node(
            self.entry,
            self.exit,
            left + self.width + right,
            self.height,
            node,
        )
    }

    /// Expands this diagram by `left`, `right`, `top`, and `bottom` cells.
    pub fn expand(
        &self,
        left: usize,
        right: usize,
        top: usize,
        bottom: usize,
        opts: &Options,
    ) -> Self {
        if left + right + top + bottom == 0 {
            return self.clone();
        }
        let line = opts.text_parts.line;
        let new_height = top + self.height + bottom;
        let new_width = self.width + left + right;
        let mut children = Vec::with_capacity(3);
        if left > 0 && self.entry < self.height && line != ' ' {
            children.push(PlacedNode {
                x: 0,
                y: top + self.entry,
                node: fill_node(line, left, 1),
            });
        }
        if self.height > 0 && self.width > 0 {
            children.push(PlacedNode {
                x: left,
                y: top,
                node: Arc::clone(&self.node),
            });
        }
        if right > 0 && self.exit < self.height && line != ' ' {
            children.push(PlacedNode {
                x: left + self.width,
                y: top + self.exit,
                node: fill_node(line, right, 1),
            });
        }
        Self::from_node(
            self.entry + top,
            self.exit + top,
            new_width,
            new_height,
            compose_nodes(children),
        )
    }

    /// Wraps text or a `TextDiagram` in a sharp rectangular box.
    pub fn rect<'a>(item: impl Into<RectItem<'a>>, dashed: bool, opts: &Options) -> Self {
        Self::rectish(false, item.into(), dashed, opts)
    }

    /// Wraps text or a `TextDiagram` in a rounded rectangular box.
    pub fn roundrect<'a>(item: impl Into<RectItem<'a>>, dashed: bool, opts: &Options) -> Self {
        Self::rectish(true, item.into(), dashed, opts)
    }

    fn rectish(round: bool, item: RectItem<'_>, dashed: bool, opts: &Options) -> Self {
        let p = &opts.text_parts;
        let (top_left, ctr_left, bot_left, top_right, ctr_right, bot_right, top_horiz, bot_horiz) =
            match (round, dashed) {
                (false, false) => (
                    p.rect_top_left,
                    p.rect_left,
                    p.rect_bot_left,
                    p.rect_top_right,
                    p.rect_right,
                    p.rect_bot_right,
                    p.rect_top,
                    p.rect_bot,
                ),
                (false, true) => (
                    p.rect_top_left,
                    p.rect_left_dashed,
                    p.rect_bot_left,
                    p.rect_top_right,
                    p.rect_right_dashed,
                    p.rect_bot_right,
                    p.rect_top_dashed,
                    p.rect_bot_dashed,
                ),
                (true, false) => (
                    p.roundrect_top_left,
                    p.roundrect_left,
                    p.roundrect_bot_left,
                    p.roundrect_top_right,
                    p.roundrect_right,
                    p.roundrect_bot_right,
                    p.roundrect_top,
                    p.roundrect_bot,
                ),
                (true, true) => (
                    p.roundrect_top_left,
                    p.roundrect_left_dashed,
                    p.roundrect_bot_left,
                    p.roundrect_top_right,
                    p.roundrect_right_dashed,
                    p.roundrect_bot_right,
                    p.roundrect_top_dashed,
                    p.roundrect_bot_dashed,
                ),
            };
        let line = p.line;
        let cross = p.cross;

        let item_td = match item {
            RectItem::Diagram(td) => td,
            RectItem::Text(s) => {
                let inner_width = char_len(s) + 2;
                let lines = vec![
                    format!(
                        " {top_left}{}{top_right} ",
                        repeat_char(top_horiz, inner_width)
                    ),
                    format!("{line}{ctr_left} {s} {ctr_right}{line}"),
                    format!(
                        " {bot_left}{}{bot_right} ",
                        repeat_char(bot_horiz, inner_width)
                    ),
                ];
                let width = inner_width + 4;
                return Self::from_node(1, 1, width, 3, Arc::new(TextNode::Lines { lines, width }));
            }
        };

        let inner_width = item_td.width + 2;
        let new_height = item_td.height + 2;
        let entry = item_td.entry + 1;
        let exit = item_td.exit + 1;
        let inner_x = 2;
        let right_x = inner_x + inner_width;

        let mut children = Vec::with_capacity(13);
        children.push(PlacedNode {
            x: 1,
            y: 0,
            node: fill_node(top_left, 1, 1),
        });
        if entry > 1 {
            children.push(PlacedNode {
                x: 1,
                y: 1,
                node: fill_node(ctr_left, 1, entry - 1),
            });
        }
        children.push(PlacedNode {
            x: 0,
            y: entry,
            node: line_node(format!("{line}{cross}"), 2),
        });
        if entry < new_height - 1 {
            if new_height - 2 > entry {
                children.push(PlacedNode {
                    x: 1,
                    y: entry + 1,
                    node: fill_node(ctr_left, 1, new_height - 2 - entry),
                });
            }
            children.push(PlacedNode {
                x: 1,
                y: new_height - 1,
                node: fill_node(bot_left, 1, 1),
            });
        }

        children.push(PlacedNode {
            x: inner_x,
            y: 0,
            node: fill_node(top_horiz, inner_width, 1),
        });
        if item_td.height > 0 {
            children.push(PlacedNode {
                x: inner_x,
                y: 1,
                node: item_td.expand(1, 1, 0, 0, opts).node,
            });
        }
        children.push(PlacedNode {
            x: inner_x,
            y: new_height - 1,
            node: fill_node(bot_horiz, inner_width, 1),
        });

        children.push(PlacedNode {
            x: right_x,
            y: 0,
            node: fill_node(top_right, 1, 1),
        });
        if exit > 1 {
            children.push(PlacedNode {
                x: right_x,
                y: 1,
                node: fill_node(ctr_right, 1, exit - 1),
            });
        }
        children.push(PlacedNode {
            x: right_x,
            y: exit,
            node: line_node(format!("{cross}{line}"), 2),
        });
        if exit < new_height - 1 {
            if new_height - 2 > exit {
                children.push(PlacedNode {
                    x: right_x,
                    y: exit + 1,
                    node: fill_node(ctr_right, 1, new_height - 2 - exit),
                });
            }
            children.push(PlacedNode {
                x: right_x,
                y: new_height - 1,
                node: fill_node(bot_right, 1, 1),
            });
        }

        Self::from_node(
            entry,
            exit,
            right_x + 2,
            new_height,
            Arc::new(TextNode::Composite(children)),
        )
    }

    /// Pads `s` on the left to `width` using repeats of `pad`.
    pub fn pad_left(s: &str, width: usize, pad: &str) -> Result<String, DiagramError> {
        pad_l_str(s, width, pad)
    }

    /// Pads `s` on the right to `width` using repeats of `pad`.
    pub fn pad_right(s: &str, width: usize, pad: &str) -> Result<String, DiagramError> {
        pad_r_str(s, width, pad)
    }
}

impl fmt::Display for TextDiagram {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        for (i, line) in self.lines().iter().enumerate() {
            if i > 0 {
                f.write_str("\n")?;
            }
            f.write_str(line)?;
        }
        f.write_str("\n")
    }
}

pub(crate) fn format_text_output(td: &TextDiagram, opts: &Options) -> Result<String, DiagramError> {
    if let Some(limit) = opts.max_text_cells {
        match td.width.checked_mul(td.height) {
            Some(cells) if cells <= limit => {}
            Some(cells) => {
                return Err(DiagramError::new(format!(
                    "Text diagram size ({}x{} = {cells} cells) exceeds max_text_cells ({limit}).",
                    td.width, td.height
                )));
            }
            None => {
                return Err(DiagramError::new(format!(
                    "Text diagram size ({}x{}) overflows usize and exceeds max_text_cells ({limit}).",
                    td.width, td.height
                )));
            }
        }
    }
    let raw = td.to_string();
    if !opts.escape_html {
        return Ok(raw);
    }
    let mut out = String::with_capacity(raw.len());
    for ch in raw.chars() {
        match ch {
            '&' => out.push_str("&amp;"),
            '<' => out.push_str("&lt;"),
            '>' => out.push_str("&gt;"),
            '"' => out.push_str("&quot;"),
            '\'' => out.push_str("&apos;"),
            _ => out.push(ch),
        }
    }
    Ok(out)
}

fn node_needs_space(node: &Node) -> bool {
    match node {
        Node::Terminal(_)
        | Node::NonTerminal(_)
        | Node::Comment(_)
        | Node::Sequence(_)
        | Node::Stack(_)
        | Node::MultipleChoice(_)
        | Node::OneOrMore(_)
        | Node::Group(_) => true,
        Node::Block(b) => b.needs_space,
        Node::Skip
        | Node::Start(_)
        | Node::End(_)
        | Node::OptionalSequence(_)
        | Node::AlternatingSequence(_)
        | Node::Choice(_)
        | Node::HorizontalChoice(_) => false,
    }
}

pub(crate) fn diagram_to_text_diagram(diagram: &Diagram, opts: &Options) -> TextDiagram {
    let separator = opts.text_parts.separator.to_string();
    let items = diagram.items();
    let mut diagram_td = node_to_text_diagram(&items[0], opts);
    for item in &items[1..] {
        let mut item_td = node_to_text_diagram(item, opts);
        if node_needs_space(item) {
            item_td = item_td.expand(1, 1, 0, 0, opts);
        }
        diagram_td = diagram_td.append_right(&item_td, &separator, opts);
    }
    diagram_td
}

fn choice_items_to_text_diagram(default: usize, items: &[Node], opts: &Options) -> TextDiagram {
    let TextParts {
        cross,
        line,
        line_vertical,
        roundcorner_bot_left,
        roundcorner_bot_right,
        roundcorner_top_left,
        roundcorner_top_right,
        ..
    } = opts.text_parts;

    let item_tds: Vec<TextDiagram> = items
        .iter()
        .map(|item| node_to_text_diagram(item, opts).expand(1, 1, 0, 0, opts))
        .collect();
    let max_item_width = item_tds.iter().map(TextDiagram::width).max().unwrap_or(0);
    let separator_td = TextDiagram::new(
        0,
        0,
        vec![format!(
            "{line_vertical}{}{line_vertical}",
            repeat_char(' ', max_item_width)
        )],
    );
    let mut diagram_td = TextDiagram::new(0, 0, Vec::new());

    for (item_num, item_td) in item_tds.into_iter().enumerate() {
        let (left_pad, right_pad) =
            gaps(max_item_width, item_td.width, opts.internal_alignment).expect("valid gaps");
        let item_td = item_td.expand(left_pad, right_pad, 0, 0, opts);
        let mut has_separator = true;
        let mut left_lines = vec![line_vertical.to_string(); item_td.height];
        let mut right_lines = vec![line_vertical.to_string(); item_td.height];
        let mut move_entry = false;
        let mut move_exit = false;

        if item_num <= default {
            left_lines[item_td.entry] = roundcorner_top_left.to_string();
            right_lines[item_td.exit] = roundcorner_top_right.to_string();
            if item_num == 0 {
                has_separator = false;
                for line in left_lines.iter_mut().take(item_td.entry) {
                    *line = " ".to_string();
                }
                for line in right_lines.iter_mut().take(item_td.exit) {
                    *line = " ".to_string();
                }
            }
        }
        if item_num >= default {
            left_lines[item_td.entry] = roundcorner_bot_left.to_string();
            right_lines[item_td.exit] = roundcorner_bot_right.to_string();
            if item_num == 0 {
                has_separator = false;
            }
            if item_num == items.len() - 1 {
                for line in left_lines.iter_mut().skip(item_td.entry + 1) {
                    *line = " ".to_string();
                }
                for line in right_lines.iter_mut().skip(item_td.exit + 1) {
                    *line = " ".to_string();
                }
            }
        }
        if item_num == default {
            left_lines[item_td.entry] = cross.to_string();
            right_lines[item_td.exit] = cross.to_string();
            move_entry = true;
            move_exit = true;
            if item_num == 0 && item_num == items.len() - 1 {
                left_lines[item_td.entry] = line.to_string();
                right_lines[item_td.exit] = line.to_string();
            } else if item_num == 0 {
                left_lines[item_td.entry] = roundcorner_top_right.to_string();
                right_lines[item_td.exit] = roundcorner_top_left.to_string();
            } else if item_num == items.len() - 1 {
                left_lines[item_td.entry] = roundcorner_bot_right.to_string();
                right_lines[item_td.exit] = roundcorner_bot_left.to_string();
            }
        }

        let left_joint_td = TextDiagram::new(item_td.entry, item_td.entry, left_lines);
        let right_joint_td = TextDiagram::new(item_td.exit, item_td.exit, right_lines);
        let item_td =
            left_joint_td
                .append_right(&item_td, "", opts)
                .append_right(&right_joint_td, "", opts);
        if has_separator {
            diagram_td = diagram_td.append_below(&separator_td, &[], false, false, opts);
        }
        diagram_td = diagram_td.append_below(&item_td, &[], move_entry, move_exit, opts);
    }

    diagram_td
}

pub(crate) fn node_to_text_diagram(node: &Node, opts: &Options) -> TextDiagram {
    let p = opts.text_parts;
    match node {
        Node::Terminal(t) => TextDiagram::roundrect(t.text.as_str(), false, opts),
        Node::NonTerminal(nt) => TextDiagram::rect(nt.text.as_str(), false, opts),
        Node::Comment(c) => TextDiagram::new(0, 0, vec![c.text.clone()]),
        Node::Skip => TextDiagram::new(0, 0, vec![p.line.to_string()]),
        Node::Block(_) => TextDiagram::rect("", false, opts),

        Node::Start(s) => {
            let mut start = match s.diagram_type {
                DiagramType::Simple => format!("{}{}{}", p.tee_right, p.cross, p.line),
                DiagramType::Complex => format!("{}{}", p.tee_right, p.line),
            };
            let label_td = match &s.label {
                Some(label) if !label.is_empty() => {
                    let width = char_len(&start).max(char_len(label));
                    start = pad_r_char(&start, width, p.line);
                    TextDiagram::new(0, 0, vec![pad_r_char(label, width, ' ')])
                }
                _ => TextDiagram::new(0, 0, Vec::new()),
            };
            let start_td = TextDiagram::new(0, 0, vec![start]);
            label_td.append_below(&start_td, &[], true, true, opts)
        }

        Node::End(e) => {
            let end = match e.diagram_type {
                DiagramType::Simple => format!("{}{}{}", p.line, p.cross, p.tee_left),
                DiagramType::Complex => format!("{}{}", p.line, p.tee_left),
            };
            TextDiagram::new(0, 0, vec![end])
        }

        Node::Sequence(seq) => {
            let separator = p.separator.to_string();
            let mut diagram_td = TextDiagram::new(0, 0, vec![String::new()]);
            for item in seq.items() {
                let mut item_td = node_to_text_diagram(item, opts);
                if node_needs_space(item) {
                    item_td = item_td.expand(1, 1, 0, 0, opts);
                }
                diagram_td = diagram_td.append_right(&item_td, &separator, opts);
            }
            diagram_td
        }

        Node::Stack(st) => {
            let item_tds: Vec<TextDiagram> = st
                .items()
                .iter()
                .map(|i| node_to_text_diagram(i, opts))
                .collect();
            let max_width = item_tds.iter().map(TextDiagram::width).max().unwrap_or(0);
            let mut left_lines: Vec<String> = Vec::new();
            let mut right_lines: Vec<String> = Vec::new();
            let separator_td = TextDiagram::new(0, 0, vec![repeat_char(p.line, max_width)]);
            let mut diagram_td: Option<TextDiagram> = None;

            for (item_num, item_td) in item_tds.iter().enumerate() {
                if item_num == 0 {
                    left_lines.push(format!("{}{}", p.line, p.line));
                    push_n(
                        &mut left_lines,
                        "  ".to_string(),
                        item_td.height as isize - item_td.entry as isize - 1,
                    );
                } else {
                    diagram_td = Some(diagram_td.take().unwrap().append_below(
                        &separator_td,
                        &[],
                        false,
                        false,
                        opts,
                    ));
                    left_lines.push(format!("{}{}", p.corner_top_left, p.line));
                    push_n(
                        &mut left_lines,
                        format!("{} ", p.line_vertical),
                        item_td.entry as isize,
                    );
                    left_lines.push(format!("{}{}", p.corner_bot_left, p.line));
                    push_n(
                        &mut left_lines,
                        "  ".to_string(),
                        item_td.height as isize - item_td.entry as isize - 1,
                    );
                    push_n(&mut right_lines, "  ".to_string(), item_td.exit as isize);
                }
                if item_num < item_tds.len() - 1 {
                    right_lines.push(format!("{}{}", p.line, p.corner_top_right));
                    push_n(
                        &mut right_lines,
                        format!(" {}", p.line_vertical),
                        item_td.height as isize - item_td.exit as isize - 1,
                    );
                    right_lines.push(format!("{}{}", p.line, p.corner_bot_right));
                } else {
                    right_lines.push(format!("{}{}", p.line, p.line));
                }
                let (left_pad, right_pad) =
                    gaps(max_width, item_td.width, opts.internal_alignment).expect("valid gaps");
                let padded = item_td.expand(left_pad, right_pad, 0, 0, opts);
                diagram_td = Some(match diagram_td {
                    None => padded,
                    Some(prev) => prev.append_below(&padded, &[], false, false, opts),
                });
            }

            let left_td = TextDiagram::new(0, 0, left_lines);
            let diagram_td = left_td.append_right(&diagram_td.unwrap(), "", opts);
            let right_td = TextDiagram::new(0, right_lines.len() - 1, right_lines);
            diagram_td.append_right(&right_td, "", opts)
        }

        Node::OptionalSequence(os) => {
            let item_tds: Vec<TextDiagram> = os
                .items()
                .iter()
                .map(|i| node_to_text_diagram(i, opts))
                .collect();
            let mut soil_height: isize = 0;
            let mut exit_drop: isize = 0;
            for td in &item_tds[..item_tds.len() - 1] {
                soil_height = soil_height.max(td.entry as isize - exit_drop);
                exit_drop += td.exit as isize - td.entry as isize;
            }

            let last_line = soil_height as usize + 1;
            let mut diagram_td = TextDiagram::from_runs(
                last_line,
                last_line,
                2,
                &[
                    (&format!("{}{}", p.roundcorner_top_left, p.line), 1),
                    (&format!("{} ", p.line_vertical), soil_height),
                    (&format!("{}{}", p.roundcorner_bot_right, p.line), 1),
                ],
            );

            for (item_num, item_td) in item_tds.iter().enumerate() {
                if item_num > 0 {
                    let skip_down_td = TextDiagram::from_runs(
                        diagram_td.exit,
                        diagram_td.exit,
                        2,
                        &[
                            (&format!("{}{}", p.line, p.line), 1),
                            ("  ", diagram_td.exit as isize - 1),
                            (&format!("{}{}", p.line, p.roundcorner_top_right), 1),
                            (
                                &format!(" {}", p.line_vertical),
                                item_td.height as isize - item_td.entry as isize - 1,
                            ),
                            (&format!(" {}", p.roundcorner_bot_left), 1),
                        ],
                    );
                    diagram_td = diagram_td.append_right(&skip_down_td, "", opts);

                    let line_to_next_item = if item_num < item_tds.len() - 1 {
                        p.line
                    } else {
                        ' '
                    };
                    let entry_td = TextDiagram::from_runs(
                        diagram_td.exit,
                        diagram_td.exit,
                        3,
                        &[
                            (
                                &format!(
                                    "{}{}{}",
                                    p.line, p.roundcorner_top_right, line_to_next_item
                                ),
                                1,
                            ),
                            (
                                &format!(" {} ", p.line_vertical),
                                diagram_td.exit as isize - 1,
                            ),
                            (
                                &format!("{}{}{}", p.line, p.roundcorner_bot_left, p.line),
                                1,
                            ),
                            ("   ", item_td.height as isize - item_td.entry as isize - 1),
                            (&repeat_char(p.line, 3), 1),
                        ],
                    );
                    diagram_td = diagram_td.append_right(&entry_td, "", opts);
                }

                let mut part_td = TextDiagram::new(0, 0, Vec::new());
                if item_num < item_tds.len() - 1 {
                    let gap =
                        (diagram_td.exit as isize - 1 - item_td.entry as isize).max(0) as usize;
                    let soil_segment =
                        TextDiagram::new(0, 0, vec![repeat_char(p.line, item_td.width)])
                            .expand(0, 0, 0, gap, opts);
                    part_td = part_td.append_below(&soil_segment, &[], false, false, opts);
                }
                part_td = part_td.append_below(item_td, &[], true, true, opts);
                if item_num > 0 {
                    let suil_segment =
                        TextDiagram::new(0, 0, vec![repeat_char(p.line, item_td.width)]);
                    part_td = part_td.append_below(&suil_segment, &[], false, false, opts);
                }
                diagram_td = diagram_td.append_right(&part_td, "", opts);

                if item_num > 0 {
                    let skip_over_char = if item_num < item_tds.len() - 1 {
                        p.line
                    } else {
                        ' '
                    };
                    let skip_up_td = TextDiagram::from_runs(
                        diagram_td.exit,
                        diagram_td.exit,
                        2,
                        &[
                            (&repeat_char(skip_over_char, 2), 1),
                            ("  ", diagram_td.exit as isize - 1),
                            (&format!("{}{}", p.line, p.roundcorner_top_left), 1),
                            (
                                &format!(" {}", p.line_vertical),
                                part_td.height as isize - part_td.exit as isize - 2,
                            ),
                            (&format!("{}{}", p.line, p.roundcorner_bot_right), 1),
                        ],
                    );
                    diagram_td = diagram_td.append_right(&skip_up_td, "", opts);
                }
            }

            diagram_td
        }

        Node::AlternatingSequence(alt) => {
            let corner_bot_left = p.roundcorner_bot_left;
            let corner_bot_right = p.roundcorner_bot_right;
            let corner_top_left = p.roundcorner_top_left;
            let corner_top_right = p.roundcorner_top_right;

            let first_td = node_to_text_diagram(&alt.first, opts);
            let second_td = node_to_text_diagram(&alt.second, opts);
            let max_width = 3.max(first_td.width).max(second_td.width);

            let mut left_lines: Vec<String> = Vec::new();
            let mut right_lines: Vec<String> = Vec::new();

            let (left_gap, right_gap) =
                gaps(max_width, first_td.width, opts.internal_alignment).expect("valid gaps");
            let diagram_td = first_td.expand(left_gap, right_gap, 0, 0, opts);
            push_n(&mut left_lines, "  ".to_string(), diagram_td.entry as isize);
            left_lines.push(format!("{corner_top_left}{}", p.line));
            push_n(
                &mut left_lines,
                format!("{} ", p.line_vertical),
                diagram_td.height as isize - diagram_td.entry as isize - 1,
            );
            left_lines.push(format!("{corner_bot_left}{}", p.line));

            push_n(&mut right_lines, "  ".to_string(), diagram_td.exit as isize);
            right_lines.push(format!("{}{corner_top_right}", p.line));
            push_n(
                &mut right_lines,
                format!(" {}", p.line_vertical),
                diagram_td.height as isize - diagram_td.exit as isize - 1,
            );
            right_lines.push(format!("{}{corner_bot_right}", p.line));

            let (left_sep_w, right_sep_w) =
                gaps(max_width, 3, Alignment::Center).expect("max_width >= 3");
            let separator = vec![
                format!(
                    "{}{corner_top_right} {corner_top_left}{}",
                    repeat_char(p.line, left_sep_w),
                    repeat_char(p.line, right_sep_w)
                ),
                format!(
                    "{} {} {}",
                    repeat_char(' ', left_sep_w),
                    p.cross_diag,
                    repeat_char(' ', right_sep_w)
                ),
                format!(
                    "{}{corner_bot_right} {corner_bot_left}{}",
                    repeat_char(p.line, left_sep_w),
                    repeat_char(p.line, right_sep_w)
                ),
            ];
            left_lines.push("  ".to_string());
            right_lines.push("  ".to_string());

            let (left_gap, right_gap) =
                gaps(max_width, second_td.width, opts.internal_alignment).expect("valid gaps");
            let second_td = second_td.expand(left_gap, right_gap, 0, 0, opts);
            let diagram_td = diagram_td.append_below(&second_td, &separator, true, true, opts);

            left_lines.push(format!("{corner_top_left}{}", p.line));
            push_n(
                &mut left_lines,
                format!("{} ", p.line_vertical),
                second_td.entry as isize,
            );
            left_lines.push(format!("{corner_bot_left}{}", p.line));

            right_lines.push(format!("{}{corner_top_right}", p.line));
            push_n(
                &mut right_lines,
                format!(" {}", p.line_vertical),
                second_td.exit as isize,
            );
            right_lines.push(format!("{}{corner_bot_right}", p.line));

            let mid = first_td.height + (separator.len() / 2);
            let diagram_td = diagram_td
                .alter(Some(mid), Some(mid), None)
                .expect("valid mid");
            let left_td = TextDiagram::new(mid, mid, left_lines);
            let right_td = TextDiagram::new(mid, mid, right_lines);
            let diagram_td = left_td
                .append_right(&diagram_td, "", opts)
                .append_right(&right_td, "", opts);
            let outer_left = TextDiagram::new(
                1,
                1,
                vec![
                    corner_top_left.to_string(),
                    p.tee_left.to_string(),
                    corner_bot_left.to_string(),
                ],
            );
            let outer_right = TextDiagram::new(
                1,
                1,
                vec![
                    corner_top_right.to_string(),
                    p.tee_right.to_string(),
                    corner_bot_right.to_string(),
                ],
            );
            outer_left
                .append_right(&diagram_td, "", opts)
                .append_right(&outer_right, "", opts)
        }

        Node::Choice(ch) => choice_items_to_text_diagram(ch.default_index(), ch.items(), opts),

        Node::MultipleChoice(mc) => {
            let any_all_text = match mc.kind() {
                MultipleChoiceType::Any => "1+",
                MultipleChoiceType::All => "all",
            };
            let any_all = TextDiagram::rect(any_all_text, false, opts);
            let diagram_td = choice_items_to_text_diagram(mc.default_index(), mc.items(), opts);
            let repeat_str = p.multi_repeat.to_string();
            let repeat_td = TextDiagram::rect(repeat_str.as_str(), false, opts);
            any_all
                .append_right(&diagram_td, "", opts)
                .append_right(&repeat_td, "", opts)
        }

        Node::HorizontalChoice(hc) => {
            let item_tds: Vec<TextDiagram> = hc
                .items()
                .iter()
                .map(|i| node_to_text_diagram(i, opts))
                .collect();
            let soil_to_baseline = item_tds[..item_tds.len() - 1]
                .iter()
                .map(TextDiagram::entry)
                .max()
                .unwrap_or(0);
            let baseline_to_suil = item_tds[1..]
                .iter()
                .map(|td| td.height as isize - td.entry.min(td.exit) as isize)
                .max()
                .unwrap_or(0)
                - 1;

            let last_line = soil_to_baseline + 1;
            let mut diagram_td = TextDiagram::from_runs(
                last_line,
                last_line,
                2,
                &[
                    (&format!("{}{}", p.roundcorner_top_left, p.line), 1),
                    (&format!("{} ", p.line_vertical), soil_to_baseline as isize),
                    (&format!("{}{}", p.roundcorner_bot_right, p.line), 1),
                ],
            );

            for (item_num, item_td) in item_tds.iter().enumerate() {
                if item_num > 0 {
                    let line_to_next_item = if item_num == item_tds.len() - 1 {
                        ' '
                    } else {
                        p.line
                    };
                    let entry_td = TextDiagram::from_runs(
                        diagram_td.exit,
                        diagram_td.exit,
                        2,
                        &[
                            (
                                &format!("{}{}", p.roundcorner_top_right, line_to_next_item),
                                1,
                            ),
                            (&format!("{} ", p.line_vertical), soil_to_baseline as isize),
                            (&format!("{}{}", p.roundcorner_bot_left, p.line), 1),
                            ("  ", baseline_to_suil),
                            (&format!("{}{}", p.line, p.line), 1),
                        ],
                    );
                    diagram_td = diagram_td.append_right(&entry_td, "", opts);
                }

                let mut part_td = TextDiagram::new(0, 0, Vec::new());
                if item_num < item_tds.len() - 1 {
                    let gap = (soil_to_baseline as isize - item_td.entry as isize).max(0) as usize;
                    let soil_segment =
                        TextDiagram::new(0, 0, vec![repeat_char(p.line, item_td.width)])
                            .expand(0, 0, 0, gap, opts);
                    part_td = part_td.append_below(&soil_segment, &[], false, false, opts);
                }
                part_td = part_td.append_below(item_td, &[], true, true, opts);
                if item_num > 0 {
                    let gap =
                        (baseline_to_suil - (item_td.height as isize - item_td.entry as isize) + 1)
                            .max(0) as usize;
                    let suil_segment =
                        TextDiagram::new(0, 0, vec![repeat_char(p.line, item_td.width)])
                            .expand(0, 0, gap, 0, opts);
                    part_td = part_td.append_below(&suil_segment, &[], false, false, opts);
                }
                diagram_td = diagram_td.append_right(&part_td, "", opts);

                if item_num < item_tds.len() - 1 {
                    let suil_line = diagram_td.entry as isize + baseline_to_suil + 1;
                    let exit_line = diagram_td.exit as isize;
                    let line_from_prev_item = if item_num > 0 { p.line } else { ' ' };
                    let double_line = format!("{}{}", p.line, p.line);
                    let exit_td = match exit_line.cmp(&suil_line) {
                        std::cmp::Ordering::Less => TextDiagram::from_runs(
                            diagram_td.exit,
                            diagram_td.entry,
                            2,
                            &[
                                (&double_line, 1),
                                ("  ", exit_line - 1),
                                (&format!("{}{}", p.line, p.roundcorner_top_right), 1),
                                (&format!(" {}", p.line_vertical), suil_line - exit_line - 1),
                                (
                                    &format!("{}{}", line_from_prev_item, p.roundcorner_bot_left),
                                    1,
                                ),
                            ],
                        ),
                        std::cmp::Ordering::Equal => TextDiagram::from_runs(
                            diagram_td.exit,
                            diagram_td.entry,
                            2,
                            &[(&double_line, 1), ("  ", exit_line - 1), (&double_line, 1)],
                        ),
                        std::cmp::Ordering::Greater => TextDiagram::from_runs(
                            diagram_td.exit,
                            diagram_td.entry,
                            2,
                            &[
                                (&double_line, 1),
                                ("  ", suil_line - 1),
                                (
                                    &format!("{}{}", line_from_prev_item, p.roundcorner_top_left),
                                    1,
                                ),
                                (&format!(" {}", p.line_vertical), exit_line - suil_line - 1),
                                (&format!("{}{}", p.line, p.roundcorner_bot_right), 1),
                            ],
                        ),
                    };
                    diagram_td = diagram_td.append_right(&exit_td, "", opts);
                } else {
                    let line_from_exit = if diagram_td.exit != diagram_td.entry {
                        ' '
                    } else {
                        p.line
                    };
                    let vert = format!(" {}", p.line_vertical);
                    let bot_right = format!("{}{}", p.line, p.roundcorner_bot_right);
                    let exit_drop = diagram_td.exit as isize - diagram_td.entry as isize;
                    let exit_td = TextDiagram::from_runs(
                        diagram_td.exit - diagram_td.entry,
                        0,
                        2,
                        &[
                            (&format!("{}{}", line_from_exit, p.roundcorner_top_left), 1),
                            (&vert, exit_drop - 1),
                            (&bot_right, isize::from(diagram_td.exit != diagram_td.entry)),
                            (&vert, baseline_to_suil - exit_drop),
                            (&bot_right, 1),
                        ],
                    );
                    diagram_td = diagram_td.append_right(&exit_td, "", opts);
                }
            }

            diagram_td
        }

        Node::OneOrMore(oom) => {
            let item_td = node_to_text_diagram(&oom.item, opts);
            let repeat_td = node_to_text_diagram(&oom.repeat, opts);
            let item_and_repeat_td = item_td.append_below(&repeat_td, &[], false, false, opts);

            let mut left_lines: Vec<String> = Vec::new();
            left_lines.push(format!("{}{}", p.repeat_top_left, p.line));
            push_n(
                &mut left_lines,
                format!("{} ", p.repeat_left),
                (item_td.height as isize - item_td.entry as isize) + repeat_td.entry as isize - 1,
            );
            left_lines.push(format!("{}{}", p.repeat_bot_left, p.line));
            let left_td =
                TextDiagram::new(0, 0, left_lines).append_right(&item_and_repeat_td, "", opts);

            let mut right_lines: Vec<String> = Vec::new();
            right_lines.push(format!("{}{}", p.line, p.repeat_top_right));
            push_n(
                &mut right_lines,
                format!(" {}", p.repeat_right),
                (item_td.height as isize - item_td.exit as isize) + repeat_td.exit as isize - 1,
            );
            right_lines.push(format!("{}{}", p.line, p.repeat_bot_right));
            let right_td = TextDiagram::new(0, 0, right_lines);
            left_td.append_right(&right_td, "", opts)
        }

        Node::Group(g) => {
            let item_td = node_to_text_diagram(&g.item, opts);
            let mut diagram_td = TextDiagram::roundrect(&item_td, true, opts);
            if let Some(label) = &g.label {
                let mut label_td = node_to_text_diagram(label, opts);
                if label_td.width < diagram_td.width {
                    let (left_gap, right_gap) =
                        gaps(diagram_td.width, label_td.width, opts.internal_alignment)
                            .expect("valid gaps");
                    label_td = label_td.pad_horizontal(left_gap, right_gap);
                } else if diagram_td.width < label_td.width {
                    diagram_td = diagram_td
                        .expand_width(label_td.width, opts)
                        .expect("valid expand_width");
                }
                diagram_td = label_td
                    .append_below(&diagram_td, &[], true, true, opts)
                    .expand(0, 0, 1, 0, opts);
            }
            diagram_td
        }
    }
}
