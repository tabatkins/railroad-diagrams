//! Cross-language parity runner invoked by `python/tests/check_parity.py`.
//!
//! Uses a tiny self-contained JSON parser/encoder so the crate keeps zero extra dependencies.

use std::collections::BTreeMap;
use std::fmt::Write as _;

use railroad_diagrams::*;

#[derive(Debug)]
enum Json {
    Null,
    Bool(bool),
    Num(f64),
    Str(String),
    Arr(Vec<Json>),
    Obj(BTreeMap<String, Json>),
}

impl Json {
    fn as_str(&self) -> &str {
        match self {
            Json::Str(s) => s,
            other => panic!("expected string, got {other:?}"),
        }
    }

    fn as_f64(&self) -> f64 {
        match self {
            Json::Num(n) => *n,
            other => panic!("expected number, got {other:?}"),
        }
    }

    fn as_usize(&self) -> usize {
        self.as_f64() as usize
    }

    fn as_bool(&self) -> bool {
        match self {
            Json::Bool(b) => *b,
            other => panic!("expected bool, got {other:?}"),
        }
    }

    fn as_arr(&self) -> &[Json] {
        match self {
            Json::Arr(a) => a,
            other => panic!("expected array, got {other:?}"),
        }
    }

    fn as_obj(&self) -> &BTreeMap<String, Json> {
        match self {
            Json::Obj(o) => o,
            other => panic!("expected object, got {other:?}"),
        }
    }
}

struct JsonParser<'a> {
    bytes: &'a [u8],
    pos: usize,
}

impl<'a> JsonParser<'a> {
    fn new(input: &'a str) -> Self {
        Self {
            bytes: input.as_bytes(),
            pos: 0,
        }
    }

    fn skip_ws(&mut self) {
        while self.pos < self.bytes.len() && self.bytes[self.pos].is_ascii_whitespace() {
            self.pos += 1;
        }
    }

    fn peek(&mut self) -> Option<u8> {
        self.skip_ws();
        self.bytes.get(self.pos).copied()
    }

    fn expect(&mut self, ch: u8) {
        self.skip_ws();
        assert_eq!(self.bytes[self.pos], ch, "expected {}", ch as char);
        self.pos += 1;
    }

    fn parse_value(&mut self) -> Json {
        match self.peek().expect("unexpected EOF") {
            b'"' => Json::Str(self.parse_string()),
            b'[' => self.parse_array(),
            b'{' => self.parse_object(),
            b't' => {
                assert_eq!(&self.bytes[self.pos..self.pos + 4], b"true");
                self.pos += 4;
                Json::Bool(true)
            }
            b'f' => {
                assert_eq!(&self.bytes[self.pos..self.pos + 5], b"false");
                self.pos += 5;
                Json::Bool(false)
            }
            b'n' => {
                assert_eq!(&self.bytes[self.pos..self.pos + 4], b"null");
                self.pos += 4;
                Json::Null
            }
            _ => self.parse_number(),
        }
    }

    fn parse_string(&mut self) -> String {
        self.expect(b'"');
        let mut out = String::new();
        while self.pos < self.bytes.len() {
            let b = self.bytes[self.pos];
            self.pos += 1;
            if b == b'"' {
                return out;
            }
            if b == b'\\' {
                let esc = self.bytes[self.pos];
                self.pos += 1;
                match esc {
                    b'"' => out.push('"'),
                    b'\\' => out.push('\\'),
                    b'/' => out.push('/'),
                    b'b' => out.push('\u{0008}'),
                    b'f' => out.push('\u{000c}'),
                    b'n' => out.push('\n'),
                    b'r' => out.push('\r'),
                    b't' => out.push('\t'),
                    b'u' => {
                        let hex = std::str::from_utf8(&self.bytes[self.pos..self.pos + 4]).unwrap();
                        self.pos += 4;
                        let code = u16::from_str_radix(hex, 16).unwrap();
                        if (0xD800..=0xDBFF).contains(&code) {
                            assert_eq!(&self.bytes[self.pos..self.pos + 2], b"\\u");
                            self.pos += 2;
                            let low_hex =
                                std::str::from_utf8(&self.bytes[self.pos..self.pos + 4]).unwrap();
                            self.pos += 4;
                            let low = u16::from_str_radix(low_hex, 16).unwrap();
                            let cp =
                                0x10000 + (((code as u32 - 0xD800) << 10) | (low as u32 - 0xDC00));
                            out.push(char::from_u32(cp).unwrap());
                        } else {
                            out.push(char::from_u32(code as u32).unwrap());
                        }
                    }
                    other => panic!("unexpected escape \\{}", other as char),
                }
            } else {
                // Re-decode UTF-8 scalar value starting at self.pos - 1.
                let start = self.pos - 1;
                let s = std::str::from_utf8(&self.bytes[start..]).unwrap();
                let ch = s.chars().next().unwrap();
                self.pos = start + ch.len_utf8();
                out.push(ch);
            }
        }
        panic!("unterminated JSON string");
    }

    fn parse_number(&mut self) -> Json {
        self.skip_ws();
        let start = self.pos;
        while self.pos < self.bytes.len()
            && matches!(
                self.bytes[self.pos],
                b'0'..=b'9' | b'-' | b'+' | b'.' | b'e' | b'E'
            )
        {
            self.pos += 1;
        }
        let s = std::str::from_utf8(&self.bytes[start..self.pos]).unwrap();
        Json::Num(s.parse().unwrap())
    }

    fn parse_array(&mut self) -> Json {
        self.expect(b'[');
        let mut items = Vec::new();
        if self.peek() == Some(b']') {
            self.pos += 1;
            return Json::Arr(items);
        }
        loop {
            items.push(self.parse_value());
            match self.peek() {
                Some(b',') => self.pos += 1,
                Some(b']') => {
                    self.pos += 1;
                    return Json::Arr(items);
                }
                other => panic!("unexpected token in array: {other:?}"),
            }
        }
    }

    fn parse_object(&mut self) -> Json {
        self.expect(b'{');
        let mut map = BTreeMap::new();
        if self.peek() == Some(b'}') {
            self.pos += 1;
            return Json::Obj(map);
        }
        loop {
            let key = self.parse_string();
            self.expect(b':');
            let val = self.parse_value();
            map.insert(key, val);
            match self.peek() {
                Some(b',') => self.pos += 1,
                Some(b'}') => {
                    self.pos += 1;
                    return Json::Obj(map);
                }
                other => panic!("unexpected token in object: {other:?}"),
            }
        }
    }
}

fn encode_json_str(s: &str, out: &mut String) {
    out.push('"');
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => {
                let _ = write!(out, "\\u{:04x}", c as u32);
            }
            c => out.push(c),
        }
    }
    out.push('"');
}

fn split_style(args: &[Json]) -> (&[Json], Option<&str>) {
    if let Some((Json::Obj(obj), rest)) = args.split_last() {
        (rest, Some(obj["style"].as_str()))
    } else {
        (args, None)
    }
}

fn build_diagram(spec: &Json) -> Diagram {
    let arr = spec.as_arr();
    let kind = arr[0].as_str();
    let (args, css) = split_style(&arr[1..]);
    let d = match kind {
        "Diagram" => Diagram::new(args.iter().map(build_node)),
        "ComplexDiagram" => Diagram::complex(args.iter().map(build_node)),
        other => panic!("expected top-level Diagram, got {other}"),
    };
    match css {
        Some(s) => d.style(s),
        None => d,
    }
}

fn build_node(spec: &Json) -> Node {
    if let Json::Str(s) = spec {
        return Node::from(s.as_str());
    }
    let arr = spec.as_arr();
    let kind = arr[0].as_str();
    let (args, css) = split_style(&arr[1..]);
    let node = match kind {
        "Sequence" => sequence(args.iter().map(build_node)).into(),
        "Stack" => stack(args.iter().map(build_node)).into(),
        "OptionalSequence" => optional_sequence(args.iter().map(build_node)),
        "AlternatingSequence" => {
            AlternatingSequence::try_from_items(args.iter().map(build_node)).unwrap()
        }
        "Choice" => choice(args[0].as_usize(), args[1..].iter().map(build_node)).into(),
        "MultipleChoice" => {
            let mc_type = match args[1].as_str() {
                "any" => MultipleChoiceType::Any,
                "all" => MultipleChoiceType::All,
                other => panic!("unknown MultipleChoice type: {other}"),
            };
            multiple_choice(
                args[0].as_usize(),
                mc_type,
                args[2..].iter().map(build_node),
            )
            .into()
        }
        "HorizontalChoice" => horizontal_choice(args.iter().map(build_node)),
        "Optional" => {
            let skip = args.get(1).is_some_and(Json::as_bool);
            optional_with_skip(build_node(&args[0]), skip).into()
        }
        "OneOrMore" => {
            let rep = args.get(1).and_then(|v| match v {
                Json::Null => None,
                other => Some(build_node(other)),
            });
            OneOrMore::with_repeat(build_node(&args[0]), rep).into()
        }
        "ZeroOrMore" => {
            let rep = args.get(1).and_then(|v| match v {
                Json::Null => None,
                other => Some(build_node(other)),
            });
            let skip = args.get(2).is_some_and(Json::as_bool);
            zero_or_more_with(build_node(&args[0]), rep, skip).into()
        }
        "Group" => {
            let mut g = group(build_node(&args[0]));
            if let Some(lbl) = args.get(1) {
                match lbl {
                    Json::Null => {}
                    Json::Str(s) => g = g.label(s.as_str()),
                    other => g = g.label(build_node(other)),
                }
            }
            g.into()
        }
        "Start" => {
            let ty = match args[0].as_str() {
                "simple" => DiagramType::Simple,
                "complex" => DiagramType::Complex,
                other => panic!("unknown Start type: {other}"),
            };
            let mut s = Start::with_type(ty);
            if let Some(Json::Str(lbl)) = args.get(1) {
                s = s.label(lbl.as_str());
            }
            s.into()
        }
        "End" => {
            let ty = match args[0].as_str() {
                "simple" => DiagramType::Simple,
                "complex" => DiagramType::Complex,
                other => panic!("unknown End type: {other}"),
            };
            End::with_type(ty).into()
        }
        "Terminal" => {
            let mut t = terminal(args[0].as_str());
            if let Some(Json::Str(h)) = args.get(1)
                && !h.is_empty()
            {
                t = t.href(h.as_str());
            }
            if let Some(Json::Str(ti)) = args.get(2)
                && !ti.is_empty()
            {
                t = t.title(ti.as_str());
            }
            if let Some(Json::Str(c)) = args.get(3)
                && !c.is_empty()
            {
                t = t.class(c.as_str());
            }
            t.into()
        }
        "NonTerminal" => {
            let mut nt = non_terminal(args[0].as_str());
            if let Some(Json::Str(h)) = args.get(1)
                && !h.is_empty()
            {
                nt = nt.href(h.as_str());
            }
            if let Some(Json::Str(ti)) = args.get(2)
                && !ti.is_empty()
            {
                nt = nt.title(ti.as_str());
            }
            if let Some(Json::Str(c)) = args.get(3)
                && !c.is_empty()
            {
                nt = nt.class(c.as_str());
            }
            nt.into()
        }
        "Comment" => {
            let mut c = comment(args[0].as_str());
            if let Some(Json::Str(h)) = args.get(1)
                && !h.is_empty()
            {
                c = c.href(h.as_str());
            }
            if let Some(Json::Str(ti)) = args.get(2)
                && !ti.is_empty()
            {
                c = c.title(ti.as_str());
            }
            if let Some(Json::Str(cl)) = args.get(3)
                && !cl.is_empty()
            {
                c = c.class(cl.as_str());
            }
            c.into()
        }
        "Skip" => skip(),
        "Block" => block()
            .width(args[0].as_f64())
            .up(args[1].as_f64())
            .height(args[2].as_f64())
            .down(args[3].as_f64())
            .needs_space(args[4].as_bool())
            .into(),
        other => panic!("unknown spec kind: {other}"),
    };
    match css {
        Some(s) => node.style(s),
        None => node,
    }
}

fn main() {
    let mut cli_args = std::env::args().skip(1);
    let cases_json = cli_args.next().expect("cases JSON argument");
    let parser_cases_json = cli_args.next().expect("parser cases JSON argument");

    let cases = JsonParser::new(&cases_json).parse_value();
    let parser_cases = JsonParser::new(&parser_cases_json).parse_value();

    let mut results: BTreeMap<String, BTreeMap<&'static str, String>> = BTreeMap::new();

    for debug in [false, true] {
        for (align_name, align) in [
            ("center", Alignment::Center),
            ("left", Alignment::Left),
            ("right", Alignment::Right),
        ] {
            for (charset_name, parts) in
                [("unicode", TextParts::UNICODE), ("ascii", TextParts::ASCII)]
            {
                let opts = Options::default()
                    .with_debug(debug)
                    .with_internal_alignment(align)
                    .with_text_parts(parts);
                for case in cases.as_arr() {
                    let obj = case.as_obj();
                    let name = obj["name"].as_str();
                    let mut case_opts = if let Some(schemes) = obj.get("allowed_schemes") {
                        opts.clone()
                            .with_allowed_schemes(schemes.as_arr().iter().map(Json::as_str))
                    } else {
                        opts.clone()
                    };
                    if let Some(allow_style) = obj.get("allow_style") {
                        case_opts = case_opts.with_allow_style(allow_style.as_bool());
                    }
                    let d = build_diagram(&obj["spec"]);
                    let key = format!(
                        "{name}|debug={}|{align_name}|{charset_name}",
                        if debug { "True" } else { "False" }
                    );
                    let mut entry = BTreeMap::new();
                    entry.insert("svg", d.to_svg_with(&case_opts, Padding::default()));
                    entry.insert("text", d.to_text_with(&case_opts));
                    if !debug && align == Alignment::Center && charset_name == "unicode" {
                        entry.insert(
                            "standalone",
                            d.to_standalone_with(None, &case_opts, Padding::default()),
                        );
                        entry.insert(
                            "standalone_custom",
                            d.to_standalone_with(
                                Some(":scope { fill: red; }"),
                                &case_opts,
                                Padding::default(),
                            ),
                        );
                        entry.insert(
                            "standalone_nocss",
                            d.to_standalone_with(Some(""), &case_opts, Padding::default()),
                        );
                    }
                    results.insert(key, entry);
                }
            }
        }
    }

    let allow_style_opts = Options::default().with_allow_style(true);
    for pcase in parser_cases.as_arr() {
        let obj = pcase.as_obj();
        let name = obj["name"].as_str();
        let syntax: Syntax = obj["syntax"].as_str().parse().unwrap();
        let source = obj["source"].as_str();
        let d = parse(source, syntax).unwrap();
        let mut entry = BTreeMap::new();
        entry.insert("detected", detect_syntax(source).as_str().to_string());
        entry.insert("svg", d.to_svg());
        entry.insert(
            "svg_allow_style",
            d.to_svg_with(&allow_style_opts, Padding::default()),
        );
        entry.insert("standalone", d.to_standalone());
        entry.insert(
            "standalone_allow_style",
            d.to_standalone_with(None, &allow_style_opts, Padding::default()),
        );
        entry.insert("unicode", d.to_text_with(&Options::unicode()));
        entry.insert("ascii", d.to_text_with(&Options::ascii()));
        results.insert(format!("parser:{name}"), entry);
    }

    let mut out = String::new();
    out.push('{');
    for (i, (k, map)) in results.iter().enumerate() {
        if i > 0 {
            out.push(',');
        }
        encode_json_str(k, &mut out);
        out.push_str(":{");
        for (j, (fk, fv)) in map.iter().enumerate() {
            if j > 0 {
                out.push(',');
            }
            encode_json_str(fk, &mut out);
            out.push(':');
            encode_json_str(fv, &mut out);
        }
        out.push('}');
    }
    out.push('}');
    print!("{out}");
}
