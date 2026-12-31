use railroad_diagrams::*;

fn assert_rectangular(text: &str) -> Vec<&str> {
    assert!(text.ends_with('\n'), "text output must end with newline");
    let lines: Vec<&str> = text.lines().collect();
    assert!(!lines.is_empty(), "text output must not be empty");
    let first_width = lines[0].chars().count();
    for line in &lines {
        assert_eq!(
            line.chars().count(),
            first_width,
            "Non-rectangular output:\n{text}"
        );
    }
    lines
}

#[test]
fn constructor_validation() {
    let td = TextDiagram::new(0, 1, vec!["abc".into(), "def".into()]);
    assert_eq!(td.width(), 3);
    assert_eq!(td.height(), 2);
    assert_eq!(td.to_string(), "abc\ndef\n");

    assert!(TextDiagram::try_new(3, 0, vec!["abc".into()]).is_err());
    assert!(TextDiagram::try_new(0, 3, vec!["abc".into()]).is_err());
    assert!(TextDiagram::try_new(0, 0, vec!["abc".into(), "de".into()]).is_err());
}

#[test]
fn alter_handles_zero_indices() {
    let td = TextDiagram::new(1, 1, vec!["aaa".into(), "bbb".into()]);
    let altered = td.alter(Some(0), Some(0), None).unwrap();
    assert_eq!(altered.entry(), 0);
    assert_eq!(altered.exit(), 0);
    assert_eq!(altered.lines(), &["aaa".to_string(), "bbb".to_string()]);
}

#[test]
fn expand_width_and_height_and_center() {
    let td = TextDiagram::new(0, 0, vec!["ab".into()]);

    let center_opts = Options::default().with_internal_alignment(Alignment::Center);
    assert_eq!(
        td.expand_width(6, &center_opts).unwrap().lines(),
        &["──ab──".to_string()]
    );

    let left_opts = Options::default().with_internal_alignment(Alignment::Left);
    assert_eq!(
        td.expand_width(5, &left_opts).unwrap().lines(),
        &["ab───".to_string()]
    );

    let right_opts = Options::default().with_internal_alignment(Alignment::Right);
    assert_eq!(
        td.expand_width(5, &right_opts).unwrap().lines(),
        &["───ab".to_string()]
    );

    let tall = td.expand_height(4).unwrap();
    assert_eq!(tall.height(), 4);
    assert_eq!(tall.entry(), 1);
    assert_eq!(tall.exit(), 1);
    assert_eq!(
        tall.lines(),
        &[
            "  ".to_string(),
            "ab".to_string(),
            "  ".to_string(),
            "  ".to_string()
        ]
    );

    let centered = td.center(6, '.').unwrap();
    assert_eq!(centered.lines(), &["..ab..".to_string()]);

    assert!(td.expand_width(1, &center_opts).is_err());
    assert!(td.expand_height(0).is_err());
    assert!(td.center(1, ' ').is_err());
}

#[test]
fn pad_left_and_pad_right() {
    assert_eq!(TextDiagram::pad_left("ab", 6, "xy").unwrap(), "xyxyab");
    assert_eq!(TextDiagram::pad_right("ab", 6, "xy").unwrap(), "abxyxy");
    assert!(TextDiagram::pad_left("ab", 5, "xy").is_err());
    assert!(TextDiagram::pad_right("abcd", 2, "x").is_err());
}

#[test]
fn lazy_composition_edge_cases_and_deep_chains() {
    fn assert_send_sync<T: Send + Sync>() {}
    assert_send_sync::<TextDiagram>();

    let opts = Options::default();
    let empty = TextDiagram::new(0, 0, Vec::new());
    for zero in [
        empty.expand(5, 5, 0, 0, &opts),
        empty.expand_width(5, &opts).unwrap(),
        empty.center(5, '.').unwrap(),
        empty.append_right(&empty, "-", &opts),
    ] {
        assert_eq!((zero.width(), zero.height()), (0, 0));
        assert!(zero.lines().is_empty());
    }

    let padded_empty = empty.expand(2, 3, 1, 0, &opts);
    assert_eq!((padded_empty.width(), padded_empty.height()), (5, 1));
    assert_eq!(padded_empty.lines(), &["     "]);
    assert_eq!(
        empty
            .append_right(&TextDiagram::new(0, 0, vec!["ab".into()]), "-", &opts)
            .lines(),
        &["-ab"]
    );
    assert_eq!(
        empty
            .append_below(&empty, &["abc".into()], false, false, &opts)
            .lines(),
        &["abc"]
    );
    assert_eq!(
        TextDiagram::new(0, 0, vec![String::new(), String::new()]).lines(),
        &["", ""]
    );
    assert_eq!(
        TextDiagram::new(0, 0, vec!["ab".into()])
            .expand(0, 0, 0, 2, &opts)
            .lines(),
        &["ab", "  ", "  "]
    );
    assert_eq!(
        TextDiagram::new(0, 1, vec!["a".into()])
            .append_right(&TextDiagram::new(1, 1, vec!["b".into()]), "-", &opts)
            .lines(),
        &["a b"]
    );
    assert_eq!(
        TextDiagram::new(0, 1, vec!["a".into()])
            .append_right(&TextDiagram::new(0, 0, vec!["b".into()]), "-", &opts)
            .lines(),
        &["a  ", " -b"]
    );
    assert_eq!(
        TextDiagram::new(0, 1, vec!["a".into()])
            .expand(1, 1, 0, 0, &opts)
            .lines(),
        &["─a "]
    );
    assert_eq!(
        TextDiagram::roundrect(&empty, false, &opts).lines(),
        &[" ╭──╮ ", "─┼──┼─"]
    );
    assert_eq!(
        TextDiagram::roundrect(&TextDiagram::new(0, 0, vec!["a".into()]), false, &opts).lines(),
        &[" ╭───╮ ", "─┼─a─┼─", " ╰───╯ "]
    );
    assert_eq!(
        TextDiagram::new(0, 0, vec!["ab".into()])
            .append_below(
                &TextDiagram::new(0, 0, vec!["cd".into()]),
                &["x".into()],
                false,
                false,
                &opts,
            )
            .lines(),
        &["ab", "x ", "cd"]
    );
    assert_eq!(
        TextDiagram::new(0, 0, vec!["ab".into()])
            .center(6, ' ')
            .unwrap()
            .lines(),
        &["  ab  "]
    );
    assert_eq!(
        TextDiagram::new(0, 0, vec!["ab".into(), "cd".into()])
            .center(5, '.')
            .unwrap()
            .lines(),
        &[".ab..", ".cd.."]
    );
    assert!(
        std::panic::catch_unwind(|| {
            TextDiagram::new(0, 0, vec!["ab".into()]).append_below(
                &TextDiagram::new(0, 0, vec!["cd".into()]),
                &["xyz".into()],
                false,
                false,
                &opts,
            )
        })
        .is_err()
    );
    assert!(
        TextDiagram::new(0, 0, vec!["ab".into()])
            .alter(Some(2), None, None)
            .is_err()
    );

    // PartialEq and Debug compare/display rendered lines regardless of composition tree.
    let composed = TextDiagram::new(0, 0, vec!["a".into()]).append_right(
        &TextDiagram::new(0, 0, vec!["b".into()]),
        "-",
        &opts,
    );
    let direct = TextDiagram::new(0, 0, vec!["a-b".into()]);
    assert_eq!(composed, direct);
    assert_eq!(format!("{composed:?}"), format!("{direct:?}"));

    // Deep append_below/append_right chains materialize and drop iteratively without overflowing.
    let unit = TextDiagram::new(0, 0, vec!["a".into()]);
    let mut tall = unit.clone();
    let mut wide = unit.clone();
    let mut unrendered = unit.clone();
    let count = 100_000;
    for _ in 1..count {
        tall = tall.append_below(&unit, &[], false, false, &opts);
        wide = wide.append_right(&unit, "", &opts);
        unrendered = unrendered.append_below(&unit, &[], false, false, &opts);
    }
    drop(unrendered);
    assert_eq!(tall.lines().len(), count);
    assert_eq!(
        (tall.lines()[0].as_str(), tall.lines()[count - 1].as_str()),
        ("a", "a")
    );
    assert_eq!(wide.lines(), &["a".repeat(count)]);
}

#[test]
fn html_escaping_all_occurrences() {
    let d = diagram(["<a & b> \"q\" 's' <c & d>"]);
    let escaped = d.to_text_with(&Options::default().with_escape_html(true));
    assert!(!escaped.contains('<'));
    assert!(!escaped.contains('>'));
    assert_eq!(escaped.matches("&lt;").count(), 2);
    assert_eq!(escaped.matches("&gt;").count(), 2);
    assert_eq!(escaped.matches("&amp;").count(), 2);
    assert_eq!(escaped.matches("&quot;").count(), 2);
    assert_eq!(escaped.matches("&apos;").count(), 2);

    let mut buf = String::new();
    d.write_text(&mut buf).unwrap();
    assert_eq!(buf, escaped);

    let raw = d.to_text_with(&Options::default().with_escape_html(false));
    assert!(raw.contains("<a & b>"));
    assert!(raw.contains("<c & d>"));
    assert_rectangular(&raw);
}

#[test]
fn group_label_has_no_stray_track_lines() {
    for align in [Alignment::Center, Alignment::Left, Alignment::Right] {
        let opts = Options::default()
            .with_escape_html(false)
            .with_internal_alignment(align);

        // Narrow label above wider group box
        let d1 = diagram([group(terminal("wide terminal")).label("top")]);
        let text1 = d1.to_text_with(&opts);
        let lines1 = assert_rectangular(&text1);
        let label_line = lines1.iter().find(|l| l.contains("top")).unwrap();
        assert!(
            !label_line.contains('─'),
            "Unexpected track line in Group label ({align:?}): {label_line:?}"
        );

        // Wide label above narrower group box
        let d2 = diagram([group(terminal("x")).label("very long group label")]);
        assert_rectangular(&d2.to_text_with(&opts));

        // Unlabeled group
        let d3 = diagram([group(terminal("x"))]);
        assert_rectangular(&d3.to_text_with(&opts));
    }
}

#[test]
fn start_short_and_long_labels() {
    let opts = Options::default().with_escape_html(false);
    for label in ["x", "ab", "Labeled Start"] {
        for dtype in [DiagramType::Simple, DiagramType::Complex] {
            let start_node: Node = Start::with_type(dtype).label(label).into();
            let start_td = start_node.to_text_diagram_with(&opts);
            assert!(start_td.lines()[0].contains(label));
            assert!(!start_td.lines()[0].contains('─'));

            let d = diagram([start_node, "foo".into()]);
            let text = d.to_text_with(&opts);
            let lines = assert_rectangular(&text);
            assert!(lines.iter().any(|l| l.contains(label)));
        }
    }
}

#[test]
fn tall_final_item_has_no_leading_blank_rows() {
    let diagrams = [
        diagram([optional_sequence(nodes![skip(), "1"])]),
        diagram([optional_sequence(nodes!["1", "2", choice(1, ["3", "4"])])]),
        diagram([optional_sequence(nodes![
            "1",
            stack(["2", "3"]),
            choice(2, ["4", "5", "6"]),
        ])]),
        diagram([optional_sequence(nodes![
            stack(["1", "2"]),
            choice(1, ["3", "4"]),
        ])]),
        diagram([horizontal_choice(nodes![skip(), "1"])]),
        diagram([horizontal_choice([
            choice(0, ["A", "a"]),
            choice(1, ["B", "b"]),
        ])]),
        diagram([horizontal_choice(nodes![
            "1",
            stack(["2", "3"]),
            choice(2, ["4", "5", "6"]),
        ])]),
    ];

    for parts in [TextParts::UNICODE, TextParts::ASCII] {
        for align in [Alignment::Center, Alignment::Left, Alignment::Right] {
            let opts = Options::default()
                .with_escape_html(false)
                .with_text_parts(parts)
                .with_internal_alignment(align);
            for d in &diagrams {
                let text = d.to_text_with(&opts);
                let lines = assert_rectangular(&text);
                assert!(!lines[0].trim().is_empty(), "Leading blank row in:\n{text}");
                assert!(
                    !lines[lines.len() - 1].trim().is_empty(),
                    "Trailing blank row in:\n{text}"
                );
            }
        }
    }
}

#[test]
fn skip_lines_stay_connected_after_stack() {
    let raw_opts = Options::default().with_escape_html(false);

    let os_mid = diagram([optional_sequence(nodes![stack(["1", "2"]), "3", "4"])]);
    let os_mid_text = os_mid.to_text_with(&raw_opts);
    let os_mid_lines = assert_rectangular(&os_mid_text);
    assert_eq!(os_mid_lines[0].trim(), "╭───────────────╮─────────────╮");
    assert_eq!(os_mid_lines[4].trim(), "┌─────────┘   │             │");

    let os_tall_mid = diagram([optional_sequence(nodes![
        stack(["1", "2"]),
        choice(2, ["a", "b", "c"]),
        "4",
    ])]);
    let os_tall_td = os_tall_mid.to_text_diagram_with(&raw_opts);
    assert_eq!(os_tall_td.entry(), 6);
    assert_eq!(
        os_tall_td.lines()[0].trim(),
        "╭───────────────╮─────────────────╮"
    );
    assert!(os_tall_td.lines()[1].contains("╭───╮"));

    let os_eq_mid = diagram([optional_sequence(nodes![
        stack(["1", "2"]),
        choice(1, ["a", "b"]),
        "4",
    ])]);
    let os_eq_td = os_eq_mid.to_text_diagram_with(&raw_opts);
    assert_eq!(os_eq_td.entry(), 2);
    assert_eq!(
        os_eq_td.lines()[0].trim(),
        "╭───────────────╮─────────────────╮"
    );

    let os_two_stacks = diagram([optional_sequence(nodes![
        stack(["1", "2"]),
        stack(["3", "4"]),
        "5",
    ])]);
    let os_two_stacks_text = os_two_stacks.to_text_with(&raw_opts);
    assert!(
        !assert_rectangular(&os_two_stacks_text)[0]
            .trim()
            .contains(' ')
    );

    let hc_below = diagram([horizontal_choice(nodes![stack(["1", "2"]), "3"])]);
    let hc_below_text = hc_below.to_text_with(&raw_opts);
    let hc_below_lines = assert_rectangular(&hc_below_text);
    assert_eq!(hc_below_lines[4].trim(), "┌─────────┘ ╭──────────╯");
    assert_eq!(hc_below_lines[5].trim(), "│  ╭───╮    │");
    assert_eq!(hc_below_lines[6].trim(), "└──│ 2 │────╯");
    assert_eq!(hc_below_lines[7].trim(), "╰───╯");

    let hc_below_one = diagram([horizontal_choice(nodes![stack(["1", "2"]), group("3")])]);
    let hc_below_one_text = hc_below_one.to_text_with(&raw_opts);
    let hc_below_one_lines = assert_rectangular(&hc_below_one_text);
    assert_eq!(
        hc_below_one_lines[5].trim(),
        "│  ╭───╮    ╭────────────────╯"
    );
    assert_eq!(hc_below_one_lines[6].trim(), "└──│ 2 │────╯");

    let hc_level = diagram([horizontal_choice(nodes![
        stack(["1", "2"]),
        choice(0, nodes!["3", skip()]),
    ])]);
    let hc_level_text = hc_level.to_text_with(&raw_opts);
    let hc_level_lines = assert_rectangular(&hc_level_text);
    assert_eq!(hc_level_lines[6].trim(), "└──│ 2 │───────────────────╯");
    assert_eq!(hc_level_lines[7].trim(), "╰───╯");

    let hc_above_one = diagram([horizontal_choice(nodes![
        stack(["1", "2"]),
        one_or_more("3").repeat("4"),
    ])]);
    let hc_above_one_text = hc_above_one.to_text_with(&raw_opts);
    let hc_above_one_lines = assert_rectangular(&hc_above_one_text);
    assert_eq!(hc_above_one_lines[6].trim(), "└──│ 2 │────╮     ╰───╯    │");
    assert_eq!(hc_above_one_lines[7].trim(), "╰───╯    ╰──────────────╯");

    let hc_below_three = diagram([horizontal_choice(nodes![stack(["1", "2"]), "3", "4"])]);
    let hc_below_three_text = hc_below_three.to_text_with(&raw_opts);
    assert_eq!(
        assert_rectangular(&hc_below_three_text)[4].trim(),
        "┌─────────┘ ╭──────────╰──────────╯"
    );

    let diagrams = [
        os_mid,
        os_tall_mid,
        os_eq_mid,
        os_two_stacks,
        hc_below,
        hc_below_one,
        hc_level,
        hc_above_one,
        hc_below_three,
        diagram([horizontal_choice(nodes![
            stack(["1", "2"]),
            choice(0, ["3", "4"]),
        ])]),
        diagram([horizontal_choice(nodes![
            stack(["1", "2"]),
            choice(1, ["3", "4"]),
        ])]),
    ];
    for parts in [TextParts::UNICODE, TextParts::ASCII] {
        for align in [Alignment::Center, Alignment::Left, Alignment::Right] {
            let opts = Options::default()
                .with_escape_html(false)
                .with_text_parts(parts)
                .with_internal_alignment(align);
            for d in &diagrams {
                let text = d.to_text_with(&opts);
                let lines = assert_rectangular(&text);
                assert!(!lines[0].trim().is_empty(), "Leading blank row in:\n{text}");
                assert!(
                    !lines[lines.len() - 1].trim().is_empty(),
                    "Trailing blank row in:\n{text}"
                );
            }
        }
    }
}

#[test]
fn all_components_across_alignments_and_charsets() {
    let diagrams = [
        diagram([
            "foo".into(),
            non_terminal("bar").into(),
            comment("baz").into(),
            skip(),
            block().into(),
        ]),
        complex_diagram(["foo"]),
        diagram([sequence(["1", "2", "3"])]),
        diagram([stack(["short", "much longer", "mid"])]),
        diagram([optional_sequence(nodes!["1", choice(1, ["2", "3"]), "4"])]),
        diagram([alternating_sequence("short", "much longer")]),
        diagram([alternating_sequence("much longer", "short")]),
        diagram([alternating_sequence(skip(), skip())]),
        diagram([choice(1, ["short", "medium", "much longer"])]),
        diagram([multiple_choice(
            0,
            MultipleChoiceType::Any,
            ["one", "two", "three"],
        )]),
        diagram([multiple_choice(
            1,
            MultipleChoiceType::All,
            ["one", "two", "three"],
        )]),
        diagram([horizontal_choice([
            choice(0, ["A", "a"]),
            choice(1, ["B", "b"]),
        ])]),
        diagram([optional("foo"), optional_skip("bar")]),
        diagram([one_or_more("short").repeat("much longer repeat")]),
        diagram([one_or_more("much longer item").repeat("r")]),
        diagram([zero_or_more_with("foo", Some(comment("sep").into()), false)]),
        diagram([group(stack(["a", "bb"])).label("group")]),
    ];

    for parts in [TextParts::UNICODE, TextParts::ASCII] {
        for align in [Alignment::Center, Alignment::Left, Alignment::Right] {
            let opts = Options::default()
                .with_escape_html(false)
                .with_text_parts(parts)
                .with_internal_alignment(align);
            for d in &diagrams {
                assert_rectangular(&d.to_text_with(&opts));
            }
        }
    }
}

#[test]
fn max_text_cells_cap() {
    assert_eq!(Options::default().max_text_cells, Some(1_000_000));
    assert_eq!(Options::ascii().max_text_cells, Some(1_000_000));

    // Cells are counted as width * height before newlines and HTML escaping.
    let d = diagram(["<a & b>"]);
    let td = d.to_text_diagram_with(&Options::default().with_max_text_cells(Some(0)));
    let cells = td.width() * td.height();
    let exact_opts = Options::default()
        .with_escape_html(true)
        .with_max_text_cells(Some(cells));
    let escaped = d.try_to_text_with(&exact_opts).unwrap();
    assert!(escaped.chars().count() > cells);
    assert_eq!(escaped, d.try_to_text().unwrap());
    let mut buf = String::new();
    d.write_text_with(&mut buf, &exact_opts).unwrap();
    assert_eq!(buf, escaped);

    for limit in [cells - 1, 0] {
        let opts = Options::default().with_max_text_cells(Some(limit));
        let err: DiagramError = d.try_to_text_with(&opts).unwrap_err();
        assert!(err.message().contains("max_text_cells"), "{err}");
        let mut out = String::new();
        assert_eq!(d.write_text_with(&mut out, &opts), Err(std::fmt::Error));
        assert!(out.is_empty());
        assert!(std::panic::catch_unwind(|| d.to_text_with(&opts)).is_err());
    }

    // Zero-cell nodes fit within Some(0); Node methods enforce the same cap.
    let empty_seq: Node = sequence(Vec::<Node>::new()).into();
    assert_eq!(
        empty_seq
            .try_to_text_with(&Options::default().with_max_text_cells(Some(0)))
            .unwrap(),
        "\n"
    );
    let leaf: Node = terminal("foo").into();
    let leaf_td = leaf.to_text_diagram_with(&Options::default().with_max_text_cells(Some(0)));
    let leaf_cells = leaf_td.width() * leaf_td.height();
    assert_eq!(
        leaf.try_to_text_with(&Options::default().with_max_text_cells(Some(leaf_cells)))
            .unwrap(),
        leaf.try_to_text().unwrap()
    );
    let tight = Options::default().with_max_text_cells(Some(leaf_cells - 1));
    assert!(leaf.try_to_text_with(&tight).is_err());
    let mut leaf_out = String::new();
    assert_eq!(
        leaf.write_text_with(&mut leaf_out, &tight),
        Err(std::fmt::Error)
    );
    assert!(leaf_out.is_empty());
    assert!(std::panic::catch_unwind(|| leaf.to_text_with(&tight)).is_err());

    // None disables the default cap.
    let over_default = diagram([terminal("x".repeat(350_000))]);
    let over_td = over_default.to_text_diagram();
    assert!(over_td.width() * over_td.height() > 1_000_000);
    assert!(over_default.try_to_text().is_err());
    let mut over_out = String::new();
    assert_eq!(over_default.write_text(&mut over_out), Err(std::fmt::Error));
    assert!(over_out.is_empty());
    let rendered = over_default
        .try_to_text_with(&Options::default().with_max_text_cells(None))
        .unwrap();
    assert_eq!(
        rendered.chars().count(),
        (over_td.width() + 1) * over_td.height()
    );

    // Huge sparse diagrams fail before materializing grids or O(N * height) connectors.
    let make_skips = |n: usize| -> Vec<Node> { std::iter::repeat_with(skip).take(n).collect() };
    let mut stack_items = vec![Node::from("x".repeat(10_000))];
    stack_items.extend(make_skips(1000));
    let mut os_items = vec![Node::from(stack(make_skips(2000)))];
    os_items.extend(make_skips(2000));
    let mut hc_items = vec![
        Node::from(choice(1999, make_skips(2000))),
        Node::from(stack(make_skips(2000))),
    ];
    hc_items.extend(make_skips(2000));
    for huge in [
        diagram([stack(stack_items)]),
        diagram([optional_sequence(os_items)]),
        diagram([horizontal_choice(hc_items)]),
    ] {
        let huge_td = huge.to_text_diagram();
        assert!(huge_td.width() * huge_td.height() > 1_000_000);
        assert!(huge.try_to_text().is_err());
    }
}
