Railroad-diagram Generator
==========================

<a href="https://github.com/tabatkins/railroad-diagrams/blob/gh-pages/docs/images/rr-title.svg"><img src="https://github.com/tabatkins/railroad-diagrams/raw/gh-pages/docs/images/rr-title.svg?sanitize=true" alt="Diagram(Stack('Generate', 'some'), OneOrMore(NonTerminal('railroad diagrams'), Comment('and more')))" title="Diagram(Stack('Generate', 'some'), OneOrMore(NonTerminal('railroad diagrams'), Comment('and more')))" width=10000></a>

```
        ╭──────────╮
├┼──────│ Generate │──┐
        ╰──────────╯  │
     ┌────────────────┘
     │    ╭──────╮           ┌───────────────────┐
     └────│ some │────────╭──│ railroad diagrams │──╮───┼┤
          ╰──────╯        │  └───────────────────┘  │
                          ╰─and more────────────────╯
(If this one looks messed up, you're probably on ChromeOS or Android,
 whose default monospace fonts don't include box-drawing characters,
 meaning it's falling back to a variable-width font for those chars.
 I can't adjust font on GitHub READMEs, but you can make sure *your*
 text editor or website uses a monospace font with proper support,
 so it'll look great when you generate text-based diagrams yourself.)
```

This is a small library for generating railroad diagrams
(like what [JSON.org](http://json.org) uses)
using SVG or Unicode/ASCII text, with both JavaScript and Python implementations.

Railroad diagrams are a way of visually representing a grammar
in a form that is more readable than using regular expressions or BNF.
They can easily represent any context-free grammar, and some more powerful grammars.
There are several railroad-diagram generators out there, but none of them had the visual appeal I wanted, so I wrote my own.

* [Interactive online generator](https://tabatkins.github.io/railroad-diagrams/docs/generator.html)
* [Example gallery](https://tabatkins.github.io/railroad-diagrams/docs/example.html)

Libraries
---------

This repository contains both the JavaScript and Python implementations with equivalent functionality:

* [JavaScript README](js/README.md) (`js/`, published on npm as `railroad-diagrams`)
* [Python README](python/README.md) (`python/`, published on PyPI as `railroad-diagrams`)

Repository Layout
-----------------

```text
railroad-diagrams/
├── python/          # Python 3.12+ package (`import railroad`) and pytest suite
├── js/              # JavaScript ESM package (`railroad-diagrams`), CSS, TypeScript defs, and node:test suite
├── docs/            # Interactive generator, examples, and documentation images
├── pyproject.toml   # Python packaging, linting, and tablish release configuration
├── semver.txt       # Shared version source of truth for PyPI and npm
└── lint             # Local test and lint runner
```

Development & Releasing
-----------------------

Run all local checks (Python tests, linters, manifest check, and JS tests when `node` is installed):

```sh
./lint
```

### Publishing to PyPI (via `tablish`)

Releases are managed with [`tablish`](https://github.com/tabatkins/tablish). Running `tablish` bumps `semver.txt`, automatically syncs `js/package.json` to the same version, runs `./lint`, builds and uploads the Python package to PyPI, commits the version bump, creates an annotated `vX.Y.Z` git tag, and pushes with `--follow-tags`:

```sh
tablish info               # inspect resolved publish settings
tablish bugfix --dry-run   # preview a patch release without uploading or committing
tablish bugfix             # publish patch release (or `feature` / `break` / explicit `X.Y.Z`)
```

### Publishing to npm

* **Automated (recommended):** Pushing a `vX.Y.Z` tag (which `tablish` does automatically) triggers [.github/workflows/publish-npm.yml](.github/workflows/publish-npm.yml) to verify versions, run the JS test suite, and publish `js/` to npm. Configure [npm Trusted Publishing](https://docs.npmjs.com/trusted-publishers/) for `railroad-diagrams` pointing at `publish-npm.yml` (or add an `NPM_TOKEN` repository secret).
* **Manual local publish:** Run from `js/`:

```sh
cd js
npm test
npm pack --dry-run
npm publish --access public
```

Caveats
-------

SVG can't actually respond to the sizes of content; in particular, there's no way to make SVG adjust sizing/positioning based on the length of some text.  Instead, I guess at some font metrics, which mostly work as long as you're using a fairly standard monospace font.  This works pretty well, but long text inside of a construct might eventually overflow the construct.


License
-------

Standard MIT license; see [LICENSE](LICENSE).

Don't ask me for permission to use any part of this project, **just use it**.
I would appreciate attribution, but that is not required by the license.
If you're doing something cool with it, again I'd appreciate it if you let me know, but that's not required either.
