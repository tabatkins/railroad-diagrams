Railroad-Diagram Generator, JS Version
=======================================

This is a small library for generating railroad diagrams
(like what [JSON.org](http://json.org) uses)
using SVG or Unicode/ASCII text, with JS, Python, and Rust ports.
[Here's an online dingus for you to play with and get SVG code from!](https://tabatkins.github.io/railroad-diagrams/generator.html)

(This is the README for the JS port;
see the [main README](https://github.com/tabatkins/railroad-diagrams) for other ports,
and for more non-JS-specific information.)

Installation
------------

Install from npm (ES module, Node 22+ or browsers, includes TypeScript declarations):

```sh
npm install railroad-diagrams
```

You can also import the default stylesheet in bundlers via `railroad-diagrams/railroad.css`, or copy `railroad.css` into your page.

Diagrams
--------

To use the library,
include `railroad.css` in your page,
and import the `railroad-diagrams` module (or `railroad.js` directly) in your script,
then call `Diagram(...)`.
Its arguments are the components of the diagram
(`Diagram` is a special form of `Sequence`).

The constructors for each node are named exports in the module;
the default export is an object of same-named functions that just call the constructors,
so you can construct diagrams without having to spam `new` all over the place:

```js
// Use the constructors
import { Diagram, Choice } from "railroad-diagrams";
const d = new Diagram("foo", new Choice(0, "bar", "baz"));

// Or use the functions that call the constructors for you
import rr from "railroad-diagrams";
const d = rr.Diagram("foo", rr.Choice(0, "bar", "baz"));

// Output as inline SVG DOM element (in a browser)...
container.appendChild(d.toSVG());
// Or output SVG source code...
container.textContent = "" + d;
// Or write out a standalone SVG as source...
console.log(d.toStandalone());
// Or instead render it as Unicode/ASCII text...
container.textContent = d.toText();
```

Alternately, you can construct a `ComplexDiagram()`;
it's identical to `Diagram()`,
but has slightly different start/end shapes,
same as what JSON.org does to distinguish between "leaf" types like number (ordinary `Diagram()`)
and "container" types like Array (`ComplexDiagram()`).

The `Diagram` class also has a few methods:

* `.walk(cb)` calls the `cb` function on the diagram, then on its child nodes, recursing down the tree (pre-order depth-first traversal). Use this if you want to inspect or sanitize nodes in the diagram.
* `.format(paddingTop?, paddingRight?, paddingBottom?, paddingLeft?, options?)` lays out the Diagram without mutating it and returns a fresh `SvgElement` (supporting `.toString()`, `.toStandalone(style?)`, `.toSVG()`, and `.addTo(parent)`). Pass 0-4 paddings, interpreted just like the CSS `padding` property; these default to `20` if not specified.
* `.toString(options?)` outputs the SVG of the diagram as a string, ready to be put into your HTML. This is *not* a standalone SVG file; it's intended to be embedded into HTML.
* `.toStandalone(style?, options?)` outputs the SVG of the diagram as a standalone SVG document string, with the embedded `<style>` placed as the first child of the root `<svg>` and wrapped in a prelude-less `@scope { ... }` rule (regardless of `Options.ALLOW_STYLE`). If `style` is omitted (`undefined`), `DEFAULT_STYLE` is embedded with `svg.railroad-diagram` rewritten to `:scope` for the root rule and dropped from descendant rules (the exported `DEFAULT_STYLE` and `railroad.css` keep `svg.railroad-diagram` for document-level stylesheets); pass a CSS string to customize it (use `:scope` to match the root `<svg>`), or `""` to omit the standalone `<style>` altogether.
* `.toSVG(options?)` outputs the diagram as an actual `<svg>` DOM element, ready for appending into a document (browser/DOM environments).
* `.toText(options?)` outputs a text-mode diagram as a string (available on `Diagram` and any `DiagramItem` sub-component). Pass `{ TEXT_PARTS: TextDiagram.PARTS_ASCII }` (or assign `Options.TEXT_PARTS = TextDiagram.PARTS_ASCII`) to switch to pure ASCII characters. Throws `RangeError` if `width * height` exceeds `Options.MAX_TEXT_CELLS`.
* `.toTextDiagram(options?)` returns the underlying `TextDiagram` object without enforcing `Options.MAX_TEXT_CELLS`, so you can inspect `.width` and `.height` before materializing `.lines` or calling `.toString()`.
* `.addTo(parent?, options?)` directly appends the diagram, as an `<svg>` element, to the specified parent element. If you omit the parent element, it appends to the parent of the last `<script>` element in the document.

CLI
---

You can also render diagrams from the command line via `npx railroad-diagrams` (or `node cli.js`), accepting Bikeshed's indentation DSL (`-s dsl`), KDL 2.0 (`-s kdl`), or auto-detected DSL/KDL (`-s auto`, the default):

```sh
npx railroad-diagrams svg -e 'Choice: 0
	T: bar
	T: baz'
npx railroad-diagrams unicode -s kdl -e 'choice 0 { t bar; t baz }'
```

Additional CLI flags (see [Options](#options) for details):

* `--allow-style`: emit inline `<style>` elements for node styles (wrapped in `@scope`; trusted diagrams only; sets `ALLOW_STYLE: true`).
* `--allow-scheme SCHEME`: allow an extra `href` URL scheme without a trailing `:` (repeatable, e.g. `--allow-scheme mailto --allow-scheme tel`; `http` and `https` are always allowed; populates `ALLOWED_SCHEMES`).
* `--max-text-cells N|none`: set the maximum text diagram size in cells (`width * height`, default `1000000`), or pass `none` to disable the limit (sets `MAX_TEXT_CELLS`).

In `unicode` and `ascii` modes, the CLI replaces C0/C1 control characters (`U+0000`–`U+001F` except tab, LF, and CR, plus `U+007F`–`U+009F`, including ANSI `ESC`) with `U+FFFD`.

Parsing Text Syntaxes (DSL & KDL 2.0)
-------------------------------------

In addition to constructing diagrams programmatically, you can parse either [Bikeshed's indentation DSL](https://github.com/tabatkins/railroad-diagrams#indentation-dsl) or [KDL 2.0](https://github.com/tabatkins/railroad-diagrams#kdl-20). See the [Input Syntaxes](https://github.com/tabatkins/railroad-diagrams#input-syntaxes) section of the main README for the full grammar, supported commands/nodes, properties, and [auto-detection](https://github.com/tabatkins/railroad-diagrams#auto-detection) rules.

```js
import { parse, parseDsl, parseKdl, detectSyntax, ParseError } from "railroad-diagrams";

// Auto-detect Bikeshed DSL vs KDL 2.0:
const d1 = parse(`
Stack:
	Or: 1
		T: --
		Seq:
			Opt: skip
				T: -
			N: ident
`);

const d2 = parse(`
stack {
	choice 1 {
		t "--"
		seq {
			opt skip { t "-" }
			n ident
		}
	}
}
`);
```

* `parse(source, syntax = "auto")`: parses `"dsl"` (`"bikeshed"`), `"kdl"`, or `"auto"` (auto-detect via `detectSyntax()`). Throws `ParseError` on invalid input.
* `parseDsl(source)`: parses Bikeshed's significant-whitespace DSL (also available with zero dependencies via `railroad-diagrams/dsl`).
* `parseKdl(source)`: parses KDL 2.0 via `kdljs` (supports `PascalCase`, `kebab-case`, and short aliases like `t`, `n`, `c`, `s`, `seq`, `or`, `opt`, `plus`, `star`).
* `detectSyntax(source)`: returns `"dsl"` or `"kdl"`.
* `ParseError`: `Error` subclass thrown on syntax or validation errors (with `.line`).
* Zero-dependency core: `railroad-diagrams/railroad.js` exports the core diagram classes with no external dependencies (for direct browser `<script type="module">` usage without an import map).


Components
----------

Components are either leaves or containers.
Every component except `Skip()` (as well as `Diagram()` and `ComplexDiagram()`) accepts an optional `style` CSS string in its options object (including a trailing `{ style }` object on containers, even when omitting optional middle arguments on `Optional`, `OneOrMore`, `ZeroOrMore`, or `Group`), stored on `.style` and emitted in SVG only when non-empty and `Options.ALLOW_STYLE` is `true` (ignored in text diagrams and `walk()`).

The leaves:
* `Terminal(text[, {href, title, cls}])` or a bare string - represents literal text.

    All the properties in the options bag are optional:
    * `href` makes the text a hyperlink with the given URL (only `http`, `https`, and relative URLs/fragments are allowed by default; see `Options.ALLOWED_SCHEMES`)
    * `title` adds an SVG `<title>` element to the element,
        giving it "hover text"
        and a description for screen-readers and other assistive tech
    * `cls` is additional classes to apply to the element,
        beyond the default `'terminal'`

* `NonTerminal(text[, {href, title, cls}])` - represents an instruction or another production.

    The optional arguments have the same meaning as for Terminal,
    except that the default class is `'non-terminal'`.

* `Comment(text[, {href, title, cls}])` - a comment.

    The optional arguments have the same meaning as for Terminal,
    except that the default class is `'comment'`.

* `Skip()` - an empty line

* `Block({width, up, height, down, needsSpace}?)` - a generic rectangular placeholder block (useful for layout testing or custom components). Each dimension is clamped to `0`–`10000` (with `NaN` mapped to `0`).

* `Start({type, label}?)` and `End({type}?)` - the start/end shapes. These are supplied by default, but if you want to supply a label to the diagram, you can create a `Start()` explicitly (as the first child of the Diagram!). The `type` property takes either `"simple"` (the default) or `"complex"`, a la `Diagram()` and `ComplexDiagram()`. All properties are optional.

The containers:
* `Sequence(...children)` - like simple concatenation in a regex.

    ![Sequence('1', '2', '3')](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-sequence.svg?sanitize=true "Sequence('1', '2', '3')")

* `Stack(...children)` - identical to a Sequence, but the items are stacked vertically rather than horizontally. Best used when a simple Sequence would be too wide; instead, you can break the items up into a Stack of Sequences of an appropriate width.

    ![Stack('1', '2', '3')](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-stack.svg?sanitize=true "Stack('1', '2', '3')")

* `OptionalSequence(...children)` - a Sequence where every item is *individually* optional, but at least one item must be chosen

    ![OptionalSequence('1', '2', '3')](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-optionalsequence.svg?sanitize=true "OptionalSequence('1', '2', '3')")

* `Choice(index, ...children)` - like `|` in a regex.  The index argument specifies which child is the "normal" choice and should go in the middle

    ![Choice(1, '1', '2', '3')](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-choice.svg?sanitize=true "Choice(1, '1', '2', '3')")

* `MultipleChoice(index, type, ...children)` - like `||` or `&&` in a CSS grammar; it's similar to a Choice, but more than one branch can be taken.  The index argument specifies which child is the "normal" choice and should go in the middle, while the type argument must be either `"any"` (1+ branches can be taken) or `"all"` (all branches must be taken).

    ![MultipleChoice(1, 'all', '1', '2', '3')](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-multiplechoice.svg?sanitize=true "MultipleChoice(1, 'all', '1', '2', '3')")

* `HorizontalChoice(...children)` - Identical to Choice, but the items are stacked horizontally rather than vertically. There's no "straight-line" choice, so it just takes a list of children. Best used when a simple Choice would be too tall; instead, you can break up the items into a HorizontalChoice of Choices of an appropriate height.

    ![HorizontalChoice(Choice(2,'0','1','2','3','4'), Choice(2, '5', '6', '7', '8', '9'))](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-horizontalchoice.svg?sanitize=true "HorizontalChoice(Choice(2,'0','1','2','3','4'), Choice(2, '5', '6', '7', '8', '9'))")

* `Optional(child[, skip])` - like `?` in a regex.  A shorthand for `Choice(1, Skip(), child)`.  If the optional `skip` parameter is `true` or `"skip"`, it instead puts the `Skip()` in the straight-line path, for when the "normal" behavior is to omit the item.

    ![Optional('foo'), Optional('bar', 'skip')](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-optional.svg?sanitize=true "Optional('foo'), Optional('bar', 'skip')")

* `OneOrMore(child[, repeat])` - like `+` in a regex.  The `repeat` argument is optional, and specifies something that must go between the repetitions (usually a `Comment()`, but sometimes things like `","`, etc.)

    ![OneOrMore('foo', Comment('bar'))](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-oneormore.svg?sanitize=true "OneOrMore('foo', Comment('bar'))")

* `AlternatingSequence(option1, option2)` - similar to a OneOrMore, where you must alternate between the two choices, but allows you to start and end with either element. (OneOrMore requires you to start and end with the "child" node.)

    ![AlternatingSequence('foo', 'bar')](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-alternatingsequence.svg?sanitize=true "AlternatingSequence('foo', 'bar')")

* `ZeroOrMore(child[, repeat[, skip]])` - like `*` in a regex.  A shorthand for `Optional(OneOrMore(child, repeat), skip)`.  Both `repeat` (same as in `OneOrMore()`) and `skip` (same as in `Optional()`) are optional.

    ![ZeroOrMore('foo', Comment('bar')), ZeroOrMore('foo', Comment('bar'), 'skip')](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-zeroormore.svg?sanitize=true "ZeroOrMore('foo', Comment('bar')), ZeroOrMore('foo', Comment('bar'), 'skip')")

* `Group(child[, label])` - highlights its child with a dashed outline, and optionally labels it. Passing a string as the label constructs a Comment, or you can build one yourself (to give an href or title).

    ![Sequence("foo", Group(Choice(0, NonTerminal('option 1'), NonTerminal('or two')), "label"), "bar")](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-group.svg?sanitize=true "Sequence('foo', Group(Choice(0, NonTerminal('option 1'), NonTerminal('or two')), 'label'), 'bar')")

Options
-------

Default rendering options live on the exported `Options` object (an instance of `RailroadOptions`), which you can mutate directly. To render with custom settings without mutating global state, construct `new RailroadOptions({ ... })` (or pass a partial options object — omitted fields use the library defaults) to `.format()`, `.toString()`, `.toStandalone()`, `.toSVG()`, `.addTo()`, `.toText()`, or `.toTextDiagram()` (for example, `d.toString(new RailroadOptions({ VS: 12, AR: 15 }))`).
You can also change the CSS file - feel free to tweak to your heart's content.
Note, though, that if you change the text sizes in the CSS,
you'll have to go adjust the options specifying the text metrics as well.

* `Options.VS` - sets the minimum amount of vertical separation between two items, in CSS px.  Note that the stroke width isn't counted when computing the separation; this shouldn't be relevant unless you have a very small separation or very large stroke width. Defaults to `8`.  Ignored for text diagrams.
* `Options.AR` - the radius of the arcs, in CSS px, used in the branching containers like Choice.  This has a relatively large effect on the size of non-trivial diagrams.  Both tight and loose values look good, depending on what you're going for. Defaults to `10`.  Ignored for text diagrams.
* `Options.DIAGRAM_CLASS` - the class set on the root `<svg>` element of each diagram, for use in the CSS stylesheet. Defaults to `"railroad-diagram"`.  Ignored for text diagrams.
* `Options.STROKE_ODD_PIXEL_LENGTH` - the default stylesheet uses odd pixel lengths for 'stroke'. Due to rasterization artifacts, they look best when the item has been translated half a pixel in both directions. If you change the styling to use a stroke with even pixel lengths, you'll want to set this variable to `false`.  Ignored for text diagrams.
* `Options.INTERNAL_ALIGNMENT` - when some branches of a container are narrower than others, this determines how they're aligned in the extra space.  Defaults to `"center"`, but can be set to `"left"` or `"right"`.
* `Options.CHAR_WIDTH` - the approximate width, in CSS px, of characters in normal text (`Terminal` and `NonTerminal`). Defaults to `8.5`.  Ignored for text diagrams.
* `Options.COMMENT_CHAR_WIDTH` - the approximate width, in CSS px, of character in `Comment` text, which by default is smaller than the other textual items. Defaults to `7`.  Ignored for text diagrams.
* `Options.DEBUG` - if `true`, writes some additional "debug information" into the attributes of elements in the output, to help debug sizing issues. Defaults to `false`.  Ignored for text diagrams.
* `Options.ESCAPE_HTML` - if `true`, causes `.toText()` to replace `"&"`, `"<"`, `">"`, `'"'`, and `"'"` with their HTML-entity equivalents, so text diagram output can be placed in HTML files unchanged.  Defaults to `true`.
* `Options.TEXT_PARTS` - map of single-character drawing strings used by text diagrams. Defaults to a copy of `TextDiagram.PARTS_UNICODE`; use `TextDiagram.PARTS_ASCII` for pure ASCII output.
* `Options.ALLOWED_SCHEMES` - array (or iterable) of additional URL schemes allowed in node `href` attributes, matched case-insensitively without a trailing `:` (e.g. `["mailto"]`). Defaults to `[]`. `http` and `https` are always allowed, along with relative URLs and fragments (such as `#foo` or `page.html`). Protocol-relative URLs (`//host`), unparseable URLs, and disallowed schemes (such as `javascript:`) omit the `<a>` wrapper and set `data-bad-url` to the rejected URL on the `<text>` element.
* `Options.ALLOW_STYLE` - if `true`, emits inline `<style>` elements for non-empty node `style` strings (including those parsed from DSL/KDL `Style` nodes and KDL `style` properties) in SVG output, wrapped in a prelude-less `@scope { ... }` rule. Defaults to `false` (so node styles are omitted). A `Diagram`'s `style` is placed directly under the root `<svg>` after `<g>` (so `:scope` matches `<svg>` and it follows any standalone `<style>`); all other node styles sit inside their node's `<g>`. Does not affect the standalone stylesheet emitted by `.toStandalone()`. Note that `@scope` is not a security boundary: untrusted CSS can escape the rule to style a host document or trigger external `url()` fetches, so only enable this for trusted diagrams.
* `Options.MAX_TEXT_CELLS` - maximum number of character cells (`width * height`, counted before newlines and HTML escaping) that `.toText()` will materialize. Defaults to `1_000_000`; must be a non-negative integer, or `null` to disable the limit. Exceeding it throws `RangeError` before rendering the text grid. `.toTextDiagram()` and raw `TextDiagram` primitives are not capped, so callers can inspect `.width` and `.height` first. Ignored for SVG diagrams.
