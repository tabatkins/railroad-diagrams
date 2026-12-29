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
fn subcomponent_text_and_inline_style() {
    let c: Node = choice(1, ["a", "b"]).into();
    assert_eq!(c.default_text(), c.to_text());
    assert!(c.to_text().contains('a'));
    let mut buf = String::new();
    c.write_text(&mut buf).unwrap();
    assert_eq!(buf, c.to_text());

    assert!(!Options::default().allow_style);
    let allow_style = Options::default().with_allow_style(true);
    let d = diagram([
        Node::from("foo"),
        style(":scope { background: white; }").into(),
    ]);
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

    assert!(
        diagram(["foo"])
            .to_svg()
            .contains("<g class=\"end\">\n<path d=\"")
    );

    let nested = diagram([
        sequence([
            Node::from("a"),
            style("path { stroke: red; }").into(),
            Node::from("b"),
        ])
        .into(),
        choice(0, [Node::from("c"), style("rect { fill: pink; }").into()]).into(),
        group("d")
            .label(Node::from(style("text { fill: green; }")))
            .into(),
        Node::from(style(":scope { background: ivory; }")),
    ]);
    assert!(!nested.to_svg().contains("<style"));
    assert_eq!(nested.to_standalone().matches("<style>").count(), 1);
    let nested_svg = nested.to_svg_with(&allow_style, Padding::default());
    assert_eq!(nested_svg.matches("<style>").count(), 4);
    assert!(nested_svg.contains("@scope {\npath { stroke: red; }\n}"));
    assert!(nested_svg.contains("@scope {\nrect { fill: pink; }\n}"));
    assert!(nested_svg.contains("@scope {\ntext { fill: green; }\n}"));
    assert!(nested_svg.ends_with(
        "</g>\n<style>/* <![CDATA[ */\n@scope {\n:scope { background: ivory; }\n}\n/* ]]> */\n</style>\n</svg>\n"
    ));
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
            "<\\/style><script>1<\\/script><\\/STYLE ><\\/StYlE/x><\\/style\n><\\/style\t><\\/style\x0c><\\/ style><\\/svg><<\\//style>",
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
        let node = style(css);
        assert_eq!(node.css, css);
        assert!(!expected_body.contains("]]>"));
        assert!(!expected_body.contains("</"));
        let expected_block = format!(
            "<style>/* <![CDATA[ */\n@scope {{\n{expected_body}\n}}\n/* ]]> */\n</style>\n"
        );

        let d = diagram([Node::from("foo"), node.into()]);
        assert!(!d.to_svg().contains("<style"));
        let mut outputs = vec![d.to_svg_with(&allow_style, Padding::default())];
        if !css.is_empty() {
            outputs.push(diagram(["foo"]).to_standalone_with(
                Some(css),
                &Options::default(),
                Padding::default(),
            ));
        }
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
    assert_eq!(escape_attr("a\tb\nc\rd\x01"), "a\tb\nc\rd\x01");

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
}
