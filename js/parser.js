import { parse as parseKdlDoc } from "kdljs";
import {
	AlternatingSequence,
	Block,
	Comment,
	Diagram,
	End,
	Group,
	NonTerminal,
	OneOrMore,
	Optional,
	Skip,
	Start,
	Terminal,
	ZeroOrMore,
} from "./railroad.js";
import {
	ParseError,
	detectSyntax,
	parseDsl,
	_MAX_DEPTH,
	_lookupCommand,
	_makeChoice,
	_makeDiagram,
	_makeHorizontalChoice,
	_makeMultipleChoice,
	_makeOptionalSequence,
	_makeSequence,
	_makeStack,
	_mergeStyles,
} from "./dsl.js";

export { ParseError, detectSyntax, parseDsl };

const _PROPS_STYLE = new Set(["style"]);
const _PROPS_TYPE = new Set(["type", "style"]);
const _PROPS_LEAF = new Set(["href", "title", "cls", "class", "style"]);
const _PROPS_START = new Set(["type", "label", "style"]);
const _PROPS_BLOCK = new Set(["width", "up", "height", "down", "needsSpace", "needs-space", "style"]);
const _PROPS_CHOICE = new Set(["default", "normal", "style"]);
const _PROPS_MULTI_CHOICE = new Set(["default", "normal", "type", "style"]);
const _PROPS_SKIP = new Set(["skip", "style"]);
const _PROPS_LABEL = new Set(["label", "style"]);

function _kdlRejectProps(props, cmd) {
	if (!props) return;
	for (const key in props) {
		if (Object.hasOwn(props, key)) {
			throw new ParseError(`${cmd} does not accept property '${key}'.`);
		}
	}
}

function _kdlCheckNoExtraProps(props, allowed, cmd) {
	if (!props) return;
	for (const key in props) {
		if (Object.hasOwn(props, key) && !allowed.has(key)) {
			throw new ParseError(`${cmd} does not accept property '${key}'.`);
		}
	}
}

function _kdlExpectStr(val, context) {
	if (typeof val !== "string") {
		throw new ParseError(`${context} must be a string, got ${typeof val}.`);
	}
	return val;
}

function _kdlExpectInt(val, context) {
	if (typeof val === "number" && Number.isInteger(val)) {
		return val;
	}
	throw new ParseError(`${context} must be an integer, got ${JSON.stringify(val)}.`);
}

function _kdlExpectNumber(val, context) {
	if (typeof val === "number" && Number.isFinite(val)) {
		return val;
	}
	throw new ParseError(`${context} must be a finite number, got ${JSON.stringify(val)}.`);
}

function _kdlExpectBool(val, context) {
	if (typeof val !== "boolean") {
		throw new ParseError(`${context} must be a boolean, got ${JSON.stringify(val)}.`);
	}
	return val;
}

function _kdlExpectSkip(val, cmd) {
	if (typeof val === "boolean") {
		return val;
	}
	if (val === "skip") {
		return true;
	}
	throw new ParseError(`${cmd} skip option must be a boolean or 'skip', got ${JSON.stringify(val)}.`);
}

function _parseKdlStyle(node) {
	if (node.children && node.children.length) {
		throw new ParseError("Style nodes cannot have children.");
	}
	_kdlRejectProps(node.properties || {}, "Style");
	const args = node.values || [];
	if (args.length !== 1) {
		throw new ParseError("Style requires exactly one CSS string argument.");
	}
	return _kdlExpectStr(args[0], "Style css");
}

function _splitKdlChildren(rawChildren, props, cmd) {
	const children = [];
	const styles = [];
	if (Object.hasOwn(props, "style")) {
		styles.push(_kdlExpectStr(props.style, `${cmd} 'style'`));
	}
	for (let i = 0; i < rawChildren.length; i++) {
		const child = rawChildren[i];
		const entry = _lookupCommand(child.name);
		if (entry !== undefined && entry.canonical === "Style") {
			styles.push(_parseKdlStyle(child));
		} else {
			children.push(child);
		}
	}
	return { children, style: _mergeStyles(styles) };
}

function _buildKdlChildren(children, depth) {
	const len = children.length;
	const out = new Array(len);
	for (let i = 0; i < len; i++) {
		out[i] = _buildKdlItem(children[i], undefined, depth);
	}
	return out;
}

function _buildKdlDiagramNode(node, canonical) {
	const args = node.values || [];
	const props = node.properties || {};
	const { children, style } = _splitKdlChildren(node.children || [], props, canonical);
	const items = _buildKdlChildren(children, 0);

	if (canonical === "ComplexDiagram") {
		if (args.length) {
			throw new ParseError("ComplexDiagram does not accept positional arguments.");
		}
		_kdlCheckNoExtraProps(props, _PROPS_STYLE, "ComplexDiagram");
		return _makeDiagram(items, true, style);
	}

	_kdlCheckNoExtraProps(props, _PROPS_TYPE, "Diagram");
	if (args.length > 1) {
		throw new ParseError("Diagram accepts at most one positional argument ('simple' or 'complex').");
	}
	if (args.length && Object.hasOwn(props, "type")) {
		throw new ParseError("Diagram cannot specify both a positional type argument and a 'type' property.");
	}
	let diagramType = "simple";
	if (args.length) {
		diagramType = _kdlExpectStr(args[0], "Diagram type");
	} else if (Object.hasOwn(props, "type")) {
		diagramType = _kdlExpectStr(props.type, "Diagram 'type'");
	}

	if (diagramType === "simple") {
		return _makeDiagram(items, false, style);
	}
	if (diagramType === "complex") {
		return _makeDiagram(items, true, style);
	}
	throw new ParseError(`Diagram type must be 'simple' or 'complex', got ${JSON.stringify(diagramType)}.`);
}

function _buildKdlLeaf(cmd, LeafClass, args, props, children, style) {
	if (children.length) {
		throw new ParseError(`${cmd} nodes can only have Style children.`);
	}
	if (args.length !== 1) {
		throw new ParseError(`${cmd} requires exactly one text argument.`);
	}
	const text = _kdlExpectStr(args[0], `${cmd} text`);
	let hasProps = false;
	for (const key in props) {
		if (Object.hasOwn(props, key)) {
			hasProps = true;
			if (!_PROPS_LEAF.has(key)) {
				throw new ParseError(`${cmd} does not accept property '${key}'.`);
			}
		}
	}
	if (!hasProps) {
		return style === undefined ? new LeafClass(text) : new LeafClass(text, { style });
	}
	if (Object.hasOwn(props, "cls") && Object.hasOwn(props, "class")) {
		throw new ParseError(`${cmd} cannot specify both 'cls' and 'class' properties.`);
	}
	const href = Object.hasOwn(props, "href") ? _kdlExpectStr(props.href, `${cmd} 'href'`) : undefined;
	const title = Object.hasOwn(props, "title") ? _kdlExpectStr(props.title, `${cmd} 'title'`) : undefined;
	const clsRaw = Object.hasOwn(props, "cls") ? props.cls : Object.hasOwn(props, "class") ? props.class : undefined;
	const cls = clsRaw !== undefined ? _kdlExpectStr(clsRaw, `${cmd} 'cls'`) : "";
	return new LeafClass(text, { href, title, cls, style });
}

function _buildKdlItem(node, entry = undefined, depth = 0) {
	if (entry === undefined) {
		entry = _lookupCommand(node.name);
	}
	if (entry === undefined) {
		throw new ParseError(`Unknown node '${node.name}'.`);
	}
	const cmd = entry.canonical;
	if (cmd === "Diagram" || cmd === "ComplexDiagram") {
		throw new ParseError(`${cmd} cannot be nested inside another node.`);
	}
	const nextDepth = depth + 1;
	if (entry.isBlock && nextDepth > _MAX_DEPTH) {
		throw new ParseError(`Maximum nesting depth of ${_MAX_DEPTH} exceeded.`);
	}

	const args = node.values || [];
	const props = node.properties || {};
	if (cmd === "Skip") {
		if (args.length) {
			throw new ParseError("Skip does not accept arguments.");
		}
		_kdlRejectProps(props, "Skip");
		if (node.children && node.children.length) {
			throw new ParseError("Skip nodes cannot have children.");
		}
		return new Skip();
	}
	const { children, style } = _splitKdlChildren(node.children || [], props, cmd);
	const styleOpts = style === undefined ? undefined : { style };

	switch (cmd) {
		case "Terminal":
			return _buildKdlLeaf("Terminal", Terminal, args, props, children, style);
		case "NonTerminal":
			return _buildKdlLeaf("NonTerminal", NonTerminal, args, props, children, style);
		case "Comment":
			return _buildKdlLeaf("Comment", Comment, args, props, children, style);

		case "Sequence":
			if (args.length) {
				throw new ParseError("Sequence does not accept positional arguments.");
			}
			_kdlCheckNoExtraProps(props, _PROPS_STYLE, "Sequence");
			if (!children.length) {
				throw new ParseError("Sequence requires at least one child.");
			}
			return _makeSequence(_buildKdlChildren(children, nextDepth), style);

		case "Choice": {
			_kdlCheckNoExtraProps(props, _PROPS_CHOICE, "Choice");
			if (Object.hasOwn(props, "default") && Object.hasOwn(props, "normal")) {
				throw new ParseError("Choice cannot specify both 'default' and 'normal'.");
			}
			if (args.length > 1) {
				throw new ParseError("Choice accepts at most one positional argument (default index).");
			}
			if (args.length && (Object.hasOwn(props, "default") || Object.hasOwn(props, "normal"))) {
				throw new ParseError("Choice cannot specify both a positional index and a 'default'/'normal' property.");
			}
			let def = 0;
			if (args.length) {
				def = _kdlExpectInt(args[0], "Choice index");
			} else if (Object.hasOwn(props, "default")) {
				def = _kdlExpectInt(props.default, "Choice 'default'");
			} else if (Object.hasOwn(props, "normal")) {
				def = _kdlExpectInt(props.normal, "Choice 'normal'");
			}
			if (!children.length) {
				throw new ParseError("Choice requires at least one child.");
			}
			if (def < 0 || def >= children.length) {
				throw new ParseError(`Choice index ${def} is out of range for ${children.length} children.`);
			}
			return _makeChoice(def, _buildKdlChildren(children, nextDepth), style);
		}

		case "Optional": {
			_kdlCheckNoExtraProps(props, _PROPS_SKIP, "Optional");
			if (args.length > 1) {
				throw new ParseError("Optional accepts at most one positional argument ('skip' or boolean).");
			}
			if (args.length && Object.hasOwn(props, "skip")) {
				throw new ParseError("Optional cannot specify both a positional argument and a 'skip' property.");
			}
			let skip = false;
			if (args.length) {
				skip = _kdlExpectSkip(args[0], "Optional");
			} else if (Object.hasOwn(props, "skip")) {
				skip = _kdlExpectSkip(props.skip, "Optional");
			}
			if (children.length !== 1) {
				throw new ParseError("Optional requires exactly one child.");
			}
			return new Optional(_buildKdlItem(children[0], undefined, nextDepth), skip, styleOpts);
		}

		case "Stack":
			if (args.length) {
				throw new ParseError("Stack does not accept positional arguments.");
			}
			_kdlCheckNoExtraProps(props, _PROPS_STYLE, "Stack");
			if (!children.length) {
				throw new ParseError("Stack requires at least one child.");
			}
			return _makeStack(_buildKdlChildren(children, nextDepth), style);

		case "OneOrMore": {
			if (args.length) {
				throw new ParseError("OneOrMore does not accept positional arguments.");
			}
			_kdlCheckNoExtraProps(props, _PROPS_STYLE, "OneOrMore");
			if (children.length < 1 || children.length > 2) {
				throw new ParseError("OneOrMore requires one or two children.");
			}
			const built = _buildKdlChildren(children, nextDepth);
			return new OneOrMore(built[0], built[1], styleOpts);
		}

		case "ZeroOrMore": {
			_kdlCheckNoExtraProps(props, _PROPS_SKIP, "ZeroOrMore");
			if (args.length > 1) {
				throw new ParseError("ZeroOrMore accepts at most one positional argument ('skip' or boolean).");
			}
			if (args.length && Object.hasOwn(props, "skip")) {
				throw new ParseError("ZeroOrMore cannot specify both a positional argument and a 'skip' property.");
			}
			let skip = false;
			if (args.length) {
				skip = _kdlExpectSkip(args[0], "ZeroOrMore");
			} else if (Object.hasOwn(props, "skip")) {
				skip = _kdlExpectSkip(props.skip, "ZeroOrMore");
			}
			if (children.length < 1 || children.length > 2) {
				throw new ParseError("ZeroOrMore requires one or two children.");
			}
			const built = _buildKdlChildren(children, nextDepth);
			const repeat = built.length === 2 ? built[1] : undefined;
			return new ZeroOrMore(built[0], repeat, skip, styleOpts);
		}

		case "Group": {
			_kdlCheckNoExtraProps(props, _PROPS_LABEL, "Group");
			if (args.length > 1) {
				throw new ParseError("Group accepts at most one positional argument (label).");
			}
			if (args.length && Object.hasOwn(props, "label")) {
				throw new ParseError("Group cannot specify both a positional label argument and a 'label' property.");
			}
			let groupLabel = null;
			if (args.length) {
				groupLabel = _kdlExpectStr(args[0], "Group label");
			} else if (Object.hasOwn(props, "label")) {
				groupLabel = _kdlExpectStr(props.label, "Group 'label'");
			}
			if (groupLabel !== null) {
				if (children.length !== 1) {
					throw new ParseError("Group with a label argument/property requires exactly one child.");
				}
				return new Group(_buildKdlItem(children[0], undefined, nextDepth), groupLabel, styleOpts);
			}
			if (children.length < 1 || children.length > 2) {
				throw new ParseError("Group requires one or two children.");
			}
			const built = _buildKdlChildren(children, nextDepth);
			return new Group(built[0], built.length === 2 ? built[1] : undefined, styleOpts);
		}

		case "Start": {
			if (children.length) {
				throw new ParseError("Start nodes can only have Style children.");
			}
			_kdlCheckNoExtraProps(props, _PROPS_START, "Start");
			if (args.length > 1) {
				throw new ParseError("Start accepts at most one positional argument (label).");
			}
			if (args.length && Object.hasOwn(props, "label")) {
				throw new ParseError("Start cannot specify both a positional label argument and a 'label' property.");
			}
			const startType = Object.hasOwn(props, "type") ? _kdlExpectStr(props.type, "Start 'type'") : "simple";
			if (startType !== "simple" && startType !== "complex") {
				throw new ParseError(`Start type must be 'simple' or 'complex', got ${JSON.stringify(startType)}.`);
			}
			let label;
			if (args.length) {
				label = _kdlExpectStr(args[0], "Start label");
			} else if (Object.hasOwn(props, "label")) {
				label = _kdlExpectStr(props.label, "Start 'label'");
			}
			return new Start({ type: startType, label: label || undefined, style });
		}

		case "End": {
			if (children.length) {
				throw new ParseError("End nodes can only have Style children.");
			}
			_kdlCheckNoExtraProps(props, _PROPS_TYPE, "End");
			if (args.length > 1) {
				throw new ParseError("End accepts at most one positional argument ('simple' or 'complex').");
			}
			if (args.length && Object.hasOwn(props, "type")) {
				throw new ParseError("End cannot specify both a positional type argument and a 'type' property.");
			}
			let endType = "simple";
			if (args.length) {
				endType = _kdlExpectStr(args[0], "End type");
			} else if (Object.hasOwn(props, "type")) {
				endType = _kdlExpectStr(props.type, "End 'type'");
			}
			if (endType !== "simple" && endType !== "complex") {
				throw new ParseError(`End type must be 'simple' or 'complex', got ${JSON.stringify(endType)}.`);
			}
			return new End({ type: endType, style });
		}

		case "Block": {
			if (children.length) {
				throw new ParseError("Block nodes can only have Style children.");
			}
			if (args.length) {
				throw new ParseError("Block does not accept positional arguments.");
			}
			_kdlCheckNoExtraProps(props, _PROPS_BLOCK, "Block");
			if (Object.hasOwn(props, "needsSpace") && Object.hasOwn(props, "needs-space")) {
				throw new ParseError("Block cannot specify both 'needsSpace' and 'needs-space'.");
			}
			const opts = {};
			if (Object.hasOwn(props, "width")) opts.width = _kdlExpectNumber(props.width, "Block 'width'");
			if (Object.hasOwn(props, "up")) opts.up = _kdlExpectNumber(props.up, "Block 'up'");
			if (Object.hasOwn(props, "height")) opts.height = _kdlExpectNumber(props.height, "Block 'height'");
			if (Object.hasOwn(props, "down")) opts.down = _kdlExpectNumber(props.down, "Block 'down'");
			if (Object.hasOwn(props, "needsSpace")) {
				opts.needsSpace = _kdlExpectBool(props.needsSpace, "Block 'needsSpace'");
			} else if (Object.hasOwn(props, "needs-space")) {
				opts.needsSpace = _kdlExpectBool(props["needs-space"], "Block 'needs-space'");
			}
			if (style !== undefined) opts.style = style;
			return new Block(opts);
		}

		case "OptionalSequence":
			if (args.length) {
				throw new ParseError("OptionalSequence does not accept positional arguments.");
			}
			_kdlCheckNoExtraProps(props, _PROPS_STYLE, "OptionalSequence");
			if (!children.length) {
				throw new ParseError("OptionalSequence requires at least one child.");
			}
			return _makeOptionalSequence(_buildKdlChildren(children, nextDepth), style);

		case "AlternatingSequence": {
			if (args.length) {
				throw new ParseError("AlternatingSequence does not accept positional arguments.");
			}
			_kdlCheckNoExtraProps(props, _PROPS_STYLE, "AlternatingSequence");
			if (children.length !== 2) {
				throw new ParseError("AlternatingSequence requires exactly two children.");
			}
			const first = _buildKdlItem(children[0], undefined, nextDepth);
			const second = _buildKdlItem(children[1], undefined, nextDepth);
			return styleOpts
				? new AlternatingSequence(first, second, styleOpts)
				: new AlternatingSequence(first, second);
		}

		case "HorizontalChoice":
			if (args.length) {
				throw new ParseError("HorizontalChoice does not accept positional arguments.");
			}
			_kdlCheckNoExtraProps(props, _PROPS_STYLE, "HorizontalChoice");
			if (!children.length) {
				throw new ParseError("HorizontalChoice requires at least one child.");
			}
			return _makeHorizontalChoice(_buildKdlChildren(children, nextDepth), style);

		case "MultipleChoice": {
			_kdlCheckNoExtraProps(props, _PROPS_MULTI_CHOICE, "MultipleChoice");
			if (Object.hasOwn(props, "default") && Object.hasOwn(props, "normal")) {
				throw new ParseError("MultipleChoice cannot specify both 'default' and 'normal'.");
			}
			if (args.length > 2) {
				throw new ParseError("MultipleChoice accepts at most two positional arguments ([default] [type]).");
			}

			let posDefault = null;
			let posType = null;
			for (let i = 0; i < args.length; i++) {
				const arg = args[i];
				if (typeof arg === "string") {
					if (posType !== null) {
						throw new ParseError("MultipleChoice received multiple type arguments.");
					}
					posType = arg;
				} else {
					if (posDefault !== null) {
						throw new ParseError("MultipleChoice received multiple index arguments.");
					}
					posDefault = _kdlExpectInt(arg, "MultipleChoice index");
				}
			}

			if (posDefault !== null && (Object.hasOwn(props, "default") || Object.hasOwn(props, "normal"))) {
				throw new ParseError("MultipleChoice cannot specify both a positional index and 'default'/'normal'.");
			}
			if (posType !== null && Object.hasOwn(props, "type")) {
				throw new ParseError("MultipleChoice cannot specify both a positional type and a 'type' property.");
			}

			let def = 0;
			if (posDefault !== null) {
				def = posDefault;
			} else if (Object.hasOwn(props, "default")) {
				def = _kdlExpectInt(props.default, "MultipleChoice 'default'");
			} else if (Object.hasOwn(props, "normal")) {
				def = _kdlExpectInt(props.normal, "MultipleChoice 'normal'");
			}

			let mcType = "any";
			if (posType !== null) {
				mcType = posType;
			} else if (Object.hasOwn(props, "type")) {
				mcType = _kdlExpectStr(props.type, "MultipleChoice 'type'");
			}

			if (mcType !== "any" && mcType !== "all") {
				throw new ParseError(`MultipleChoice type must be 'any' or 'all', got ${JSON.stringify(mcType)}.`);
			}
			if (!children.length) {
				throw new ParseError("MultipleChoice requires at least one child.");
			}
			if (def < 0 || def >= children.length) {
				throw new ParseError(`MultipleChoice index ${def} is out of range for ${children.length} children.`);
			}
			return _makeMultipleChoice(def, mcType, _buildKdlChildren(children, nextDepth), style);
		}

		default:
			throw new ParseError(`Unknown node '${node.name}'.`);
	}
}

export function parseKdl(source) {
	let result;
	try {
		result = parseKdlDoc(source);
	} catch (err) {
		// kdljs parses recursively; V8/JSC throw RangeError and SpiderMonkey throws InternalError.
		if (err instanceof RangeError || err?.name === "InternalError") {
			throw new ParseError(`Invalid KDL: ${err.message || "maximum nesting depth exceeded"}`);
		}
		throw err;
	}
	if (result.errors && result.errors.length > 0) {
		const first = result.errors[0];
		const line = first?.token?.startLine ?? null;
		const msg = first?.message || String(first);
		throw new ParseError(`Invalid KDL: ${msg}`, { line });
	}
	const nodes = result.output || [];
	if (!nodes.length) {
		return new Diagram();
	}

	if (nodes.length === 1) {
		const firstEntry = _lookupCommand(nodes[0].name);
		if (firstEntry !== undefined && (firstEntry.canonical === "Diagram" || firstEntry.canonical === "ComplexDiagram")) {
			return _buildKdlDiagramNode(nodes[0], firstEntry.canonical);
		}
	}

	const items = [];
	const styles = [];
	for (let i = 0; i < nodes.length; i++) {
		const node = nodes[i];
		const entry = _lookupCommand(node.name);
		if (entry !== undefined && (entry.canonical === "Diagram" || entry.canonical === "ComplexDiagram")) {
			throw new ParseError(`${entry.canonical} must be the sole top-level node.`);
		}
		if (entry !== undefined && entry.canonical === "Style") {
			styles.push(_parseKdlStyle(node));
		} else {
			items.push(_buildKdlItem(node, entry));
		}
	}
	return _makeDiagram(items, false, _mergeStyles(styles));
}

export function parse(source, syntax = "auto") {
	let mode;
	if (syntax === "auto") {
		mode = detectSyntax(source);
	} else if (syntax === "dsl" || syntax === "kdl" || syntax === "bikeshed") {
		mode = syntax;
	} else {
		mode = String(syntax).toLowerCase();
		if (mode === "auto") {
			mode = detectSyntax(source);
		}
	}
	if (mode === "dsl" || mode === "bikeshed") {
		return parseDsl(source);
	}
	if (mode === "kdl") {
		return parseKdl(source);
	}
	throw new RangeError(`Unknown syntax ${JSON.stringify(syntax)}; expected 'auto', 'dsl', or 'kdl'.`);
}
