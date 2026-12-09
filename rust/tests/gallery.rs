use railroad_diagrams::*;

fn build_gallery() -> Vec<(&'static str, Diagram)> {
    vec![
        (
            "test choice up",
            diagram([choice(
                2,
                nodes![
                    group(choice(
                        1,
                        nodes![skip(), group(stack([skip(), skip()])).label("inner")],
                    ))
                    .label("top"),
                    group(choice(
                        1,
                        nodes![skip(), group(stack([skip(), skip()])).label("inner")],
                    ))
                    .label("top"),
                    skip(),
                ],
            )]),
        ),
        (
            "test choice down",
            diagram([choice(
                0,
                nodes![
                    group(choice(
                        0,
                        nodes![
                            skip(),
                            group(stack(nodes![terminal("abc"), skip()])).label("inner"),
                        ],
                    ))
                    .label("top"),
                    terminal("xyz"),
                ],
            )]),
        ),
        (
            "comment",
            diagram(nodes![
                "/*",
                zero_or_more(non_terminal("anything but * followed by /")),
                "*/",
            ]),
        ),
        (
            "newline",
            diagram([choice(0, ["\\n", "\\r\\n", "\\r", "\\f"])]),
        ),
        (
            "whitespace",
            diagram([choice(0, nodes!["space", "\\t", non_terminal("newline")])]),
        ),
        ("hex digit", diagram([non_terminal("0-9 a-f or A-F")])),
        (
            "escape",
            diagram(nodes![
                "\\",
                choice(
                    0,
                    nodes![
                        non_terminal("not newline or hex digit"),
                        sequence(nodes![
                            one_or_more(non_terminal("hex digit")).repeat(comment("1-6 times")),
                            optional_skip(non_terminal("whitespace")),
                        ]),
                    ],
                ),
            ]),
        ),
        (
            "<whitespace-token>",
            diagram([one_or_more(non_terminal("whitespace"))]),
        ),
        (
            "ws*",
            diagram([zero_or_more(non_terminal("<whitespace-token>"))]),
        ),
        (
            "<ident-token>",
            diagram(nodes![
                choice(0, nodes![skip(), "-"]),
                choice(
                    0,
                    [
                        non_terminal("a-z A-Z _ or non-ASCII"),
                        non_terminal("escape"),
                    ],
                ),
                zero_or_more(choice(
                    0,
                    [
                        non_terminal("a-z A-Z 0-9 _ - or non-ASCII"),
                        non_terminal("escape"),
                    ],
                )),
            ]),
        ),
        (
            "<function-token>",
            diagram(nodes![non_terminal("<ident-token>"), "("]),
        ),
        (
            "<at-keyword-token>",
            diagram(nodes!["@", non_terminal("<ident-token>")]),
        ),
        (
            "<hash-token>",
            diagram(nodes![
                "#",
                one_or_more(choice(
                    0,
                    [
                        non_terminal("a-z A-Z 0-9 _ - or non-ASCII"),
                        non_terminal("escape"),
                    ],
                )),
            ]),
        ),
        (
            "<string-token>",
            diagram([choice(
                0,
                [
                    sequence(nodes![
                        "\"",
                        zero_or_more(choice(
                            0,
                            nodes![
                                non_terminal("not \" \\ or newline"),
                                non_terminal("escape"),
                                sequence(nodes!["\\", non_terminal("newline")]),
                            ],
                        )),
                        "\"",
                    ]),
                    sequence(nodes![
                        "'",
                        zero_or_more(choice(
                            0,
                            nodes![
                                non_terminal("not ' \\ or newline"),
                                non_terminal("escape"),
                                sequence(nodes!["\\", non_terminal("newline")]),
                            ],
                        )),
                        "'",
                    ]),
                ],
            )]),
        ),
        (
            "<url-token>",
            diagram(nodes![
                non_terminal("<ident-token \"url\">"),
                "(",
                non_terminal("ws*"),
                optional(sequence(nodes![
                    choice(0, [non_terminal("url-unquoted"), non_terminal("STRING")]),
                    non_terminal("ws*"),
                ])),
                ")",
            ]),
        ),
        (
            "url-unquoted",
            diagram([one_or_more(choice(
                0,
                [
                    non_terminal("not \" ' ( ) \\ whitespace or non-printable"),
                    non_terminal("escape"),
                ],
            ))]),
        ),
        (
            "<number-token>",
            diagram(nodes![
                choice(1, nodes!["+", skip(), "-"]),
                choice(
                    0,
                    nodes![
                        sequence(nodes![
                            one_or_more(non_terminal("digit")),
                            ".",
                            one_or_more(non_terminal("digit")),
                        ]),
                        one_or_more(non_terminal("digit")),
                        sequence(nodes![".", one_or_more(non_terminal("digit"))]),
                    ],
                ),
                choice(
                    0,
                    nodes![
                        skip(),
                        sequence(nodes![
                            choice(0, ["e", "E"]),
                            choice(1, nodes!["+", skip(), "-"]),
                            one_or_more(non_terminal("digit")),
                        ]),
                    ],
                ),
            ]),
        ),
        (
            "<dimension-token>",
            diagram([
                non_terminal("<number-token>"),
                non_terminal("<ident-token>"),
            ]),
        ),
        (
            "<percentage-token>",
            diagram(nodes![non_terminal("<number-token>"), "%"]),
        ),
        (
            "<unicode-range-token>",
            diagram(nodes![
                choice(0, ["U", "u"]),
                "+",
                choice(
                    0,
                    [
                        sequence([
                            one_or_more(non_terminal("hex digit")).repeat(comment("1-6 times"))
                        ]),
                        sequence(nodes![
                            zero_or_more_with(
                                non_terminal("hex digit"),
                                Some(comment("1-5 times").into()),
                                false,
                            ),
                            one_or_more("?").repeat(comment("1 to (6 - digits) times")),
                        ]),
                        sequence(nodes![
                            one_or_more(non_terminal("hex digit")).repeat(comment("1-6 times")),
                            "-",
                            one_or_more(non_terminal("hex digit")).repeat(comment("1-6 times")),
                        ]),
                    ],
                ),
            ]),
        ),
        (
            "Stylesheet",
            diagram([zero_or_more(choice(
                3,
                [
                    non_terminal("<CDO-token>"),
                    non_terminal("<CDC-token>"),
                    non_terminal("<whitespace-token>"),
                    non_terminal("Qualified rule"),
                    non_terminal("At-rule"),
                ],
            ))]),
        ),
        (
            "Rule list",
            diagram([zero_or_more(choice(
                1,
                [
                    non_terminal("<whitespace-token>"),
                    non_terminal("Qualified rule"),
                    non_terminal("At-rule"),
                ],
            ))]),
        ),
        (
            "At-rule",
            diagram(nodes![
                non_terminal("<at-keyword-token>"),
                zero_or_more(non_terminal("Component value")),
                choice(0, nodes![non_terminal("{} block"), ";"]),
            ]),
        ),
        (
            "Qualified rule",
            diagram(nodes![
                zero_or_more(non_terminal("Component value")),
                non_terminal("{} block"),
            ]),
        ),
        (
            "Declaration list",
            diagram(nodes![
                non_terminal("ws*"),
                choice(
                    0,
                    [
                        sequence([
                            optional(non_terminal("Declaration")),
                            optional(sequence(nodes![";", non_terminal("Declaration list")])),
                        ]),
                        sequence([non_terminal("At-rule"), non_terminal("Declaration list")]),
                    ],
                ),
            ]),
        ),
        (
            "Declaration",
            diagram(nodes![
                non_terminal("<ident-token>"),
                non_terminal("ws*"),
                ":",
                zero_or_more(non_terminal("Component value")),
                optional(non_terminal("!important")),
            ]),
        ),
        (
            "!important",
            diagram(nodes![
                "!",
                non_terminal("ws*"),
                non_terminal("<ident-token \"important\">"),
                non_terminal("ws*"),
            ]),
        ),
        (
            "Component value",
            diagram([choice(
                0,
                [
                    non_terminal("Preserved token"),
                    non_terminal("{} block"),
                    non_terminal("() block"),
                    non_terminal("[] block"),
                    non_terminal("Function block"),
                ],
            )]),
        ),
        (
            "{} block",
            diagram(nodes![
                "{",
                zero_or_more(non_terminal("Component value")),
                "}"
            ]),
        ),
        (
            "() block",
            diagram(nodes![
                "(",
                zero_or_more(non_terminal("Component value")),
                ")"
            ]),
        ),
        (
            "[] block",
            diagram(nodes![
                "[",
                zero_or_more(non_terminal("Component value")),
                "]"
            ]),
        ),
        (
            "Function block",
            diagram(nodes![
                non_terminal("<function-token>"),
                zero_or_more(non_terminal("Component value")),
                ")",
            ]),
        ),
        (
            "glob pattern",
            diagram([alternating_sequence(non_terminal("ident"), "*")]),
        ),
        (
            "SQL",
            diagram([stack([
                sequence(nodes![
                    "SELECT",
                    optional_skip("DISTINCT"),
                    choice(
                        0,
                        nodes![
                            "*",
                            one_or_more(sequence(nodes![
                                non_terminal("expression"),
                                optional(sequence(nodes!["AS", non_terminal("output_name")])),
                            ]))
                            .repeat(","),
                        ],
                    ),
                    "FROM",
                    one_or_more(non_terminal("from_item")).repeat(","),
                    optional(sequence(nodes!["WHERE", non_terminal("condition")])),
                ]),
                sequence(nodes![
                    optional(sequence(nodes!["GROUP BY", non_terminal("expression")])),
                    optional(sequence(nodes!["HAVING", non_terminal("condition")])),
                    optional(sequence(nodes![
                        choice(0, ["UNION", "INTERSECT", "EXCEPT"]),
                        optional("ALL"),
                        non_terminal("select"),
                    ])),
                ]),
                sequence(nodes![
                    optional(sequence(nodes![
                        "ORDER BY",
                        one_or_more(sequence(nodes![
                            non_terminal("expression"),
                            choice(0, nodes![skip(), "ASC", "DESC"]),
                        ]))
                        .repeat(","),
                    ])),
                    optional(sequence(nodes![
                        "LIMIT",
                        choice(0, nodes![non_terminal("count"), "ALL"]),
                    ])),
                    optional(sequence(nodes![
                        "OFFSET",
                        non_terminal("start"),
                        optional("ROWS"),
                    ])),
                ]),
            ])]),
        ),
        (
            "Group example",
            diagram(nodes![
                "foo",
                zero_or_more(group(stack(["foo", "bar"])).label("label")),
                "bar",
            ]),
        ),
        (
            "Class example",
            diagram(nodes![
                "foo",
                terminal("blue").class("blue"),
                non_terminal("blue").class("blue"),
                comment("blue").class("blue"),
            ]),
        ),
        (
            "rr-alternatingsequence",
            diagram([alternating_sequence("foo", "bar")]),
        ),
        ("rr-choice", diagram([choice(1, ["1", "2", "3"])])),
        (
            "rr-group",
            diagram(nodes![
                terminal("foo"),
                group(choice(
                    0,
                    [non_terminal("option 1"), non_terminal("or two")]
                )),
                terminal("bar"),
            ]),
        ),
        (
            "rr-horizontalchoice",
            diagram([horizontal_choice([
                choice(2, ["0", "1", "2", "3", "4"]),
                choice(2, ["5", "6", "7", "8", "9"]),
                choice(2, ["a", "b", "c", "d", "e"]),
            ])]),
        ),
        (
            "rr-multchoice",
            diagram([multiple_choice(1, MultipleChoiceType::All, ["1", "2", "3"])]),
        ),
        ("rr-oneormore", diagram([one_or_more("foo").repeat("bar")])),
        (
            "rr-optional",
            diagram([optional("foo"), optional_skip("bar")]),
        ),
        (
            "rr-optionalsequence",
            diagram([optional_sequence(["1", "2", "3"])]),
        ),
        ("rr-sequence", diagram([sequence(["1", "2", "3"])])),
        ("rr-stack", diagram([stack(["1", "2", "3"])])),
        (
            "rr-title",
            diagram(nodes![
                stack([terminal("Generate"), terminal("some")]),
                one_or_more(non_terminal("railroad diagrams")).repeat(comment("and more")),
            ]),
        ),
        (
            "rr-zeroormore-1",
            diagram([zero_or_more_with("foo", Some(comment("bar").into()), false)]),
        ),
        (
            "rr-zeroormore-2",
            diagram([
                zero_or_more_with("foo", Some(comment("bar").into()), false),
                zero_or_more_with("foo", Some(comment("bar").into()), true),
            ]),
        ),
        (
            "complicated-horizontalchoice-1",
            diagram([
                horizontal_choice([
                    choice(0, ["1", "2", "3", "4", "5"]),
                    choice(4, ["1", "2", "3", "4", "5"]),
                    choice(2, ["1", "2", "3", "4", "5"]),
                    choice(3, ["1", "2", "3", "4", "5"]),
                    choice(1, ["1", "2", "3", "4", "5"]),
                ]),
                horizontal_choice(["1", "2", "3", "4", "5"]),
            ]),
        ),
        (
            "complicated-horizontalchoice-2",
            diagram([horizontal_choice(nodes![
                choice(0, ["1", "2", "3", "4"]),
                "4",
                choice(3, ["1", "2", "3", "4"]),
            ])]),
        ),
        (
            "complicated-horizontalchoice-3",
            diagram([horizontal_choice(nodes![
                choice(0, ["1", "2", "3", "4"]),
                stack(["1", "2", "3"]),
                choice(3, ["1", "2", "3", "4"]),
            ])]),
        ),
        (
            "complicated-horizontalchoice-4",
            diagram([horizontal_choice(nodes![
                choice(0, ["1", "2", "3", "4"]),
                choice(3, ["1", "2", "3", "4"]),
                stack(["1", "2", "3"]),
            ])]),
        ),
        (
            "complicated-horizontalchoice-5",
            diagram([horizontal_choice(nodes![
                stack(["1", "2", "3"]),
                choice(0, ["1", "2", "3", "4"]),
                choice(3, ["1", "2", "3", "4"]),
            ])]),
        ),
        ("single-stack", diagram([stack(["1"])])),
        (
            "complicated-optionalsequence-1",
            diagram([optional_sequence(nodes![
                "1",
                choice(2, ["2", "3", "4", "5"]),
                stack(["6", "7", "8", "9", "10"]),
                "11",
            ])]),
        ),
        (
            "labeled-start",
            diagram(nodes![
                start().label("Labeled Start"),
                sequence(["1", "2", "3"]),
            ]),
        ),
        ("complex", complex_diagram([sequence(["1", "2", "3"])])),
        ("simple", diagram([sequence(["1", "2", "3"])])),
        (
            "issue-123",
            diagram([choice(
                0,
                [
                    horizontal_choice(["A", "a"]),
                    horizontal_choice(["B", "b"]),
                    horizontal_choice(["C", "c"]),
                    horizontal_choice(["D", "d"]),
                ],
            )]),
        ),
    ]
}

#[test]
fn gallery_all_modes() {
    let unicode_opts = Options::unicode().with_escape_html(false);
    let ascii_opts = Options::ascii().with_escape_html(false);

    for (name, d) in build_gallery() {
        let svg = d.to_svg();
        assert!(svg.starts_with("<svg "), "{name}: invalid svg");
        assert!(svg.trim_end().ends_with("</svg>"), "{name}: unclosed svg");

        let standalone = d.to_standalone();
        assert!(
            standalone.contains("xmlns=\"http://www.w3.org/2000/svg\""),
            "{name}: missing xmlns"
        );

        for (label, opts) in [("unicode", &unicode_opts), ("ascii", &ascii_opts)] {
            let text = d.to_text_with(opts);
            let lines: Vec<&str> = text.lines().collect();
            assert!(!lines.is_empty(), "{name} ({label}): empty text");
            let w = lines[0].chars().count();
            for line in &lines {
                assert_eq!(
                    line.chars().count(),
                    w,
                    "{name} ({label}): non-rectangular:\n{text}"
                );
            }
        }
    }
}
