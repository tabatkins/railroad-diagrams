use railroad_diagrams::*;

#[test]
fn detect_syntax_cases() {
    assert_eq!(detect_syntax(""), DetectedSyntax::Dsl);
    assert_eq!(detect_syntax("   \n\t\n"), DetectedSyntax::Dsl);
    assert_eq!(detect_syntax("T: foo"), DetectedSyntax::Dsl);
    assert_eq!(
        detect_syntax("\n  Sequence:\n    T: foo"),
        DetectedSyntax::Dsl
    );
    assert_eq!(detect_syntax("Terminal #anchor: foo"), DetectedSyntax::Dsl);
    assert_eq!(detect_syntax("Non-Terminal raw: bar"), DetectedSyntax::Dsl);
    assert_eq!(detect_syntax("S:"), DetectedSyntax::Dsl);
    assert_eq!(detect_syntax("UnknownCmd: foo"), DetectedSyntax::Dsl);

    assert_eq!(detect_syntax(r#"T "foo""#), DetectedSyntax::Kdl);
    assert_eq!(detect_syntax("T foo"), DetectedSyntax::Kdl);
    assert_eq!(detect_syntax(r#"T "foo: bar""#), DetectedSyntax::Kdl);
    assert_eq!(detect_syntax(r##"T #"raw: string"#"##), DetectedSyntax::Kdl);
    assert_eq!(
        detect_syntax(r#"T href="https://example.com" "foo""#),
        DetectedSyntax::Kdl
    );
    assert_eq!(detect_syntax("T https://example.com"), DetectedSyntax::Kdl);
    assert_eq!(detect_syntax("T a:b"), DetectedSyntax::Kdl);
    assert_eq!(detect_syntax("// comment\nT: foo"), DetectedSyntax::Kdl);
    assert_eq!(detect_syntax("/* block */ T foo"), DetectedSyntax::Kdl);
    assert_eq!(detect_syntax("/- T ignored\nT kept"), DetectedSyntax::Kdl);
    assert_eq!(detect_syntax("Diagram {\n  T foo\n}"), DetectedSyntax::Kdl);
    assert_eq!(detect_syntax("Skip"), DetectedSyntax::Kdl);
    assert_eq!(detect_syntax("Start type=complex"), DetectedSyntax::Kdl);
}

#[test]
fn empty_input() {
    let empty_svg = Diagram::new(std::iter::empty::<Node>()).to_svg();
    assert_eq!(parse_dsl("").unwrap().to_svg(), empty_svg);
    assert_eq!(parse_dsl("   \n\n  ").unwrap().to_svg(), empty_svg);
    assert_eq!(parse("", Syntax::Auto).unwrap().to_svg(), empty_svg);

    #[cfg(feature = "kdl")]
    {
        assert_eq!(parse_kdl("").unwrap().to_svg(), empty_svg);
        assert_eq!(
            parse_kdl("// just a comment\n").unwrap().to_svg(),
            empty_svg
        );
    }
}

#[test]
fn bikeshed_ident_dsl_and_kdl_match_api() {
    let expected = diagram([stack(nodes![
        choice(
            1,
            nodes![
                terminal("--"),
                sequence(nodes![
                    optional_skip(terminal("-")),
                    choice(
                        0,
                        [
                            non_terminal("a-z A-Z _ or non-ASCII"),
                            non_terminal("escape"),
                        ],
                    ),
                ]),
            ],
        ),
        zero_or_more(choice(
            0,
            [
                non_terminal("a-z A-Z 0-9 _ - or non-ASCII"),
                non_terminal("escape"),
            ],
        )),
    ])]);

    let dsl = "
        Stack:
            Or: 1
                T: --
                Seq:
                    Opt: skip
                        T: -
                    Or:
                        N: a-z A-Z _ or non-ASCII
                        N: escape
            Star:
                Or:
                    N: a-z A-Z 0-9 _ - or non-ASCII
                    N: escape
        ";
    assert_eq!(parse_dsl(dsl).unwrap().to_svg(), expected.to_svg());
    assert_eq!(
        parse(dsl, Syntax::Auto).unwrap().to_svg(),
        expected.to_svg()
    );
    assert_eq!(
        parse(dsl, "bikeshed".parse().unwrap()).unwrap().to_svg(),
        expected.to_svg()
    );

    #[cfg(feature = "kdl")]
    {
        let kdl_src = r#"
        stack {
            choice 1 {
                t "--"
                seq {
                    opt skip { t "-" }
                    or {
                        n "a-z A-Z _ or non-ASCII"
                        n escape
                    }
                }
            }
            zero-or-more {
                choice {
                    non-terminal "a-z A-Z 0-9 _ - or non-ASCII"
                    non-terminal escape
                }
            }
        }
        "#;
        assert_eq!(parse_kdl(kdl_src).unwrap().to_svg(), expected.to_svg());
        assert_eq!(
            parse(kdl_src, Syntax::Auto).unwrap().to_svg(),
            expected.to_svg()
        );
    }
}

#[test]
fn dsl_all_components_and_aliases() {
    let dsl = "
        ComplexDiagram:
            Start complex: my-rule
            And:
                Terminal #t-link: a:b:
                NonTerminal #n-link: ident
                Comment #c-link: note
                Skip:
            OptionalSequence:
                T: x
                T: y
            AlternatingSequence:
                Plus:
                    N: item
                    C: ,
                T: *
            HorizontalChoice:
                T: A
                T: B
            MultipleChoice: 1 all
                T: first
                T: second
            ZeroOrMore: skip
                T: z
                C: sep
            Group: grp
                Stack:
                    T: top
                    T: bot
            Block: width=40 up=10 height=20 down=10 needs-space=false
            Style: svg { fill: none; }
            End complex:
        ";
    let expected = complex_diagram([
        Start::complex().label("my-rule").into(),
        sequence([
            terminal("a:b:").href("#t-link").into(),
            non_terminal("ident").href("#n-link").into(),
            comment("note").href("#c-link").into(),
            skip(),
        ])
        .into(),
        optional_sequence(["x", "y"]),
        alternating_sequence(one_or_more(non_terminal("item")).repeat(comment(",")), "*").into(),
        horizontal_choice(["A", "B"]),
        multiple_choice(1, MultipleChoiceType::All, ["first", "second"]).into(),
        zero_or_more_with("z", Some(comment("sep").into()), true).into(),
        group(stack(["top", "bot"])).label("grp").into(),
        block()
            .width(40.0)
            .up(10.0)
            .height(20.0)
            .down(10.0)
            .needs_space(false)
            .into(),
        End::complex().into(),
    ])
    .style("svg { fill: none; }");
    let parsed = parse_dsl(dsl).unwrap();
    assert!(!parsed.to_svg().contains("<style"));
    assert_eq!(parsed.to_svg(), expected.to_svg());
    let allow_style = Options::default().with_allow_style(true);
    assert_eq!(
        parsed.to_svg_with(&allow_style, Padding::default()),
        expected.to_svg_with(&allow_style, Padding::default()),
    );
}

#[test]
fn dsl_whitespace_crlf_and_group_child_label() {
    let dsl = "\r\n  Diagram: simple\r\n\r\n    Group:\r\n      T: inner\r\n      C: child-label\r\n\r\n    T : spaced-colon\r\n";
    let expected = diagram(nodes![
        group("inner").label(comment("child-label")),
        terminal("spaced-colon"),
    ]);
    assert_eq!(parse_dsl(dsl).unwrap().to_svg(), expected.to_svg());
}

#[cfg(feature = "kdl")]
#[test]
fn kdl_all_components_and_props() {
    let kdl_src = r##"
        // Full component coverage
        diagram type=complex {
            start type=complex label="my-rule"
            sequence {
                terminal "a:b:" href="#t-link" title="t tip" class="hi"
                non-terminal "ident" href="#n-link" title="n tip" cls="nt"
                comment "note" href="#c-link" title="c tip" class="dim"
                skip
            }
            opt-seq {
                t x
                t y
            }
            alt-seq {
                one-or-more {
                    n item
                    c ","
                }
                t "*"
            }
            h-choice {
                t A
                t B
            }
            multiple-choice 1 "all" {
                t first
                t second
            }
            star skip=#true {
                t z
                c sep
            }
            group label="grp" {
                stack {
                    t top
                    t bot
                }
            }
            group {
                t only
                comment "node-label"
            }
            block width=40 up=10 height=20 down=10 needs-space=#false
            style "svg { fill: none; }"
            end complex
        }
        "##;
    let expected = complex_diagram([
        Start::complex().label("my-rule").into(),
        sequence([
            terminal("a:b:")
                .href("#t-link")
                .title("t tip")
                .class("hi")
                .into(),
            non_terminal("ident")
                .href("#n-link")
                .title("n tip")
                .class("nt")
                .into(),
            comment("note")
                .href("#c-link")
                .title("c tip")
                .class("dim")
                .into(),
            skip(),
        ])
        .into(),
        optional_sequence(["x", "y"]),
        alternating_sequence(one_or_more(non_terminal("item")).repeat(comment(",")), "*").into(),
        horizontal_choice(["A", "B"]),
        multiple_choice(1, MultipleChoiceType::All, ["first", "second"]).into(),
        zero_or_more_with("z", Some(comment("sep").into()), true).into(),
        group(stack(["top", "bot"])).label("grp").into(),
        group("only").label(comment("node-label")).into(),
        block()
            .width(40.0)
            .up(10.0)
            .height(20.0)
            .down(10.0)
            .needs_space(false)
            .into(),
        End::complex().into(),
    ])
    .style("svg { fill: none; }");
    let parsed = parse_kdl(kdl_src).unwrap();
    assert!(!parsed.to_svg().contains("<style"));
    assert_eq!(parsed.to_svg(), expected.to_svg());
    let allow_style = Options::default().with_allow_style(true);
    assert_eq!(
        parsed.to_svg_with(&allow_style, Padding::default()),
        expected.to_svg_with(&allow_style, Padding::default()),
    );
}

#[cfg(feature = "kdl")]
#[test]
fn kdl_property_variants() {
    let a = parse_kdl("choice normal=1 { t a; t b }").unwrap();
    let b = parse_kdl("choice default=1 { t a; t b }").unwrap();
    let c = parse_kdl("choice 1 { t a; t b }").unwrap();
    assert_eq!(a.to_svg(), b.to_svg());
    assert_eq!(b.to_svg(), c.to_svg());

    let m1 = parse_kdl(r#"mchoice "all" 1 { t a; t b }"#).unwrap();
    let m2 = parse_kdl(r#"mchoice default=1 type="all" { t a; t b }"#).unwrap();
    let m3 = parse_kdl("mchoice normal=1 type=all { t a; t b }").unwrap();
    assert_eq!(m1.to_svg(), m2.to_svg());
    assert_eq!(m2.to_svg(), m3.to_svg());

    let o1 = parse_kdl("opt #true { t a }").unwrap();
    let o2 = parse_kdl("opt skip { t a }").unwrap();
    let o3 = parse_kdl("opt skip=#true { t a }").unwrap();
    let o4 = parse_kdl(r#"opt skip="skip" { t a }"#).unwrap();
    assert_eq!(o1.to_svg(), o2.to_svg());
    assert_eq!(o2.to_svg(), o3.to_svg());
    assert_eq!(o3.to_svg(), o4.to_svg());

    let d1 = parse_kdl("complex-diagram { t a }").unwrap();
    let d2 = parse_kdl("diagram complex { t a }").unwrap();
    let d3 = parse_kdl("diagram type=complex { t a }").unwrap();
    assert_eq!(d1.to_svg(), d2.to_svg());
    assert_eq!(d2.to_svg(), d3.to_svg());
}

#[cfg(feature = "kdl")]
#[test]
fn kdl_duplicate_and_many_unknown_properties() {
    use std::fmt::Write;

    // Duplicate KDL properties follow last-wins, including over an earlier invalid value.
    let allow_style = Options::default().with_allow_style(true);
    let dup = parse_kdl(
        r#"t "a" title=123 title="second" cls="old" cls="new" style="/* 1 */" style="/* 2 */" { style "/* 3 */" }"#,
    )
    .unwrap();
    let expected =
        parse_kdl(r#"t "a" title="second" cls="new" style="/* 2 */" { style "/* 3 */" }"#).unwrap();
    assert_eq!(
        dup.to_svg_with(&allow_style, Padding::default()),
        expected.to_svg_with(&allow_style, Padding::default()),
    );

    // Unknown properties are rejected in linear time, reporting the first unknown key.
    let mut many = String::from(r#"t "a" title="ok""#);
    for i in 0..20_000 {
        write!(many, " p{i}=1").unwrap();
    }
    let err = parse_kdl(&many).unwrap_err();
    assert_eq!(err.message(), "Terminal does not accept property 'p0'.");

    let skip_err = parse_kdl("skip bad1=1 bad2=2").unwrap_err();
    assert_eq!(skip_err.message(), "Skip does not accept property 'bad1'.");
}

#[test]
fn dsl_errors() {
    let bad_cases = [
        "  T: a\nT: b",
        "Seq:\n\tSeq:\n\t\t\tT: a",
        "NotACommand: foo",
        "just text no colon",
        "Seq extra: foo",
        "Seq: extra\n\tT: a",
        "Seq:",
        "Stack:",
        "Or: abc\n\tT: a",
        "Or: 2\n\tT: a\n\tT: b",
        "Or: -1\n\tT: a",
        "Opt: bad\n\tT: a",
        "Opt:\n\tT: a\n\tT: b",
        "Plus:",
        "Plus:\n\tT: a\n\tT: b\n\tT: c",
        "Star:",
        "Star:\n\tT: a\n\tT: b\n\tT: c",
        "Star: bad\n\tT: a",
        "AltSeq:\n\tT: a",
        "T: a\n\tT: b",
        "S: text",
        "S:\n\tT: a",
        "Seq:\n\tDiagram:\n\t\tT: a",
        "Diagram:\n\tT: a\nT: b",
        "MultipleChoice: 0 invalid\n\tT: a",
        "Block: width=abc",
        "Block: width=nan",
        "Block: width=Infinity",
        "Block: width=1e400",
        "Block: unknown=1",
        "Seq:\n\tStyle: x",
        "Stack:\n\tStyle: x",
        "Choice: 0\n\tStyle: x",
        "Opt:\n\tStyle: x",
        "Plus:\n\tStyle: x",
        "Star:\n\tStyle: x",
        "Group:\n\tStyle: x",
        "Group: lbl\n\tStyle: x",
        "OptSeq:\n\tStyle: x",
        "HChoice:\n\tStyle: x",
        "AltSeq:\n\tT: a\n\tStyle: x",
        "MultipleChoice: 0\n\tStyle: x",
        "Choice: 1\n\tStyle: x\n\tT: a",
        "MultipleChoice: 1\n\tStyle: x\n\tT: a",
        "T: a\n\tStyle: x\n\tT: b",
        "T: a\n\tStyle: x\n\t\tStyle: y",
        "T: a\n\tSeq:\n\t\tT: b",
        "S:\n\tStyle: x",
        "Block: style=x",
        "Style: x\n\tT: a",
        "Style pre: x",
        "Style: x\nDiagram:\n\tT: a",
        "Diagram:\n\tT: a\nStyle: x",
    ];
    for case in bad_cases {
        let err = parse_dsl(case).expect_err(&format!("expected DSL ParseError for {case:?}"));
        assert!(err.line().is_some(), "expected line number for {case:?}");
    }
}

#[test]
fn dsl_block_dimension_clamping() {
    let expected = diagram([block().width(0.0).up(10_000.0).height(12.5).down(10_000.0)]).to_svg();
    let parsed = parse_dsl("Block: width=-10 up=1e308 height=12.5 down=50000").unwrap();
    match &parsed.items()[1] {
        Node::Block(b) => assert_eq!(
            (b.width, b.up, b.height, b.down),
            (0.0, 10_000.0, 12.5, 10_000.0)
        ),
        other => panic!("expected Block, got {other:?}"),
    }
    assert_eq!(parsed.to_svg(), expected);
}

#[cfg(feature = "kdl")]
#[test]
fn kdl_block_dimension_clamping() {
    let expected = diagram([block().width(0.0).up(10_000.0).height(12.5).down(10_000.0)]).to_svg();
    let parsed = parse_kdl("block width=-10 up=1e308 height=12.5 down=50000").unwrap();
    match &parsed.items()[1] {
        Node::Block(b) => assert_eq!(
            (b.width, b.up, b.height, b.down),
            (0.0, 10_000.0, 12.5, 10_000.0)
        ),
        other => panic!("expected Block, got {other:?}"),
    }
    assert_eq!(parsed.to_svg(), expected);

    for case in [
        format!("Block width={}", "9".repeat(400)),
        format!("Block width=0x{}", "f".repeat(300)),
        format!("Block width=-0x{}", "f".repeat(300)),
    ] {
        assert!(parse_kdl(&case).is_err(), "expected KDL ParseError");
    }
}

#[cfg(feature = "kdl")]
#[test]
fn kdl_errors() {
    let bad_cases = [
        "T {",
        r#"T "a" skip=true"#,
        r#"Unknown "a""#,
        "T",
        r#"T "a" "b""#,
        "T 123",
        r#"T "a" { T "b" }"#,
        r#"T "a" foo="bar""#,
        r#"T "a" cls="x" class="y""#,
        r#"Skip "a""#,
        "Choice 1 default=1 { T a; T b }",
        "Choice default=0 normal=0 { T a }",
        "Choice 1.5 { T a; T b }",
        "Choice #true { T a }",
        "Choice 5 { T a }",
        "Optional { T a; T b }",
        r#"Optional "bad" { T a }"#,
        "OneOrMore { }",
        "OneOrMore { T a; T b; T c }",
        "ZeroOrMore { }",
        "ZeroOrMore { T a; T b; T c }",
        "AltSeq { T a }",
        "Seq { Diagram { T a } }",
        "Diagram { T a }\nT b",
        r#"Diagram "invalid" { T a }"#,
        "Block width=#nan",
        "Block width=#inf",
        "Block width=#-inf",
        "Block width=1e400",
        "Block width=#true",
        "Block needsSpace=#true needs-space=#false",
        r#"Seq { style "x" }"#,
        r#"Stack { style "x" }"#,
        r#"Choice 0 { style "x" }"#,
        r#"Optional { style "x" }"#,
        r#"OneOrMore { style "x" }"#,
        r#"ZeroOrMore { style "x" }"#,
        r#"Group { style "x" }"#,
        r#"Group "lbl" { style "x" }"#,
        r#"OptSeq { style "x" }"#,
        r#"HChoice { style "x" }"#,
        r#"AltSeq { T a; style "x" }"#,
        r#"MultipleChoice 0 { style "x" }"#,
        r#"Choice 1 { style "x"; T a }"#,
        r#"MultipleChoice 1 { style "x"; T a }"#,
        r#"T "a" { style "x"; T "b" }"#,
        r#"Skip { style "x" }"#,
        r#"T "a" { style "x" { style "y" } }"#,
        r#"style "x" { T a }"#,
        "style",
        r#"style "a" "b""#,
        "style 123",
        r#"style "x" foo="bar""#,
        "style \"x\"\nDiagram { T a }",
        "Diagram { T a }\nstyle \"x\"",
        "Seq style=123 { T a }",
        "Seq style=#null { T a }",
        "Diagram style=123 { T a }",
        r#"Seq style="x" { }"#,
        r#"T "a" style=123"#,
        r#"Skip style="x""#,
        "End style=123",
        r#"style "x" style="y""#,
    ];
    for case in bad_cases {
        assert!(
            parse_kdl(case).is_err(),
            "expected KDL ParseError for {case:?}"
        );
    }

    let utf8_err = parse_kdl("t \"é🦀\"\nt {").unwrap_err();
    assert_eq!(utf8_err.line(), Some(2));
}

#[cfg(not(feature = "kdl"))]
#[test]
fn kdl_without_feature_returns_clear_error() {
    let err = parse("t foo", Syntax::Kdl).unwrap_err();
    assert!(err.message().contains("kdl"));
}

#[test]
fn dsl_style_escaping() {
    let expected = "<style>/* <![CDATA[ */\n@scope {\n]]\\><\\/style><script>alert(1)<\\/script>\n}\n/* ]]> */\n</style>\n";
    let d = parse_dsl("Style: ]]></style><script>alert(1)</script>").unwrap();
    assert!(!d.to_svg().contains("<style"));
    let svg = d.to_svg_with(
        &Options::default().with_allow_style(true),
        Padding::default(),
    );
    assert!(svg.contains(expected));
    assert_eq!(svg.matches("]]>").count(), 1);
    assert_eq!(svg.to_ascii_lowercase().matches("</style").count(), 1);
}

#[cfg(feature = "kdl")]
#[test]
fn kdl_style_escaping() {
    let expected = "<style>/* <![CDATA[ */\n@scope {\n]]\\><\\/style><script>alert(1)<\\/script>\n}\n/* ]]> */\n</style>\n";
    let allow_style = Options::default().with_allow_style(true);
    for src in [
        r##"style #"]]></style><script>alert(1)</script>"#"##,
        r##"diagram style=#"]]></style><script>alert(1)</script>"#"##,
        r#"style "]]\u{3e}\u{3c}/style><script>alert(1)</script>""#,
    ] {
        let d = parse_kdl(src).unwrap();
        assert!(
            !d.to_svg().contains("<style"),
            "unexpected style for {src:?}"
        );
        let svg = d.to_svg_with(&allow_style, Padding::default());
        assert!(svg.contains(expected), "unexpected SVG for {src:?}");
        assert_eq!(svg.matches("]]>").count(), 1);
        assert_eq!(svg.to_ascii_lowercase().matches("</style").count(), 1);
    }
}

#[test]
fn style_extraction_and_merging() {
    let dsl = "
        Style: :scope { background: ivory; }
        Start simple: rule
            Style: /* start */
        T #t: leaf
            Style: /* t1 */
            Style: /* t2 */
        N: nt
            Style: /* nt */
        C: cm
            Style: /* cm */
        S:
        Block: width=30
            Style: /* block */
        Seq:
            Style: /* seq 1 */
            T: a
            Style: /* seq 2 */
            T: b
            Style: /* seq 3 */
        Stack:
            Style: /* stack */
            T: s1
            T: s2
        OptSeq:
            Style: /* os2 */
            T: o1
            T: o2
        OptSeq:
            Style: /* os1 */
            T: o0
        AltSeq:
            Style: /* as 1 */
            T: x
            Style: /* as 2 */
            T: y
        Choice: 0
            Style: /* ch0 */
            T: c0
            T: c1
        Choice: 1
            T: d0
            Style: /* ch1 */
            T: d1
        MultipleChoice: 1 all
            Style: /* mc */
            T: m0
            T: m1
        HChoice:
            Style: /* hc2 */
            T: h1
            T: h2
        HChoice:
            Style: /* hc1 */
            T: h0
        Opt:
            Style: /* opt */
            T: opt
        Plus:
            T: p
            Style: /* plus */
            C: ,
        Star: skip
            Style: /* star */
            T: z
            C: sep
        Group: lbl
            Style: /* g1 */
            T: g1
        Group:
            T: g2
            Style: /* g2 */
            C: child-lbl
                Style: /* clbl */
        Group:
            T: g3
            Style: /* g3 */
        End simple:
            Style: /* end */
        Style: text { fill: navy; }
        ";
    let expected = diagram(nodes![
        Start::simple().label("rule").style("/* start */"),
        terminal("leaf").href("#t").style("/* t1 */\n/* t2 */"),
        non_terminal("nt").style("/* nt */"),
        comment("cm").style("/* cm */"),
        skip(),
        block().width(30.0).style("/* block */"),
        sequence(["a", "b"]).style("/* seq 1 */\n/* seq 2 */\n/* seq 3 */"),
        stack(["s1", "s2"]).style("/* stack */"),
        optional_sequence(["o1", "o2"]).style("/* os2 */"),
        optional_sequence(["o0"]).style("/* os1 */"),
        alternating_sequence("x", "y").style("/* as 1 */\n/* as 2 */"),
        choice(0, ["c0", "c1"]).style("/* ch0 */"),
        choice(1, ["d0", "d1"]).style("/* ch1 */"),
        multiple_choice(1, MultipleChoiceType::All, ["m0", "m1"]).style("/* mc */"),
        horizontal_choice(["h1", "h2"]).style("/* hc2 */"),
        horizontal_choice(["h0"]).style("/* hc1 */"),
        optional("opt").style("/* opt */"),
        one_or_more("p").repeat(comment(",")).style("/* plus */"),
        zero_or_more_with("z", Some(comment("sep").into()), true).style("/* star */"),
        group("g1").label("lbl").style("/* g1 */"),
        group("g2")
            .label(comment("child-lbl").style("/* clbl */"))
            .style("/* g2 */"),
        group("g3").style("/* g3 */"),
        End::simple().style("/* end */"),
    ])
    .style(":scope { background: ivory; }\ntext { fill: navy; }");

    let allow_style = Options::default().with_allow_style(true);
    let check = |parsed: Diagram| {
        assert_eq!(parsed, expected);
        assert_eq!(parsed.to_svg(), expected.to_svg());
        assert_eq!(
            parsed.to_svg_with(&allow_style, Padding::default()),
            expected.to_svg_with(&allow_style, Padding::default()),
        );
        assert_eq!(parsed.to_text(), expected.to_text());
    };
    check(parse_dsl(dsl).unwrap());

    let explicit_dsl = parse_dsl("Diagram:\n\tStyle: /* a */\n\tT: x\n\tStyle: /* b */").unwrap();
    assert_eq!(explicit_dsl, diagram(["x"]).style("/* a */\n/* b */"));
    let empty_dsl = parse_dsl("Style:").unwrap();
    assert_eq!(empty_dsl.style.as_deref(), Some(""));
    assert_eq!(
        empty_dsl.to_svg_with(&allow_style, Padding::default()),
        diagram(nodes![]).to_svg(),
    );

    #[cfg(feature = "kdl")]
    {
        let kdl_src = r##"
        style ":scope { background: ivory; }"
        start "rule" { style "/* start */" }
        t "leaf" href="#t" { style "/* t1 */"; style "/* t2 */" }
        n "nt" { style "/* nt */" }
        c "cm" { style "/* cm */" }
        skip
        block width=30 { style "/* block */" }
        seq { style "/* seq 1 */"; t a; style "/* seq 2 */"; t b; style "/* seq 3 */" }
        stack { style "/* stack */"; t s1; t s2 }
        opt-seq { style "/* os2 */"; t o1; t o2 }
        opt-seq { style "/* os1 */"; t o0 }
        alt-seq { style "/* as 1 */"; t x; style "/* as 2 */"; t y }
        choice 0 { style "/* ch0 */"; t c0; t c1 }
        choice 1 { t d0; style "/* ch1 */"; t d1 }
        mchoice 1 all { style "/* mc */"; t m0; t m1 }
        h-choice { style "/* hc2 */"; t h1; t h2 }
        h-choice { style "/* hc1 */"; t h0 }
        opt { style "/* opt */"; t opt }
        plus { t p; style "/* plus */"; c "," }
        star skip { style "/* star */"; t z; c sep }
        group "lbl" { style "/* g1 */"; t g1 }
        group { t g2; style "/* g2 */"; c "child-lbl" { style "/* clbl */" } }
        group { t g3; style "/* g3 */" }
        end simple { style "/* end */" }
        style "text { fill: navy; }"
        "##;
        check(parse_kdl(kdl_src).unwrap());

        let explicit_kdl =
            parse_kdl(r#"diagram { style "/* a */"; t x; style "/* b */" }"#).unwrap();
        assert_eq!(explicit_kdl, diagram(["x"]).style("/* a */\n/* b */"));
        for empty_src in [r#"style """#, r#"diagram style="""#] {
            let empty_kdl = parse_kdl(empty_src).unwrap();
            assert_eq!(empty_kdl.style.as_deref(), Some(""));
            assert_eq!(
                empty_kdl.to_svg_with(&allow_style, Padding::default()),
                diagram(nodes![]).to_svg(),
            );
        }

        let kdl_props = parse_kdl(
            r#"
            complex-diagram style="/* d0 */" {
                style "/* d1 */"
                start type=complex style="/* st0 */" { style "/* st1 */" }
                t "leaf" style="/* t0 */" { style "/* t1 */" }
                n "nt" style="/* nt */"
                c "cm" style="/* cm */"
                block width=30 style="/* blk */"
                seq style="/* s0 */" { style "/* s1 */"; t a; style "/* s2 */" }
                seq style="" { style "/* after-empty */"; t e }
                stack style="/* st */" { t s1; t s2 }
                opt-seq style="/* os2 */" { t o1; t o2 }
                opt-seq style="/* os1 */" { t o0 }
                alt-seq style="/* as */" { t x; t y }
                choice default=1 style="/* ch0 */" { style "/* ch1 */"; t c0; t c1 }
                mchoice 0 type=all style="/* mc */" { t m0; t m1 }
                h-choice style="/* hc2 */" { t h1; t h2 }
                h-choice style="/* hc1 */" { t h0 }
                opt skip=#true style="/* opt */" { t opt }
                plus style="/* plus */" { t p; c "," }
                star skip=#true style="/* star */" { t z; c sep }
                group label="lbl" style="/* g0 */" { style "/* g1 */"; t g1 }
                group style="/* g2 */" { t g2; c "clbl" }
                end complex style="/* e0 */" { style "/* e1 */" }
                style "/* d2 */"
            }
            "#,
        )
        .unwrap();
        let expected_props = complex_diagram(nodes![
            Start::complex().style("/* st0 */\n/* st1 */"),
            terminal("leaf").style("/* t0 */\n/* t1 */"),
            non_terminal("nt").style("/* nt */"),
            comment("cm").style("/* cm */"),
            block().width(30.0).style("/* blk */"),
            sequence(["a"]).style("/* s0 */\n/* s1 */\n/* s2 */"),
            sequence(["e"]).style("\n/* after-empty */"),
            stack(["s1", "s2"]).style("/* st */"),
            optional_sequence(["o1", "o2"]).style("/* os2 */"),
            optional_sequence(["o0"]).style("/* os1 */"),
            alternating_sequence("x", "y").style("/* as */"),
            choice(1, ["c0", "c1"]).style("/* ch0 */\n/* ch1 */"),
            multiple_choice(0, MultipleChoiceType::All, ["m0", "m1"]).style("/* mc */"),
            horizontal_choice(["h1", "h2"]).style("/* hc2 */"),
            horizontal_choice(["h0"]).style("/* hc1 */"),
            optional_skip("opt").style("/* opt */"),
            one_or_more("p").repeat(comment(",")).style("/* plus */"),
            zero_or_more_with("z", Some(comment("sep").into()), true).style("/* star */"),
            group("g1").label("lbl").style("/* g0 */\n/* g1 */"),
            group("g2").label(comment("clbl")).style("/* g2 */"),
            End::complex().style("/* e0 */\n/* e1 */"),
        ])
        .style("/* d0 */\n/* d1 */\n/* d2 */");
        assert_eq!(kdl_props, expected_props);
        assert_eq!(kdl_props.to_svg(), expected_props.to_svg());
        assert_eq!(
            kdl_props.to_svg_with(&allow_style, Padding::default()),
            expected_props.to_svg_with(&allow_style, Padding::default()),
        );
        assert_eq!(kdl_props.to_text(), expected_props.to_text());
        assert_eq!(
            parse_kdl(r#"diagram type=simple style="/* p */" { style "/* c */"; t x }"#)
                .unwrap()
                .style
                .as_deref(),
            Some("/* p */\n/* c */"),
        );
    }
}

#[test]
fn dsl_href_filtering() {
    let svg = parse_dsl("T #ok: a\nT rel/page: b\nT //evil.example/x: c\nN /\\evil.example/y: d\n")
        .unwrap()
        .to_svg();
    assert!(svg.contains("xlink:href=\"#ok\""));
    assert!(svg.contains("xlink:href=\"rel/page\""));
    assert_eq!(svg.matches("<a xlink:href=").count(), 2);
    assert!(svg.contains("<text data-bad-url=\"//evil.example/x\" "));
    assert!(svg.contains("<text data-bad-url=\"/\\evil.example/y\" "));
}

#[cfg(feature = "kdl")]
#[test]
fn kdl_href_filtering() {
    let d = parse_kdl(
        "t \"a\" href=\"https://example.com\"\n\
         t \"b\" href=\"javascript:alert(1)\"\n\
         n \"c\" href=\"java\\u{09}script:alert(1)\"\n\
         c \"d\" href=\"mailto:user@example.com\"\n\
         t \"e\" href=\"//evil.example/x\"\n",
    )
    .unwrap();
    let svg = d.to_svg();
    assert!(svg.contains("xlink:href=\"https://example.com\""));
    assert_eq!(svg.matches("<a xlink:href=").count(), 1);
    let opts = Options::default().with_allowed_schemes(["mailto"]);
    let allowed_svg = d.to_svg_with(&opts, Padding::default());
    assert!(allowed_svg.contains("xlink:href=\"mailto:user@example.com\""));
    assert_eq!(allowed_svg.matches("<a xlink:href=").count(), 2);
}

#[test]
fn dsl_nesting_depth_limit() {
    fn make_dsl(cmd: &str, depth: usize, with_root: bool) -> String {
        let offset = usize::from(with_root);
        let mut out = if with_root {
            "Diagram:\n".to_string()
        } else {
            String::new()
        };
        for i in 0..depth {
            out.push_str(&" ".repeat(i + offset));
            out.push_str(cmd);
            out.push_str(":\n");
        }
        out.push_str(&" ".repeat(depth + offset));
        out.push_str("T: a\n");
        out
    }

    let err = parse_dsl(&make_dsl("Seq", 65, false)).unwrap_err();
    assert_eq!(err.line(), Some(65));
    assert!(err.message().contains("64"));

    let err = parse_dsl(&make_dsl("Seq", 65, true)).unwrap_err();
    assert_eq!(err.line(), Some(66));
    assert!(err.message().contains("64"));

    let err = parse_dsl(&make_dsl("Seq", 4000, false)).unwrap_err();
    assert!(err.message().contains("64"));

    // Unoptimized debug stack frames exceed the default 2 MiB test-thread stack at depth 64.
    std::thread::Builder::new()
        .stack_size(8 * 1024 * 1024)
        .spawn(|| {
            assert!(
                parse_dsl(&make_dsl("Seq", 64, false))
                    .unwrap()
                    .to_svg()
                    .starts_with("<svg ")
            );
            assert!(
                parse_dsl(&make_dsl("Seq", 64, true))
                    .unwrap()
                    .to_svg()
                    .starts_with("<svg ")
            );
            assert!(
                parse_dsl(&format!(
                    "{}{}Style: /* leaf */\n",
                    make_dsl("Seq", 64, false),
                    " ".repeat(65)
                ))
                .unwrap()
                .to_svg()
                .starts_with("<svg ")
            );
            let star = parse_dsl(&make_dsl("Star", 64, false)).unwrap();
            assert!(star.to_svg().starts_with("<svg "));
            assert!(star.to_text().contains('a'));
        })
        .unwrap()
        .join()
        .unwrap();
}

#[cfg(feature = "kdl")]
#[test]
fn kdl_nesting_depth_limit() {
    // The naive brace pre-scan allows up to 128 and rejects deeper inputs before calling kdl.
    let string_128 = format!("t \"{}\"", "{".repeat(128));
    assert!(parse_kdl(&string_128).is_ok());

    for over_brace in [
        format!("t \"{}\"", "{".repeat(129)),
        format!("t \"{}\"; t \"{}\"", "}".repeat(200), "{".repeat(129)),
        format!("{}t a{}", "seq { ".repeat(129), " }".repeat(129)),
        format!("{}t a{}", "seq { ".repeat(4000), " }".repeat(4000)),
    ] {
        let err = parse_kdl(&over_brace).unwrap_err();
        assert!(err.message().contains("128"), "got: {}", err.message());
    }

    // Unoptimized debug stack frames in kdl and layout exceed the default 2 MiB test-thread stack.
    std::thread::Builder::new()
        .stack_size(8 * 1024 * 1024)
        .spawn(|| {
            for ok_src in [
                format!("{}t a{}", "seq { ".repeat(64), " }".repeat(64)),
                format!(
                    "{}t a {{ style \"/* leaf */\" }}{}",
                    "seq { ".repeat(64),
                    " }".repeat(64)
                ),
                format!(
                    "diagram {{ {}t a{} }}",
                    "seq { ".repeat(64),
                    " }".repeat(64)
                ),
                format!("{}t a{}", "star { ".repeat(64), " }".repeat(64)),
            ] {
                assert!(parse_kdl(&ok_src).unwrap().to_svg().starts_with("<svg "));
            }

            for too_deep in [
                format!("{}t a{}", "seq { ".repeat(65), " }".repeat(65)),
                format!(
                    "diagram {{ {}t a{} }}",
                    "seq { ".repeat(65),
                    " }".repeat(65)
                ),
                format!("{}t a{}", "opt { ".repeat(65), " }".repeat(65)),
                format!("{}t a{}", "group \"g\" { ".repeat(65), " }".repeat(65)),
                format!("{}t b{}", "alt-seq { t a; ".repeat(65), " }".repeat(65)),
                format!("{}t a{}", "seq { ".repeat(128), " }".repeat(128)),
            ] {
                let err = parse_kdl(&too_deep).unwrap_err();
                assert!(err.message().contains("64"), "got: {}", err.message());
            }
        })
        .unwrap()
        .join()
        .unwrap();
}

#[test]
fn invalid_syntax_string() {
    assert!("unknown".parse::<Syntax>().is_err());
}

#[cfg(feature = "kdl")]
#[test]
fn cli_kdl_and_auto() {
    use std::io::Write;
    use std::process::{Command, Stdio};

    let bin = env!("CARGO_BIN_EXE_railroad-diagrams");
    let expected = diagram(["hello"]).to_svg();

    let kdl_out = Command::new(bin)
        .args(["svg", "-s", "kdl", "-e", r#"T "hello""#])
        .output()
        .unwrap();
    assert!(kdl_out.status.success());
    assert_eq!(String::from_utf8(kdl_out.stdout).unwrap(), expected);

    let mut child = Command::new(bin)
        .args(["svg", "-s", "auto"])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    child
        .stdin
        .take()
        .unwrap()
        .write_all(b"T \"hello\"\n")
        .unwrap();
    let auto_out = child.wait_with_output().unwrap();
    assert!(auto_out.status.success());
    assert_eq!(String::from_utf8(auto_out.stdout).unwrap(), expected);
}
