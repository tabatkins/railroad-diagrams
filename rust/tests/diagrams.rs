use std::io::Write;
use std::process::{Command, Stdio};

use railroad_diagrams::*;

#[test]
fn basic_diagram_outputs_svg() {
    let d = diagram([Node::from("foo"), choice(0, ["bar", "baz"]).into()]);
    let svg = d.to_svg();
    assert_eq!(d.to_string(), svg);

    let mut buf = String::new();
    d.write_svg(&mut buf).unwrap();
    assert_eq!(buf, svg);

    assert!(svg.starts_with("<svg "));
    assert!(svg.contains("class=\"railroad-diagram\""));
    assert!(svg.contains("width=\""));
    assert!(svg.contains("height=\""));
    assert!(svg.contains("viewBox=\"0 0 "));
    assert!(!svg.contains("xmlns="));
    assert!(svg.trim_end().ends_with("</svg>"));
}

#[test]
fn standalone_svg_css_and_no_mutation() {
    let d = diagram([Node::from("foo"), non_terminal("bar").into()]);
    let standalone = d.to_standalone();
    assert!(standalone.contains("xmlns=\"http://www.w3.org/2000/svg\""));
    assert!(standalone.contains("xmlns:xlink=\"http://www.w3.org/1999/xlink\""));
    assert_eq!(standalone.matches("<style>").count(), 1);
    let after_open = standalone.split_once('\n').unwrap().1;
    assert!(after_open.starts_with("<style>/* <![CDATA[ */\n@scope {\n:scope {\n"));
    assert!(standalone.contains("\npath {\n"));
    assert!(standalone.contains("\ng.diagram-text:hover path.diagram-text {\n"));
    assert!(standalone.contains("}\n}\n/* ]]> */\n</style>\n<g "));
    assert!(!standalone.contains("svg.railroad-diagram"));
    assert!(DEFAULT_STYLE.contains("svg.railroad-diagram {"));
    assert!(DEFAULT_STYLE.contains("path.diagram-text"));

    // Subsequent inline rendering must not contain standalone attributes or style.
    let inline = d.to_svg();
    assert!(!inline.contains("<style>"));
    assert!(!inline.contains("xmlns="));

    // Custom CSS overrides DEFAULT_STYLE and is wrapped in @scope as the first child of <svg>.
    let custom = d.to_standalone_with(
        Some(":scope { fill: red; }"),
        &Options::default(),
        Padding::default(),
    );
    let custom_after_open = custom.split_once('\n').unwrap().1;
    assert!(custom_after_open.starts_with(
        "<style>/* <![CDATA[ */\n@scope {\n:scope { fill: red; }\n}\n/* ]]> */\n</style>\n<g "
    ));
    assert!(!custom.contains("hsl(30,20%,95%)"));

    // Empty string omits <style> altogether.
    let no_css = d.to_standalone_with(Some(""), &Options::default(), Padding::default());
    assert!(!no_css.contains("<style>"));
    assert!(no_css.contains("xmlns=\"http://www.w3.org/2000/svg\""));

    // write_standalone matches to_standalone.
    let mut buf = String::new();
    d.write_standalone(&mut buf).unwrap();
    assert_eq!(buf, standalone);
}

#[test]
fn complex_diagram_and_explicit_start() {
    let d1 = Diagram::with_type(DiagramType::Complex, ["a"]);
    let d2 = complex_diagram(["a"]);
    assert_eq!(d1.diagram_type(), DiagramType::Complex);
    assert_eq!(d1.to_svg(), d2.to_svg());
    assert_eq!(d1.to_text(), d2.to_text());

    let d3 = complex_diagram([Start::complex().label("Rule").into(), Node::from("a")]);
    assert!(d3.to_svg().contains("Rule"));
    assert!(d3.to_text().contains("Rule"));
}

#[test]
fn empty_diagrams_and_sequence() {
    let cases = [
        Diagram::new(std::iter::empty::<Node>()),
        Diagram::complex(std::iter::empty::<Node>()),
        diagram([sequence(std::iter::empty::<Node>())]),
    ];
    for d in &cases {
        let svg = d.to_svg();
        assert!(svg.starts_with("<svg "));
        assert!(svg.trim_end().ends_with("</svg>"));
        assert!(!d.to_text().trim().is_empty());
    }
}

#[test]
fn leaf_classes_href_and_title() {
    let d = diagram(nodes![
        terminal("t").href("#t").title("term tip").class("custom"),
        non_terminal("nt").href("#nt").title("nt tip"),
        comment("c").href("#c").title("comment tip").class("note"),
    ]);
    let svg = d.to_standalone();
    assert!(svg.contains("class=\"terminal custom\""));
    assert!(svg.contains("class=\"non-terminal\""));
    assert!(svg.contains("class=\"comment note\""));
    assert_eq!(svg.matches("<a xlink:href=").count(), 3);
    assert!(svg.contains("<title>term tip</title>"));
    assert!(svg.contains("<title>nt tip</title>"));
    assert!(svg.contains("<title>comment tip</title>"));
}

#[test]
fn default_leaf_classes_have_no_trailing_space() {
    let d = diagram(nodes![terminal("a"), non_terminal("b"), comment("c")]);
    let svg = d.to_svg();
    assert!(svg.contains("class=\"terminal\""));
    assert!(svg.contains("class=\"non-terminal\""));
    assert!(svg.contains("class=\"comment\""));
}

#[test]
fn block_component() {
    let b = block()
        .width(60.0)
        .up(20.0)
        .height(10.0)
        .down(15.0)
        .needs_space(false);
    assert_eq!(b.width, 60.0);
    assert_eq!(b.up, 20.0);
    assert_eq!(b.height, 10.0);
    assert_eq!(b.down, 15.0);
    assert!(!b.needs_space);
    let d = diagram([b]);
    assert!(d.to_svg().contains("width=\"60\""));

    let clamped = block()
        .width(-10.0)
        .up(-0.0)
        .height(10_000.0)
        .down(25_000.0);
    assert_eq!(
        (clamped.width, clamped.up, clamped.height, clamped.down),
        (0.0, 0.0, 10_000.0, 10_000.0)
    );
    assert!(clamped.up.is_sign_positive());

    let extreme = block()
        .width(f64::NAN)
        .up(f64::NEG_INFINITY)
        .height(f64::INFINITY)
        .down(1e308);
    assert_eq!(
        (extreme.width, extreme.up, extreme.height, extreme.down),
        (0.0, 0.0, 10_000.0, 10_000.0)
    );

    let fractional = block().width(0.5).up(9999.5).height(10_000.5).down(-1e308);
    assert_eq!(
        (
            fractional.width,
            fractional.up,
            fractional.height,
            fractional.down
        ),
        (0.5, 9999.5, 10_000.0, 0.0)
    );

    // Directly constructed or mutated fields are also clamped during SVG layout.
    let raw = Block {
        width: -5.0,
        up: 20_000.0,
        height: f64::NAN,
        down: f64::INFINITY,
        ..Default::default()
    };
    let svg = diagram([raw]).to_svg();
    let rect_line = svg.lines().find(|l| l.starts_with("<rect ")).unwrap();
    assert!(rect_line.contains("width=\"0\""), "{rect_line}");
    assert!(rect_line.contains("height=\"20000\""), "{rect_line}");
}

#[test]
fn optional_and_zero_or_more_skip_values() {
    assert_eq!(
        diagram([optional("a")]).to_svg(),
        diagram([optional_with_skip("a", false)]).to_svg()
    );
    assert_eq!(
        diagram([optional_skip("a")]).to_svg(),
        diagram([optional_with_skip("a", true)]).to_svg()
    );
    assert_ne!(
        diagram([optional("a")]).to_svg(),
        diagram([optional_skip("a")]).to_svg()
    );
    assert_ne!(
        diagram([zero_or_more_with("a", Some(",".into()), false)]).to_svg(),
        diagram([zero_or_more_with("a", Some(",".into()), true)]).to_svg()
    );
}

#[test]
fn single_item_fallbacks_and_validation() {
    assert!(matches!(optional_sequence(["a"]), Node::Sequence(_)));
    assert!(matches!(
        AlternatingSequence::try_from_items(["a"]).unwrap(),
        Node::Sequence(_)
    ));
    assert!(matches!(horizontal_choice(["a"]), Node::Sequence(_)));

    assert!(Stack::try_new(std::iter::empty::<Node>()).is_err());
    assert!(OptionalSequence::try_new(std::iter::empty::<Node>()).is_err());
    assert!(AlternatingSequence::try_from_items(std::iter::empty::<Node>()).is_err());
    assert!(AlternatingSequence::try_from_items(["a", "b", "c"]).is_err());
    assert!(HorizontalChoice::try_new(std::iter::empty::<Node>()).is_err());
    assert!(Choice::try_new(2, ["a", "b"]).is_err());
    assert!(Choice::try_new(0, std::iter::empty::<Node>()).is_err());
    assert!(MultipleChoice::try_new(5, MultipleChoiceType::Any, ["a"]).is_err());
}

#[test]
fn all_containers_and_multiple_choice() {
    let d = diagram([
        sequence(["a", "b"]).into(),
        stack(["c", "d"]).into(),
        optional_sequence(["e", "f", "g"]),
        alternating_sequence("h", "i").into(),
        choice(1, ["j", "k", "l"]).into(),
        multiple_choice(0, MultipleChoiceType::Any, ["m", "n"]).into(),
        multiple_choice(1, MultipleChoiceType::All, ["o", "p", "q"]).into(),
        horizontal_choice(["r", "s", "t"]),
        optional("u").into(),
        one_or_more("v").repeat(",").into(),
        zero_or_more_with("w", Some(comment("sep").into()), false).into(),
        group("x").label("lbl").into(),
        group("y").into(),
        skip(),
        block().into(),
    ]);
    let standalone = d.to_standalone();
    assert!(standalone.starts_with("<svg "));
    assert!(standalone.contains("take one or more branches"));
    assert!(standalone.contains("take all branches"));
    for cls in [
        "railroad-diagram",
        "start",
        "end",
        "sequence",
        "stack",
        "optional-sequence",
        "alternating-sequence",
        "choice",
        "multiple-choice",
        "horizontal-choice",
        "one-or-more",
        "group",
        "terminal",
        "comment",
        "skip",
        "block",
    ] {
        assert!(
            standalone.contains(&format!("class=\"{cls}\"")),
            "missing class {cls:?}"
        );
    }
}

#[test]
fn horizontal_choice_svg_does_not_backtrack() {
    let term_svg = diagram([horizontal_choice(nodes![stack(["1", "2"]), "3"])]).to_svg();
    assert!(term_svg.contains(r#"d="M158.5 60h38.5a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10""#));
    assert!(term_svg.contains(r#"d="M138.5 80a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10""#));

    let comment_svg =
        diagram([horizontal_choice(nodes![stack(["1", "2"]), comment("x")])]).to_svg();
    assert!(comment_svg.contains(r#"d="M158.5 60h27a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10""#));

    let flat_block_svg = diagram([horizontal_choice(nodes![
        stack(["1", "2"]),
        block().width(40.0).up(0.0).height(0.0).down(0.0),
    ])])
    .to_svg();
    assert!(flat_block_svg.contains(r#"d="M158.5 60h50a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10""#));

    let skip_last_svg = diagram([horizontal_choice(nodes![stack(["1", "2"]), skip()])]).to_svg();
    assert!(skip_last_svg.contains(r#"d="M158.5 60h0a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10""#));
    assert!(skip_last_svg.contains("<g class=\"skip\">\n<path d=\"M158.5 40h10\" />\n</g>"));
    assert!(skip_last_svg.contains(r#"d="M168.5 40h10""#));

    let skip_first_svg = diagram([horizontal_choice(nodes![skip(), "a"])]).to_svg();
    assert!(skip_first_svg.contains(r#"d="M40 40a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10h0""#));
    assert!(skip_first_svg.contains("<g class=\"skip\">\n<path d=\"M50 40h10\" />\n</g>"));
    assert!(skip_first_svg.contains(r#"d="M60 20a10 10 0 0 1 10 10v0a10 10 0 0 0 10 10""#));
    assert!(skip_first_svg.contains(r#"d="M80 60h38.5a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10""#));

    let skip_ends_svg = diagram([horizontal_choice(nodes![skip(), "3", skip()])]).to_svg();
    assert!(skip_ends_svg.contains(r#"d="M40 40a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10h68.5""#));
    assert!(skip_ends_svg.contains(r#"d="M60 20a10 10 0 0 1 10 10v0a10 10 0 0 0 10 10""#));
    assert!(skip_ends_svg.contains(r#"d="M80 60h68.5a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10""#));
    assert!(skip_ends_svg.contains(r#"d="M128.5 40a10 10 0 0 1 10 10v0a10 10 0 0 0 10 10""#));

    let tall_last_svg = diagram([horizontal_choice(nodes![
        stack(["1", "2"]),
        block()
            .width(0.0)
            .up(0.0)
            .height(20.0)
            .down(0.0)
            .needs_space(false),
    ])])
    .to_svg();
    assert!(tall_last_svg.contains(r#"d="M158.5 68h0a10 10 0 0 0 10 -10v-8a10 10 0 0 1 10 -10""#));

    let level_svg = diagram([horizontal_choice(nodes![
        block().width(20.0).up(0.0).height(20.0).down(0.0),
        "3",
    ])])
    .to_svg();
    assert!(level_svg.contains(r#"d="M90 60h20""#));
    assert!(level_svg.contains(r#"d="M110 60h38.5a10 10 0 0 0 10 -10v0a10 10 0 0 1 10 -10""#));
}

#[test]
fn walk_preorder_depth_first() {
    let d = diagram(nodes![
        sequence(nodes![
            "a",
            group(one_or_more("b").repeat("c")).label("grp")
        ]),
        group("d"),
    ]);
    let mut visited = Vec::new();
    d.walk(|node| {
        let name = match node {
            Node::Start(_) => "Start",
            Node::End(_) => "End",
            Node::Sequence(_) => "Sequence",
            Node::Terminal(_) => "Terminal",
            Node::Group(_) => "Group",
            Node::OneOrMore(_) => "OneOrMore",
            Node::Comment(_) => "Comment",
            _ => "Other",
        };
        visited.push(name);
    });
    assert_eq!(
        visited,
        vec![
            "Start",
            "Sequence",
            "Terminal",
            "Group",
            "OneOrMore",
            "Terminal",
            "Terminal",
            "Comment",
            "Group",
            "Terminal",
            "End",
        ]
    );
}

#[test]
fn padding_variants() {
    let d = diagram(["a"]);
    let opts = Options::default();
    let extract = |svg: &str, attr: &str| -> f64 {
        let pat = format!("{attr}=\"");
        let start = svg.find(&pat).unwrap() + pat.len();
        let end = svg[start..].find('"').unwrap() + start;
        svg[start..end].parse().unwrap()
    };
    let s1 = d.to_svg_with(&opts, 10.0);
    let s2 = d.to_svg_with(&opts, (10.0, 20.0));
    let s3 = d.to_svg_with(&opts, (10.0, 20.0, 30.0));
    let s4 = d.to_svg_with(&opts, (10.0, 20.0, 30.0, 40.0));

    assert_eq!(extract(&s2, "width") - extract(&s1, "width"), 20.0);
    assert_eq!(extract(&s3, "height") - extract(&s2, "height"), 20.0);
    assert_eq!(extract(&s4, "width") - extract(&s3, "width"), 20.0);
}

#[test]
fn options_affect_svg_output() {
    let opts_left = Options::default()
        .with_debug(true)
        .with_diagram_class("custom-rr")
        .with_stroke_odd_pixel_length(false)
        .with_vs(12.0)
        .with_ar(15.0)
        .with_char_width(10.0)
        .with_comment_char_width(8.0)
        .with_internal_alignment(Alignment::Left);

    let d = diagram(nodes![
        choice(0, ["short", "much longer terminal"]),
        comment("note"),
    ]);
    let svg = d.to_svg_with(&opts_left, Padding::default());
    assert!(svg.contains("class=\"custom-rr\""));
    assert!(!svg.contains("translate(.5 .5)"));
    assert!(svg.contains("data-updown="));
    assert!(svg.contains("data-type=\"choice\""));
    assert!(svg.contains("data-type=\"comment\""));

    let opts_right = opts_left.with_internal_alignment(Alignment::Right);
    let svg_right = d.to_svg_with(&opts_right, Padding::default());
    assert_ne!(svg, svg_right);
}

#[test]
fn xml_escaping_and_number_formatting() {
    let d = diagram([terminal("<a & \"b\" 'c'>")
        .href("https://example.com?a=1&b=2<3>")
        .title("x & \"y\"")]);
    let svg = d.to_standalone();
    assert!(svg.contains("&lt;a &amp; \"b\" 'c'&gt;</text>"));
    assert!(svg.contains("xlink:href=\"https://example.com?a=1&amp;b=2&lt;3&gt;\""));
    assert!(svg.contains("<title>x &amp; \"y\"</title>"));
    assert!(svg.contains(" />"));
    assert!(!svg.contains(".0\""));
    assert!(!svg.contains("h0.0"));
}

#[test]
fn xml_illegal_chars_sanitized_in_svg() {
    let raw = "\x00\x01\x08\t\n\x0b\x0c\r\x0e\x1b\x1f \x7f\u{0080}\u{009f}\u{FFFD}\u{FFFE}\u{FFFF}\u{1F600}";
    let clean = "\u{FFFD}\u{FFFD}\u{FFFD}\t\n\u{FFFD}\u{FFFD}\r\u{FFFD}\u{FFFD}\u{FFFD} \x7f\u{0080}\u{009f}\u{FFFD}\u{FFFD}\u{FFFD}\u{1F600}";
    assert_eq!(
        escape_attr(&format!("{raw}&<>\"")),
        format!("{clean}&amp;&lt;&gt;&quot;")
    );
    assert_eq!(
        escape_html(&format!("{raw}&<>\"")),
        format!("{clean}&amp;&lt;&gt;\"")
    );

    let term = terminal(raw)
        .title(format!("tip:{raw}"))
        .class(format!("c:{raw}"));
    assert_eq!(term.text, raw);
    let style = format!("/* {raw} */]]></style\x0c>");
    let d = diagram(nodes![
        Start::simple().label(format!("lbl:{raw}")),
        term,
        non_terminal(format!("nt:{raw}")),
        comment(format!("cm:{raw}")),
    ])
    .style(style.clone());
    assert_eq!(d.style.as_deref(), Some(style.as_str()));

    let opts = Options::default()
        .with_allow_style(true)
        .with_diagram_class(format!("rr:{raw}"));
    let standalone_css = format!("/* stand:{raw} */");
    let svg = d.to_standalone_with(Some(&standalone_css), &opts, Padding::default());
    assert!(svg.contains(&format!("class=\"rr:{clean}\"")));
    assert!(svg.contains(&format!("class=\"terminal c:{clean}\"")));
    assert!(svg.contains(&format!(">{clean}</text>")));
    assert!(svg.contains(&format!("<title>tip:{clean}</title>")));
    assert!(svg.contains(&format!(">lbl:{clean}</text>")));
    assert!(svg.contains(&format!(">nt:{clean}</text>")));
    assert!(svg.contains(&format!(">cm:{clean}</text>")));
    assert!(svg.contains(&format!("/* {clean} */]]\\><\\/style\u{FFFD}>")));
    assert!(svg.contains(&format!("/* stand:{clean} */")));

    // Library to_text() output stays untouched.
    assert!(diagram(["a\x1b[31mb"]).to_text().contains("\x1b[31m"));
}

#[test]
fn subcomponent_text_and_inline_style() {
    let c: Node = choice(1, ["a", "b"]).into();
    assert_eq!(c.default_text(), c.to_text());
    assert!(c.to_text().contains('a'));
    let mut buf = String::new();
    c.write_text(&mut buf).unwrap();
    assert_eq!(buf, c.to_text());

    assert!(!Options::default().allow_style);
    let allow_style = Options::default().with_allow_style(true);
    assert_eq!(diagram(["foo"]).style, None);
    let d = diagram(["foo"]).style(":scope { background: white; }");
    assert_eq!(d.style.as_deref(), Some(":scope { background: white; }"));
    assert_eq!(d.to_svg(), diagram(["foo"]).to_svg());
    assert_eq!(d.to_standalone(), diagram(["foo"]).to_standalone());
    assert_eq!(
        d.to_standalone_with(
            Some("path { stroke: blue; }"),
            &Options::default(),
            Padding::default(),
        ),
        diagram(["foo"]).to_standalone_with(
            Some("path { stroke: blue; }"),
            &Options::default(),
            Padding::default(),
        ),
    );
    let style_block =
        "<style>/* <![CDATA[ */\n@scope {\n:scope { background: white; }\n}\n/* ]]> */\n</style>\n";
    let svg = d.to_svg_with(&allow_style, Padding::default());
    assert!(svg.ends_with(&format!("</g>\n{style_block}</svg>\n")));
    let standalone = d.to_standalone_with(None, &allow_style, Padding::default());
    assert!(
        standalone
            .split_once('\n')
            .unwrap()
            .1
            .starts_with("<style>/* <![CDATA[ */\n@scope {\n:scope {\n")
    );
    assert!(standalone.ends_with(&format!("</g>\n{style_block}</svg>\n")));
    assert_eq!(d.to_text(), diagram(["foo"]).to_text());

    let cd = complex_diagram(["foo"]).style(":scope { color: teal; }");
    assert_eq!(cd.style.as_deref(), Some(":scope { color: teal; }"));
    assert!(
        cd.to_svg_with(&allow_style, Padding::default())
            .contains("@scope {\n:scope { color: teal; }\n}")
    );
    assert!(
        !diagram(nodes![sequence(["a"]).style(""), terminal("b").style("")])
            .style("")
            .to_svg_with(&allow_style, Padding::default())
            .contains("<style")
    );
    assert!(
        diagram(["foo"])
            .to_svg()
            .contains("<g class=\"end\">\n<path d=\"")
    );

    let nested = diagram(nodes![
        start().label("s").style("/* start */"),
        terminal("t").style("/* term */"),
        non_terminal("nt").style("/* nt */"),
        comment("cm").style("/* comment */"),
        skip(),
        block().style("/* block */"),
        sequence(["a", "b"]).style("path { stroke: red; }"),
        stack(["s1", "s2"]).style("/* stack */"),
        optional_sequence(["o1", "o2"]).style("/* optseq */"),
        alternating_sequence("x", "y").style("/* altseq */"),
        choice(0, ["c"]).style("rect { fill: pink; }"),
        multiple_choice(0, MultipleChoiceType::Any, ["m1", "m2"]).style("/* mchoice */"),
        horizontal_choice(["h1", "h2"]).style("/* hchoice */"),
        optional("opt").style("/* opt */"),
        one_or_more("p").repeat(",").style("/* plus */"),
        zero_or_more_with("z", Some(",".into()), true).style("/* star */"),
        group("d").label("lbl").style("text { fill: green; }"),
        end().style("/* end */"),
    ])
    .style(":scope { background: ivory; }");
    let unstyled = diagram(nodes![
        start().label("s"),
        terminal("t"),
        non_terminal("nt"),
        comment("cm"),
        skip(),
        block(),
        sequence(["a", "b"]),
        stack(["s1", "s2"]),
        optional_sequence(["o1", "o2"]),
        alternating_sequence("x", "y"),
        choice(0, ["c"]),
        multiple_choice(0, MultipleChoiceType::Any, ["m1", "m2"]),
        horizontal_choice(["h1", "h2"]),
        optional("opt"),
        one_or_more("p").repeat(","),
        zero_or_more_with("z", Some(",".into()), true),
        group("d").label("lbl"),
        end(),
    ]);
    assert_eq!(nested.to_svg(), unstyled.to_svg());
    assert!(!nested.to_svg().contains("<style"));
    assert_eq!(nested.to_text(), unstyled.to_text());
    let mut nested_kinds = Vec::new();
    let mut unstyled_kinds = Vec::new();
    nested.walk(|n| nested_kinds.push(std::mem::discriminant(n)));
    unstyled.walk(|n| unstyled_kinds.push(std::mem::discriminant(n)));
    assert_eq!(nested_kinds, unstyled_kinds);
    assert_eq!(nested.to_standalone().matches("<style>").count(), 1);
    let nested_svg = nested.to_svg_with(&allow_style, Padding::default());
    assert_eq!(nested_svg.matches("<style>").count(), 18);
    for css in [
        "/* start */",
        "/* term */",
        "/* nt */",
        "/* comment */",
        "/* block */",
        "/* end */",
        "path { stroke: red; }",
        "/* stack */",
        "/* optseq */",
        "/* altseq */",
        "rect { fill: pink; }",
        "/* mchoice */",
        "/* hchoice */",
        "/* opt */",
        "/* plus */",
        "/* star */",
        "text { fill: green; }",
    ] {
        assert!(
            nested_svg.contains(&format!("@scope {{\n{css}\n}}")),
            "{css}"
        );
    }
    assert!(nested_svg.ends_with(
        "</g>\n<style>/* <![CDATA[ */\n@scope {\n:scope { background: ivory; }\n}\n/* ]]> */\n</style>\n</svg>\n"
    ));

    // Node::style works on single-item Sequence fallbacks and AlternatingSequence,
    // and is a no-op on Node::Skip (which stays a Copy unit struct).
    for single in [
        optional_sequence(["a"]).style("/* one */"),
        horizontal_choice(["a"]).style("/* one */"),
        AlternatingSequence::try_from_items(["a"])
            .unwrap()
            .style("/* one */"),
    ] {
        match &single {
            Node::Sequence(s) => assert_eq!(s.style.as_deref(), Some("/* one */")),
            other => panic!("expected Sequence fallback, got {other:?}"),
        }
        assert!(
            diagram([single])
                .to_svg_with(&allow_style, Padding::default())
                .contains("@scope {\n/* one */\n}")
        );
    }
    match AlternatingSequence::try_from_items(["a", "b"])
        .unwrap()
        .style("/* two */")
    {
        Node::AlternatingSequence(s) => assert_eq!(s.style.as_deref(), Some("/* two */")),
        other => panic!("expected AlternatingSequence, got {other:?}"),
    }
    assert_eq!(skip().style("/* sk */"), Node::Skip);
    let s = Skip;
    assert_eq!(Node::from(s), Node::from(s));
}

#[test]
fn style_escaping_prevents_markup_injection() {
    let cases = [
        (
            "]]></style><script>alert(1)</script>",
            r"]]\><\/style><script>alert(1)<\/script>",
        ),
        (
            "/* ]]> */<script>alert(1)</script><![CDATA[",
            r"/* ]]\> */<script>alert(1)<\/script><![CDATA[",
        ),
        (
            "]]]]><img src=x onerror=alert(1)>",
            r"]]]]\><img src=x onerror=alert(1)>",
        ),
        (
            "</style><script>1</script></STYLE ></StYlE/x></style\n></style\t></style\x0c></ style></svg><<//style>",
            "<\\/style><script>1<\\/script><\\/STYLE ><\\/StYlE/x><\\/style\n><\\/style\t><\\/style\u{FFFD}><\\/ style><\\/svg><<\\//style>",
        ),
        (
            r#"text::after { content: "\</style> \\</style> \]]> \\]]>"; }"#,
            r#"text::after { content: "\<\/style> \\<\/style> \]]\> \\]]\>"; }"#,
        ),
        (
            r#"text::after { content: "<\/style> ]]\>"; }"#,
            r#"text::after { content: "<\/style> ]]\>"; }"#,
        ),
        ("", ""),
        ("/* unclosed", "/* unclosed"),
        ("trailing ]]", "trailing ]]"),
        ("trailing <", "trailing <"),
        (
            "svg > g > path { fill: red; } g { & rect { fill: blue; } } @media (width < 600px) and (height <= 800px) { a[x=']'][y='1']>b { opacity: 1; } }",
            "svg > g > path { fill: red; } g { & rect { fill: blue; } } @media (width < 600px) and (height <= 800px) { a[x=']'][y='1']>b { opacity: 1; } }",
        ),
    ];

    let allow_style = Options::default().with_allow_style(true);
    for (css, expected_body) in cases {
        let d = diagram(["foo"]).style(css);
        assert_eq!(d.style.as_deref(), Some(css));
        assert!(!expected_body.contains("]]>"));
        assert!(!expected_body.contains("</"));
        assert!(!d.to_svg().contains("<style"));
        if css.is_empty() {
            assert!(
                !d.to_svg_with(&allow_style, Padding::default())
                    .contains("<style")
            );
            assert!(
                !diagram(["foo"])
                    .to_standalone_with(Some(css), &Options::default(), Padding::default())
                    .contains("<style")
            );
            continue;
        }
        let expected_block = format!(
            "<style>/* <![CDATA[ */\n@scope {{\n{expected_body}\n}}\n/* ]]> */\n</style>\n"
        );

        let outputs = [
            d.to_svg_with(&allow_style, Padding::default()),
            diagram(["foo"]).to_standalone_with(Some(css), &Options::default(), Padding::default()),
        ];
        for svg in outputs {
            assert!(
                svg.contains(&expected_block),
                "missing expected block for {css:?}"
            );
            assert_eq!(svg.matches("]]>").count(), 1);
            assert_eq!(svg.to_ascii_lowercase().matches("</style").count(), 1);
        }
    }
}

#[test]
fn href_scheme_filtering_and_allowed_schemes() {
    let allowed = [
        "http://example.com",
        "https://example.com/path?a=1&b=2#frag",
        "HTTP://example.com",
        "HTTPS://example.com:8443/x",
        "http://[::1]:8080/a",
        "https://a.invalid/ok",
        "http://b.invalid/ok",
        "#t",
        "#javascript:alert(1)",
        "?javascript:alert(1)",
        "foo/bar.html",
        "foo/bar:baz",
        "./javascript:alert(1)",
        "../up",
        "/abs/path",
        "/a//b",
        "&#106;avascript:alert(1)",
    ];
    for href in allowed {
        let svg = diagram([terminal("x").href(href)]).to_svg();
        assert_eq!(
            svg.matches("<a xlink:href=").count(),
            1,
            "expected allowed: {href:?}"
        );
        assert!(
            !svg.contains("data-bad-url"),
            "unexpected data-bad-url for {href:?}"
        );
    }
    assert!(
        diagram([terminal("x").href("&#106;avascript:alert(1)")])
            .to_svg()
            .contains("xlink:href=\"&amp;#106;avascript:alert(1)\"")
    );

    let url_escaped = [
        (
            "https://example.com/\x00\x01\x08\t\n\x0b\x0c\r\x0e\x1f a%20b\x7f\u{FFFE}\u{FFFF}\u{1F600}?x=1&y=2<3>\"",
            "https://example.com/%00%01%08%09%0A%0B%0C%0D%0E%1F a%20b\x7f%EF%BF%BE%EF%BF%BF\u{1F600}?x=1&y=2<3>\"",
        ),
        ("java\x00script:alert(1)", "java%00script:alert(1)"),
        ("#sec\t1\n2\r3 4", "#sec%091%0A2%0D3 4"),
        ("\x01https://example.com", "%01https://example.com"),
        ("\x0bhttps://example.com", "%0Bhttps://example.com"),
        ("\nhttps://example.com", "https://example.com"),
        (
            " \t\n\x0c\rhttps://example.com/a b\r\n\t\x0c ",
            "https://example.com/a b",
        ),
        (" \x01https://example.com ", "%01https://example.com"),
        ("  \t\n  ", ""),
        ("\u{00a0}javascript:alert(1)", "\u{00a0}javascript:alert(1)"),
    ];
    for (raw, expected_href) in url_escaped {
        let node = terminal("x").href(raw);
        assert_eq!(node.href.as_deref(), Some(raw));
        let svg = diagram([node]).to_svg();
        let expected_attr = format!("xlink:href=\"{}\"", escape_attr(expected_href));
        assert!(
            svg.contains(&expected_attr),
            "unexpected escaped href for {raw:?}: {svg}"
        );
        assert!(!svg.contains("data-bad-url"));
    }
    assert_eq!(escape_attr("a\tb\nc\rd\x01"), "a\tb\nc\rd\u{FFFD}");

    let disallowed = [
        "javascript:alert(1)",
        "javascript:alert(1)\" onload=\"alert(2)&<x>",
        "javascript:",
        "JaVaScRiPt:alert(1)",
        "  javascript:alert(1)",
        "\x00javascript:alert(1)",
        "\x01javascript:alert(1)",
        "\x0b\x0cjavascript:alert(1)",
        "\x1fjavascript:alert(1)",
        "javascript:\x08\x0e\u{FFFE}\u{FFFF}\x7f\u{1F600}",
        "java\tscript:alert(1)",
        "java\nscript:alert(1)",
        "java\rscript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "vbscript:msgbox(1)",
        "file:///etc/passwd",
        "blob:https://example.com/123",
        "mailto:user@example.com",
        "tel:+15550100",
        "foo:bar",
        "//example.com",
        "//example.com/foo",
        "///example.com/foo",
        "//a.invalid",
        "//b.invalid",
        "//user@a.invalid",
        "//",
        "//?x",
        "//#x",
        r"/\example.com",
        r"\/example.com",
        r"\\example.com",
        "  //example.com",
        "/\t/example.com",
        "/\t\\example.com",
        "\x01/\\example.com",
        "http://",
        "https:",
        "http:",
        "http://[invalid",
        "//[invalid",
        "http://example.com:99999",
        "https://example.com:abc",
    ];
    let plain = diagram(nodes![
        terminal("t"),
        non_terminal("nt"),
        comment("c"),
        group("g").label(comment("lbl")),
    ])
    .to_svg();
    for href in disallowed {
        let node = terminal("t").href(href);
        assert_eq!(node.href.as_deref(), Some(href));
        let d = diagram(nodes![
            node,
            non_terminal("nt").href(href),
            comment("c").href(href),
            group("g").label(comment("lbl").href(href)),
        ]);
        let svg = d.to_svg();
        let sanitized = match href {
            "\x00javascript:alert(1)" => "\u{FFFD}javascript:alert(1)",
            "\x01javascript:alert(1)" => "\u{FFFD}javascript:alert(1)",
            "\x0b\x0cjavascript:alert(1)" => "\u{FFFD}\u{FFFD}javascript:alert(1)",
            "\x1fjavascript:alert(1)" => "\u{FFFD}javascript:alert(1)",
            "javascript:\x08\x0e\u{FFFE}\u{FFFF}\x7f\u{1F600}" => {
                "javascript:\u{FFFD}\u{FFFD}\u{FFFD}\u{FFFD}\x7f\u{1F600}"
            }
            "\x01/\\example.com" => "\u{FFFD}/\\example.com",
            other => other,
        };
        let attr = format!("data-bad-url=\"{}\"", escape_attr(sanitized));
        assert!(!svg.contains("<a "), "expected disallowed: {href:?}");
        assert!(!svg.contains("xlink:href"), "expected no href: {href:?}");
        assert_eq!(svg.matches(&format!("<text {attr} ")).count(), 2);
        assert_eq!(
            svg.matches(&format!("<text class=\"comment\" {attr} "))
                .count(),
            2
        );
        assert_eq!(svg.matches("data-bad-url=").count(), 4);
        assert_eq!(svg.replace(&format!(" {attr}"), ""), plain);
    }

    let d = diagram(nodes![
        terminal("http").href("http://example.com"),
        terminal("https").href("https://example.com"),
        terminal("mail").href("MAILTO:user@example.com"),
        terminal("tel").href("tel:+15550100"),
        terminal("js").href("javascript:alert(1)"),
        terminal("proto").href("//example.com"),
    ]);
    let opts = Options::default().with_allowed_schemes(["mailto", "TEL"]);
    assert_eq!(opts.allowed_schemes, vec!["mailto", "tel"]);
    let svg = d.to_svg_with(&opts, Padding::default());
    assert!(svg.contains("xlink:href=\"http://example.com\""));
    assert!(svg.contains("xlink:href=\"https://example.com\""));
    assert!(svg.contains("xlink:href=\"MAILTO:user@example.com\""));
    assert!(svg.contains("xlink:href=\"tel:+15550100\""));
    assert!(!svg.contains("xlink:href=\"javascript:alert(1)\""));
    assert!(!svg.contains("xlink:href=\"//example.com\""));
    assert!(svg.contains("data-bad-url=\"javascript:alert(1)\""));
    assert!(svg.contains("data-bad-url=\"//example.com\""));
    assert_eq!(svg.matches("data-bad-url=").count(), 2);

    let empty_svg = d.to_svg_with(
        &Options::default().with_allowed_schemes(std::iter::empty::<&str>()),
        Padding::default(),
    );
    assert!(empty_svg.contains("xlink:href=\"http://example.com\""));
    assert!(empty_svg.contains("xlink:href=\"https://example.com\""));
    assert_eq!(empty_svg.matches("<a xlink:href=").count(), 2);
    assert_eq!(empty_svg.matches("data-bad-url=").count(), 4);

    let colon_svg = d.to_svg_with(
        &Options::default().with_allowed_schemes(["mailto:"]),
        Padding::default(),
    );
    assert!(!colon_svg.contains("xlink:href=\"MAILTO:user@example.com\""));
    assert!(colon_svg.contains("data-bad-url=\"MAILTO:user@example.com\""));

    let mut mutated = Options::default();
    mutated.allowed_schemes.push("MAILTO".to_string());
    assert!(
        d.to_svg_with(&mutated, Padding::default())
            .contains("xlink:href=\"MAILTO:user@example.com\"")
    );
}

trait DefaultTextExt {
    fn default_text(&self) -> String;
}

impl DefaultTextExt for Node {
    fn default_text(&self) -> String {
        self.to_text_with(&Options::default())
    }
}

#[test]
fn cli_entrypoint_modes() {
    let bin = env!("CARGO_BIN_EXE_railroad-diagrams");
    for mode in ["svg", "standalone", "unicode", "ascii"] {
        let output = Command::new(bin)
            .args([
                mode,
                "-s",
                "dsl",
                "-e",
                "T: foo\nChoice: 0\n\tT: bar\n\tT: baz",
            ])
            .output()
            .expect("run CLI");
        assert!(output.status.success(), "CLI failed for mode {mode}");
        let stdout = String::from_utf8(output.stdout).unwrap();
        assert!(!stdout.trim().is_empty());
        if matches!(mode, "svg" | "standalone") {
            assert!(stdout.starts_with("<svg "));
        }
    }

    // Stdin input with auto-detection.
    let mut child = Command::new(bin)
        .args(["svg", "-s", "auto"])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .expect("spawn CLI");
    child
        .stdin
        .take()
        .unwrap()
        .write_all(b"T: hello\n")
        .unwrap();
    let out = child.wait_with_output().unwrap();
    assert!(out.status.success());
    assert_eq!(
        String::from_utf8(out.stdout).unwrap(),
        diagram(["hello"]).to_svg()
    );

    let expected_version = format!("railroad-diagrams {}\n", env!("CARGO_PKG_VERSION"));
    for flag in ["-V", "--version"] {
        let output = Command::new(bin).arg(flag).output().expect("run CLI");
        assert!(output.status.success(), "CLI failed for {flag}");
        assert_eq!(String::from_utf8(output.stdout).unwrap(), expected_version);
    }

    // Oversized text output exits cleanly with status 1 instead of panicking.
    let mut oversized = format!("Stack:\n\tT: {}\n", "x".repeat(2000));
    for _ in 0..300 {
        oversized.push_str("\tT: a\n");
    }
    for mode in ["unicode", "ascii"] {
        let mut child = Command::new(bin)
            .args([mode, "-s", "dsl"])
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .expect("spawn CLI");
        child
            .stdin
            .take()
            .unwrap()
            .write_all(oversized.as_bytes())
            .unwrap();
        let out = child.wait_with_output().unwrap();
        assert_eq!(out.status.code(), Some(1), "unexpected status for {mode}");
        assert!(out.stdout.is_empty());
        let stderr = String::from_utf8(out.stderr).unwrap();
        assert!(stderr.contains("max_text_cells"), "{stderr}");
        assert!(!stderr.contains("panicked"), "{stderr}");
    }
}

#[test]
fn cli_config_flags() {
    let bin = env!("CARGO_BIN_EXE_railroad-diagrams");
    let run = |args: &[&str]| Command::new(bin).args(args).output().expect("run CLI");

    let help = run(&["--help"]);
    assert!(help.status.success());
    let help_text = String::from_utf8(help.stdout).unwrap();
    for flag in ["--allow-style", "--allow-scheme", "--max-text-cells"] {
        assert!(help_text.contains(flag), "missing {flag} in --help");
    }

    // --allow-style applies to svg and standalone.
    let styled = "Style: path { stroke: red; }\nT: foo";
    for mode in ["svg", "standalone"] {
        let default_out = run(&[mode, "-s", "dsl", "-e", styled]);
        assert!(default_out.status.success());
        assert!(
            !String::from_utf8(default_out.stdout)
                .unwrap()
                .contains("stroke: red")
        );

        let allowed_out = run(&[mode, "-s", "dsl", "--allow-style", "-e", styled]);
        assert!(allowed_out.status.success());
        assert!(
            String::from_utf8(allowed_out.stdout)
                .unwrap()
                .contains("@scope {\npath { stroke: red; }\n}")
        );
    }

    // --allow-scheme is repeatable and case-insensitive; http/https stay allowed, others stay blocked.
    // (DSL splits on the first ':', so scheme-bearing hrefs use KDL; still check flag parsing without kdl.)
    assert!(
        run(&[
            "svg",
            "-s",
            "dsl",
            "--allow-scheme",
            "mailto",
            "--allow-scheme",
            "tel",
            "-e",
            "T #ok: a",
        ])
        .status
        .success()
    );
    #[cfg(feature = "kdl")]
    {
        let linked = concat!(
            "t \"mail\" href=\"mailto:a@example.com\"\n",
            "t \"call\" href=\"tel:+15550100\"\n",
            "t \"web\" href=\"https://example.com\"\n",
            "t \"bad\" href=\"javascript:alert(1)\"",
        );
        for mode in ["svg", "standalone"] {
            let default_out = run(&[mode, "-s", "kdl", "-e", linked]);
            assert!(default_out.status.success());
            let default_svg = String::from_utf8(default_out.stdout).unwrap();
            assert!(default_svg.contains(r#"data-bad-url="mailto:a@example.com""#));
            assert!(default_svg.contains(r#"data-bad-url="tel:+15550100""#));

            let allowed_out = run(&[
                mode,
                "-s",
                "kdl",
                "--allow-scheme",
                "MAILTO",
                "--allow-scheme",
                "tel",
                "-e",
                linked,
            ]);
            assert!(allowed_out.status.success());
            let allowed_svg = String::from_utf8(allowed_out.stdout).unwrap();
            assert!(allowed_svg.contains(r#"xlink:href="mailto:a@example.com""#));
            assert!(allowed_svg.contains(r#"xlink:href="tel:+15550100""#));
            assert!(allowed_svg.contains(r#"xlink:href="https://example.com""#));
            assert!(allowed_svg.contains(r#"data-bad-url="javascript:alert(1)""#));
        }
    }

    // --max-text-cells enforces exact bounds, treats 0 as 0, and supports 'none' (last wins).
    let td = diagram(["foo"]).to_text_diagram();
    let cells = td.width() * td.height();
    let exact = cells.to_string();
    let under = (cells - 1).to_string();
    for mode in ["unicode", "ascii"] {
        let ok = run(&[
            mode,
            "-s",
            "dsl",
            "--max-text-cells",
            &exact,
            "-e",
            "T: foo",
        ]);
        assert!(ok.status.success());
        assert!(!ok.stdout.is_empty());

        for limit in [under.as_str(), "0"] {
            let err = run(&[mode, "-s", "dsl", "--max-text-cells", limit, "-e", "T: foo"]);
            assert_eq!(err.status.code(), Some(1));
            assert!(err.stdout.is_empty());
            assert!(
                String::from_utf8(err.stderr)
                    .unwrap()
                    .contains("max_text_cells")
            );
        }

        let overridden = run(&[
            mode,
            "-s",
            "dsl",
            "--max-text-cells",
            "0",
            "--max-text-cells",
            "none",
            "-e",
            "T: foo",
        ]);
        assert!(overridden.status.success());
    }

    let oversized = format!("T: {}\n", "x".repeat(350_000));
    let mut child = Command::new(bin)
        .args(["ascii", "-s", "dsl", "--max-text-cells", "none"])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .expect("spawn CLI");
    child
        .stdin
        .take()
        .unwrap()
        .write_all(oversized.as_bytes())
        .unwrap();
    let uncapped = child.wait_with_output().unwrap();
    assert!(uncapped.status.success());
    assert!(uncapped.stdout.len() > 1_000_000);

    // Invalid and missing flag arguments exit with status 1.
    for args in [
        &["svg", "--allow-scheme", "", "-e", "T: foo"][..],
        &["svg", "--allow-scheme"][..],
        &["unicode", "--max-text-cells"][..],
    ] {
        let out = run(args);
        assert_eq!(out.status.code(), Some(1), "{args:?}");
        assert!(!out.stderr.is_empty());
    }
    for bad in [
        "-1",
        "",
        "1.5",
        "+5",
        "1_000",
        "1e5",
        "abc",
        "None",
        "\u{0661}\u{0662}",
    ] {
        let out = run(&["unicode", "--max-text-cells", bad, "-e", "T: foo"]);
        assert_eq!(out.status.code(), Some(1), "{bad:?}");
        assert!(
            String::from_utf8(out.stderr)
                .unwrap()
                .contains("Invalid --max-text-cells"),
            "{bad:?}"
        );
    }
    let huge = "9".repeat(41);
    let out = run(&["unicode", "--max-text-cells", &huge, "-e", "T: foo"]);
    assert_eq!(out.status.code(), Some(1));
    assert!(String::from_utf8(out.stderr).unwrap().contains("too large"));
}

#[test]
fn cli_sanitizes_terminal_controls_in_text_output() {
    let bin = env!("CARGO_BIN_EXE_railroad-diagrams");
    let run_stdin = |args: &[&str], input: &str| -> String {
        let mut child = Command::new(bin)
            .args(args)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .expect("spawn CLI");
        child
            .stdin
            .take()
            .unwrap()
            .write_all(input.as_bytes())
            .unwrap();
        let out = child.wait_with_output().unwrap();
        assert!(
            out.status.success(),
            "CLI failed for {args:?}: {}",
            String::from_utf8_lossy(&out.stderr)
        );
        String::from_utf8(out.stdout).unwrap()
    };

    let dsl = "T: a\x00\x01\x07\x08\x0e\x1b[31m\x1f\x7f\u{0080}\u{009b}31m\u{009f} \t\u{00a0}b\n";
    let expected_dsl = "a\u{FFFD}\u{FFFD}\u{FFFD}\u{FFFD}\u{FFFD}\u{FFFD}[31m\u{FFFD}\u{FFFD}\u{FFFD}\u{FFFD}31m\u{FFFD} \t\u{00a0}b";
    for mode in ["unicode", "ascii"] {
        let out = run_stdin(&[mode, "-s", "dsl"], dsl);
        assert!(out.contains(expected_dsl), "{mode}: {out:?}");
        #[cfg(feature = "kdl")]
        {
            let kdl_out = run_stdin(&[mode, "-s", "kdl"], "t \"x\\u{0b}\\u{0c}\\u{85}\\ry\"\n");
            assert!(
                kdl_out.contains("x\u{FFFD}\u{FFFD}\u{FFFD}\ry"),
                "{mode}: {kdl_out:?}"
            );
        }
    }

    // SVG mode applies XML 1.0 sanitization (replaces ESC, keeps XML-legal DEL and C1).
    let svg = run_stdin(&["svg", "-s", "dsl"], "T: a\x1b\x7f\u{009b}b\n");
    assert!(svg.contains(">a\u{FFFD}\x7f\u{009b}b</text>"), "{svg:?}");
}
