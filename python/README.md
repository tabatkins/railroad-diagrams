Railroad-Diagram Generator, Python Version
==========================================

This is a small library for generating railroad diagrams
(like what [JSON.org](http://json.org) uses)
using SVG or Unicode/ASCII text, with JS, Python, and Rust ports.
[Here's an online dingus for you to play with and get SVG code from!](https://tabatkins.github.io/railroad-diagrams/generator.html)

(This is the README for the Python port;
see the [main README](https://github.com/tabatkins/railroad-diagrams) for other ports,
and for more non-Python-specific information.)

Installation
------------

Requires Python 3.12+.

```sh
uv add railroad-diagrams
```

(Or with `pip`: `pip install railroad-diagrams`.)

Diagrams
--------

Constructing a diagram is a set of nested calls.
To create an SVG diagram:

```python
import sys
from railroad import Diagram, Choice

d = Diagram("foo", Choice(0, "bar", "baz"))
# Stream directly to a file/writer:
d.writeSvg(sys.stdout.write)
# Or get a string directly:
svg = d.toSvg()  # or str(d)
```

To create a text-format diagram:

```python
import sys
from railroad import Diagram, Choice

d = Diagram("foo", Choice(0, "bar", "baz"))
d.writeText(sys.stdout.write)
# Or get a string directly:
text = d.toText()
```

A railroad diagram must be started as a `Diagram` (or `ComplexDiagram`) object,
which takes a list of diagram items,
defined below.

The `Diagram()` constructor also optionally takes a `type` keyword argument:

* `type`: JSON.org, the inspiration for these diagram's styling, technically has two varieties of Diagrams: a `"simple"` kind it uses for "leaf" types like numbers, and a `"complex"` kind which is used for container types like arrays. The only difference is the shape of the start/end indicators of the diagram.

    Diagrams default to being `"simple"`, but you can choose by passing `type="simple"` or `type="complex"`, or by using `ComplexDiagram(...)` directly.

Diagram objects are pure AST nodes evaluated lazily at render time. Call `.format(*paddings, options=None)` to lay out a diagram without mutating it and return an `SvgElement` (supporting `.writeSvg(cb)`, `.toSvg()`, `.writeStandalone(cb, css=None)`, and `.toStandalone(css=None)`), specifying 0-4 CSS-style padding values (defaulting to 20px).

Output methods on `Diagram` (and `.writeText()` / `.toText()` / `.toTextDiagram()` on any `DiagramItem`) also accept an optional `options: RailroadOptions | None = None` argument to override the shared `Options` without mutating global state:

* `.writeSvg(cb, options=None)` / `.toSvg(options=None)` / `str(diagram)`: produces an SVG fragment appropriate to include directly in HTML. For `.writeSvg(cb)`, pass a callback such as `sys.stdout.write` or any file object's `.write`.
* `.writeStandalone(cb, css=None, options=None)` / `.toStandalone(css=None, options=None)`: formats the SVG as a standalone SVG document (including XML namespaces and an embedded `<style>` element placed as the first child of the root `<svg>`, wrapped in a prelude-less `@scope { ... }` rule, regardless of `ALLOW_STYLE`). If `css` is omitted or `None`, `DEFAULT_STYLE` is included with `svg.railroad-diagram` rewritten to `:scope` for the root rule and dropped from descendant rules (the exported `DEFAULT_STYLE` keeps `svg.railroad-diagram` for document-level stylesheets); pass your own CSS string to override it (use `:scope` to match the root `<svg>`), or `""` to omit the standalone `<style>` altogether.
* `.writeText(cb, options=None)` / `.toText(options=None)`: renders the diagram (or any sub-component) as pre-formatted Unicode (or ASCII) text. Pass `options=RailroadOptions(TEXT_PARTS=TextDiagram.PARTS_ASCII)` (or set `Options.TEXT_PARTS = TextDiagram.PARTS_ASCII`) to switch to pure ASCII box characters. Raises `ValueError` if `width * height` exceeds `MAX_TEXT_CELLS`.
* `.toTextDiagram(options=None)`: returns the underlying `TextDiagram` object without enforcing `MAX_TEXT_CELLS`, so you can inspect `.width` and `.height` before materializing `.lines` or calling `str()`.
* `.walk(cb)`: walks the component tree in pre-order depth-first traversal (the node first, then each child).

CLI
---

You can also render diagrams from the command line via `railroad-diagrams` (or `python -m railroad`), accepting Bikeshed's indentation DSL (`-s dsl`), KDL 2.0 (`-s kdl`), or auto-detected DSL/KDL (`-s auto`, the default):

```sh
railroad-diagrams svg -e 'Choice: 0
	T: bar
	T: baz'
railroad-diagrams unicode -s kdl -e 'choice 0 { t bar; t baz }'
```

Additional CLI flags (see [Options](#options) for details):

* `--allow-style`: emit inline `<style>` elements for node styles (wrapped in `@scope`; trusted diagrams only; sets `ALLOW_STYLE=True`).
* `--allow-scheme SCHEME`: allow an extra `href` URL scheme without a trailing `:` (repeatable, e.g. `--allow-scheme mailto --allow-scheme tel`; `http` and `https` are always allowed; populates `ALLOWED_SCHEMES`).
* `--max-text-cells N|none`: set the maximum text diagram size in cells (`width * height`, default `1000000`), or pass `none` to disable the limit (sets `MAX_TEXT_CELLS`).

In `unicode` and `ascii` modes, the CLI replaces C0/C1 control characters (`U+0000`–`U+001F` except tab, LF, and CR, plus `U+007F`–`U+009F`, including ANSI `ESC`) with `U+FFFD`.

Parsing Text Syntaxes (DSL & KDL 2.0)
-------------------------------------

In addition to constructing diagrams programmatically, you can parse either [Bikeshed's indentation DSL](https://github.com/tabatkins/railroad-diagrams#indentation-dsl) or [KDL 2.0](https://github.com/tabatkins/railroad-diagrams#kdl-20). See the [Input Syntaxes](https://github.com/tabatkins/railroad-diagrams#input-syntaxes) section of the main README for the full grammar, supported commands/nodes, properties, and [auto-detection](https://github.com/tabatkins/railroad-diagrams#auto-detection) rules.

```python
import railroad

# Auto-detect Bikeshed DSL vs KDL 2.0:
d1 = railroad.parse("""
Stack:
	Or: 1
		T: --
		Seq:
			Opt: skip
				T: -
			N: ident
""")

d2 = railroad.parse("""
stack {
	choice 1 {
		t "--"
		seq {
			opt skip { t "-" }
			n ident
		}
	}
}
""")
```

Available helpers:

* `parse(source, syntax="auto")`: parses `"dsl"` (`"bikeshed"`), `"kdl"`, or `"auto"` (auto-detect via `detectSyntax()`). Raises `ParseError` on invalid input.
* `parseDsl(source)`: parses Bikeshed's significant-whitespace DSL.
* `parseKdl(source)`: parses KDL 2.0 (supports `PascalCase`, `kebab-case`, and short aliases like `t`, `n`, `c`, `s`, `seq`, `or`, `opt`, `plus`, `star`).
* `detectSyntax(source)`: returns `"dsl"` or `"kdl"`.
* `ParseError`: `ValueError` subclass raised on syntax or validation errors (with optional `.line`).

Components
----------

Components are either leaves (containing only text or similar)
or containers (containing other components).
Every component except `Skip()` (as well as `Diagram()` and `ComplexDiagram()`) accepts an optional keyword-only `style: str | None = None` CSS string, stored on `.style` and emitted in SVG only when non-empty and `ALLOW_STYLE` is `True` (ignored in text diagrams and `walk()`).

The leaves:
* `Terminal(text, href=None, title=None, cls="")` or a bare string - represents literal text.

    All arguments past the first are optional:
    * `href` makes the text a hyperlink with the given URL (only `http`, `https`, and relative URLs/fragments are allowed by default; see `ALLOWED_SCHEMES`)
    * `title` adds an SVG `<title>` element to the element,
        giving it "hover text"
        and a description for screen-readers and other assistive tech
    * `cls` is additional classes to apply to the element,
        beyond the default `'terminal'`

* `NonTerminal(text, href=None, title=None, cls="")` - represents an instruction or another production.

    The optional arguments have the same meaning as for Terminal,
    except that the default class is `'non-terminal'`.

* `Comment(text, href=None, title=None, cls="")` - a comment.

    The optional arguments have the same meaning as for Terminal,
    except that the default class is `'comment'`.

* `Skip()` - an empty line

* `Block(width=50, up=15, height=25, down=15, needsSpace=True)` - a generic rectangular placeholder block (useful for layout testing or custom components). Each dimension is clamped to `0`–`10000` (with `NaN` mapped to `0`).

* `Start(type="simple", label=None)` and `End(type="simple")` - the start/end shapes. These are supplied by default, but if you want to supply a label to the diagram, you can create a `Start()` explicitly (as the first child of the Diagram!). The `type` argument takes either `"simple"` (the default) or `"complex"`, a la `Diagram()` and `ComplexDiagram()`. All arguments are optional.

The containers:
* `Sequence(*children)` - like simple concatenation in a regex.

    ![Sequence('1', '2', '3')](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-sequence.svg?sanitize=true "Sequence('1', '2', '3')")

* `Stack(*children)` - identical to a Sequence, but the items are stacked vertically rather than horizontally. Best used when a simple Sequence would be too wide; instead, you can break the items up into a Stack of Sequences of an appropriate width.

    ![Stack('1', '2', '3')](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-stack.svg?sanitize=true "Stack('1', '2', '3')")

* `OptionalSequence(*children)` - a Sequence where every item is *individually* optional, but at least one item must be chosen

    ![OptionalSequence('1', '2', '3')](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-optionalsequence.svg?sanitize=true "OptionalSequence('1', '2', '3')")

* `Choice(index, *children)` - like `|` in a regex.  The index argument specifies which child is the "normal" choice and should go in the middle (starting from 0 for the first child).

    ![Choice(1, '1', '2', '3')](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-choice.svg?sanitize=true "Choice(1, '1', '2', '3')")

* `MultipleChoice(index, type, *children)` - like `||` or `&&` in a CSS grammar; it's similar to a Choice, but more than one branch can be taken.  The index argument specifies which child is the "normal" choice and should go in the middle, while the type argument must be either `"any"` (1+ branches can be taken) or `"all"` (all branches must be taken).

    ![MultipleChoice(1, 'all', '1', '2', '3')](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-multiplechoice.svg?sanitize=true "MultipleChoice(1, 'all', '1', '2', '3')")

* `HorizontalChoice(*children)` - Identical to Choice, but the items are stacked horizontally rather than vertically. There's no "straight-line" choice, so it just takes a list of children. Best used when a simple Choice would be too tall; instead, you can break up the items into a HorizontalChoice of Choices of an appropriate height.

    ![HorizontalChoice(Choice(2,'0','1','2','3','4'), Choice(2, '5', '6', '7', '8', '9'))](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-horizontalchoice.svg?sanitize=true "HorizontalChoice(Choice(2,'0','1','2','3','4'), Choice(2, '5', '6', '7', '8', '9'))")

* `Optional(child, skip=False)` - like `?` in a regex.  A shorthand for `Choice(1, Skip(), child)`.  If the optional `skip` parameter is `True` (or `"skip"`), it instead puts the `Skip()` in the straight-line path, for when the "normal" behavior is to omit the item.

    ![Optional('foo'), Optional('bar', 'skip')](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-optional.svg?sanitize=true "Optional('foo'), Optional('bar', 'skip')")

* `OneOrMore(child, repeat=None)` - like `+` in a regex.  The `repeat` argument is optional, and specifies something that must go between the repetitions (usually a `Comment()`, but sometimes things like `","`, etc.)

    ![OneOrMore('foo', Comment('bar'))](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-oneormore.svg?sanitize=true "OneOrMore('foo', Comment('bar'))")

* `AlternatingSequence(option1, option2)` - similar to a OneOrMore, where you must alternate between the two choices, but allows you to start and end with either element. (OneOrMore requires you to start and end with the "child" node.)

    ![AlternatingSequence('foo', 'bar')](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-alternatingsequence.svg?sanitize=true "AlternatingSequence('foo', 'bar')")

* `ZeroOrMore(child, repeat=None, skip=False)` - like `*` in a regex.  A shorthand for `Optional(OneOrMore(child, repeat), skip)`.  Both `repeat` (same as in `OneOrMore()`) and `skip` (same as in `Optional()`) are optional.

    ![ZeroOrMore('foo', Comment('bar')), ZeroOrMore('foo', Comment('bar'), 'skip')](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-zeroormore.svg?sanitize=true "ZeroOrMore('foo', Comment('bar')), ZeroOrMore('foo', Comment('bar'), 'skip')")

* `Group(child, label=None)` - highlights its child with a dashed outline, and optionally labels it. Passing a string as the label constructs a Comment, or you can build one yourself (to give an href or title).

    ![Sequence("foo", Group(Choice(0, NonTerminal('option 1'), NonTerminal('or two')), "label"), "bar")](https://github.com/tabatkins/railroad-diagrams/raw/main/docs/images/rr-group.svg?sanitize=true "Sequence('foo', Group(Choice(0, NonTerminal('option 1'), NonTerminal('or two')), 'label'), 'bar')")


Options
-------

Default rendering options live on `railroad.Options` (an instance of the `RailroadOptions` dataclass), which you can mutate directly via `railroad.Options.OPTION_NAME_HERE = ...`. To render with custom settings without mutating global state, instantiate `RailroadOptions(...)` and pass it as `options=...` to `.format()`, `.toSvg()`, `.writeSvg()`, `.toStandalone()`, `.writeStandalone()`, `.toText()`, `.writeText()`, or `.toTextDiagram()` (for example, `diagram.toSvg(options=RailroadOptions(VS=12, AR=15))`).
Note that if you change the text sizes in the CSS,
you'll have to adjust the text metrics here as well.

* `VS` - sets the minimum amount of vertical separation between two items, in CSS px.  Note that the stroke width isn't counted when computing the separation; this shouldn't be relevant unless you have a very small separation or very large stroke width. Defaults to `8`.  Ignored for text diagrams.
* `AR` - the radius of the arcs, in CSS px, used in the branching containers like Choice.  This has a relatively large effect on the size of non-trivial diagrams.  Both tight and loose values look good, depending on what you're going for. Defaults to `10`.  Ignored for text diagrams.
* `DIAGRAM_CLASS` - the class set on the root `<svg>` element of each diagram, for use in the CSS stylesheet. Defaults to `"railroad-diagram"`.  Ignored for text diagrams.
* `STROKE_ODD_PIXEL_LENGTH` - the default stylesheet uses odd pixel lengths for 'stroke'. Due to rasterization artifacts, they look best when the item has been translated half a pixel in both directions. If you change the styling to use a stroke with even pixel lengths, you'll want to set this variable to `False`.  Ignored for text diagrams.
* `INTERNAL_ALIGNMENT` - when some branches of a container are narrower than others, this determines how they're aligned in the extra space.  Defaults to `"center"`, but can be set to `"left"` or `"right"`.
* `CHAR_WIDTH` - the approximate width, in CSS px, of characters in normal text (`Terminal` and `NonTerminal`). Defaults to `8.5`.  Ignored for text diagrams.
* `COMMENT_CHAR_WIDTH` - the approximate width, in CSS px, of character in `Comment` text, which by default is smaller than the other textual items. Defaults to `7`.  Ignored for text diagrams.
* `DEBUG` - if `True`, writes some additional "debug information" into the attributes of elements in the output, to help debug sizing issues. Defaults to `False`.  Ignored for text diagrams.
* `ESCAPE_HTML` - if `True`, causes `Diagram.writeText()` and `Diagram.toText()` to replace `"&"`, `"<"`, `">"`, `'"'`, and `"'"` with their HTML-entity equivalents, so text diagram output can be placed in HTML files unchanged.  Defaults to `True`.
* `TEXT_PARTS` - mapping of single-character drawing strings used for text diagrams. Defaults to a copy of `TextDiagram.PARTS_UNICODE`; use `TextDiagram.PARTS_ASCII` for pure ASCII output.
* `ALLOWED_SCHEMES` - set of additional URL schemes allowed in node `href` attributes, matched case-insensitively without a trailing `:` (e.g. `{"mailto"}`). Defaults to an empty set. `http` and `https` are always allowed, along with relative URLs and fragments (such as `#foo` or `page.html`). Protocol-relative URLs (`//host`), unparseable URLs, and disallowed schemes (such as `javascript:`) omit the `<a>` wrapper and set `data-bad-url` to the rejected URL on the `<text>` element.
* `ALLOW_STYLE` - if `True`, emits inline `<style>` elements for non-empty node `style` strings (including those parsed from DSL/KDL `Style` nodes and KDL `style` properties) in SVG output, wrapped in a prelude-less `@scope { ... }` rule. Defaults to `False` (so node styles are omitted). A `Diagram`'s `style` is placed directly under the root `<svg>` after `<g>` (so `:scope` matches `<svg>` and it follows any standalone `<style>`); all other node styles sit inside their node's `<g>`. Does not affect the standalone stylesheet emitted by `toStandalone()` / `writeStandalone()`. Note that `@scope` is not a security boundary: untrusted CSS can escape the rule to style a host document or trigger external `url()` fetches, so only enable this for trusted diagrams.
* `MAX_TEXT_CELLS` - maximum number of character cells (`width * height`, counted before newlines and HTML escaping) that `.toText()` and `.writeText()` will materialize. Defaults to `1_000_000`; must be a non-negative `int`, or `None` to disable the limit. Exceeding it raises `ValueError` before rendering the text grid. `.toTextDiagram()` and raw `TextDiagram` primitives are not capped, so callers can inspect `.width` and `.height` first. Ignored for SVG diagrams.
