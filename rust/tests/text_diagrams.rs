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
