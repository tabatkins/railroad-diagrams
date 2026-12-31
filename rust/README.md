Railroad-Diagram Generator, Rust Version
========================================

This is a small library for generating railroad diagrams
(like what [JSON.org](http://json.org) uses)
using SVG or Unicode/ASCII text, with JS, Python, and Rust ports.
[Here's an online dingus for you to play with and get SVG code from!](https://tabatkins.github.io/railroad-diagrams/generator.html)

(This is the README for the Rust port;
see the [main README](https://github.com/tabatkins/railroad-diagrams) for other ports,
and for more non-Rust-specific information.)

Installation
------------

Requires Rust 1.95+ (edition 2024).

```sh
cargo add railroad-diagrams
```

Or in `Cargo.toml`:

```toml
[dependencies]
railroad-diagrams = "3.0"
```

### Feature Flags

* `kdl` *(enabled by default)*: enables KDL 2.0 parsing (`parse_kdl` and KDL support in `parse`) via [`kdl`](https://crates.io/crates/kdl).
* To drop the optional `kdl` dependency (programmatic API + Bikeshed indentation DSL; only [`url`](https://crates.io/crates/url) remains required for `href` validation), disable default features:

```toml
[dependencies]
railroad-diagrams = { version = "3.0", default-features = false }
```

Diagrams
--------

Construct diagrams using the ergonomic helper functions (or struct constructors) and the `nodes![...]` macro for heterogeneous child lists:

```rust
use railroad_diagrams::*;

fn main() {
    let d = diagram(nodes![
        "foo",
        choice(0, ["bar", "baz"]),
    ]);

    // Embeddable SVG fragment (Display also writes SVG):
    let svg = d.to_svg();

    // Standalone SVG document with DEFAULT_STYLE embedded:
    let standalone = d.to_standalone();

    // Unicode text diagram:
    let unicode = d.to_text();

    // Pure ASCII text diagram (raw, without HTML escaping):
    let ascii = d.to_text_with(&Options::ascii().with_escape_html(false));

    println!("{svg}\n{standalone}\n{unicode}\n{ascii}");
}
```

A railroad diagram is represented by `Diagram` (constructed via `diagram(...)` / `Diagram::new(...)` for `"simple"` style, or `complex_diagram(...)` / `Diagram::complex(...)` for JSON.org `"complex"` container style).

Output and inspection methods on `Diagram`:

* `.to_svg()` / `.write_svg(&mut w)` / `Display`: produces an SVG fragment suitable for embedding directly in HTML (using default `Options` and `Padding`).
* `.to_svg_with(&opts, padding)` / `.write_svg_with(&mut w, &opts, padding)`: renders SVG with custom `Options` and `Padding` (accepts `f64`, `(v, h)`, `(t, h, b)`, `(t, r, b, l)`, or `Padding`).
* `.to_standalone()` / `.to_standalone_with(css, &opts, padding)` / `.write_standalone(&mut w)`: produces a standalone SVG document with XML namespaces and an embedded `<style>` element placed as the first child of the root `<svg>`, wrapped in a prelude-less `@scope { ... }` rule (regardless of `Options::allow_style`). Pass `None` for `DEFAULT_STYLE` rewritten for `@scope` (`:scope` for the root rule, `svg.railroad-diagram` prefix dropped from descendants; exported `DEFAULT_STYLE` is unchanged), `Some(custom_css)` to override it (use `:scope` to match the root `<svg>`), or `Some("")` to omit the standalone `<style>` altogether.
* `.to_text()` / `.to_text_with(&opts)` / `.try_to_text()` / `.try_to_text_with(&opts)` / `.write_text(&mut w)` / `.write_text_with(&mut w, &opts)`: renders the diagram as pre-formatted Unicode or ASCII text (also available on any `Node` sub-component). If `width * height` exceeds `Options::max_text_cells`, `try_to_text*` returns `Err(DiagramError)`, `to_text*` panics, and `write_text*` returns `Err(fmt::Error)`.
* `.to_text_diagram()` / `.to_text_diagram_with(&opts)`: returns the underlying `TextDiagram` without enforcing `Options::max_text_cells`, so you can inspect `.width()` and `.height()` before materializing `.lines()` or formatting it.
* `.walk(|node| ...)`: walks all nodes in pre-order depth-first order.

CLI
---

Installing the crate also provides the `railroad-diagrams` CLI binary, accepting Bikeshed's indentation DSL (`-s dsl`), KDL 2.0 (`-s kdl`), or auto-detected DSL/KDL (`-s auto`, the default):

```sh
cargo install railroad-diagrams

railroad-diagrams svg -e 'Choice: 0
	T: bar
	T: baz'
railroad-diagrams unicode -s kdl -e 'choice 0 { t bar; t baz }'
```

Additional CLI flags (see [Options](#options) for details):

* `--allow-style`: emit inline `<style>` elements for node styles (wrapped in `@scope`; trusted diagrams only; sets `allow_style = true`).
* `--allow-scheme SCHEME`: allow an extra `href` URL scheme without a trailing `:` (repeatable, e.g. `--allow-scheme mailto --allow-scheme tel`; `http` and `https` are always allowed; populates `allowed_schemes`).
* `--max-text-cells N|none`: set the maximum text diagram size in cells (`width * height`, default `1000000`), or pass `none` to disable the limit (sets `max_text_cells`).

In `unicode` and `ascii` modes, the CLI replaces C0/C1 control characters (`U+0000`–`U+001F` except tab, LF, and CR, plus `U+007F`–`U+009F`, including ANSI `ESC`) with `U+FFFD`.

Parsing Text Syntaxes (DSL & KDL 2.0)
-------------------------------------

In addition to constructing diagrams programmatically, you can parse either [Bikeshed's indentation DSL](https://github.com/tabatkins/railroad-diagrams#indentation-dsl) or [KDL 2.0](https://github.com/tabatkins/railroad-diagrams#kdl-20). See the [Input Syntaxes](https://github.com/tabatkins/railroad-diagrams#input-syntaxes) section of the main README for the full grammar, supported commands/nodes, properties, and [auto-detection](https://github.com/tabatkins/railroad-diagrams#auto-detection) rules.

```rust
use railroad_diagrams::{Syntax, parse};

let d1 = parse("
Stack:
\tOr: 1
\t\tT: --
\t\tSeq:
\t\t\tOpt: skip
\t\t\t\tT: -
\t\t\tN: ident
", Syntax::Auto).unwrap();

let d2 = parse(r#"
stack {
    choice 1 {
        t "--"
        seq {
            opt skip { t "-" }
            n ident
        }
    }
}
"#, Syntax::Auto).unwrap();

assert_eq!(d1.to_svg(), d2.to_svg());
```

Available helpers:

* `parse(source, syntax)`: parses `Syntax::Auto`, `Syntax::Dsl`, or `Syntax::Kdl`, returning `Result<Diagram, ParseError>`.
* `parse_dsl(source)`: parses Bikeshed's significant-whitespace DSL (available without the `kdl` feature).
* `parse_kdl(source)`: parses KDL 2.0 via `kdl` (available when the `kdl` feature is enabled).
* `detect_syntax(source)`: returns `DetectedSyntax::Dsl` or `DetectedSyntax::Kdl`.
* `ParseError`: error type with `.message()` and optional 1-based `.line()`.

Components
----------

All component structs implement `Into<Node>`, and `&str` / `String` also implement `Into<Node>` (wrapping into a `Terminal`). Use `nodes![...]` to mix different node types in a container without manual `.into()` calls. Every component struct except `Skip` (plus `Diagram`) exposes `pub style: Option<String>` and a `.style(css)` builder for inline CSS, and `Node` also provides `.style(css)` (a no-op on `Node::Skip`) so `Node`-returning constructors (`optional_sequence`, `horizontal_choice`, `AlternatingSequence::try_from_items`) chain `.style(css)` directly (emitted in SVG only when non-empty and `Options::allow_style` is `true`; ignored in text diagrams and `walk()`).

### Leaves

* `terminal(text)` / `Terminal::new(text)` (or bare `&str` / `String`): literal text. Chain `.href(url)`, `.title(text)`, `.class(cls)`.
* `non_terminal(text)` / `NonTerminal::new(text)`: grammar production reference. Chain `.href(...)`, `.title(...)`, `.class(...)`.
* `comment(text)` / `Comment::new(text)`: comment text. Chain `.href(...)`, `.title(...)`, `.class(...)`.
* `skip()` / `Skip`: an empty track segment.
* `block()` / `Block::new()`: rectangular placeholder block. Chain `.width(f64)`, `.up(f64)`, `.height(f64)`, `.down(f64)`, `.needs_space(bool)`. Each dimension is clamped to `0.0..=10_000.0` (with `NaN` mapped to `0.0`) by the builders and during SVG layout.
* `start()` / `Start::new()` and `end()` / `End::new()`: explicit start/end markers (`Start::simple()`, `Start::complex()`, `.label(text)`).

### Containers

Containers with preconditions provide both a panicking `::new(...)` / free-function helper and a fallible `::try_new(...) -> Result<_, DiagramError>` constructor:

* `sequence(items)` / `Sequence::new(items)`: horizontal concatenation.
* `stack(items)` / `Stack::try_new(items)`: vertical concatenation (1+ children).
* `optional_sequence(items)` / `OptionalSequence::try_new(items)`: individually optional sequence, at least one chosen (1+ children; 1 child returns `Sequence`).
* `alternating_sequence(first, second)` / `AlternatingSequence::new(first, second)`: alternating repetition between two items.
* `choice(default, items)` / `Choice::try_new(default, items)`: vertical choice with straight-line branch index `default`.
* `multiple_choice(default, kind, items)` / `MultipleChoice::try_new(default, kind, items)`: multi-branch choice (`MultipleChoiceType::Any` or `MultipleChoiceType::All`).
* `horizontal_choice(items)` / `HorizontalChoice::try_new(items)`: horizontal choice (1+ children; 1 child returns `Sequence`).
* `optional(item)` / `optional_skip(item)` / `optional_with_skip(item, skip)`: shorthand for `Choice` with `Skip`.
* `one_or_more(item)` / `OneOrMore::new(item)`: one or more repetitions; chain `.repeat(node)` for a separator.
* `zero_or_more(item)` / `zero_or_more_with(item, repeat, skip)`: shorthand for `optional_with_skip(OneOrMore::with_repeat(item, repeat), skip)`.
* `group(item)` / `Group::new(item)`: dashed group outline; chain `.label("text")` (wraps in `Comment`) or `.label(node)`.

Options
-------

Rendering options live on the immutable, thread-safe `Options` struct (passed to `*_with` methods; `Options::default()` is used by `to_svg()`, `to_standalone()`, and `to_text()`):

* `debug` (`bool`, default `false`): emits `data-updown` and `data-type` attributes in SVG.
* `vs` (`f64`, default `8.0`): minimum vertical separation in CSS px.
* `ar` (`f64`, default `10.0`): arc radius in CSS px.
* `diagram_class` (`String`, default `"railroad-diagram"`): root `<svg>` class attribute.
* `stroke_odd_pixel_length` (`bool`, default `true`): translates `<g>` by `.5 .5` for crisp odd-pixel strokes.
* `internal_alignment` (`Alignment`, default `Alignment::Center`): `Center`, `Left`, or `Right`.
* `char_width` (`f64`, default `8.5`): monospace character width estimate for `Terminal`/`NonTerminal`/`Start`.
* `comment_char_width` (`f64`, default `7.0`): monospace character width estimate for `Comment`.
* `escape_html` (`bool`, default `true`): HTML-escapes `&`, `<`, `>`, `"`, `'` in `to_text()` output.
* `text_parts` (`TextParts`, default `TextParts::UNICODE`): box-drawing character set (`TextParts::UNICODE`, `TextParts::ASCII`, or custom).
* `allowed_schemes` (`Vec<String>`, default empty; builder `.with_allowed_schemes(...)`): additional URL schemes allowed in node `href` attributes, matched case-insensitively without a trailing `:` (e.g. `["mailto"]`). `http` and `https` are always allowed, along with relative URLs and fragments (such as `#foo` or `page.html`). Protocol-relative URLs (`//host`), unparseable URLs, and disallowed schemes (such as `javascript:`) omit the `<a>` wrapper and set `data-bad-url` to the rejected URL on the `<text>` element.
* `allow_style` (`bool`, default `false`; builder `.with_allow_style(bool)`): if `true`, emits inline `<style>` elements for non-empty node `style` strings (including those parsed from DSL/KDL `Style` nodes and KDL `style` properties) in SVG output, wrapped in a prelude-less `@scope { ... }` rule. A `Diagram`'s `style` is placed directly under the root `<svg>` after `<g>` (so `:scope` matches `<svg>` and it follows any standalone `<style>`); all other node styles sit inside their node's `<g>`. Does not affect the standalone stylesheet emitted by `to_standalone()` / `to_standalone_with()`. Note that `@scope` is not a security boundary: untrusted CSS can escape the rule to style a host document or trigger external `url()` fetches, so only enable this for trusted diagrams.
* `max_text_cells` (`Option<usize>`, default `Some(1_000_000)`; builder `.with_max_text_cells(Option<usize>)`): maximum number of character cells (`width * height`, counted before newlines and HTML escaping) allowed when rendering text output via `to_text*`, `try_to_text*`, and `write_text*` (checked before materializing the text grid). Set to `None` to disable the limit. `to_text_diagram*` and raw `TextDiagram` primitives are not capped, so callers can inspect `.width()` and `.height()` first. Ignored for SVG diagrams.
