// Restricted, eval-free parser for basic JavaScript railroad-diagram expressions.
// Supports only allowlisted diagram constructor calls (with optional `new`),
// string/number/boolean/null/undefined literals, `+` on strings and numbers,
// unary `+`/`-` on numbers, parentheses, options objects with known keys,
// trailing commas, optional trailing semicolons, and JS `//` and `/* */` comments.

const ROOT_CALLS = new Set(["Diagram", "ComplexDiagram"]);

const ALLOWED_CALLS = new Set([
	"Diagram",
	"ComplexDiagram",
	"Sequence",
	"Stack",
	"OptionalSequence",
	"AlternatingSequence",
	"Choice",
	"HorizontalChoice",
	"MultipleChoice",
	"Optional",
	"OneOrMore",
	"ZeroOrMore",
	"Group",
	"Start",
	"End",
	"Terminal",
	"NonTerminal",
	"Comment",
	"Skip",
	"Block",
]);

const OPTION_TYPES = Object.assign(Object.create(null), {
	href: "string",
	title: "string",
	cls: "string",
	type: "string",
	label: "string",
	style: "string",
	width: "number",
	up: "number",
	height: "number",
	down: "number",
	needsSpace: "boolean",
});

const NULLABLE_OPTIONS = new Set(["href", "title", "label", "style"]);

const MAX_DEPTH = 256;
const MAX_ARGS = 1000;

function makeError(source, pos, message) {
	let line = 1;
	let col = 1;
	const limit = Math.min(pos, source.length);
	for (let i = 0; i < limit; i++) {
		const ch = source.charCodeAt(i);
		if (ch === 13) {
			if (i + 1 < limit && source.charCodeAt(i + 1) === 10) i++;
			line++;
			col = 1;
		} else if (ch === 10) {
			line++;
			col = 1;
		} else {
			col++;
		}
	}
	return new SyntaxError(`${message} (line ${line}, column ${col})`);
}

function isDigit(code) {
	return code >= 48 && code <= 57;
}

function hexValue(code) {
	if (code >= 48 && code <= 57) return code - 48;
	if (code >= 65 && code <= 70) return code - 55;
	if (code >= 97 && code <= 102) return code - 87;
	return -1;
}

function isIdentStart(code) {
	return (code >= 65 && code <= 90) || (code >= 97 && code <= 122) || code === 95 || code === 36;
}

function isIdentPart(code) {
	return isIdentStart(code) || isDigit(code);
}

function isLineTerminator(code) {
	return code === 10 || code === 13 || code === 0x2028 || code === 0x2029;
}

function isWhitespace(code) {
	return (
		code === 32 ||
		code === 9 ||
		code === 10 ||
		code === 13 ||
		code === 11 ||
		code === 12 ||
		code === 0x00a0 ||
		code === 0xfeff ||
		code === 0x2028 ||
		code === 0x2029 ||
		(code > 127 && /\s/.test(String.fromCharCode(code)))
	);
}

class Parser {
	constructor(source) {
		this.source = source;
		this.len = source.length;
		this.pos = 0;
		this.depth = 0;
		this.token = this.nextToken();
	}

	fail(message, pos = this.token.pos) {
		throw makeError(this.source, pos, message);
	}

	enter() {
		this.depth++;
		if (this.depth > MAX_DEPTH) {
			this.fail(`Expression exceeds maximum nesting depth of ${MAX_DEPTH}.`);
		}
	}

	leave() {
		this.depth--;
	}

	skipTrivia() {
		const s = this.source;
		while (this.pos < this.len) {
			const code = s.charCodeAt(this.pos);
			if (isWhitespace(code)) {
				this.pos++;
				continue;
			}
			if (code === 47 && this.pos + 1 < this.len) {
				const next = s.charCodeAt(this.pos + 1);
				if (next === 47) {
					this.pos += 2;
					while (this.pos < this.len && !isLineTerminator(s.charCodeAt(this.pos))) {
						this.pos++;
					}
					continue;
				}
				if (next === 42) {
					const start = this.pos;
					const end = s.indexOf("*/", this.pos + 2);
					if (end === -1) {
						this.fail("Unterminated block comment.", start);
					}
					this.pos = end + 2;
					continue;
				}
			}
			break;
		}
	}

	readString(quote) {
		const s = this.source;
		const start = this.pos;
		const isTemplate = quote === 96;
		this.pos++;
		let out = "";
		while (this.pos < this.len) {
			const code = s.charCodeAt(this.pos);
			if (code === quote) {
				this.pos++;
				return { type: isTemplate ? "template" : "string", value: out, pos: start };
			}
			if (isTemplate && code === 36 && this.pos + 1 < this.len && s.charCodeAt(this.pos + 1) === 123) {
				this.fail("Template literal interpolation (${...}) is not supported.", this.pos);
			}
			if (code === 10 || code === 13) {
				if (!isTemplate) {
					this.fail("Unterminated string literal.", start);
				}
				if (code === 13 && this.pos + 1 < this.len && s.charCodeAt(this.pos + 1) === 10) {
					this.pos++;
				}
				this.pos++;
				out += "\n";
				continue;
			}
			if (code === 92) {
				const escPos = this.pos;
				this.pos++;
				if (this.pos >= this.len) {
					this.fail("Unterminated string literal.", start);
				}
				const esc = s.charCodeAt(this.pos++);
				if (esc === 13) {
					if (this.pos < this.len && s.charCodeAt(this.pos) === 10) this.pos++;
				} else if (esc === 10 || esc === 0x2028 || esc === 0x2029) {
					// Line continuation.
				} else if (esc === 110) {
					out += "\n";
				} else if (esc === 114) {
					out += "\r";
				} else if (esc === 116) {
					out += "\t";
				} else if (esc === 98) {
					out += "\b";
				} else if (esc === 102) {
					out += "\f";
				} else if (esc === 118) {
					out += "\v";
				} else if (esc === 48) {
					if (this.pos < this.len && isDigit(s.charCodeAt(this.pos))) {
						this.fail("Octal escape sequences are not supported.", escPos);
					}
					out += "\0";
				} else if (esc >= 49 && esc <= 57) {
					this.fail("Octal and decimal escape sequences are not supported.", escPos);
				} else if (esc === 120) {
					out += String.fromCharCode(this.readFixedHex(2, escPos));
				} else if (esc === 117) {
					if (this.pos < this.len && s.charCodeAt(this.pos) === 123) {
						this.pos++;
						let cp = 0;
						let digits = 0;
						while (this.pos < this.len && s.charCodeAt(this.pos) !== 125) {
							const d = hexValue(s.charCodeAt(this.pos++));
							if (d === -1) {
								this.fail("Invalid Unicode escape sequence.", escPos);
							}
							cp = cp * 16 + d;
							if (cp > 0x10ffff) {
								this.fail("Unicode code point out of range.", escPos);
							}
							digits++;
						}
						if (digits === 0 || this.pos >= this.len) {
							this.fail("Invalid Unicode escape sequence.", escPos);
						}
						this.pos++;
						out += String.fromCodePoint(cp);
					} else {
						out += String.fromCharCode(this.readFixedHex(4, escPos));
					}
				} else {
					out += String.fromCharCode(esc);
				}
				continue;
			}
			out += s[this.pos++];
		}
		this.fail(isTemplate ? "Unterminated template literal." : "Unterminated string literal.", start);
	}

	readFixedHex(count, escPos) {
		let val = 0;
		for (let i = 0; i < count; i++) {
			if (this.pos >= this.len) {
				this.fail("Invalid escape sequence.", escPos);
			}
			const d = hexValue(this.source.charCodeAt(this.pos++));
			if (d === -1) {
				this.fail("Invalid escape sequence.", escPos);
			}
			val = val * 16 + d;
		}
		return val;
	}

	readNumber() {
		const s = this.source;
		const start = this.pos;
		if (s.charCodeAt(this.pos) === 48 && this.pos + 1 < this.len && isDigit(s.charCodeAt(this.pos + 1))) {
			this.fail("Leading zeros on numbers are not supported.", start);
		}
		while (this.pos < this.len && isDigit(s.charCodeAt(this.pos))) {
			this.pos++;
		}
		if (this.pos < this.len && s.charCodeAt(this.pos) === 46) {
			this.pos++;
			while (this.pos < this.len && isDigit(s.charCodeAt(this.pos))) {
				this.pos++;
			}
		}
		if (this.pos < this.len) {
			const e = s.charCodeAt(this.pos);
			if (e === 101 || e === 69) {
				this.pos++;
				if (this.pos < this.len) {
					const sign = s.charCodeAt(this.pos);
					if (sign === 43 || sign === 45) this.pos++;
				}
				const expStart = this.pos;
				while (this.pos < this.len && isDigit(s.charCodeAt(this.pos))) {
					this.pos++;
				}
				if (this.pos === expStart) {
					this.fail("Invalid number literal.", start);
				}
			}
		}
		if (this.pos < this.len) {
			const next = s.charCodeAt(this.pos);
			if (isIdentPart(next) || next === 46) {
				this.fail("Invalid number literal.", start);
			}
		}
		const value = Number(s.slice(start, this.pos));
		if (!Number.isFinite(value)) {
			this.fail("Number literal must be finite.", start);
		}
		return { type: "number", value, pos: start };
	}

	nextToken() {
		this.skipTrivia();
		if (this.pos >= this.len) {
			return { type: "eof", value: "", pos: this.pos };
		}
		const s = this.source;
		const start = this.pos;
		const code = s.charCodeAt(start);

		if (code === 39 || code === 34 || code === 96) {
			return this.readString(code);
		}
		if (isDigit(code) || (code === 46 && start + 1 < this.len && isDigit(s.charCodeAt(start + 1)))) {
			return this.readNumber();
		}
		if (isIdentStart(code)) {
			this.pos++;
			while (this.pos < this.len && isIdentPart(s.charCodeAt(this.pos))) {
				this.pos++;
			}
			return { type: "ident", value: s.slice(start, this.pos), pos: start };
		}

		const ch = s[start];
		if (ch === "+" || ch === "-") {
			const next = start + 1 < this.len ? s[start + 1] : "";
			if (next === ch || next === "=") {
				this.fail(`Unsupported operator '${ch}${next}'.`, start);
			}
			this.pos++;
			return { type: ch, value: ch, pos: start };
		}
		if (ch === "(" || ch === ")" || ch === "{" || ch === "}" || ch === "," || ch === ":" || ch === ";") {
			this.pos++;
			return { type: ch, value: ch, pos: start };
		}
		this.fail(`Unexpected character '${ch}'.`, start);
	}

	advance() {
		const prev = this.token;
		this.token = this.nextToken();
		return prev;
	}

	expect(type) {
		if (this.token.type !== type) {
			const found = this.token.type === "eof" ? "end of input" : `'${this.token.value}'`;
			this.fail(`Expected '${type}', got ${found}.`);
		}
		return this.advance();
	}

	parseProgram() {
		if (this.token.type === "eof") {
			this.fail("Expected a Diagram(...) or ComplexDiagram(...) expression.");
		}
		const root = this.parseAdditive();
		while (this.token.type === ";") {
			this.advance();
		}
		if (this.token.type !== "eof") {
			this.fail(`Unexpected token '${this.token.value}'.`);
		}
		if (root.type !== "call" || !ROOT_CALLS.has(root.name)) {
			this.fail("Expression must be a Diagram(...) or ComplexDiagram(...) call.", root.pos);
		}
		return root;
	}

	parseAdditive() {
		const first = this.parseUnary();
		if (this.token.type !== "+") {
			return first;
		}
		const pos = this.token.pos;
		const terms = [first];
		while (this.token.type === "+") {
			this.advance();
			terms.push(this.parseUnary());
		}
		return { type: "add", terms, pos };
	}

	parseUnary() {
		if (this.token.type === "+" || this.token.type === "-") {
			const op = this.advance();
			this.enter();
			const operand = this.parseUnary();
			this.leave();
			return { type: "unary", op: op.type, operand, pos: op.pos };
		}
		return this.parsePrimary();
	}

	parsePrimary() {
		const tok = this.token;
		if (tok.type === "string" || tok.type === "template" || tok.type === "number") {
			this.advance();
			return { type: "literal", value: tok.value, pos: tok.pos };
		}
		if (tok.type === "(") {
			this.advance();
			this.enter();
			const expr = this.parseAdditive();
			this.leave();
			this.expect(")");
			return expr;
		}
		if (tok.type === "{") {
			return this.parseObject();
		}
		if (tok.type === "ident") {
			if (tok.value === "true") {
				this.advance();
				return { type: "literal", value: true, pos: tok.pos };
			}
			if (tok.value === "false") {
				this.advance();
				return { type: "literal", value: false, pos: tok.pos };
			}
			if (tok.value === "null") {
				this.advance();
				return { type: "literal", value: null, pos: tok.pos };
			}
			if (tok.value === "undefined") {
				this.advance();
				return { type: "literal", value: undefined, pos: tok.pos };
			}
			if (tok.value === "new") {
				this.advance();
				if (this.token.type !== "ident") {
					this.fail("Expected a diagram constructor name after 'new'.");
				}
				return this.parseCall(tok.pos);
			}
			return this.parseCall(tok.pos);
		}
		const found = tok.type === "eof" ? "end of input" : `'${tok.value}'`;
		this.fail(`Unexpected ${found}.`);
	}

	parseCall(startPos) {
		const nameTok = this.advance();
		if (this.token.type !== "(") {
			this.fail(`Unexpected identifier '${nameTok.value}'; only diagram constructor calls are allowed.`, nameTok.pos);
		}
		if (!ALLOWED_CALLS.has(nameTok.value)) {
			this.fail(`Unsupported function '${nameTok.value}'.`, nameTok.pos);
		}
		this.advance();
		this.enter();
		const args = [];
		while (this.token.type !== ")") {
			if (args.length >= MAX_ARGS) {
				this.fail(`Call to '${nameTok.value}' exceeds maximum of ${MAX_ARGS} arguments.`);
			}
			const arg = this.parseAdditive();
			if (arg.type === "call" && ROOT_CALLS.has(arg.name)) {
				this.fail(`${arg.name} cannot be nested inside another call.`, arg.pos);
			}
			args.push(arg);
			if (this.token.type === ",") {
				this.advance();
			} else {
				break;
			}
		}
		this.leave();
		this.expect(")");
		return { type: "call", name: nameTok.value, args, pos: startPos };
	}

	parseObject() {
		const start = this.advance().pos;
		this.enter();
		const entries = [];
		while (this.token.type !== "}") {
			const keyTok = this.token;
			if (keyTok.type !== "ident" && keyTok.type !== "string") {
				const found = keyTok.type === "eof" ? "end of input" : `'${keyTok.value}'`;
				this.fail(`Expected an option name, got ${found}.`);
			}
			if (OPTION_TYPES[keyTok.value] === undefined) {
				this.fail(`Unknown option '${keyTok.value}'.`, keyTok.pos);
			}
			this.advance();
			this.expect(":");
			const value = this.parseAdditive();
			entries.push({ key: keyTok.value, value, pos: value.pos });
			if (this.token.type === ",") {
				this.advance();
			} else {
				break;
			}
		}
		this.leave();
		this.expect("}");
		return { type: "object", entries, pos: start };
	}
}

function evalNode(node, constructors, source) {
	switch (node.type) {
		case "literal":
			return node.value;
		case "unary": {
			const val = evalNode(node.operand, constructors, source);
			if (typeof val !== "number") {
				throw makeError(source, node.pos, `Unary '${node.op}' only supports numbers.`);
			}
			return node.op === "-" ? -val : +val;
		}
		case "add": {
			let acc = evalNode(node.terms[0], constructors, source);
			if (typeof acc !== "string" && typeof acc !== "number") {
				throw makeError(source, node.pos, "Operator '+' only supports strings and numbers.");
			}
			for (let i = 1; i < node.terms.length; i++) {
				const rhs = evalNode(node.terms[i], constructors, source);
				if (typeof rhs !== "string" && typeof rhs !== "number") {
					throw makeError(source, node.pos, "Operator '+' only supports strings and numbers.");
				}
				acc = acc + rhs;
				if (typeof acc === "number" && !Number.isFinite(acc)) {
					throw makeError(source, node.pos, "Numeric result must be finite.");
				}
			}
			return acc;
		}
		case "object": {
			const obj = Object.create(null);
			for (const entry of node.entries) {
				const expected = OPTION_TYPES[entry.key];
				const val = evalNode(entry.value, constructors, source);
				const isNullOk = val === null && NULLABLE_OPTIONS.has(entry.key);
				if (val !== undefined && !isNullOk && typeof val !== expected) {
					throw makeError(source, entry.pos, `Option '${entry.key}' must be a ${expected}.`);
				}
				obj[entry.key] = val;
			}
			return obj;
		}
		case "call": {
			if (!ALLOWED_CALLS.has(node.name) || !Object.hasOwn(constructors, node.name)) {
				throw makeError(source, node.pos, `Unsupported function '${node.name}'.`);
			}
			const fn = constructors[node.name];
			if (typeof fn !== "function") {
				throw makeError(source, node.pos, `Unsupported function '${node.name}'.`);
			}
			const args = node.args.map((arg) => evalNode(arg, constructors, source));
			return fn(...args);
		}
		default:
			throw makeError(source, node.pos, "Unsupported expression.");
	}
}

/**
 * Parse and construct a railroad diagram from a restricted JS expression string
 * without invoking `eval` or `Function`.
 */
export function parseJsExpr(source, constructors) {
	if (typeof source !== "string") {
		throw new TypeError("Expression source must be a string.");
	}
	const ast = new Parser(source).parseProgram();
	return evalNode(ast, constructors, source);
}
