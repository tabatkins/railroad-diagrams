//! CLI for rendering railroad diagrams from Bikeshed DSL or KDL 2.0 to SVG or text.

use std::io::{self, Read, Write};
use std::process::ExitCode;

use railroad_diagrams::{Options, Padding, Syntax, parse};

#[derive(Clone, Copy)]
enum Mode {
    Svg,
    Standalone,
    Unicode,
    Ascii,
}

fn print_usage(mut out: impl Write) {
    let _ = writeln!(
        out,
        concat!(
            "Usage: railroad-diagrams [svg|standalone|unicode|ascii] [-s auto|dsl|kdl] [-e SOURCE] [options]\n",
            "\n",
            "Render a Bikeshed DSL or KDL 2.0 railroad diagram to SVG or text.\n",
            "Reads from stdin if -e/--expr is omitted.\n",
            "\n",
            "Options:\n",
            "  -s, --syntax SYNTAX      Input syntax (default: auto).\n",
            "  -e, --expr SOURCE        Diagram source string (reads from stdin if omitted).\n",
            "  --allow-style            Emit inline <style> elements for node styles (wrapped in @scope; trusted input only).\n",
            "  --allow-scheme SCHEME    Allow an extra href URL scheme without trailing ':' (repeatable; http/https always allowed).\n",
            "  --max-text-cells N|none  Maximum text diagram cells (width * height), or 'none' to disable (default: 1000000).\n",
            "  -V, --version            Show version and exit.\n",
            "  -h, --help               Show this help message and exit.",
        )
    );
}

fn is_terminal_control(ch: char) -> bool {
    matches!(
        ch,
        '\x00'..='\x08' | '\x0b'..='\x0c' | '\x0e'..='\x1f' | '\x7f'..='\u{9f}'
    )
}

fn sanitize_terminal_text(text: String) -> String {
    if !text.chars().any(is_terminal_control) {
        return text;
    }
    text.chars()
        .map(|ch| {
            if is_terminal_control(ch) {
                '\u{FFFD}'
            } else {
                ch
            }
        })
        .collect()
}

fn parse_max_text_cells(value: &str) -> Result<Option<usize>, String> {
    if value == "none" {
        return Ok(None);
    }
    if value.is_empty() || !value.bytes().all(|b| b.is_ascii_digit()) {
        return Err(format!(
            "Invalid --max-text-cells value '{value}'; expected a non-negative integer or 'none'."
        ));
    }
    value.parse::<usize>().map(Some).map_err(|_| {
        "Invalid --max-text-cells value; value is too large (use 'none' to disable the limit)."
            .to_string()
    })
}

fn run() -> Result<(), String> {
    let mut args = std::env::args().skip(1);
    let mut mode = Mode::Svg;
    let mut mode_set = false;
    let mut syntax = Syntax::Auto;
    let mut expr: Option<String> = None;
    let mut allow_style = false;
    let mut allowed_schemes: Vec<String> = Vec::new();
    let mut max_text_cells = Options::default().max_text_cells;

    while let Some(arg) = args.next() {
        match arg.as_str() {
            "-h" | "--help" => {
                print_usage(io::stdout());
                return Ok(());
            }
            "-V" | "--version" => {
                println!("railroad-diagrams {}", env!("CARGO_PKG_VERSION"));
                return Ok(());
            }
            "-s" | "--syntax" => {
                let Some(val) = args.next() else {
                    return Err(format!("{arg} requires a syntax argument."));
                };
                syntax = val.parse().map_err(|e| format!("{e}"))?;
            }
            "-e" | "--expr" => {
                let Some(val) = args.next() else {
                    return Err(format!("{arg} requires a source argument."));
                };
                expr = Some(val);
            }
            "--allow-style" => {
                allow_style = true;
            }
            "--allow-scheme" => {
                let Some(val) = args.next() else {
                    return Err(format!("{arg} requires a scheme argument."));
                };
                if val.is_empty() {
                    return Err("--allow-scheme must not be empty.".to_string());
                }
                allowed_schemes.push(val);
            }
            "--max-text-cells" => {
                let Some(val) = args.next() else {
                    return Err(format!("{arg} requires an integer or 'none' argument."));
                };
                max_text_cells = parse_max_text_cells(&val)?;
            }
            "svg" if !mode_set => {
                mode = Mode::Svg;
                mode_set = true;
            }
            "standalone" if !mode_set => {
                mode = Mode::Standalone;
                mode_set = true;
            }
            "unicode" if !mode_set => {
                mode = Mode::Unicode;
                mode_set = true;
            }
            "ascii" if !mode_set => {
                mode = Mode::Ascii;
                mode_set = true;
            }
            other => {
                return Err(format!("Unknown argument: {other}"));
            }
        }
    }

    let source = match expr {
        Some(s) => s,
        None => {
            let mut buf = String::new();
            io::stdin()
                .read_to_string(&mut buf)
                .map_err(|e| format!("Failed to read stdin: {e}"))?;
            buf
        }
    };

    let diagram = parse(&source, syntax).map_err(|e| e.to_string())?;
    let options = match mode {
        Mode::Svg | Mode::Standalone => Options::default(),
        Mode::Unicode => Options::unicode(),
        Mode::Ascii => Options::ascii(),
    }
    .with_allow_style(allow_style)
    .with_allowed_schemes(allowed_schemes)
    .with_max_text_cells(max_text_cells);
    let output = match mode {
        Mode::Svg => diagram.to_svg_with(&options, Padding::default()),
        Mode::Standalone => diagram.to_standalone_with(None, &options, Padding::default()),
        Mode::Unicode | Mode::Ascii => sanitize_terminal_text(
            diagram
                .try_to_text_with(&options)
                .map_err(|e| e.to_string())?,
        ),
    };
    io::stdout()
        .write_all(output.as_bytes())
        .map_err(|e| format!("Failed to write stdout: {e}"))?;
    Ok(())
}

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(msg) => {
            let _ = writeln!(io::stderr(), "{msg}");
            ExitCode::FAILURE
        }
    }
}
