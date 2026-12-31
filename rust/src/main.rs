//! CLI for rendering railroad diagrams from Bikeshed DSL or KDL 2.0 to SVG or text.

use std::io::{self, Read, Write};
use std::process::ExitCode;

use railroad_diagrams::{Options, Syntax, parse};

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
            "Usage: railroad-diagrams [svg|standalone|unicode|ascii] [-s auto|dsl|kdl] [-e SOURCE]\n",
            "\n",
            "Render a Bikeshed DSL or KDL 2.0 railroad diagram to SVG or text.\n",
            "Reads from stdin if -e/--expr is omitted.\n",
            "\n",
            "Options:\n",
            "  -s, --syntax SYNTAX  Input syntax (default: auto).\n",
            "  -e, --expr SOURCE    Diagram source string (reads from stdin if omitted).\n",
            "  -V, --version        Show version and exit.\n",
            "  -h, --help           Show this help message and exit.",
        )
    );
}

fn run() -> Result<(), String> {
    let mut args = std::env::args().skip(1);
    let mut mode = Mode::Svg;
    let mut mode_set = false;
    let mut syntax = Syntax::Auto;
    let mut expr: Option<String> = None;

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
    let output = match mode {
        Mode::Svg => diagram.to_svg(),
        Mode::Standalone => diagram.to_standalone(),
        Mode::Unicode => diagram
            .try_to_text_with(&Options::unicode())
            .map_err(|e| e.to_string())?,
        Mode::Ascii => diagram
            .try_to_text_with(&Options::ascii())
            .map_err(|e| e.to_string())?,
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
