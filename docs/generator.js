import rr, * as rrClass from "../js/railroad.js";
import { detectSyntax, parseDsl } from "../js/dsl.js";
import { parseJsExpr } from "./js-expr.js";

Object.assign(window, rr);
window.rrOptions = rrClass.Options;
console.log(rr);

const DEFAULT_EXAMPLES = {
	js: `Diagram(
  Optional('+', 'skip'),
  Choice(0,
    NonTerminal('name-start char'),
    NonTerminal('escape')),
  ZeroOrMore(
    Choice(0,
      NonTerminal('name char'),
      NonTerminal('escape'))))`,
	dsl: `Opt: skip
  T: +
Choice: 0
  N: name-start char
  N: escape
ZeroOrMore:
  Choice: 0
    N: name char
    N: escape`,
	kdl: `opt skip {
  t "+"
}
choice 0 {
  n "name-start char"
  n escape
}
zero-or-more {
  choice 0 {
    n "name char"
    n escape
  }
}`,
};
const DEFAULT_SET = new Set(Object.values(DEFAULT_EXAMPLES).map((s) => s.trim()));

let parserModPromise = null;
function loadKdlParser() {
	if (!parserModPromise) {
		parserModPromise = import("../js/parser.js").catch((err) => {
			parserModPromise = null;
			throw new Error(`Failed to load KDL parser (kdljs): ${err.message}`);
		});
	}
	return parserModPromise;
}

const find = document.querySelector.bind(document);

find('.input').addEventListener('input', (e) => process(e.target.value), false);
find('#option-input-syntax').addEventListener('change', onSyntaxChange, false);
document.addEventListener('DOMContentLoaded', initialProcess, false);
window.addEventListener('hashchange', hashProcess, false);
find('.info').addEventListener('input', (e) => {
	if (e.target.id !== 'option-input-syntax') process();
}, false);

function parseHash() {
	if (!location.hash || location.hash.length <= 1) {
		return null;
	}
	const raw = location.hash.slice(1);
	for (const prefix of ['dsl', 'kdl', 'auto']) {
		if (raw.startsWith(`${prefix}:`)) {
			return { syntax: prefix, code: decodeURIComponent(raw.slice(prefix.length + 1)) };
		}
	}
	return { syntax: 'js', code: decodeURIComponent(raw) };
}

function buildHash(syntax, code) {
	if (syntax === 'js') {
		return '#' + encodeURIComponent(code);
	}
	return `#${syntax}:${encodeURIComponent(code)}`;
}

function onSyntaxChange() {
	const syntax = find('#option-input-syntax').value;
	const inputEl = find('.input');
	const trimmed = inputEl.value.trim();
	if (!trimmed || DEFAULT_SET.has(trimmed)) {
		const targetExample = syntax === 'auto' ? DEFAULT_EXAMPLES.kdl : DEFAULT_EXAMPLES[syntax];
		if (targetExample) {
			inputEl.value = targetExample;
		}
	}
	process();
}

function initialProcess() {
	const parsed = parseHash();
	if (parsed) {
		find('#option-input-syntax').value = parsed.syntax;
		find('.input').value = parsed.code;
	}
	process();
}

function hashProcess() {
	const parsed = parseHash();
	if (!parsed) return;
	const inputEl = find('.input');
	const syntaxEl = find('#option-input-syntax');
	if (inputEl.value !== parsed.code || syntaxEl.value !== parsed.syntax) {
		syntaxEl.value = parsed.syntax;
		inputEl.value = parsed.code;
		process(parsed.code);
	}
}

let renderSeq = 0;

async function process(input) {
	const seq = ++renderSeq;
	if (input === undefined) input = find('.input').value;
	const inputSyntax = find('#option-input-syntax').value;
	const outputType = find('#option-type').value;
	rrOptions.VS = parseFloat(find("#option-vs").value);
	rrOptions.AR = parseFloat(find("#option-ar").value);
	rrOptions.STROKE_ODD_PIXEL_LENGTH = find("#option-odd-stroke").checked;
	rrOptions.CHAR_WIDTH = parseFloat(find("#option-char-width").value);
	rrOptions.COMMENT_CHAR_WIDTH = parseFloat(find("#option-comment-width").value);
	rrOptions.INTERNAL_ALIGNMENT = find("#option-alignment").value;

	let result;
	try {
		if (inputSyntax === 'js') {
			result = parseJsExpr(input, rr);
		} else if (inputSyntax === 'dsl') {
			result = parseDsl(input);
		} else if (inputSyntax === 'kdl') {
			const { parseKdl } = await loadKdlParser();
			if (seq !== renderSeq) return;
			result = parseKdl(input);
		} else if (inputSyntax === 'auto') {
			const detected = detectSyntax(input);
			if (detected === 'dsl') {
				result = parseDsl(input);
			} else {
				const { parseKdl } = await loadKdlParser();
				if (seq !== renderSeq) return;
				result = parseKdl(input);
			}
		} else {
			throw new Error(`Unknown input syntax '${inputSyntax}'.`);
		}
		const newHash = buildHash(inputSyntax, input);
		if (location.hash !== newHash) {
			location.hash = newHash;
		}
	} catch (e) {
		if (seq !== renderSeq) return;
		find('.output-text').textContent = "Invalid input.\n" + e;
		throw e;
	}

	if (outputType == "svg" || outputType == "standalone") {
		find('.output-image').innerHTML = '';
		result.addTo(find('.output-image'));
		find('.output-text').textContent = outputType == "standalone" ? result.toStandalone() : result.toString();
	} else if (outputType == "text") {
		find('.output-image').innerHTML = '';
		try {
			find('.output-text').textContent = result.toText();
		} catch (e) {
			find('.output-text').textContent = "Error rendering text diagram.\n" + e;
			throw e;
		}
	} else {
		console.error(`Unknown output type '${outputType}'.`);
	}
	console.log(result);
}
