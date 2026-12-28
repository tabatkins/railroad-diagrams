# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
Python, JavaScript, and Rust releases share a single synchronized version via `[project].version` in `pyproject.toml`.

## [Unreleased]

- Add a --version/-V flag to the CLI
- Only allow http/https schemes on links by default (bad links stay as text, putting the disallowed url into a 'data-bad-url' attribute). Added ALLOWED_SCHEMES/allowed_schemes config to allowlist additional schemes. Relative or fragment links always remain valid.
- The interactive widget no longer accepts *full* arbitrary JS; instead, it manually parses a limited subset of JS (enough to handle every test in the suite and a reasonable amount of further syntax), so no more arbitrary JS execution.
- JS/Python CLI no longer accepts raw code as an expr syntax, only the Bikeshed and KDL syntaxes. If you want to write raw code on the command line, use the standard tools for that, importing the module instead.
- Forcibly stringify the title attribute in JS and Python
- Add a 64-deep nesting limit for diagrams, to avoid hitting stack overflows. (Since these are uncatchable in Rust, apply a naive scan counting the {} characters before invoking the kdl parser.)

## [4.0.2] - 2026-12-25

- **JS:** Raised minimum Node version to 22+ (dropping EOL Node 18/20), bumped `kdljs` to `^0.3.1` (including in `docs/generator.html`), and removed the now-unused `lodash-es` override.
- **CI:** Updated the JS test matrix to Node 22, 24, and 26, and bumped `actions/checkout` and `actions/setup-node` to `v7`.

## [4.0.1] - 2026-12-25

- **JS:** Normalized `bin["railroad-diagrams"]` in `js/package.json` from `"./cli.js"` to `"cli.js"` to eliminate npm's publish-time auto-correction warning.
- **CI:** Switched `.github/workflows/publish-npm.yml` to staged publishing (`npm stage publish`) for 2FA-approved releases and passed `--ignore-scripts` during staging so `npm test` only runs once.
- **build**: Switched the local project handling to uv and uv-build
- **all**: Escape the contents of styles, so malicious diagrams can't escape the <style> element.

## [4.0.0] - 2026-12-10

### Note for JavaScript users upgrading from npm 1.0.0

The npm package was last published at `1.0.0` in March 2015; `2.x` and `3.x` were released only on PyPI. `4.0.0` skips straight ahead to synchronize npm, PyPI, and the new crates.io package under a unified `semver.txt`. In addition to the changes since `3.0.1` listed below, major JS changes accumulated since npm `1.0.0` include:

- **Native ES modules and entrypoint:** Replaced the old non-module `railroad-diagrams.js` file with native ESM (`"type": "module"`, entrypoint `index.js` / `railroad.js`); the non-module script has been removed. Named exports are classes (`new Diagram(...)`), and the default export provides factory functions callable without `new` (`import rr from "railroad-diagrams"; rr.Diagram(...)`).
- **License metadata:** Updated `package.json` from `CC0-1.0` to `MIT` to match `LICENSE`.
- **Constructor signatures:** `Start` and `End` switched from a positional type argument to options bags (`{ type, label }` and `{ type }`); `Terminal`, `NonTerminal`, and `Comment` gained an optional `{ href, title, cls }` options bag; and non-`DiagramItem` children are automatically stringified into `Terminal`s.
- **Additional components:** Added `OptionalSequence`, `AlternatingSequence`, `MultipleChoice`, `HorizontalChoice`, `Group`, `Block`, and `Style`, and exported `Start`, `End`, and `Path`.
- **Additional helpers and layout fixes:** Added `toStandalone(style?)`, `walk(cb)`, and `DEBUG` / character-width settings on `Options`, alongside layout fixes across `Stack`, `Choice`, `OptionalSequence`, `HorizontalChoice`, and `Comment`.

See [js/README.md](js/README.md) for the current JavaScript API, or inspect the [full diff since npm 1.0.0][js-1.0.0-diff].

### Breaking Changes

- **Separate AST and SVG layers (JS & Python):** Diagram components are now pure AST nodes measured lazily at render time without mutating instances or storing SVG/layout state (`tagName`/`name`, `attrs`, `children`, `formatted`, or cached metrics such as `width`, `height`, `up`, `down`, `separators`, `innerWidth`, and `boxUp` — except on `Block`, where dimension fields are constructor inputs). `Diagram.format(...)` now returns a fresh `SvgElement` instead of `this`/`self`.
- **Plain `Options` object (Python):** Removed the mutable top-level module option globals (`VS`, `AR`, `DEBUG`, `DIAGRAM_CLASS`, `STROKE_ODD_PIXEL_LENGTH`, `INTERNAL_ALIGNMENT`, `CHAR_WIDTH`, `COMMENT_CHAR_WIDTH`, `ESCAPE_HTML`) in favor of `railroad.Options`, an instance of the `RailroadOptions` dataclass.
- **Move text drawing characters onto options (JS & Python):** Removed global `TextDiagram.parts` and `TextDiagram.setFormatting()` in favor of `RailroadOptions.TEXT_PARTS` (defaulting to a validated shallow copy of `TextDiagram.PARTS_UNICODE`; `TextDiagram.PARTS_UNICODE` and `TextDiagram.PARTS_ASCII` remain available as constants).
- **Removed legacy aliases and unused APIs:**
  - **JS:** Removed `FakeSVG` (use `DiagramItem` for AST nodes and `SvgElement` for rendered SVG nodes), `defaultCSS` (use `DEFAULT_STYLE`), `Diagram.addTo(diagramItem)`, `Path` inheriting from `DiagramItem`, and `Path.format()`.
  - **Python:** Removed `textDiagram()` (use `toTextDiagram()`), the `addDebug` export, `doubleenumerate`, and `Path.format()`.
- **Repository structure and runtime requirements:** Reorganized the repository into `python/`, `js/`, `rust/`, and `docs/`. Python moved from a single `railroad.py` module to the `railroad` package configured with `pyproject.toml` (requiring Python 3.12+); JS ships as ESM from `js/` (requiring Node 18+); Rust ships from `rust/` (requiring Rust 1.95).
- **Harmonized SVG output:** Normalized SVG formatting and added identifying kebab-case `class` attributes to every rendered component wrapper across Python, JS, and Rust.

### Added

- **Rust port (`railroad-diagrams` crate, MSRV 1.95+):** Added a Rust implementation in `rust/` with an immutable AST, SVG and Unicode/ASCII text renderers, optional `kdl` feature (enabled by default), and a `railroad-diagrams` CLI binary.
- **Text-mode diagram rendering (JS & Python):** Added preformatted Unicode and ASCII box-drawing output via `toText()` and `toTextDiagram()` (plus `writeText()` in Python) on diagrams and individual sub-components (#94, #105, #110), along with a text output mode in the online generator.
- **DSL and KDL 2.0 parsers (JS, Python & Rust):** Added `parse()`, `parseDsl()`, `parseKdl()`, and `detectSyntax()` (`parse_dsl()`, `parse_kdl()`, `detect_syntax()` in Rust) for Bikeshed's indentation-based DSL and a KDL 2.0 syntax, including syntax selection and auto-detection in the CLIs and online generator.
- **Per-call `RailroadOptions` overrides (JS & Python):** Exported `RailroadOptions` and accepted optional `options` overrides on formatting, SVG, text, and relevant `TextDiagram` methods (JS also accepts partial option objects), enabling isolated rendering without mutating global `Options`. (Rust accepts `&Options` on its `*_with` methods.)
- **Exported `SvgElement` (JS & Python):** Added the lightweight SVG element type returned by `Diagram.format(...)`, with non-mutating standalone SVG output.
- **Command-line interfaces:** Added `railroad-diagrams` CLIs for Python (`python -m railroad`), JS (`npx railroad-diagrams` / `js/cli.js`), and Rust supporting `svg`, `standalone`, `unicode`, and `ascii` output modes.
- **TypeScript declarations (JS):** Added `js/railroad.d.ts` and `js/tsconfig.json`, checked by `tsc` in `./lint`, CI, and the npm publish workflow.
- **CI, publishing, and GitHub Pages workflows:** Added workflows for multi-version CI (including 3-way byte-for-byte parity checks), GitHub Pages deployment from `main` serving `docs/` at the site root (with a new `docs/index.html` landing page), npm Trusted Publishing, and crates.io publishing.

### Changed

- **Cross-language API alignment:** Harmonized JS and Python naming and behavior (`DEFAULT_STYLE`, `Style` nodes, `.normal` and `.default` on `Choice` and `MultipleChoice`, and sub-component text output).
- **Python module split:** Refactored `python/railroad/` into an imports-only `__init__.py` backed by `diagram.py`, `svg.py`, `text.py`, `options.py`, and `parser.py`.
- **Online generator:** Defaulted `docs/generator.html` to KDL syntax and updated its font styling and disclaimer text for text-mode diagrams.
- **Maintenance and tooling:** Switched default branch references from `gh-pages` to `main`, adopted `tablish` for synchronized releases, updated `./lint`.

### Fixed

- Fixed `Choice` vertical sizing calculations for children with non-zero height (#106).
- Fixed `AlternatingSequence` text-diagram alignment to respect `INTERNAL_ALIGNMENT` instead of hard-coded padding (#122, #124).
- Fixed `HorizontalChoice` text-diagram output and updated `TextDiagram.appendBelow()` to honor `INTERNAL_ALIGNMENT`.
- Added missing `__repr__` methods to Python's `Group` and `HorizontalChoice` (#101, #102).
- Fixed flake8 configuration comment style prior to adopting Ruff (#103, #104).

[Unreleased]: https://github.com/tabatkins/railroad-diagrams/compare/v4.0.0...HEAD
[4.0.0]: https://github.com/tabatkins/railroad-diagrams/compare/c3a16b9dcb06f5d0ae2260f8414136917871d4c5...v4.0.0
[js-1.0.0-diff]: https://github.com/tabatkins/railroad-diagrams/compare/c20d5f11a1350e0b0e5818937e5b1c419adc8d94...v4.0.0
