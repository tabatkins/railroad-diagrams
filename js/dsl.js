import {
	AlternatingSequence,
	Block,
	Choice,
	Comment,
	ComplexDiagram,
	Diagram,
	End,
	Group,
	HorizontalChoice,
	MultipleChoice,
	NonTerminal,
	OneOrMore,
	Optional,
	OptionalSequence,
	Sequence,
	Skip,
	Stack,
	Start,
	Terminal,
	ZeroOrMore,
} from "./railroad.js";

export class ParseError extends Error {
	constructor(message, { line = null } = {}) {
		super(message);
		this.name = "ParseError";
		this.line = line;
	}
}

export const _MAX_DEPTH = 64;

export const _BLOCK_COMMANDS = Object.assign(Object.create(null), {
	diagram: "Diagram",
	complexdiagram: "ComplexDiagram",
	and: "Sequence",
	seq: "Sequence",
	sequence: "Sequence",
	stack: "Stack",
	optseq: "OptionalSequence",
	optionalsequence: "OptionalSequence",
	altseq: "AlternatingSequence",
	alternatingsequence: "AlternatingSequence",
	or: "Choice",
	choice: "Choice",
	hchoice: "HorizontalChoice",
	horizontalchoice: "HorizontalChoice",
	mchoice: "MultipleChoice",
	multiplechoice: "MultipleChoice",
	opt: "Optional",
	optional: "Optional",
	plus: "OneOrMore",
	oneormore: "OneOrMore",
	star: "ZeroOrMore",
	zeroormore: "ZeroOrMore",
	group: "Group",
});

export const _LEAF_COMMANDS = Object.assign(Object.create(null), {
	t: "Terminal",
	terminal: "Terminal",
	n: "NonTerminal",
	nonterminal: "NonTerminal",
	c: "Comment",
	comment: "Comment",
	s: "Skip",
	skip: "Skip",
	start: "Start",
	end: "End",
	block: "Block",
	style: "Style",
});

const _NORMALIZED_COMMANDS = Object.create(null);
for (const k in _BLOCK_COMMANDS) {
	_NORMALIZED_COMMANDS[k] = { canonical: _BLOCK_COMMANDS[k], isBlock: true };
}
for (const k in _LEAF_COMMANDS) {
	_NORMALIZED_COMMANDS[k] = { canonical: _LEAF_COMMANDS[k], isBlock: false };
}

// Fast-path lookup covering PascalCase, lowercase, kebab-case, and short aliases
// so common spellings avoid toLowerCase()/replace() allocations entirely.
const _COMMAND_TABLE = Object.assign(Object.create(null), _NORMALIZED_COMMANDS, {
	Diagram: _NORMALIZED_COMMANDS.diagram,
	ComplexDiagram: _NORMALIZED_COMMANDS.complexdiagram,
	"complex-diagram": _NORMALIZED_COMMANDS.complexdiagram,
	And: _NORMALIZED_COMMANDS.and,
	Seq: _NORMALIZED_COMMANDS.seq,
	Sequence: _NORMALIZED_COMMANDS.sequence,
	Stack: _NORMALIZED_COMMANDS.stack,
	OptSeq: _NORMALIZED_COMMANDS.optseq,
	"opt-seq": _NORMALIZED_COMMANDS.optseq,
	OptionalSequence: _NORMALIZED_COMMANDS.optionalsequence,
	"optional-sequence": _NORMALIZED_COMMANDS.optionalsequence,
	AltSeq: _NORMALIZED_COMMANDS.altseq,
	"alt-seq": _NORMALIZED_COMMANDS.altseq,
	AlternatingSequence: _NORMALIZED_COMMANDS.alternatingsequence,
	"alternating-sequence": _NORMALIZED_COMMANDS.alternatingsequence,
	Or: _NORMALIZED_COMMANDS.or,
	Choice: _NORMALIZED_COMMANDS.choice,
	HChoice: _NORMALIZED_COMMANDS.hchoice,
	"h-choice": _NORMALIZED_COMMANDS.hchoice,
	HorizontalChoice: _NORMALIZED_COMMANDS.horizontalchoice,
	"horizontal-choice": _NORMALIZED_COMMANDS.horizontalchoice,
	MChoice: _NORMALIZED_COMMANDS.mchoice,
	"m-choice": _NORMALIZED_COMMANDS.mchoice,
	MultipleChoice: _NORMALIZED_COMMANDS.multiplechoice,
	"multiple-choice": _NORMALIZED_COMMANDS.multiplechoice,
	Opt: _NORMALIZED_COMMANDS.opt,
	Optional: _NORMALIZED_COMMANDS.optional,
	Plus: _NORMALIZED_COMMANDS.plus,
	OneOrMore: _NORMALIZED_COMMANDS.oneormore,
	"one-or-more": _NORMALIZED_COMMANDS.oneormore,
	Star: _NORMALIZED_COMMANDS.star,
	ZeroOrMore: _NORMALIZED_COMMANDS.zeroormore,
	"zero-or-more": _NORMALIZED_COMMANDS.zeroormore,
	Group: _NORMALIZED_COMMANDS.group,
	T: _NORMALIZED_COMMANDS.t,
	Terminal: _NORMALIZED_COMMANDS.terminal,
	N: _NORMALIZED_COMMANDS.n,
	NonTerminal: _NORMALIZED_COMMANDS.nonterminal,
	"non-terminal": _NORMALIZED_COMMANDS.nonterminal,
	"Non-Terminal": _NORMALIZED_COMMANDS.nonterminal,
	C: _NORMALIZED_COMMANDS.c,
	Comment: _NORMALIZED_COMMANDS.comment,
	S: _NORMALIZED_COMMANDS.s,
	Skip: _NORMALIZED_COMMANDS.skip,
	Start: _NORMALIZED_COMMANDS.start,
	End: _NORMALIZED_COMMANDS.end,
	Block: _NORMALIZED_COMMANDS.block,
	Style: _NORMALIZED_COMMANDS.style,
});

const _FIRST_NONBLANK_LINE_RE = /\S[^\r\n]*/;
const _DSL_HEAD_RE = /^[A-Za-z][A-Za-z0-9_-]*\s*:/;
const _DSL_LEAF_PRELUDE_RE =
	/^(?:T|Terminal|N|Non-?Terminal|C|Comment|S|Skip|Start|End|Block|Style)\s+[^\s:{}"=][^:{}"=]*:(?:\s|$)/i;
const _VALID_IDENT_RE = /^[A-Za-z][A-Za-z0-9_-]*$/;
const _DSL_INT_RE = /^[+-]?\d+$/;

export function _normalizeCommand(name) {
	return name.toLowerCase().replace(/[-_]/g, "");
}

export function _lookupCommand(name) {
	const entry = _COMMAND_TABLE[name];
	if (entry !== undefined) {
		return entry;
	}
	return _NORMALIZED_COMMANDS[_normalizeCommand(name)];
}

function _isSpaceCharCode(code) {
	return code === 32 || code === 9 || code === 11 || code === 12 || code === 160 || (code > 127 && /\s/.test(String.fromCharCode(code)));
}

export function detectSyntax(source) {
	const match = _FIRST_NONBLANK_LINE_RE.exec(source);
	if (match === null) {
		return "dsl";
	}
	const firstLine = match[0];
	const c0 = firstLine.charCodeAt(0);
	// '(' 40, '"' 34, '#' 35, '{' 123, '/' 47 followed by '/' 47, '*' 42, or '-' 45
	if (c0 === 40 || c0 === 34 || c0 === 35 || c0 === 123) {
		return "kdl";
	}
	if (c0 === 47 && firstLine.length > 1) {
		const c1 = firstLine.charCodeAt(1);
		if (c1 === 47 || c1 === 42 || c1 === 45) {
			return "kdl";
		}
	}
	if (_DSL_HEAD_RE.test(firstLine) || _DSL_LEAF_PRELUDE_RE.test(firstLine)) {
		return "dsl";
	}
	return "kdl";
}

function _parseDslInt(raw, cmd, line) {
	if (!_DSL_INT_RE.test(raw)) {
		throw new ParseError(`Line ${line} - ${cmd} preludes must be an integer. Got:\n${raw}`, { line });
	}
	return Number.parseInt(raw, 10);
}

function _parseDslBlockAttrs(text, line) {
	const opts = {};
	if (text) {
		for (const token of text.split(/\s+/)) {
			const eq = token.indexOf("=");
			if (eq === -1) {
				throw new ParseError(`Line ${line} - Block arguments must be key=value pairs. Got:\n${token}`, {
					line,
				});
			}
			const k = token.slice(0, eq);
			const v = token.slice(eq + 1);
			const kNorm = _normalizeCommand(k);
			if (kNorm === "width" || kNorm === "up" || kNorm === "height" || kNorm === "down") {
				if (v === "") {
					throw new ParseError(`Line ${line} - Block '${k}' must be a number. Got:\n${v}`, { line });
				}
				const num = Number(v);
				if (!Number.isFinite(num)) {
					throw new ParseError(`Line ${line} - Block '${k}' must be a finite number. Got:\n${v}`, { line });
				}
				opts[kNorm] = num;
			} else if (kNorm === "needsspace") {
				const vLow = v.toLowerCase();
				if (vLow === "true") {
					opts.needsSpace = true;
				} else if (vLow === "false") {
					opts.needsSpace = false;
				} else {
					throw new ParseError(`Line ${line} - Block '${k}' must be 'true' or 'false'. Got:\n${v}`, { line });
				}
			} else {
				throw new ParseError(`Line ${line} - Unknown Block property '${k}'.`, { line });
			}
		}
	}
	return new Block(opts);
}

export function _mergeStyles(styles) {
	return styles.length ? styles.join("\n") : undefined;
}

// Construct variadic containers from already-validated DiagramItem arrays
// without spreading them onto the JS call stack.
export function _makeDiagram(items, complex = false, style = undefined) {
	const diagram = complex ? new ComplexDiagram() : new Diagram();
	const normalized = items.slice();
	if (!(normalized[0] instanceof Start)) {
		normalized.unshift(complex ? new Start({ type: "complex" }) : new Start());
	}
	if (!(normalized[normalized.length - 1] instanceof End)) {
		normalized.push(complex ? new End({ type: "complex" }) : new End());
	}
	diagram.items = normalized;
	diagram.style = style;
	return diagram;
}

export function _makeSequence(items, style = undefined) {
	const node = new Sequence();
	node.items = items;
	node.style = style;
	return node;
}

export function _makeStack(items, style = undefined) {
	const node = new Stack(items[0]);
	node.items = items;
	node.style = style;
	return node;
}

export function _makeOptionalSequence(items, style = undefined) {
	if (items.length === 1) {
		return _makeSequence(items, style);
	}
	const node = new OptionalSequence(items[0], items[1]);
	node.items = items;
	node.style = style;
	return node;
}

export function _makeHorizontalChoice(items, style = undefined) {
	if (items.length === 1) {
		return _makeSequence(items, style);
	}
	const node = new HorizontalChoice(items[0], items[1]);
	node.items = items;
	node.style = style;
	return node;
}

export function _makeChoice(normal, items, style = undefined) {
	const node = new Choice(0, items[0]);
	node.items = items;
	node.normal = normal;
	node.style = style;
	return node;
}

export function _makeMultipleChoice(normal, type, items, style = undefined) {
	const node = new MultipleChoice(0, type, items[0]);
	node.items = items;
	node.normal = normal;
	node.style = style;
	return node;
}

function _buildDslDiagramNode(frame) {
	const style = _mergeStyles(frame.styles);
	if (frame.canonical === "ComplexDiagram") {
		if (frame.prelude) {
			throw new ParseError(`Line ${frame.line} - ComplexDiagram commands cannot have preludes.`, {
				line: frame.line,
			});
		}
		return _makeDiagram(frame.children, true, style);
	}
	const diagramType = frame.prelude || "simple";
	if (diagramType === "simple") {
		return _makeDiagram(frame.children, false, style);
	}
	if (diagramType === "complex") {
		return _makeDiagram(frame.children, true, style);
	}
	throw new ParseError(
		`Line ${frame.line} - Diagram preludes must be nothing, 'simple', or 'complex'. Got:\n${frame.prelude}`,
		{ line: frame.line },
	);
}

function _buildDslLeaf(cmd, prelude, text, line) {
	switch (cmd) {
		case "Terminal":
			return new Terminal(text, { href: prelude ?? undefined });
		case "NonTerminal":
			return new NonTerminal(text, { href: prelude ?? undefined });
		case "Comment":
			return new Comment(text, { href: prelude ?? undefined });
		case "Skip":
			if (prelude) {
				throw new ParseError(`Line ${line} - Skip commands cannot have preludes.`, { line });
			}
			if (text) {
				throw new ParseError(`Line ${line} - Skip commands cannot have text.`, { line });
			}
			return new Skip();
		case "Start": {
			const startType = prelude || "simple";
			if (startType !== "simple" && startType !== "complex") {
				throw new ParseError(
					`Line ${line} - Start preludes must be nothing, 'simple', or 'complex'. Got:\n${prelude}`,
					{ line },
				);
			}
			return new Start({ type: startType, label: text || undefined });
		}
		case "End": {
			if (text) {
				throw new ParseError(`Line ${line} - End commands cannot have text.`, { line });
			}
			const endType = prelude || "simple";
			if (endType !== "simple" && endType !== "complex") {
				throw new ParseError(
					`Line ${line} - End preludes must be nothing, 'simple', or 'complex'. Got:\n${prelude}`,
					{ line },
				);
			}
			return new End({ type: endType });
		}
		case "Block":
			if (prelude) {
				throw new ParseError(`Line ${line} - Block commands cannot have preludes.`, { line });
			}
			return _parseDslBlockAttrs(text, line);
		default:
			throw new ParseError(`Line ${line} - Unknown command '${cmd}'.`, { line });
	}
}

function _finishDslBlock(frame) {
	const style = _mergeStyles(frame.styles);
	if (frame.leaf !== null) {
		frame.leaf.style = style;
		return frame.leaf;
	}
	const cmd = frame.canonical;
	const line = frame.line;
	const prelude = frame.prelude;
	const children = frame.children;
	const styleOpts = style === undefined ? undefined : { style };

	switch (cmd) {
		case "Sequence":
			if (prelude) {
				throw new ParseError(`Line ${line} - Sequence commands cannot have preludes.`, { line });
			}
			if (!children.length) {
				throw new ParseError(`Line ${line} - Sequence commands need at least one child.`, { line });
			}
			return _makeSequence(children, style);

		case "Choice": {
			const def = !prelude ? 0 : _parseDslInt(prelude, "Choice", line);
			if (!children.length) {
				throw new ParseError(`Line ${line} - Choice commands need at least one child.`, { line });
			}
			if (def < 0 || def >= children.length) {
				throw new ParseError(
					`Line ${line} - Choice index ${def} is out of range for ${children.length} children.`,
					{ line },
				);
			}
			return _makeChoice(def, children, style);
		}

		case "Optional":
			if (prelude !== "" && prelude !== "skip") {
				throw new ParseError(`Line ${line} - Optional preludes must be nothing or 'skip'. Got:\n${prelude}`, {
					line,
				});
			}
			if (children.length !== 1) {
				throw new ParseError(`Line ${line} - Optional commands need exactly one child.`, { line });
			}
			return new Optional(children[0], prelude === "skip", styleOpts);

		case "Stack":
			if (prelude) {
				throw new ParseError(`Line ${line} - Stack commands cannot have preludes.`, { line });
			}
			if (!children.length) {
				throw new ParseError(`Line ${line} - Stack commands need at least one child.`, { line });
			}
			return _makeStack(children, style);

		case "OneOrMore":
			if (prelude) {
				throw new ParseError(`Line ${line} - OneOrMore commands cannot have preludes.`, { line });
			}
			if (children.length < 1 || children.length > 2) {
				throw new ParseError(`Line ${line} - OneOrMore commands must have one or two children.`, { line });
			}
			return new OneOrMore(children[0], children[1], styleOpts);

		case "ZeroOrMore": {
			if (prelude !== "" && prelude !== "skip") {
				throw new ParseError(
					`Line ${line} - ZeroOrMore preludes must be nothing or 'skip'. Got:\n${prelude}`,
					{ line },
				);
			}
			if (children.length < 1 || children.length > 2) {
				throw new ParseError(`Line ${line} - ZeroOrMore commands must have one or two children.`, { line });
			}
			const repeat = children.length === 2 ? children[1] : undefined;
			return new ZeroOrMore(children[0], repeat, prelude === "skip", styleOpts);
		}

		case "Group":
			if (prelude) {
				if (children.length !== 1) {
					throw new ParseError(
						`Line ${line} - Group commands with a label prelude need exactly one child.`,
						{ line },
					);
				}
				return new Group(children[0], prelude, styleOpts);
			}
			if (children.length < 1 || children.length > 2) {
				throw new ParseError(`Line ${line} - Group commands must have one or two children.`, { line });
			}
			return new Group(children[0], children.length === 2 ? children[1] : undefined, styleOpts);

		case "OptionalSequence":
			if (prelude) {
				throw new ParseError(`Line ${line} - OptionalSequence commands cannot have preludes.`, { line });
			}
			if (!children.length) {
				throw new ParseError(`Line ${line} - OptionalSequence commands need at least one child.`, { line });
			}
			return _makeOptionalSequence(children, style);

		case "AlternatingSequence":
			if (prelude) {
				throw new ParseError(`Line ${line} - AlternatingSequence commands cannot have preludes.`, { line });
			}
			if (children.length !== 2) {
				throw new ParseError(`Line ${line} - AlternatingSequence commands need exactly two children.`, {
					line,
				});
			}
			return styleOpts
				? new AlternatingSequence(children[0], children[1], styleOpts)
				: new AlternatingSequence(children[0], children[1]);

		case "HorizontalChoice":
			if (prelude) {
				throw new ParseError(`Line ${line} - HorizontalChoice commands cannot have preludes.`, { line });
			}
			if (!children.length) {
				throw new ParseError(`Line ${line} - HorizontalChoice commands need at least one child.`, { line });
			}
			return _makeHorizontalChoice(children, style);

		case "MultipleChoice": {
			const parts = prelude ? prelude.split(/\s+/) : [];
			let def = 0;
			let mcType = "any";
			if (parts.length === 1) {
				if (parts[0] === "any" || parts[0] === "all") {
					mcType = parts[0];
				} else {
					def = _parseDslInt(parts[0], "MultipleChoice", line);
				}
			} else if (parts.length === 2) {
				def = _parseDslInt(parts[0], "MultipleChoice", line);
				if (parts[1] !== "any" && parts[1] !== "all") {
					throw new ParseError(
						`Line ${line} - MultipleChoice type must be 'any' or 'all'. Got:\n${parts[1]}`,
						{ line },
					);
				}
				mcType = parts[1];
			} else if (parts.length > 2) {
				throw new ParseError(
					`Line ${line} - MultipleChoice prelude must be '[index] [any|all]'. Got:\n${prelude}`,
					{ line },
				);
			}
			if (!children.length) {
				throw new ParseError(`Line ${line} - MultipleChoice commands need at least one child.`, { line });
			}
			if (def < 0 || def >= children.length) {
				throw new ParseError(
					`Line ${line} - MultipleChoice index ${def} is out of range for ${children.length} children.`,
					{ line },
				);
			}
			return _makeMultipleChoice(def, mcType, children, style);
		}

		default:
			throw new ParseError(`Line ${line} - Unknown command '${frame.rawName}'.`, { line });
	}
}

export function parseDsl(source) {
	const srcLen = source.length;
	let initialIndent = null;
	let initialLen = 0;
	let indentText = null;
	let indentLen = 0;
	let indentCharCode = -1;

	const root = { canonical: "__root__", rawName: "Diagram", prelude: "", children: [], styles: [], line: 0, leaf: null };
	const stack = [root];
	let hasRootDiagram = false;
	let lastIndent = 0;
	let prevChildless = null;
	let prevChildlessLine = 0;

	let lineStart = 0;
	let lineNum = 0;

	while (lineStart <= srcLen) {
		let nl = source.indexOf("\n", lineStart);
		if (nl === -1) {
			nl = srcLen;
		}
		const lineEnd = nl > lineStart && source.charCodeAt(nl - 1) === 13 ? nl - 1 : nl;
		lineNum += 1;

		let firstNonSpace = lineStart;
		while (firstNonSpace < lineEnd && _isSpaceCharCode(source.charCodeAt(firstNonSpace))) {
			firstNonSpace += 1;
		}

		if (firstNonSpace < lineEnd) {
			let pos;
			let indent;
			if (initialIndent === null) {
				initialIndent = source.slice(lineStart, firstNonSpace);
				initialLen = firstNonSpace - lineStart;
				pos = firstNonSpace;
				indent = 0;
			} else {
				if (initialLen > 0) {
					if (lineEnd - lineStart < initialLen || !source.startsWith(initialIndent, lineStart)) {
						throw new ParseError(
							`Inconsistent indentation: line ${lineNum} is indented less than the first line.`,
							{ line: lineNum },
						);
					}
					pos = lineStart + initialLen;
				} else {
					pos = lineStart;
				}

				if (indentText === null) {
					if (firstNonSpace > pos) {
						indentText = source.slice(pos, firstNonSpace);
						indentLen = firstNonSpace - pos;
						indentCharCode = indentLen === 1 ? indentText.charCodeAt(0) : -1;
						indent = 1;
						pos = firstNonSpace;
					} else {
						indent = 0;
					}
				} else {
					indent = 0;
					if (indentCharCode !== -1) {
						while (pos < firstNonSpace && source.charCodeAt(pos) === indentCharCode) {
							indent += 1;
							pos += 1;
						}
					} else {
						while (pos + indentLen <= firstNonSpace && source.startsWith(indentText, pos)) {
							indent += 1;
							pos += indentLen;
						}
					}
					pos = firstNonSpace;
				}
			}

			if (indent > lastIndent + 1) {
				throw new ParseError(
					`Line ${lineNum} jumps more than 1 indent level from the previous line:\n${source.slice(pos, lineEnd).trim()}`,
					{ line: lineNum },
				);
			}

			if (prevChildless !== null && indent === lastIndent + 1) {
				throw new ParseError(`Line ${prevChildlessLine} - ${prevChildless} commands cannot have children.`, {
					line: prevChildlessLine,
				});
			}

			const colon = source.indexOf(":", pos);
			if (colon === -1 || colon >= lineEnd) {
				throw new ParseError(
					`Line ${lineNum} doesn't contain a valid railroad-diagram command. Got:\n${source.slice(pos, lineEnd).trim()}`,
					{ line: lineNum },
				);
			}

			let nameEnd = pos;
			while (nameEnd < colon && !_isSpaceCharCode(source.charCodeAt(nameEnd))) {
				nameEnd += 1;
			}
			const rawName = source.slice(pos, nameEnd);
			if (!rawName) {
				throw new ParseError(
					`Line ${lineNum} doesn't contain a valid railroad-diagram command. Got:\n${source.slice(pos, lineEnd).trim()}`,
					{ line: lineNum },
				);
			}

			let preStart = nameEnd;
			while (preStart < colon && _isSpaceCharCode(source.charCodeAt(preStart))) {
				preStart += 1;
			}
			let beforeColon = null;
			if (preStart < colon) {
				let preEnd = colon;
				while (preEnd > preStart && _isSpaceCharCode(source.charCodeAt(preEnd - 1))) {
					preEnd -= 1;
				}
				beforeColon = source.slice(preStart, preEnd);
			}

			let entry = _COMMAND_TABLE[rawName];
			if (entry === undefined) {
				entry = _NORMALIZED_COMMANDS[_normalizeCommand(rawName)];
				if (entry === undefined) {
					if (_VALID_IDENT_RE.test(rawName)) {
						throw new ParseError(`Line ${lineNum} - Unknown command '${rawName}'.`, { line: lineNum });
					}
					throw new ParseError(
						`Line ${lineNum} doesn't contain a valid railroad-diagram command. Got:\n${source.slice(pos, lineEnd).trim()}`,
						{ line: lineNum },
					);
				}
			}

			const { canonical, isBlock } = entry;
			let afterStart = colon + 1;
			while (afterStart < lineEnd && _isSpaceCharCode(source.charCodeAt(afterStart))) {
				afterStart += 1;
			}
			let afterEnd = lineEnd;
			while (afterEnd > afterStart && _isSpaceCharCode(source.charCodeAt(afterEnd - 1))) {
				afterEnd -= 1;
			}
			const afterColon = afterStart < afterEnd ? source.slice(afterStart, afterEnd) : "";

			while (stack.length > indent + 1) {
				const finished = stack.pop();
				if (finished.canonical === "Diagram" || finished.canonical === "ComplexDiagram") {
					if (stack.length > 1) {
						throw new ParseError(
							`Line ${finished.line} - ${finished.canonical} cannot be nested inside another command.`,
							{ line: finished.line },
						);
					}
					throw new ParseError(
						`Line ${finished.line} - ${finished.canonical} must be the sole top-level command.`,
						{ line: finished.line },
					);
				}
				stack[stack.length - 1].children.push(_finishDslBlock(finished));
			}

			const parent = stack[stack.length - 1];
			if (parent.leaf !== null && canonical !== "Style") {
				throw new ParseError(`Line ${parent.line} - ${parent.canonical} commands can only have Style children.`, {
					line: parent.line,
				});
			}

			lastIndent = indent;

			if (isBlock) {
				if (beforeColon !== null) {
					throw new ParseError(
						`Line ${lineNum} doesn't match the grammar 'Command: optional-prelude'. Got:\n${source.slice(pos, lineEnd).trim()}`,
						{ line: lineNum },
					);
				}
				if (canonical === "Diagram" || canonical === "ComplexDiagram") {
					if (indent > 0) {
						throw new ParseError(
							`Line ${lineNum} - ${canonical} cannot be nested inside another command.`,
							{ line: lineNum },
						);
					}
					if (root.children.length || root.styles.length) {
						throw new ParseError(
							`Line ${lineNum} - ${canonical} must be the sole top-level command.`,
							{ line: lineNum },
						);
					}
					hasRootDiagram = true;
				} else if (stack.length - (hasRootDiagram ? 1 : 0) > _MAX_DEPTH) {
					throw new ParseError(
						`Line ${lineNum} - Maximum nesting depth of ${_MAX_DEPTH} exceeded.`,
						{ line: lineNum },
					);
				}
				stack.push({ canonical, rawName, prelude: afterColon, children: [], styles: [], line: lineNum, leaf: null });
				prevChildless = null;
			} else if (canonical === "Style") {
				if (beforeColon) {
					throw new ParseError(`Line ${lineNum} - Style commands cannot have preludes.`, { line: lineNum });
				}
				parent.styles.push(afterColon);
				prevChildless = "Style";
				prevChildlessLine = lineNum;
			} else if (canonical === "Skip") {
				parent.children.push(_buildDslLeaf(canonical, beforeColon, afterColon, lineNum));
				prevChildless = "Skip";
				prevChildlessLine = lineNum;
			} else {
				const leaf = _buildDslLeaf(canonical, beforeColon, afterColon, lineNum);
				stack.push({ canonical, rawName, prelude: "", children: [], styles: [], line: lineNum, leaf });
				prevChildless = null;
			}
		}

		if (nl === srcLen) {
			break;
		}
		lineStart = nl + 1;
	}

	while (stack.length > 1) {
		const finished = stack.pop();
		if (finished.canonical === "Diagram" || finished.canonical === "ComplexDiagram") {
			if (stack.length > 1) {
				throw new ParseError(
					`Line ${finished.line} - ${finished.canonical} cannot be nested inside another command.`,
					{ line: finished.line },
				);
			}
			if (root.children.length || root.styles.length) {
				throw new ParseError(
					`Line ${finished.line} - ${finished.canonical} must be the sole top-level command.`,
					{ line: finished.line },
				);
			}
			return _buildDslDiagramNode(finished);
		}
		stack[stack.length - 1].children.push(_finishDslBlock(finished));
	}

	return _makeDiagram(root.children, false, _mergeStyles(root.styles));
}
