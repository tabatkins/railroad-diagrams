"use strict";
/*
Railroad Diagrams
by Tab Atkins-Bittner (and others)
https://xanthir.com
https://github.com/tabatkins/railroad-diagrams

Licensed under the MIT License; see LICENSE.
*/

// Export function versions of all the constructors.
// Each class will add itself to this object.
const funcs = {};
export default funcs;

// Note: All drawing sequences below must be single characters.
const PARTS_UNICODE = {
	"cross_diag"				:	"\u2573",
	"corner_bot_left"			:	"\u2514",
	"corner_bot_right"			:	"\u2518",
	"corner_top_left"			:	"\u250c",
	"corner_top_right"			:	"\u2510",
	"cross"						:	"\u253c",
	"left"						:	"\u2502",
	"line"						:	"\u2500",
	"line_vertical"				:	"\u2502",
	"multi_repeat"				:	"\u21ba",
	"rect_bot"					:	"\u2500",
	"rect_bot_dashed"			:	"\u2504",
	"rect_bot_left"				:	"\u2514",
	"rect_bot_right"			:	"\u2518",
	"rect_left"					:	"\u2502",
	"rect_left_dashed"			:	"\u2506",
	"rect_right"				:	"\u2502",
	"rect_right_dashed"			:	"\u2506",
	"rect_top"					:	"\u2500",
	"rect_top_dashed"			:	"\u2504",
	"rect_top_left"				:	"\u250c",
	"rect_top_right"			:	"\u2510",
	"repeat_bot_left"			:	"\u2570",
	"repeat_bot_right"			:	"\u256f",
	"repeat_left"				:	"\u2502",
	"repeat_right"				:	"\u2502",
	"repeat_top_left"			:	"\u256d",
	"repeat_top_right"			:	"\u256e",
	"right"						:	"\u2502",
	"roundcorner_bot_left"		:	"\u2570",
	"roundcorner_bot_right"		:	"\u256f",
	"roundcorner_top_left"		:	"\u256d",
	"roundcorner_top_right"		:	"\u256e",
	"roundrect_bot"				:	"\u2500",
	"roundrect_bot_dashed"		:	"\u2504",
	"roundrect_bot_left"		:	"\u2570",
	"roundrect_bot_right"		:	"\u256f",
	"roundrect_left"			:	"\u2502",
	"roundrect_left_dashed"		:	"\u2506",
	"roundrect_right"			:	"\u2502",
	"roundrect_right_dashed"	:	"\u2506",
	"roundrect_top"				:	"\u2500",
	"roundrect_top_dashed"		:	"\u2504",
	"roundrect_top_left"		:	"\u256d",
	"roundrect_top_right"		:	"\u256e",
	"separator"					:	"\u2500",
	"tee_left"					:	"\u2524",
	"tee_right"					:	"\u251c",
};

const PARTS_ASCII = {
	"cross_diag"				:	"X",
	"corner_bot_left"			:	"\\",
	"corner_bot_right"			:	"/",
	"corner_top_left"			:	"/",
	"corner_top_right"			:	"\\",
	"cross"						:	"+",
	"left"						:	"|",
	"line"						:	"-",
	"line_vertical"				:	"|",
	"multi_repeat"				:	"&",
	"rect_bot"					:	"-",
	"rect_bot_dashed"			:	"-",
	"rect_bot_left"				:	"+",
	"rect_bot_right"			:	"+",
	"rect_left"					:	"|",
	"rect_left_dashed"			:	"|",
	"rect_right"				:	"|",
	"rect_right_dashed"			:	"|",
	"rect_top_dashed"			:	"-",
	"rect_top"					:	"-",
	"rect_top_left"				:	"+",
	"rect_top_right"			:	"+",
	"repeat_bot_left"			:	"\\",
	"repeat_bot_right"			:	"/",
	"repeat_left"				:	"|",
	"repeat_right"				:	"|",
	"repeat_top_left"			:	"/",
	"repeat_top_right"			:	"\\",
	"right"						:	"|",
	"roundcorner_bot_left"		:	"\\",
	"roundcorner_bot_right"		:	"/",
	"roundcorner_top_left"		:	"/",
	"roundcorner_top_right"		:	"\\",
	"roundrect_bot"				:	"-",
	"roundrect_bot_dashed"		:	"-",
	"roundrect_bot_left"		:	"\\",
	"roundrect_bot_right"		:	"/",
	"roundrect_left"			:	"|",
	"roundrect_left_dashed"		:	"|",
	"roundrect_right"			:	"|",
	"roundrect_right_dashed"	:	"|",
	"roundrect_top"				:	"-",
	"roundrect_top_dashed"		:	"-",
	"roundrect_top_left"		:	"/",
	"roundrect_top_right"		:	"\\",
	"separator"					:	"-",
	"tee_left"					:	"|",
	"tee_right"					:	"|",
};

function validateMaxTextCells(value) {
	if(value === null) return null;
	if(typeof value !== "number" || !Number.isInteger(value)) {
		throw new TypeError("MAX_TEXT_CELLS must be a non-negative integer or null.");
	}
	if(value < 0) {
		throw new RangeError("MAX_TEXT_CELLS must be non-negative.");
	}
	return value === 0 ? 0 : value;
}

export class RailroadOptions {
	constructor({
		DEBUG = false,
		VS = 8,
		AR = 10,
		DIAGRAM_CLASS = 'railroad-diagram',
		STROKE_ODD_PIXEL_LENGTH = true,
		INTERNAL_ALIGNMENT = 'center',
		CHAR_WIDTH = 8.5,
		COMMENT_CHAR_WIDTH = 7,
		ESCAPE_HTML = true,
		TEXT_PARTS = PARTS_UNICODE,
		ALLOWED_SCHEMES = [],
		ALLOW_STYLE = false,
		MAX_TEXT_CELLS = 1_000_000,
	} = {}) {
		this.DEBUG = DEBUG; // if true, writes some debug information into attributes
		this.VS = VS; // minimum vertical separation between things. For a 3px stroke, must be at least 4
		this.AR = AR; // radius of arcs
		this.DIAGRAM_CLASS = DIAGRAM_CLASS; // class to put on the root <svg>
		this.STROKE_ODD_PIXEL_LENGTH = STROKE_ODD_PIXEL_LENGTH; // is the stroke width an odd (1px, 3px, etc) pixel length?
		this.INTERNAL_ALIGNMENT = INTERNAL_ALIGNMENT; // how to align items when they have extra space. left/right/center
		this.CHAR_WIDTH = CHAR_WIDTH; // width of each monospace character. play until you find the right value for your font
		this.COMMENT_CHAR_WIDTH = COMMENT_CHAR_WIDTH; // comments are in smaller text by default
		this.ESCAPE_HTML = ESCAPE_HTML; // Should Diagram.toText() produce HTML-escaped text, or raw?
		this.TEXT_PARTS = { ...TEXT_PARTS }; // Box-drawing characters used for text diagrams
		for(const [name, value] of Object.entries(this.TEXT_PARTS)) {
			if(value.length != 1) {
				throw new Error(`Text part ${name} must be 1 character, got '${value}'`);
			}
		}
		if(typeof ALLOWED_SCHEMES === 'string') {
			throw new TypeError("ALLOWED_SCHEMES must be an iterable of scheme strings, not a string.");
		}
		this.ALLOWED_SCHEMES = Array.from(ALLOWED_SCHEMES, s => String(s).toLowerCase()); // Extra allowed href schemes (http/https always allowed)
		this.ALLOW_STYLE = ALLOW_STYLE; // if true, emits inline <style> elements for node style CSS (wrapped in @scope)
		this.MAX_TEXT_CELLS = validateMaxTextCells(MAX_TEXT_CELLS); // max width * height cells for toText(), or null for no cap
	}
}

export const Options = new RailroadOptions();

function resolveOptions(options) {
	return options === undefined ? Options : new RailroadOptions(options);
}

export const DEFAULT_STYLE = `svg.railroad-diagram {
	background-color: hsl(30,20%,95%);
}
svg.railroad-diagram path {
	stroke-width: 3;
	stroke: black;
	fill: rgba(0,0,0,0);
}
svg.railroad-diagram text {
	font: bold 14px monospace;
	text-anchor: middle;
	white-space: pre;
}
svg.railroad-diagram text.diagram-text {
	font-size: 12px;
}
svg.railroad-diagram text.diagram-arrow {
	font-size: 16px;
}
svg.railroad-diagram text.label {
	text-anchor: start;
}
svg.railroad-diagram text.comment {
	font: italic 12px monospace;
}
svg.railroad-diagram g.non-terminal text {
	/*font-style: italic;*/
}
svg.railroad-diagram rect {
	stroke-width: 3;
	stroke: black;
	fill: hsl(120,100%,90%);
}
svg.railroad-diagram rect.group-box {
	stroke: gray;
	stroke-dasharray: 10 5;
	fill: none;
}
svg.railroad-diagram path.diagram-text {
	stroke-width: 3;
	stroke: black;
	fill: white;
	cursor: help;
}
svg.railroad-diagram g.diagram-text:hover path.diagram-text {
	fill: #eee;
}
`;


const SCOPED_DEFAULT_STYLE = DEFAULT_STYLE
	.replaceAll("svg.railroad-diagram {", ":scope {")
	.replaceAll("svg.railroad-diagram ", "")
	.replace(/\n$/, "");


// ---------------------------------------------------------------------------
// SVG representation
// ---------------------------------------------------------------------------

export class SvgElement {
	constructor(tagName, attrs, text) {
		this.tagName = tagName;
		this.attrs = unnull(attrs, {});
		this.children = text ? text : [];
		this._raw = false;
	}
	static _rawStyle(css) {
		const el = new SvgElement('style', {}, `@scope {\n${css}\n}`);
		el._raw = true;
		return el;
	}
	addTo(parent) {
		if(parent instanceof SvgElement) {
			parent.children.push(this);
			return this;
		}
		var svg = this.toSVG();
		parent.appendChild(svg);
		return svg;
	}
	toSVG() {
		var el = SVG(this.tagName, this.attrs);
		if(typeof this.children == 'string') {
			el.textContent = sanitizeXmlText(this.children);
		} else {
			for(const child of this.children) {
				if(child instanceof SvgElement || child instanceof Path) {
					el.appendChild(child.toSVG());
				} else {
					el.appendChild(document.createTextNode(sanitizeXmlText(child)));
				}
			}
		}
		return el;
	}
	toString() {
		if(this._raw) {
			const body = Array.isArray(this.children) ? this.children.join('') : String(this.children);
			return `<${this.tagName}>/* <![CDATA[ */\n${escapeStyle(body)}\n/* ]]> */\n</${this.tagName}>\n`;
		}
		var str = '<' + this.tagName;
		var group = this.tagName == "g" || this.tagName == "svg";
		for(const attr of Object.keys(this.attrs).sort()) {
			str += ' ' + attr + '="' + escapeAttr(this.attrs[attr]) + '"';
		}
		if(this.children.length === 0) {
			return str + ' />\n';
		}
		str += '>';
		if(group) str += "\n";
		if(typeof this.children == 'string') {
			str += escapeHtml(this.children);
		} else {
			for(const child of this.children) {
				if(child instanceof SvgElement || child instanceof Path) {
					str += child.toString();
				} else {
					str += escapeHtml(String(child));
				}
			}
		}
		str += '</' + this.tagName + '>\n';
		return str;
	}
	toStandalone(style) {
		const css = style === undefined ? SCOPED_DEFAULT_STYLE : style;
		const attrs = {
			...this.attrs,
			xmlns: "http://www.w3.org/2000/svg",
			'xmlns:xlink': "http://www.w3.org/1999/xlink",
		};
		const children = typeof this.children == 'string'
			? this.children
			: (css ? [SvgElement._rawStyle(css), ...this.children] : this.children);
		const el = new SvgElement(this.tagName, attrs, children);
		return el.toString();
	}
}


export class Path {
	constructor(x, y, options) {
		this._options = resolveOptions(options);
		this.attrs = {d: "M"+x+' '+y};
	}
	m(x, y) {
		this.attrs.d += 'm'+x+' '+y;
		return this;
	}
	h(val) {
		this.attrs.d += 'h'+val;
		return this;
	}
	right(val) { return this.h(Math.max(0, val)); }
	left(val) { return this.h(-Math.max(0, val)); }
	v(val) {
		this.attrs.d += 'v'+val;
		return this;
	}
	down(val) { return this.v(Math.max(0, val)); }
	up(val) { return this.v(-Math.max(0, val)); }
	arc(sweep) {
		// 1/4 of a circle
		const arc = this._options.AR;
		var x = arc;
		var y = arc;
		if(sweep[0] == 'e' || sweep[1] == 'w') {
			x *= -1;
		}
		if(sweep[0] == 's' || sweep[1] == 'n') {
			y *= -1;
		}
		var cw;
		if(sweep == 'ne' || sweep == 'es' || sweep == 'sw' || sweep == 'wn') {
			cw = 1;
		} else {
			cw = 0;
		}
		this.attrs.d += "a"+arc+" "+arc+" 0 0 "+cw+' '+x+' '+y;
		return this;
	}
	arc_8(start, dir) {
		// 1/8 of a circle
		const arc = this._options.AR;
		const s2 = 1/Math.sqrt(2) * arc;
		const s2inv = (arc - s2);
		let path = "a " + arc + " " + arc + " 0 0 " + (dir=='cw' ? "1" : "0") + " ";
		const sd = start+dir;
		const offset =
			sd == 'ncw'   ? [s2, s2inv] :
			sd == 'necw'  ? [s2inv, s2] :
			sd == 'ecw'   ? [-s2inv, s2] :
			sd == 'secw'  ? [-s2, s2inv] :
			sd == 'scw'   ? [-s2, -s2inv] :
			sd == 'swcw'  ? [-s2inv, -s2] :
			sd == 'wcw'   ? [s2inv, -s2] :
			sd == 'nwcw'  ? [s2, -s2inv] :
			sd == 'nccw'  ? [-s2, s2inv] :
			sd == 'nwccw' ? [-s2inv, s2] :
			sd == 'wccw'  ? [s2inv, s2] :
			sd == 'swccw' ? [s2, s2inv] :
			sd == 'sccw'  ? [s2, -s2inv] :
			sd == 'seccw' ? [s2inv, -s2] :
			sd == 'eccw'  ? [-s2inv, -s2] :
			sd == 'neccw' ? [-s2, -s2inv] : null
		;
		path += offset.join(" ");
		this.attrs.d += path;
		return this;
	}
	l(x, y) {
		this.attrs.d += 'l'+x+' '+y;
		return this;
	}
	addTo(parent) {
		if(parent instanceof SvgElement) {
			parent.children.push(this);
			return this;
		}
		var svg = this.toSVG();
		parent.appendChild(svg);
		return svg;
	}
	toSVG() {
		return SVG('path', this.attrs);
	}
	toString() {
		var str = '<path';
		for(const attr of Object.keys(this.attrs).sort()) {
			str += ' ' + attr + '="' + escapeAttr(this.attrs[attr]) + '"';
		}
		return str + ' />\n';
	}
	toTextDiagram() {
		return new TextDiagram(0, 0, []);
	}
}


// ---------------------------------------------------------------------------
// Diagram AST nodes
// ---------------------------------------------------------------------------

export class DiagramItem {
	toTextDiagram(options) {
		return new TextDiagram(0, 0, []);
	}
	toText(options) {
		const opts = resolveOptions(options);
		const limit = validateMaxTextCells(opts.MAX_TEXT_CELLS);
		var outputTD = this.toTextDiagram(opts);
		if(limit !== null) {
			const cells = outputTD.width * outputTD.height;
			if(cells > limit) {
				throw new RangeError(`Text diagram size (${outputTD.width}x${outputTD.height} = ${cells} cells) exceeds MAX_TEXT_CELLS (${limit}).`);
			}
		}
		var output = outputTD+"";
		if(opts.ESCAPE_HTML) {
			output = output
				.replaceAll("&", "&amp;")
				.replaceAll("<", "&lt;")
				.replaceAll(">", "&gt;")
				.replaceAll('"', "&quot;")
				.replaceAll("'", "&apos;");
		}
		return output;
	}
	walk(cb) {
		cb(this);
	}
}


function isPlainObject(value) {
	if(typeof value !== "object" || value === null) return false;
	const proto = Object.getPrototypeOf(value);
	return proto === Object.prototype || proto === null;
}

function validateStyle(style) {
	if(style === undefined || style === null) return undefined;
	if(typeof style !== "string") {
		throw new TypeError(`The 'style' option must be a string, got ${typeof style}.`);
	}
	return style;
}

function parseContainerOptions(options) {
	if(options === undefined) return undefined;
	if(!isPlainObject(options)) {
		throw new TypeError("Container options must be a plain object.");
	}
	for(const key of Object.keys(options)) {
		if(key !== "style") {
			throw new TypeError(`Unknown container option '${key}'.`);
		}
	}
	return validateStyle(options.style);
}

function splitContainerArgs(args) {
	if(args.length > 0 && isPlainObject(args[args.length - 1])) {
		return [args.slice(0, -1), parseContainerOptions(args[args.length - 1])];
	}
	return [args, undefined];
}


export class DiagramMultiContainer extends DiagramItem {
	constructor(items, options) {
		super();
		this.items = items.map(wrapString);
		this.style = parseContainerOptions(options);
	}
	walk(cb) {
		cb(this);
		this.items.forEach(x=>x.walk(cb));
	}
}


export class Diagram extends DiagramMultiContainer {
	constructor(...args) {
		const [items, style] = splitContainerArgs(args);
		super(items);
		this.style = style;
		if(!(this.items[0] instanceof Start)) {
			this.items.unshift(new Start());
		}
		if(!(this.items[this.items.length-1] instanceof End)) {
			this.items.push(new End());
		}
	}
	format(paddingt, paddingr, paddingb, paddingl, options) {
		return renderSvg(this, [paddingt, paddingr, paddingb, paddingl], resolveOptions(options));
	}
	addTo(parent, options) {
		if(!parent) {
			var scriptTag = document.getElementsByTagName('script');
			scriptTag = scriptTag[scriptTag.length - 1];
			parent = scriptTag.parentNode;
		}
		var svg = this.toSVG(options);
		parent.appendChild(svg);
		return svg;
	}
	toSVG(options) {
		return this.format(undefined, undefined, undefined, undefined, options).toSVG();
	}
	toString(options) {
		return this.format(undefined, undefined, undefined, undefined, options).toString();
	}
	toStandalone(style, options) {
		return this.format(undefined, undefined, undefined, undefined, options).toStandalone(style);
	}
	toTextDiagram(options) {
		const opts = resolveOptions(options);
		var [separator] = TextDiagram._getParts(["separator"], opts);
		var diagramTD = this.items[0].toTextDiagram(opts);
		for(const item of this.items.slice(1)) {
			var itemTD = item.toTextDiagram(opts);
			if(nodeNeedsSpace(item)) {
				itemTD = itemTD.expand(1, 1, 0, 0, opts);
			}
			diagramTD = diagramTD.appendRight(itemTD, separator);
		}
		return diagramTD;
	}
}
funcs.Diagram = (...args)=>new Diagram(...args);


export class ComplexDiagram extends Diagram {
	constructor(...args) {
		const [items, style] = splitContainerArgs(args);
		const normalized = items.map(wrapString);
		if(!(normalized[0] instanceof Start)) {
			normalized.unshift(new Start({type:"complex"}));
		}
		if(!(normalized[normalized.length-1] instanceof End)) {
			normalized.push(new End({type:"complex"}));
		}
		super();
		this.items = normalized;
		this.style = style;
	}
}
funcs.ComplexDiagram = (...args)=>new ComplexDiagram(...args);


export class Sequence extends DiagramMultiContainer {
	constructor(...args) {
		const [items, style] = splitContainerArgs(args);
		super(items);
		this.style = style;
	}
	toTextDiagram(options) {
		const opts = resolveOptions(options);
		var [separator] = TextDiagram._getParts(["separator"], opts);
		var diagramTD = new TextDiagram(0, 0, [""]);
		for(const item of this.items) {
			var itemTD = item.toTextDiagram(opts);
			if(nodeNeedsSpace(item)) {
				itemTD = itemTD.expand(1, 1, 0, 0, opts);
			}
			diagramTD = diagramTD.appendRight(itemTD, separator);
		}
		return diagramTD;
	}
}
funcs.Sequence = (...args)=>new Sequence(...args);


export class Stack extends DiagramMultiContainer {
	constructor(...args) {
		const [items, style] = splitContainerArgs(args);
		super(items);
		if(items.length === 0) {
			throw new RangeError("Stack() must have at least one child.");
		}
		this.style = style;
	}
	toTextDiagram(options) {
		const opts = resolveOptions(options);
		var [corner_bot_left, corner_bot_right, corner_top_left, corner_top_right, line, line_vertical] = TextDiagram._getParts(["corner_bot_left", "corner_bot_right", "corner_top_left", "corner_top_right", "line", "line_vertical"], opts);

		// Format all the child items, so we can know the maximum width.
		var itemTDs = [];
		for(const item of this.items) {
			itemTDs.push(item.toTextDiagram(opts));
		}
		var maxWidth = max(itemTDs, itemTD => itemTD.width);

		var leftLines = [];
		var rightLines = [];
		var separatorTD = new TextDiagram(0, 0, [line.repeat(maxWidth)]);
		var diagramTD = null;  // Top item will replace it

		for(var [itemNum, itemTD] of enumerate(itemTDs)) {
			if(itemNum == 0) {
				// The top item enters directly from its left.
				leftLines.push(line + line);
				for(var i = 0; i < (itemTD.height - itemTD.entry - 1); i++) {
					leftLines.push("  ");
				}
			} else {
				// All items below the top enter from a snake-line from the previous item's exit.
				// Here, we resume that line, already having descended from above on the right.
				diagramTD = diagramTD.appendBelow(separatorTD, [], false, false, opts);
				leftLines.push(corner_top_left + line);
				for(i = 0; i < itemTD.entry; i++) {
					leftLines.push(line_vertical + " ");
				}
				leftLines.push(corner_bot_left + line);
				for(i = 0; i < (itemTD.height - itemTD.entry - 1); i++) {
					leftLines.push("  ");
				}
				for(i = 0; i < itemTD.exit; i++) {
					rightLines.push("  ");
				}
			}
			if(itemNum < itemTDs.length - 1) {
				// All items above the bottom exit via a snake-line to the next item's entry.
				// Here, we start that line on the right.
				rightLines.push(line + corner_top_right);
				for(i = 0; i < (itemTD.height - itemTD.exit - 1); i++) {
					rightLines.push(" " + line_vertical);
				}
				rightLines.push(line + corner_bot_right);
			} else {
				// The bottom item exits directly to its right.
				rightLines.push(line + line);
			}
			var [leftPad, rightPad] = TextDiagram._gaps(maxWidth, itemTD.width, undefined, opts);
			itemTD = itemTD.expand(leftPad, rightPad, 0, 0, opts);
			if(itemNum == 0) {
				diagramTD = itemTD;
			} else {
				diagramTD = diagramTD.appendBelow(itemTD, [], false, false, opts);
			}
		}

		var leftTD = new TextDiagram(0, 0, leftLines);
		diagramTD = leftTD.appendRight(diagramTD, "");
		var rightTD = new TextDiagram(0, rightLines.length - 1, rightLines);
		diagramTD = diagramTD.appendRight(rightTD, "");
		return diagramTD;
	}
}
funcs.Stack = (...args)=>new Stack(...args);


export class OptionalSequence extends DiagramMultiContainer {
	constructor(...args) {
		const [items, style] = splitContainerArgs(args);
		super(items);
		if(items.length === 0) {
			throw new RangeError("OptionalSequence() must have at least one child.");
		}
		if(items.length === 1) {
			return new Sequence(items[0], {style});
		}
		this.style = style;
	}
	toTextDiagram(options) {
		const opts = resolveOptions(options);
		var [line, line_vertical, roundcorner_bot_left, roundcorner_bot_right, roundcorner_top_left, roundcorner_top_right] = TextDiagram._getParts(["line", "line_vertical", "roundcorner_bot_left", "roundcorner_bot_right", "roundcorner_top_left", "roundcorner_top_right"], opts);

		// Format all the child items, so we can know the maximum entry.
		var itemTDs = [];
		for(const item of this.items) {
			itemTDs.push(item.toTextDiagram(opts));
		}
		// SOILHeight: rows between the skip-over-items line and the entry baseline,
		// accounting for how far earlier items lower the exit line.
		// If the rightmost item rises above the skip-over-items line, appendRight pads the top.
		var SOILHeight = 0;
		var exitDrop = 0;
		for(const itemTD of itemTDs.slice(0, -1)) {
			SOILHeight = Math.max(SOILHeight, itemTD.entry - exitDrop);
			exitDrop += itemTD.exit - itemTD.entry;
		}

		// The diagram starts with a line from its entry up to the skip-over-items line
		var diagramTD = TextDiagram._fromRuns(SOILHeight + 1, SOILHeight + 1, 2, [
			[roundcorner_top_left + line, 1],
			[line_vertical + " ", SOILHeight],
			[roundcorner_bot_right + line, 1],
		]);
		for(const [itemNum, itemTD] of enumerate(itemTDs)) {
			if(itemNum > 0) {
				// All items except the leftmost start with a line from their entry down to their skip-under-item line,
				// with a joining-line across at the skip-over-items line
				var skipDownTD = TextDiagram._fromRuns(diagramTD.exit, diagramTD.exit, 2, [
					[line + line, 1],
					["  ", diagramTD.exit - 1],
					[line + roundcorner_top_right, 1],
					[" " + line_vertical, itemTD.height - itemTD.entry - 1],
					[" " + roundcorner_bot_left, 1],
				]);
				diagramTD = diagramTD.appendRight(skipDownTD, "");
				// All items except the leftmost next have a line from skip-over-items line down to their entry,
				// with joining-lines at their entry and at their skip-under-item line
				// All such items except the rightmost also have a continuation of the skip-over-items line
				var lineToNextItem = itemNum < itemTDs.length - 1 ? line : " ";
				var entryTD = TextDiagram._fromRuns(diagramTD.exit, diagramTD.exit, 3, [
					[line + roundcorner_top_right + lineToNextItem, 1],
					[" " + line_vertical + " ", diagramTD.exit - 1],
					[line + roundcorner_bot_left + line, 1],
					["   ", itemTD.height - itemTD.entry - 1],
					[line + line + line, 1],
				]);
				diagramTD = diagramTD.appendRight(entryTD, "");
			}
			var partTD = new TextDiagram(0, 0, []);
			if(itemNum < itemTDs.length - 1) {
				// All items except the rightmost have a segment of the skip-over-items line at the top,
				// followed by enough blank lines to push their entry down to the previous item's exit
				var soilGap = Math.max(0, diagramTD.exit - 1 - itemTD.entry);
				var SOILSegment = new TextDiagram(0, 0, [line.repeat(itemTD.width)]).expand(0, 0, 0, soilGap, opts);
				partTD = partTD.appendBelow(SOILSegment, [], false, false, opts);
			}
			partTD = partTD.appendBelow(itemTD, [], true, true, opts);
			if(itemNum > 0) {
				// All items except the leftmost have their skip-under-item line at the bottom.
				var SUILSegment = new TextDiagram(0, 0, [line.repeat(itemTD.width)]);
				partTD = partTD.appendBelow(SUILSegment, [], false, false, opts);
			}
			diagramTD = diagramTD.appendRight(partTD, "");
			if(0 < itemNum) {
				// All items except the leftmost have a line from their skip-under-item line to their exit
				// All such items except the rightmost also have a joining-line across at the skip-over-items line
				var skipOverChar = itemNum < itemTDs.length - 1 ? line : " ";
				var skipUpTD = TextDiagram._fromRuns(diagramTD.exit, diagramTD.exit, 2, [
					[skipOverChar.repeat(2), 1],
					["  ", diagramTD.exit - 1],
					[line + roundcorner_top_left, 1],
					[" " + line_vertical, partTD.height - partTD.exit - 2],
					[line + roundcorner_bot_right, 1],
				]);
				diagramTD = diagramTD.appendRight(skipUpTD, "");
			}
		}
		return diagramTD;
	}
}
funcs.OptionalSequence = (...args)=>new OptionalSequence(...args);


export class AlternatingSequence extends DiagramMultiContainer {
	constructor(...args) {
		const [items, style] = splitContainerArgs(args);
		super(items);
		if(items.length === 1) {
			return new Sequence(items[0], {style});
		}
		if(items.length !== 2) {
			throw new RangeError("AlternatingSequence() must have one or two children.");
		}
		this.style = style;
	}
	toTextDiagram(options) {
		const opts = resolveOptions(options);
		var [cross_diag, corner_bot_left, corner_bot_right, corner_top_left, corner_top_right, line, line_vertical, tee_left, tee_right] = TextDiagram._getParts(["cross_diag", "roundcorner_bot_left", "roundcorner_bot_right", "roundcorner_top_left", "roundcorner_top_right", "line", "line_vertical", "tee_left", "tee_right"], opts);

		var firstTD = this.items[0].toTextDiagram(opts);
		var secondTD = this.items[1].toTextDiagram(opts);
		var maxWidth = Math.max(3, TextDiagram._maxWidth(firstTD, secondTD));
		var leftLines = [];
		var rightLines = [];
		var separator = [];
		var [leftGap, rightGap] = TextDiagram._gaps(maxWidth, firstTD.width, undefined, opts);
		var diagramTD = firstTD.expand(leftGap, rightGap, 0, 0, opts);
		for(var i = 0; i < diagramTD.entry; i++) {
			leftLines.push("  ");
		}
		leftLines.push(corner_top_left + line);
		for(i = 0; i < (diagramTD.height - diagramTD.entry - 1); i++) {
			leftLines.push(line_vertical + " ");
		}
		leftLines.push(corner_bot_left + line);
		for(i = 0; i < diagramTD.exit; i++) {
			rightLines.push("  ");
		}
		rightLines.push(line + corner_top_right);
		for(i = 0; i < (diagramTD.height - diagramTD.exit - 1); i++) {
			rightLines.push(" " + line_vertical);
		}
		rightLines.push(line + corner_bot_right);

		var [leftSepWidth, rightSepWidth] = TextDiagram._gaps(maxWidth, 3, "center");
		separator.push((line.repeat(leftSepWidth)) + corner_top_right + " " + corner_top_left + (line.repeat(rightSepWidth)));
		separator.push((" ".repeat(leftSepWidth)) + " " + cross_diag + " " + (" ".repeat(rightSepWidth)));
		separator.push((line.repeat(leftSepWidth)) + corner_bot_right + " " + corner_bot_left + (line.repeat(rightSepWidth)));
		leftLines.push("  ");
		rightLines.push("  ");

		[leftGap, rightGap] = TextDiagram._gaps(maxWidth, secondTD.width, undefined, opts);
		secondTD = secondTD.expand(leftGap, rightGap, 0, 0, opts);
		diagramTD = diagramTD.appendBelow(secondTD, separator, true, true, opts);
		leftLines.push(corner_top_left + line);
		for(i = 0; i < secondTD.entry; i++) {
			leftLines.push(line_vertical + " ");
		}
		leftLines.push(corner_bot_left + line);
		rightLines.push(line + corner_top_right);
		for(i = 0; i < secondTD.exit; i++) {
			rightLines.push(" " + line_vertical);
		}
		rightLines.push(line + corner_bot_right);

		diagramTD = diagramTD.alter({entry:firstTD.height + Math.trunc(separator.length / 2), exit:firstTD.height + Math.trunc(separator.length / 2)});
		var leftTD = new TextDiagram(firstTD.height + Math.trunc(separator.length / 2), firstTD.height + Math.trunc(separator.length / 2), leftLines);
		var rightTD = new TextDiagram(firstTD.height + Math.trunc(separator.length / 2), firstTD.height + Math.trunc(separator.length / 2), rightLines);
		diagramTD = leftTD.appendRight(diagramTD, "").appendRight(rightTD, "");
		diagramTD = new TextDiagram(1, 1, [corner_top_left, tee_left, corner_bot_left]).appendRight(diagramTD, "").appendRight(new TextDiagram(1, 1, [corner_top_right, tee_right, corner_bot_right]), "");
		return diagramTD;
	}
}
funcs.AlternatingSequence = (...args)=>new AlternatingSequence(...args);


export class Choice extends DiagramMultiContainer {
	constructor(normal, ...args) {
		const [items, style] = splitContainerArgs(args);
		super(items);
		if(typeof normal !== "number" || normal !== Math.floor(normal)) {
			throw new TypeError("The first argument of Choice() must be an integer.");
		} else if(normal < 0 || normal >= items.length) {
			throw new RangeError("The first argument of Choice() must be an index for one of the items.");
		}
		this.normal = normal;
		this.style = style;
	}
	toTextDiagram(options) {
		const opts = resolveOptions(options);
		var [cross, line, line_vertical, roundcorner_bot_left, roundcorner_bot_right, roundcorner_top_left, roundcorner_top_right] = TextDiagram._getParts(["cross", "line", "line_vertical", "roundcorner_bot_left", "roundcorner_bot_right", "roundcorner_top_left", "roundcorner_top_right"], opts);
		// Format all the child items, so we can know the maximum width.
		var itemTDs = [];
		for(const item of this.items) {
			itemTDs.push(item.toTextDiagram(opts).expand(1, 1, 0, 0, opts));
		}
		var max_item_width = max(itemTDs, itemTD => itemTD.width);
		var separatorTD = new TextDiagram(0, 0, [line_vertical + " ".repeat(max_item_width) + line_vertical]);
		var diagramTD = new TextDiagram(0, 0, []);
		// Format the choice collection.
		for(var [itemNum, itemTD] of enumerate(itemTDs)) {
			var [leftPad, rightPad] = TextDiagram._gaps(max_item_width, itemTD.width, undefined, opts);
			itemTD = itemTD.expand(leftPad, rightPad, 0, 0, opts);
			var hasSeparator = true;
			var leftLines = [];
			var rightLines = [];
			for(var i = 0; i < itemTD.height; i++) {
				leftLines.push(line_vertical);
				rightLines.push(line_vertical);
			}
			var moveEntry = false;
			var moveExit = false;
			if(itemNum <= this.normal) {
				// Item above the line: round off the entry/exit lines upwards.
				leftLines[itemTD.entry] = roundcorner_top_left;
				rightLines[itemTD.exit] = roundcorner_top_right;
				if(itemNum == 0) {
					// First item and above the line: also remove ascenders above the item's entry and exit, suppress the separator above it.
					hasSeparator = false;
					for(i = 0; i < itemTD.entry; i++) {
						leftLines[i] = " ";
					}
					for(i = 0; i < itemTD.exit; i++) {
						rightLines[i] = " ";
					}
				}
			}
			if(itemNum >= this.normal) {
				// Item below the line: round off the entry/exit lines downwards.
				leftLines[itemTD.entry] = roundcorner_bot_left;
				rightLines[itemTD.exit] = roundcorner_bot_right;
				if(itemNum == 0) {
					// First item and below the line: also suppress the separator above it.
					hasSeparator = false;
				}
				if(itemNum == (this.items.length - 1)) {
					// Last item and below the line: also remove descenders below the item's entry and exit
					for(i = itemTD.entry + 1; i < itemTD.height; i++) {
						leftLines[i] = " ";
					}
					for(i = itemTD.exit + 1; i < itemTD.height; i++) {
						rightLines[i] = " ";
					}
				}
			}
			if(itemNum == this.normal) {
				// Item on the line: entry/exit are horizontal, and sets the outer entry/exit.
				leftLines[itemTD.entry] = cross;
				rightLines[itemTD.exit] = cross;
				moveEntry = true;
				moveExit = true;
				if(itemNum == 0 && itemNum == (this.items.length - 1)) {
					// Only item and on the line: set entry/exit for straight through.
					leftLines[itemTD.entry] = line;
					rightLines[itemTD.exit] = line;
				} else if(itemNum == 0) {
					// First item and on the line: set entry/exit for no ascenders.
					leftLines[itemTD.entry] = roundcorner_top_right;
					rightLines[itemTD.exit] = roundcorner_top_left;
				} else if(itemNum == (this.items.length - 1)) {
					// Last item and on the line: set entry/exit for no descenders.
					leftLines[itemTD.entry] = roundcorner_bot_right;
					rightLines[itemTD.exit] = roundcorner_bot_left;
				}
			}
			var leftJointTD = new TextDiagram(itemTD.entry, itemTD.entry, leftLines);
			var rightJointTD = new TextDiagram(itemTD.exit, itemTD.exit, rightLines);
			itemTD = leftJointTD.appendRight(itemTD, "").appendRight(rightJointTD, "");
			if(hasSeparator) {
				diagramTD = diagramTD.appendBelow(separatorTD, [], false, false, opts);
			}
			diagramTD = diagramTD.appendBelow(itemTD, [], moveEntry, moveExit, opts);
		}
		return diagramTD;
	}
	get default() {
		return this.normal;
	}
	set default(val) {
		this.normal = val;
	}
}
funcs.Choice = (...args)=>new Choice(...args);


export class HorizontalChoice extends DiagramMultiContainer {
	constructor(...args) {
		const [items, style] = splitContainerArgs(args);
		super(items);
		if(items.length === 0) {
			throw new RangeError("HorizontalChoice() must have at least one child.");
		}
		if(items.length === 1) {
			return new Sequence(items[0], {style});
		}
		this.style = style;
	}
	toTextDiagram(options) {
		const opts = resolveOptions(options);
		var [line, line_vertical, roundcorner_bot_left, roundcorner_bot_right, roundcorner_top_left, roundcorner_top_right] = TextDiagram._getParts(["line", "line_vertical", "roundcorner_bot_left", "roundcorner_bot_right", "roundcorner_top_left", "roundcorner_top_right"], opts);

		// Format all the child items, so we can know the maximum entry, exit, and height.
		var itemTDs = [];
		for(const item of this.items) {
			itemTDs.push(item.toTextDiagram(opts));
		}
		// SOILToBaseline: rows between the skip-over-items line and the entry baseline.
		// If the rightmost item rises above the skip-over-items line, appendRight pads the top.
		var SOILToBaseline = max(itemTDs.slice(0, -1), itemTD => itemTD.entry);
		// baselineToSUIL: distance from lowest entry or exit after leftmost item to bottom, aka distance from entry to skip-under-items line, aka SUIL height.
		var baselineToSUIL = max(itemTDs.slice(1), itemTD => itemTD.height - Math.min(itemTD.entry, itemTD.exit) - 1);

		// The diagram starts with a line from its entry up to skip-over-items line
		var diagramTD = TextDiagram._fromRuns(SOILToBaseline + 1, SOILToBaseline + 1, 2, [
			[roundcorner_top_left + line, 1],
			[line_vertical + " ", SOILToBaseline],
			[roundcorner_bot_right + line, 1],
		]);
		for(const [itemNum, itemTD] of enumerate(itemTDs)) {
			if(itemNum > 0) {
				// All items except the leftmost start with a line from the skip-over-items line down to their entry,
				// with a joining-line across at the skip-under-items line
				// All such items except the rightmost also have a continuation of the skip-over-items line
				var lineToNextItem = itemNum == itemTDs.length - 1 ? " " : line;
				var entryTD = TextDiagram._fromRuns(diagramTD.exit, diagramTD.exit, 2, [
					[roundcorner_top_right + lineToNextItem, 1],
					[line_vertical + " ", SOILToBaseline],
					[roundcorner_bot_left + line, 1],
					["  ", baselineToSUIL],
					[line + line, 1],
				]);
				diagramTD = diagramTD.appendRight(entryTD, "");
			}
			var partTD = new TextDiagram(0, 0, []);
			if(itemNum < itemTDs.length - 1) {
				// All items except the rightmost start with a segment of the skip-over-items line at the top.
				// followed by enough blank lines to push their entry down to the previous item's exit
				var soilGap = Math.max(0, SOILToBaseline - itemTD.entry);
				var SOILSegment = new TextDiagram(0, 0, [line.repeat(itemTD.width)]).expand(0, 0, 0, soilGap, opts);
				partTD = partTD.appendBelow(SOILSegment, [], false, false, opts);
			}
			partTD = partTD.appendBelow(itemTD, [], true, true, opts);
			if(itemNum > 0) {
				// All items except the leftmost end with enough blank lines to pad down to the skip-under-items
				// line, followed by a segment of the skip-under-items line
				var suilGap = Math.max(0, baselineToSUIL - (itemTD.height - itemTD.entry) + 1);
				var SUILSegment = new TextDiagram(0, 0, [line.repeat(itemTD.width)]).expand(0, 0, suilGap, 0, opts);
				partTD = partTD.appendBelow(SUILSegment, [], false, false, opts);
			}
			diagramTD = diagramTD.appendRight(partTD, "");
			if(itemNum < itemTDs.length - 1) {
				// All items except the rightmost have a line from their exit to the skip-under-items line,
				// with a joining-line across at the skip-over-items line.
				// The leftmost item's exit can sit at or below the skip-under-items line.
				var SUILLine = diagramTD.entry + baselineToSUIL + 1;
				// All such items except the leftmost also have a continuation of the skip-under-items line from the previous item
				var lineFromPrevItem = itemNum > 0 ? line : " ";
				var runs = [[line + line, 1]];
				if(diagramTD.exit < SUILLine) {
					runs.push(
						["  ", diagramTD.exit - 1],
						[line + roundcorner_top_right, 1],
						[" " + line_vertical, SUILLine - diagramTD.exit - 1],
						[lineFromPrevItem + roundcorner_bot_left, 1],
					);
				} else if(diagramTD.exit == SUILLine) {
					runs.push(
						["  ", diagramTD.exit - 1],
						[line + line, 1],
					);
				} else {
					runs.push(
						["  ", SUILLine - 1],
						[lineFromPrevItem + roundcorner_top_left, 1],
						[" " + line_vertical, diagramTD.exit - SUILLine - 1],
						[line + roundcorner_bot_right, 1],
					);
				}
				var exitTD = TextDiagram._fromRuns(diagramTD.exit, diagramTD.entry, 2, runs);
				diagramTD = diagramTD.appendRight(exitTD, "");
			} else {
				// The rightmost item has a line from the skip-under-items line and from its exit up to the diagram exit
				var lineFromExit = diagramTD.exit != diagramTD.entry ? " " : line;
				exitTD = TextDiagram._fromRuns(diagramTD.exit - diagramTD.entry, 0, 2, [
					[lineFromExit + roundcorner_top_left, 1],
					[" " + line_vertical, diagramTD.exit - diagramTD.entry - 1],
					[line + roundcorner_bot_right, diagramTD.exit != diagramTD.entry ? 1 : 0],
					[" " + line_vertical, baselineToSUIL - (diagramTD.exit - diagramTD.entry)],
					[line + roundcorner_bot_right, 1],
				]);
				diagramTD = diagramTD.appendRight(exitTD, "");
			}
		}
		return diagramTD;
	}
}
funcs.HorizontalChoice = (...args)=>new HorizontalChoice(...args);


export class MultipleChoice extends DiagramMultiContainer {
	constructor(normal, type, ...args) {
		const [items, style] = splitContainerArgs(args);
		super(items);
		if(typeof normal !== "number" || normal !== Math.floor(normal)) {
			throw new TypeError("The first argument of MultipleChoice() must be an integer.");
		} else if(normal < 0 || normal >= items.length) {
			throw new RangeError("The first argument of MultipleChoice() must be an index for one of the items.");
		}
		this.normal = normal;
		if(type != "any" && type != "all") {
			throw new SyntaxError("The second argument of MultipleChoice must be 'any' or 'all'.");
		}
		this.type = type;
		this.style = style;
	}
	toTextDiagram(options) {
		const opts = resolveOptions(options);
		var [multi_repeat] = TextDiagram._getParts(["multi_repeat"], opts);
		var anyAll = TextDiagram.rect(this.type == "any" ? "1+" : "all", false, opts);
		var diagramTD = Choice.prototype.toTextDiagram.call(this, opts);
		var repeatTD = TextDiagram.rect(multi_repeat, false, opts);
		diagramTD = anyAll.appendRight(diagramTD, "");
		diagramTD = diagramTD.appendRight(repeatTD, "");
		return diagramTD;
	}
	get default() {
		return this.normal;
	}
	set default(val) {
		this.normal = val;
	}
}
funcs.MultipleChoice = (...args)=>new MultipleChoice(...args);


export class Optional extends DiagramItem {
	constructor(item, skip, options) {
		if(options === undefined && isPlainObject(skip)) {
			options = skip;
			skip = undefined;
		}
		const style = parseContainerOptions(options);
		if(skip === undefined || skip === false)
			return new Choice(1, new Skip(), item, {style});
		else if(skip === "skip" || skip === true)
			return new Choice(0, new Skip(), item, {style});
		else
			throw new RangeError("Unknown value for Optional()'s 'skip' argument.");
	}
}
funcs.Optional = (...args)=>new Optional(...args);


export class OneOrMore extends DiagramItem {
	constructor(item, rep, options) {
		super();
		if(options === undefined && isPlainObject(rep)) {
			options = rep;
			rep = undefined;
		}
		const style = parseContainerOptions(options);
		rep = rep || (new Skip());
		this.item = wrapString(item);
		this.rep = wrapString(rep);
		this.style = style;
	}
	toTextDiagram(options) {
		const opts = resolveOptions(options);
		var [line, repeat_top_left, repeat_left, repeat_bot_left, repeat_top_right, repeat_right, repeat_bot_right] = TextDiagram._getParts(["line", "repeat_top_left", "repeat_left", "repeat_bot_left", "repeat_top_right", "repeat_right", "repeat_bot_right"], opts);
		// Format the item and then format the repeat and append it to the bottom, after a spacer.
		var itemTD = this.item.toTextDiagram(opts);
		var repeatTD = this.rep.toTextDiagram(opts);
		var itemAndRepeatTD = itemTD.appendBelow(repeatTD, [], false, false, opts);
		// Build the left side of the repeat line and append the combined item and repeat to its right.
		var leftLines = [];
		leftLines.push(repeat_top_left + line);
		for(var i = 0; i < ((itemTD.height - itemTD.entry) + repeatTD.entry - 1); i++) {
			leftLines.push(repeat_left + " ");
		}
		leftLines.push(repeat_bot_left + line);
		var leftTD = new TextDiagram(0, 0, leftLines);
		leftTD = leftTD.appendRight(itemAndRepeatTD, "");
		// Build the right side of the repeat line and append it to the combined left side, item, and repeat's right.
		var rightLines = [];
		rightLines.push(line + repeat_top_right);
		for(i = 0; i < ((itemTD.height - itemTD.exit) + repeatTD.exit - 1); i++) {
			rightLines.push(" " + repeat_right);
		}
		rightLines.push(line + repeat_bot_right);
		var rightTD = new TextDiagram(0, 0, rightLines);
		var diagramTD = leftTD.appendRight(rightTD, "");
		return diagramTD;
	}
	walk(cb) {
		cb(this);
		this.item.walk(cb);
		this.rep.walk(cb);
	}
}
funcs.OneOrMore = (...args)=>new OneOrMore(...args);


export class ZeroOrMore extends DiagramItem {
	constructor(item, rep, skip, options) {
		if(options === undefined && skip === undefined && isPlainObject(rep)) {
			options = rep;
			rep = undefined;
		} else if(options === undefined && isPlainObject(skip)) {
			options = skip;
			skip = undefined;
		}
		return new Optional(new OneOrMore(item, rep, {}), skip, options);
	}
}
funcs.ZeroOrMore = (...args)=>new ZeroOrMore(...args);


export class Group extends DiagramItem {
	constructor(item, label, options) {
		super();
		if(options === undefined && isPlainObject(label)) {
			options = label;
			label = undefined;
		}
		const style = parseContainerOptions(options);
		this.item = wrapString(item);
		this.label =
			label instanceof DiagramItem
			  ? label
			: label
			  ? new Comment(label)
			  : undefined;
		this.style = style;
	}
	toTextDiagram(options) {
		const opts = resolveOptions(options);
		var diagramTD = TextDiagram.roundrect(this.item.toTextDiagram(opts), true, opts);
		if(this.label != undefined) {
			var labelTD = this.label.toTextDiagram(opts);
			if(labelTD.width < diagramTD.width) {
				var [leftGap, rightGap] = TextDiagram._gaps(diagramTD.width, labelTD.width, undefined, opts);
				labelTD = labelTD._padHorizontal(leftGap, rightGap);
			} else if(diagramTD.width < labelTD.width) {
				diagramTD = diagramTD.expandWidth(labelTD.width, opts);
			}
			diagramTD = labelTD.appendBelow(diagramTD, [], true, true, opts).expand(0, 0, 1, 0);
		}
		return diagramTD;
	}
	walk(cb) {
		cb(this);
		this.item.walk(cb);
		if(this.label) this.label.walk(cb);
	}
}
funcs.Group = (...args)=>new Group(...args);


export class Start extends DiagramItem {
	constructor({type="simple", label, style}={}) {
		if(type !== "simple" && type !== "complex") {
			throw new RangeError(`Start type must be 'simple' or 'complex', got '${type}'.`);
		}
		super();
		this.type = type;
		if(label) {
			this.label = ""+label;
		}
		this.style = validateStyle(style);
	}
	toTextDiagram(options) {
		const opts = resolveOptions(options);
		var [cross, line, tee_right] = TextDiagram._getParts(["cross", "line", "tee_right"], opts);
		var start = this.type === "simple" ? tee_right + cross + line : tee_right + line;
		var labelTD = new TextDiagram(0, 0, []);
		if(this.label != undefined) {
			var width = Math.max(start.length, this.label.length);
			labelTD = new TextDiagram(0, 0, [TextDiagram._padR(this.label, width, " ")]);
			start = TextDiagram._padR(start, width, line);
		}
		var startTD = new TextDiagram(0, 0, [start]);
		return labelTD.appendBelow(startTD, [], true, true, opts);
	}
}
funcs.Start = (...args)=>new Start(...args);


export class End extends DiagramItem {
	constructor({type="simple", style}={}) {
		if(type !== "simple" && type !== "complex") {
			throw new RangeError(`End type must be 'simple' or 'complex', got '${type}'.`);
		}
		super();
		this.type = type;
		this.style = validateStyle(style);
	}
	toTextDiagram(options) {
		var [cross, line, tee_left] = TextDiagram._getParts(["cross", "line", "tee_left"], options);
		var end = this.type === "simple" ? line + cross + tee_left : line + tee_left;
		return new TextDiagram(0, 0, [end]);
	}
}
funcs.End = (...args)=>new End(...args);


export class Terminal extends DiagramItem {
	constructor(text, {href, title, cls="", style}={}) {
		super();
		this.text = ""+text;
		this.href = href;
		this.title = title != null ? String(title) : title;
		this.cls = cls;
		this.style = validateStyle(style);
	}
	toTextDiagram(options) {
		// Note: href, title, cls, and style are ignored for text diagrams.
		return TextDiagram.roundrect(this.text, false, options);
	}
}
funcs.Terminal = (...args)=>new Terminal(...args);


export class NonTerminal extends DiagramItem {
	constructor(text, {href, title, cls="", style}={}) {
		super();
		this.text = ""+text;
		this.href = href;
		this.title = title != null ? String(title) : title;
		this.cls = cls;
		this.style = validateStyle(style);
	}
	toTextDiagram(options) {
		// Note: href, title, cls, and style are ignored for text diagrams.
		return TextDiagram.rect(this.text, false, options);
	}
}
funcs.NonTerminal = (...args)=>new NonTerminal(...args);


export class Comment extends DiagramItem {
	constructor(text, {href, title, cls="", style}={}) {
		super();
		this.text = ""+text;
		this.href = href;
		this.title = title != null ? String(title) : title;
		this.cls = cls;
		this.style = validateStyle(style);
	}
	toTextDiagram() {
		// Note: href, title, cls, and style are ignored for text diagrams.
		return new TextDiagram(0, 0, [this.text]);
	}
}
funcs.Comment = (...args)=>new Comment(...args);


export class Skip extends DiagramItem {
	toTextDiagram(options) {
		var [line] = TextDiagram._getParts(["line"], options);
		return new TextDiagram(0, 0, [line]);
	}
}
funcs.Skip = (...args)=>new Skip(...args);


const MAX_BLOCK_DIM = 10000;

function clampBlockDim(val) {
	const n = Number(val);
	return n > 0 ? Math.min(n, MAX_BLOCK_DIM) : 0;
}

export class Block extends DiagramItem {
	constructor({width=50, up=15, height=25, down=15, needsSpace=true, style}={}) {
		super();
		this.width = clampBlockDim(width);
		this.height = clampBlockDim(height);
		this.up = clampBlockDim(up);
		this.down = clampBlockDim(down);
		this.needsSpace = needsSpace;
		this.style = validateStyle(style);
	}
	toTextDiagram(options) {
		return TextDiagram.rect("", false, options);
	}
}
funcs.Block = (...args)=>new Block(...args);


// ---------------------------------------------------------------------------
// SVG measurement and layout
// ---------------------------------------------------------------------------

function nodeNeedsSpace(node) {
	if(node instanceof Block) return node.needsSpace;
	return node instanceof Sequence
		|| node instanceof Stack
		|| node instanceof MultipleChoice
		|| node instanceof OneOrMore
		|| node instanceof Group
		|| node instanceof Terminal
		|| node instanceof NonTerminal
		|| node instanceof Comment;
}

function addStyle(el, style, opts) {
	if(opts.ALLOW_STYLE && style) {
		SvgElement._rawStyle(style).addTo(el);
	}
}

function horizontalChoiceItemWidths(items, ar) {
	// The upper track's entry and lower track's exit each span 2*ar horizontally,
	// while the outer baseline tracks are only ar (plus ar after a tall last item),
	// so the first and flat last items must be at least ar wide to avoid backtracking.
	const last = items.length - 1;
	return items.map((item, i) => {
		const w = item.width + (item.needsSpace ? 20 : 0);
		return (i === 0 || (i === last && item.height <= 0)) ? Math.max(ar, w) : w;
	});
}

function measureNode(node, opts) {
	const ar = opts.AR;
	const vs = opts.VS;
	if(node instanceof Sequence) {
		const items = node.items.map(item => measureNode(item, opts));
		let up = 0, down = 0, height = 0, width = 0;
		for(const item of items) {
			width += item.width + (item.needsSpace ? 20 : 0);
			up = Math.max(up, item.up - height);
			height += item.height;
			down = Math.max(down - item.height, item.down);
		}
		if(items.length > 0) {
			if(items[0].needsSpace) width -= 10;
			if(items[items.length - 1].needsSpace) width -= 10;
		}
		return {node, width, height, up, down, needsSpace: true, items};
	}
	if(node instanceof Stack) {
		const items = node.items.map(item => measureNode(item, opts));
		let width = max(items, e => e.width + (e.needsSpace ? 20 : 0));
		if(items.length > 1) {
			width += ar * 2;
		}
		const up = items[0].up;
		const down = items[items.length - 1].down;
		let height = 0;
		const last = items.length - 1;
		for(let i = 0; i < items.length; i++) {
			const item = items[i];
			height += item.height;
			if(i > 0) {
				height += Math.max(ar * 2, item.up + vs);
			}
			if(i < last) {
				height += Math.max(ar * 2, item.down + vs);
			}
		}
		return {node, width, height, up, down, needsSpace: true, items};
	}
	if(node instanceof OptionalSequence) {
		const items = node.items.map(item => measureNode(item, opts));
		let width = 0;
		let up = 0;
		const height = sum(items, x => x.height);
		let down = items[0].down;
		let heightSoFar = 0;
		for(let i = 0; i < items.length; i++) {
			const item = items[i];
			up = Math.max(up, Math.max(ar * 2, item.up + vs) - heightSoFar);
			heightSoFar += item.height;
			if(i > 0) {
				down = Math.max(height + down, heightSoFar + Math.max(ar * 2, item.down + vs)) - height;
			}
			const itemWidth = (item.needsSpace ? 10 : 0) + item.width;
			if(i === 0) {
				width += ar + Math.max(itemWidth, ar);
			} else {
				width += ar * 2 + Math.max(itemWidth, ar) + ar;
			}
		}
		return {node, width, height, up, down, needsSpace: false, items};
	}
	if(node instanceof AlternatingSequence) {
		const first = measureNode(node.items[0], opts);
		const second = measureNode(node.items[1], opts);
		const arcX = 1 / Math.sqrt(2) * ar * 2;
		const arcY = (1 - 1 / Math.sqrt(2)) * ar * 2;
		const crossY = Math.max(ar, vs);
		const crossX = (crossY - arcY) + arcX;
		const firstOut = Math.max(ar + ar, crossY / 2 + ar + ar, crossY / 2 + vs + first.down);
		const up = firstOut + first.height + first.up;
		const secondIn = Math.max(ar + ar, crossY / 2 + ar + ar, crossY / 2 + vs + second.up);
		const down = secondIn + second.height + second.down;
		const firstWidth = 2 * (first.needsSpace ? 10 : 0) + first.width;
		const secondWidth = 2 * (second.needsSpace ? 10 : 0) + second.width;
		const width = 2 * ar + Math.max(firstWidth, crossX, secondWidth) + 2 * ar;
		return {node, width, height: 0, up, down, needsSpace: false, items: [first, second]};
	}
	if(node instanceof Choice) {
		const items = node.items.map(item => measureNode(item, opts));
		const normal = node.normal;
		const width = max(items, el => el.width) + ar * 4;
		const separators = Array.from({length: items.length - 1}, () => 0);
		let up = 0;
		for(let i = normal - 1; i >= 0; i--) {
			const arcs = i == normal - 1 ? ar * 2 : ar;
			const item = items[i];
			const lowerItem = items[i + 1];
			const entryDelta = lowerItem.up + vs + item.down + item.height;
			const exitDelta = lowerItem.height + lowerItem.up + vs + item.down;
			let separator = vs;
			if(exitDelta < arcs || entryDelta < arcs) {
				separator += Math.max(arcs - entryDelta, arcs - exitDelta);
			}
			separators[i] = separator;
			up += lowerItem.up + separator + item.down + item.height;
		}
		up += items[0].up;
		const height = items[normal].height;
		let down = 0;
		for(let i = normal + 1; i < items.length; i++) {
			const arcs = i == normal + 1 ? ar * 2 : ar;
			const item = items[i];
			const upperItem = items[i - 1];
			const entryDelta = upperItem.height + upperItem.down + vs + item.up;
			const exitDelta = upperItem.down + vs + item.up + item.height;
			let separator = vs;
			if(entryDelta < arcs || exitDelta < arcs) {
				separator += Math.max(arcs - entryDelta, arcs - exitDelta);
			}
			separators[i - 1] = separator;
			down += upperItem.down + separator + item.up + item.height;
		}
		down += items[items.length - 1].down;
		return {node, width, height, up, down, needsSpace: false, items, separators};
	}
	if(node instanceof HorizontalChoice) {
		const items = node.items.map(item => measureNode(item, opts));
		const allButLast = items.slice(0, -1);
		const middles = items.slice(1, -1);
		const first = items[0];
		const last = items[items.length - 1];
		const itemWidths = horizontalChoiceItemWidths(items, ar);
		let width = ar; // starting track
		width += ar * 2 * (items.length - 1); // inbetween tracks
		width += sum(itemWidths, w => w); // items
		width += (last.height > 0 ? ar : 0); // needs space to curve up
		width += ar; // ending track
		const upperTrack = Math.max(ar * 2, vs, max(allButLast, x => x.up) + vs);
		const up = Math.max(upperTrack, last.up);
		let lowerTrack = Math.max(
			ar * 2,
			vs,
			max(middles, x => x.height + Math.max(x.down + vs, ar * 2)),
			last.height + last.down + vs,
		);
		if(first.height < lowerTrack) {
			lowerTrack = Math.max(lowerTrack, first.height + ar * 2);
		}
		const down = Math.max(lowerTrack, first.height + first.down);
		return {node, width, height: 0, up, down, needsSpace: false, items, upperTrack, lowerTrack};
	}
	if(node instanceof MultipleChoice) {
		const items = node.items.map(item => measureNode(item, opts));
		const normal = node.normal;
		const innerWidth = max(items, x => x.width);
		const width = 30 + ar + innerWidth + ar + 20;
		let up = items[0].up;
		let down = items[items.length - 1].down;
		const height = items[normal].height;
		for(let i = 0; i < items.length; i++) {
			const item = items[i];
			const minimum = (i == normal - 1 || i == normal + 1) ? 10 + ar : ar;
			if(i < normal) {
				up += Math.max(minimum, item.height + item.down + vs + items[i + 1].up);
			} else if(i > normal) {
				down += Math.max(minimum, item.up + vs + items[i - 1].down + items[i - 1].height);
			}
		}
		down -= items[normal].height; // already counted in height
		return {node, width, height, up, down, needsSpace: true, items, innerWidth};
	}
	if(node instanceof OneOrMore) {
		const item = measureNode(node.item, opts);
		const rep = measureNode(node.rep, opts);
		const width = Math.max(item.width, rep.width) + ar * 2;
		const down = Math.max(ar * 2, item.down + vs + rep.up + rep.height + rep.down);
		return {node, width, height: item.height, up: item.up, down, needsSpace: true, item, rep};
	}
	if(node instanceof Group) {
		const item = measureNode(node.item, opts);
		const label = node.label ? measureNode(node.label, opts) : undefined;
		const width = Math.max(item.width + (item.needsSpace ? 20 : 0), label ? label.width : 0, ar * 2);
		const boxUp = Math.max(item.up + vs, ar);
		const up = label ? boxUp + label.up + label.height + label.down : boxUp;
		const down = Math.max(item.down + vs, ar);
		return {node, width, height: item.height, up, down, needsSpace: true, item, label, boxUp};
	}
	if(node instanceof Start) {
		const width = node.label ? Math.max(20, node.label.length * opts.CHAR_WIDTH + 10) : 20;
		return {node, width, height: 0, up: 10, down: 10, needsSpace: false};
	}
	if(node instanceof End) {
		return {node, width: 20, height: 0, up: 10, down: 10, needsSpace: false};
	}
	if(node instanceof Terminal || node instanceof NonTerminal) {
		const width = node.text.length * opts.CHAR_WIDTH + 20;
		return {node, width, height: 0, up: 11, down: 11, needsSpace: true};
	}
	if(node instanceof Comment) {
		const width = node.text.length * opts.COMMENT_CHAR_WIDTH + 10;
		return {node, width, height: 0, up: 8, down: 8, needsSpace: true};
	}
	if(node instanceof Skip) {
		return {node, width: 0, height: 0, up: 0, down: 0, needsSpace: false};
	}
	if(node instanceof Block) {
		return {
			node,
			width: clampBlockDim(node.width),
			height: clampBlockDim(node.height),
			up: clampBlockDim(node.up),
			down: clampBlockDim(node.down),
			needsSpace: node.needsSpace,
		};
	}
	throw new TypeError(`Unknown diagram item: ${node}`);
}

function layoutNode(m, x, y, width, opts) {
	const node = m.node;
	const ar = opts.AR;
	const vs = opts.VS;
	if(node instanceof Sequence) {
		const el = new SvgElement('g', {class: 'sequence'});
		addDebug(el, "sequence", m, opts);
		const gaps = determineGaps(width, m.width, opts);
		new Path(x, y, opts).h(gaps[0]).addTo(el);
		new Path(x + gaps[0] + m.width, y + m.height, opts).h(gaps[1]).addTo(el);
		x += gaps[0];
		for(let i = 0; i < m.items.length; i++) {
			const item = m.items[i];
			if(item.needsSpace && i > 0) {
				new Path(x, y, opts).h(10).addTo(el);
				x += 10;
			}
			layoutNode(item, x, y, item.width, opts).addTo(el);
			x += item.width;
			y += item.height;
			if(item.needsSpace && i < m.items.length - 1) {
				new Path(x, y, opts).h(10).addTo(el);
				x += 10;
			}
		}
		addStyle(el, node.style, opts);
		return el;
	}
	if(node instanceof Stack) {
		const el = new SvgElement('g', {class: 'stack'});
		addDebug(el, "stack", m, opts);
		const gaps = determineGaps(width, m.width, opts);
		new Path(x, y, opts).h(gaps[0]).addTo(el);
		x += gaps[0];
		const xInitial = x;
		if(m.items.length > 1) {
			new Path(x, y, opts).h(ar).addTo(el);
			x += ar;
		}
		for(let i = 0; i < m.items.length; i++) {
			const item = m.items[i];
			const innerWidth = m.width - (m.items.length > 1 ? ar * 2 : 0);
			layoutNode(item, x, y, innerWidth, opts).addTo(el);
			x += innerWidth;
			y += item.height;
			if(i !== m.items.length - 1) {
				new Path(x, y, opts)
					.arc('ne').down(Math.max(0, item.down + vs - ar * 2))
					.arc('es').left(innerWidth)
					.arc('nw').down(Math.max(0, m.items[i + 1].up + vs - ar * 2))
					.arc('ws').addTo(el);
				y += Math.max(item.down + vs, ar * 2) + Math.max(m.items[i + 1].up + vs, ar * 2);
				x = xInitial + ar;
			}
		}
		if(m.items.length > 1) {
			new Path(x, y, opts).h(ar).addTo(el);
			x += ar;
		}
		new Path(x, y, opts).h(gaps[1]).addTo(el);
		addStyle(el, node.style, opts);
		return el;
	}
	if(node instanceof OptionalSequence) {
		const el = new SvgElement('g', {class: 'optional-sequence'});
		addDebug(el, "optseq", m, opts);
		const gaps = determineGaps(width, m.width, opts);
		new Path(x, y, opts).right(gaps[0]).addTo(el);
		new Path(x + gaps[0] + m.width, y + m.height, opts).right(gaps[1]).addTo(el);
		x += gaps[0];
		const upperLineY = y - m.up;
		const last = m.items.length - 1;
		for(let i = 0; i < m.items.length; i++) {
			const item = m.items[i];
			const itemSpace = item.needsSpace ? 10 : 0;
			const itemWidth = item.width + itemSpace;
			if(i === 0) {
				new Path(x, y, opts)
					.arc('se')
					.up(y - upperLineY - ar * 2)
					.arc('wn')
					.right(itemWidth - ar)
					.arc('ne')
					.down(y + item.height - upperLineY - ar * 2)
					.arc('ws')
					.addTo(el);
				new Path(x, y, opts)
					.right(itemSpace + ar)
					.addTo(el);
				layoutNode(item, x + itemSpace + ar, y, item.width, opts).addTo(el);
				x += itemWidth + ar;
				y += item.height;
			} else if(i < last) {
				new Path(x, upperLineY, opts)
					.right(ar * 2 + Math.max(itemWidth, ar) + ar)
					.arc('ne')
					.down(y - upperLineY + item.height - ar * 2)
					.arc('ws')
					.addTo(el);
				new Path(x, y, opts)
					.right(ar * 2)
					.addTo(el);
				layoutNode(item, x + ar * 2, y, item.width, opts).addTo(el);
				new Path(x + item.width + ar * 2, y + item.height, opts)
					.right(itemSpace + ar)
					.addTo(el);
				new Path(x, y, opts)
					.arc('ne')
					.down(item.height + Math.max(item.down + vs, ar * 2) - ar * 2)
					.arc('ws')
					.right(itemWidth - ar)
					.arc('se')
					.up(item.down + vs - ar * 2)
					.arc('wn')
					.addTo(el);
				x += ar * 2 + Math.max(itemWidth, ar) + ar;
				y += item.height;
			} else {
				new Path(x, y, opts)
					.right(ar * 2)
					.addTo(el);
				layoutNode(item, x + ar * 2, y, item.width, opts).addTo(el);
				new Path(x + ar * 2 + item.width, y + item.height, opts)
					.right(itemSpace + ar)
					.addTo(el);
				new Path(x, y, opts)
					.arc('ne')
					.down(item.height + Math.max(item.down + vs, ar * 2) - ar * 2)
					.arc('ws')
					.right(itemWidth - ar)
					.arc('se')
					.up(item.down + vs - ar * 2)
					.arc('wn')
					.addTo(el);
			}
		}
		addStyle(el, node.style, opts);
		return el;
	}
	if(node instanceof AlternatingSequence) {
		const el = new SvgElement('g', {class: 'alternating-sequence'});
		addDebug(el, "altseq", m, opts);
		const gaps = determineGaps(width, m.width, opts);
		new Path(x, y, opts).right(gaps[0]).addTo(el);
		x += gaps[0];
		new Path(x + m.width, y, opts).right(gaps[1]).addTo(el);
		const [first, second] = m.items;

		const firstIn = m.up - first.up;
		const firstOut = m.up - first.up - first.height;
		new Path(x, y, opts).arc('se').up(firstIn - 2 * ar).arc('wn').addTo(el);
		layoutNode(first, x + 2 * ar, y - firstIn, m.width - 4 * ar, opts).addTo(el);
		new Path(x + m.width - 2 * ar, y - firstOut, opts).arc('ne').down(firstOut - 2 * ar).arc('ws').addTo(el);

		const secondIn = m.down - second.down - second.height;
		const secondOut = m.down - second.down;
		new Path(x, y, opts).arc('ne').down(secondIn - 2 * ar).arc('ws').addTo(el);
		layoutNode(second, x + 2 * ar, y + secondIn, m.width - 4 * ar, opts).addTo(el);
		new Path(x + m.width - 2 * ar, y + secondOut, opts).arc('se').up(secondOut - 2 * ar).arc('wn').addTo(el);

		const arcX = 1 / Math.sqrt(2) * ar * 2;
		const arcY = (1 - 1 / Math.sqrt(2)) * ar * 2;
		const crossY = Math.max(ar, vs);
		const crossX = (crossY - arcY) + arcX;
		const crossBar = (m.width - 4 * ar - crossX) / 2;
		new Path(x + ar, y - crossY / 2 - ar, opts).arc('ws').right(crossBar)
			.arc_8('n', 'cw').l(crossX - arcX, crossY - arcY).arc_8('sw', 'ccw')
			.right(crossBar).arc('ne').addTo(el);
		new Path(x + ar, y + crossY / 2 + ar, opts).arc('wn').right(crossBar)
			.arc_8('s', 'ccw').l(crossX - arcX, -(crossY - arcY)).arc_8('nw', 'cw')
			.right(crossBar).arc('se').addTo(el);
		addStyle(el, node.style, opts);
		return el;
	}
	if(node instanceof Choice) {
		const el = new SvgElement('g', {class: 'choice'});
		addDebug(el, "choice", m, opts);
		const gaps = determineGaps(width, m.width, opts);
		new Path(x, y, opts).h(gaps[0]).addTo(el);
		new Path(x + gaps[0] + m.width, y + m.height, opts).h(gaps[1]).addTo(el);
		x += gaps[0];
		const last = m.items.length - 1;
		const innerWidth = m.width - ar * 4;

		let distanceFromY = 0;
		for(let i = node.normal - 1; i >= 0; i--) {
			const item = m.items[i];
			const lowerItem = m.items[i + 1];
			distanceFromY += lowerItem.up + m.separators[i] + item.down + item.height;
			new Path(x, y, opts)
				.arc('se')
				.up(distanceFromY - ar * 2)
				.arc('wn').addTo(el);
			layoutNode(item, x + ar * 2, y - distanceFromY, innerWidth, opts).addTo(el);
			new Path(x + ar * 2 + innerWidth, y - distanceFromY + item.height, opts)
				.arc('ne')
				.down(distanceFromY - item.height + m.height - ar * 2)
				.arc('ws').addTo(el);
		}

		new Path(x, y, opts).right(ar * 2).addTo(el);
		layoutNode(m.items[node.normal], x + ar * 2, y, innerWidth, opts).addTo(el);
		new Path(x + ar * 2 + innerWidth, y + m.height, opts).right(ar * 2).addTo(el);

		distanceFromY = 0;
		for(let i = node.normal + 1; i <= last; i++) {
			const item = m.items[i];
			const upperItem = m.items[i - 1];
			distanceFromY += upperItem.height + upperItem.down + m.separators[i - 1] + item.up;
			new Path(x, y, opts)
				.arc('ne')
				.down(distanceFromY - ar * 2)
				.arc('ws').addTo(el);
			layoutNode(item, x + ar * 2, y + distanceFromY, innerWidth, opts).addTo(el);
			new Path(x + ar * 2 + innerWidth, y + distanceFromY + item.height, opts)
				.arc('se')
				.up(distanceFromY - ar * 2 + item.height - m.height)
				.arc('wn').addTo(el);
		}
		addStyle(el, node.style, opts);
		return el;
	}
	if(node instanceof HorizontalChoice) {
		const el = new SvgElement('g', {class: 'horizontal-choice'});
		addDebug(el, "horizontalchoice", m, opts);
		const gaps = determineGaps(width, m.width, opts);
		new Path(x, y, opts).h(gaps[0]).addTo(el);
		new Path(x + gaps[0] + m.width, y + m.height, opts).h(gaps[1]).addTo(el);
		x += gaps[0];
		const last = m.items[m.items.length - 1];
		const itemWidths = horizontalChoiceItemWidths(m.items, ar);

		const upperSpan = sum(itemWidths.slice(0, -1), w => w)
			+ (m.items.length - 2) * ar * 2
			- ar;
		new Path(x, y, opts)
			.arc('se')
			.v(-(m.upperTrack - ar * 2))
			.arc('wn')
			.h(upperSpan)
			.addTo(el);

		const lowerSpan = sum(itemWidths.slice(1), w => w)
			+ (m.items.length - 2) * ar * 2
			+ (last.height > 0 ? ar : 0)
			- ar;
		const lowerStart = x + ar + itemWidths[0] + ar * 2;
		new Path(lowerStart, y + m.lowerTrack, opts)
			.h(lowerSpan)
			.arc('se')
			.v(-(m.lowerTrack - ar * 2))
			.arc('wn')
			.addTo(el);

		for(const [i, item] of enumerate(m.items)) {
			if(i === 0) {
				new Path(x, y, opts).h(ar).addTo(el);
				x += ar;
			} else {
				new Path(x, y - m.upperTrack, opts)
					.arc('ne')
					.v(m.upperTrack - ar * 2)
					.arc('ws')
					.addTo(el);
				x += ar * 2;
			}
			const itemWidth = itemWidths[i];
			layoutNode(item, x, y, itemWidth, opts).addTo(el);
			x += itemWidth;
			if(i === m.items.length - 1) {
				if(item.height === 0) {
					new Path(x, y, opts).h(ar).addTo(el);
				} else {
					new Path(x, y + item.height, opts).arc('se').addTo(el);
				}
			} else if(i === 0 && item.height >= m.lowerTrack) {
				if(item.height === m.lowerTrack) {
					new Path(x, y + item.height, opts).h(ar * 2).addTo(el);
				} else if(item.height - m.lowerTrack >= ar * 2) {
					new Path(x, y + item.height, opts)
						.arc('se')
						.v(m.lowerTrack - item.height + ar * 2)
						.arc('wn')
						.addTo(el);
				} else {
					new Path(x, y + item.height, opts)
						.l(ar * 2, m.lowerTrack - item.height)
						.addTo(el);
				}
			} else {
				new Path(x, y + item.height, opts)
					.arc('ne')
					.v(m.lowerTrack - item.height - ar * 2)
					.arc('ws')
					.addTo(el);
			}
		}
		addStyle(el, node.style, opts);
		return el;
	}
	if(node instanceof MultipleChoice) {
		const el = new SvgElement('g', {class: 'multiple-choice'});
		addDebug(el, "multiplechoice", m, opts);
		const gaps = determineGaps(width, m.width, opts);
		new Path(x, y, opts).right(gaps[0]).addTo(el);
		new Path(x + gaps[0] + m.width, y + m.height, opts).right(gaps[1]).addTo(el);
		x += gaps[0];
		const normal = m.items[node.normal];

		let distanceFromY;
		for(let i = node.normal - 1; i >= 0; i--) {
			const item = m.items[i];
			if(i == node.normal - 1) {
				distanceFromY = Math.max(10 + ar, normal.up + vs + item.down + item.height);
			}
			new Path(x + 30, y, opts)
				.up(distanceFromY - ar)
				.arc('wn').addTo(el);
			layoutNode(item, x + 30 + ar, y - distanceFromY, m.innerWidth, opts).addTo(el);
			new Path(x + 30 + ar + m.innerWidth, y - distanceFromY + item.height, opts)
				.arc('ne')
				.down(distanceFromY - item.height + m.height - ar - 10)
				.addTo(el);
			if(i !== 0) {
				distanceFromY += Math.max(ar, item.up + vs + m.items[i - 1].down + m.items[i - 1].height);
			}
		}

		new Path(x + 30, y, opts).right(ar).addTo(el);
		layoutNode(normal, x + 30 + ar, y, m.innerWidth, opts).addTo(el);
		new Path(x + 30 + ar + m.innerWidth, y + m.height, opts).right(ar).addTo(el);

		for(let i = node.normal + 1; i < m.items.length; i++) {
			const item = m.items[i];
			if(i == node.normal + 1) {
				distanceFromY = Math.max(10 + ar, normal.height + normal.down + vs + item.up);
			}
			new Path(x + 30, y, opts)
				.down(distanceFromY - ar)
				.arc('ws')
				.addTo(el);
			layoutNode(item, x + 30 + ar, y + distanceFromY, m.innerWidth, opts).addTo(el);
			new Path(x + 30 + ar + m.innerWidth, y + distanceFromY + item.height, opts)
				.arc('se')
				.up(distanceFromY - ar + item.height - normal.height - 10)
				.addTo(el);
			if(i != m.items.length - 1) {
				distanceFromY += Math.max(ar, item.height + item.down + vs + m.items[i + 1].up);
			}
		}
		const text = new SvgElement('g', {"class": "diagram-text"}).addTo(el);
		new SvgElement('title', {}, node.type == "any" ? "take one or more branches, once each, in any order" : "take all branches, once each, in any order").addTo(text);
		new SvgElement('path', {
			"d": "M " + (x + 30) + " " + (y - 10) + " h -26 a 4 4 0 0 0 -4 4 v 12 a 4 4 0 0 0 4 4 h 26 z",
			"class": "diagram-text",
		}).addTo(text);
		new SvgElement('text', {
			"x": x + 15,
			"y": y + 4,
			"class": "diagram-text",
		}, node.type == "any" ? "1+" : "all").addTo(text);
		new SvgElement('path', {
			"d": "M " + (x + m.width - 20) + " " + (y - 10) + " h 16 a 4 4 0 0 1 4 4 v 12 a 4 4 0 0 1 -4 4 h -16 z",
			"class": "diagram-text",
		}).addTo(text);
		new SvgElement('path', {
			"d": "M " + (x + m.width - 13) + " " + (y - 2) + " a 4 4 0 1 0 6 -1 m 2.75 -1 h -4 v 4 m 0 -3 h 2",
			"style": "stroke-width: 1.75",
		}).addTo(text);
		addStyle(el, node.style, opts);
		return el;
	}
	if(node instanceof OneOrMore) {
		const el = new SvgElement('g', {class: 'one-or-more'});
		addDebug(el, "oneormore", m, opts);
		const gaps = determineGaps(width, m.width, opts);
		new Path(x, y, opts).h(gaps[0]).addTo(el);
		new Path(x + gaps[0] + m.width, y + m.height, opts).h(gaps[1]).addTo(el);
		x += gaps[0];

		new Path(x, y, opts).right(ar).addTo(el);
		layoutNode(m.item, x + ar, y, m.width - ar * 2, opts).addTo(el);
		new Path(x + m.width - ar, y + m.height, opts).right(ar).addTo(el);

		const distanceFromY = Math.max(ar * 2, m.item.height + m.item.down + vs + m.rep.up);
		new Path(x + ar, y, opts).arc('nw').down(distanceFromY - ar * 2).arc('ws').addTo(el);
		layoutNode(m.rep, x + ar, y + distanceFromY, m.width - ar * 2, opts).addTo(el);
		new Path(x + m.width - ar, y + distanceFromY + m.rep.height, opts).arc('se').up(distanceFromY - ar * 2 + m.rep.height - m.item.height).arc('en').addTo(el);
		addStyle(el, node.style, opts);
		return el;
	}
	if(node instanceof Group) {
		const el = new SvgElement('g', {class: 'group'});
		addDebug(el, "group", m, opts);
		const gaps = determineGaps(width, m.width, opts);
		new Path(x, y, opts).h(gaps[0]).addTo(el);
		new Path(x + gaps[0] + m.width, y + m.height, opts).h(gaps[1]).addTo(el);
		x += gaps[0];
		new SvgElement('rect', {
			x,
			y: y - m.boxUp,
			width: m.width,
			height: m.boxUp + m.height + m.down,
			rx: ar,
			ry: ar,
			'class': 'group-box',
		}).addTo(el);
		layoutNode(m.item, x, y, m.width, opts).addTo(el);
		if(m.label) {
			layoutNode(m.label, x, y - (m.boxUp + m.label.down + m.label.height), m.label.width, opts).addTo(el);
		}
		addStyle(el, node.style, opts);
		return el;
	}
	if(node instanceof Start) {
		const el = new SvgElement('g', {class: 'start'});
		addDebug(el, "start", m, opts);
		const path = new Path(x, y - 10, opts);
		if(node.type === "complex") {
			path.down(20).m(0, -10).right(m.width).addTo(el);
		} else {
			path.down(20).m(10, -20).down(20).m(-10, -10).right(m.width).addTo(el);
		}
		if(node.label) {
			new SvgElement('text', {x, y: y - 15, style: "text-anchor:start"}, node.label).addTo(el);
		}
		addStyle(el, node.style, opts);
		return el;
	}
	if(node instanceof End) {
		const el = new SvgElement('g', {class: 'end'});
		addDebug(el, "end", m, opts);
		const d = node.type === "complex"
			? 'M ' + x + ' ' + y + ' h 20 m 0 -10 v 20'
			: 'M ' + x + ' ' + y + ' h 20 m -10 -10 v 20 m 10 -20 v 20';
		new SvgElement('path', {d}).addTo(el);
		addStyle(el, node.style, opts);
		return el;
	}
	if(node instanceof Terminal) {
		const el = new SvgElement('g', {'class': node.cls ? `terminal ${node.cls}` : 'terminal'});
		addDebug(el, "terminal", m, opts);
		const gaps = determineGaps(width, m.width, opts);
		new Path(x, y, opts).h(gaps[0]).addTo(el);
		new Path(x + gaps[0] + m.width, y, opts).h(gaps[1]).addTo(el);
		x += gaps[0];
		new SvgElement('rect', {x, y: y - 11, width: m.width, height: m.up + m.down, rx: 10, ry: 10}).addTo(el);
		const text = new SvgElement('text', {x: x + m.width / 2, y: y + 4}, node.text);
		addLeafText(el, text, node.href, opts);
		if(node.title) new SvgElement('title', {}, String(node.title)).addTo(el);
		addStyle(el, node.style, opts);
		return el;
	}
	if(node instanceof NonTerminal) {
		const el = new SvgElement('g', {'class': node.cls ? `non-terminal ${node.cls}` : 'non-terminal'});
		addDebug(el, "nonterminal", m, opts);
		const gaps = determineGaps(width, m.width, opts);
		new Path(x, y, opts).h(gaps[0]).addTo(el);
		new Path(x + gaps[0] + m.width, y, opts).h(gaps[1]).addTo(el);
		x += gaps[0];
		new SvgElement('rect', {x, y: y - 11, width: m.width, height: m.up + m.down}).addTo(el);
		const text = new SvgElement('text', {x: x + m.width / 2, y: y + 4}, node.text);
		addLeafText(el, text, node.href, opts);
		if(node.title) new SvgElement('title', {}, String(node.title)).addTo(el);
		addStyle(el, node.style, opts);
		return el;
	}
	if(node instanceof Comment) {
		const el = new SvgElement('g', {'class': node.cls ? `comment ${node.cls}` : 'comment'});
		addDebug(el, "comment", m, opts);
		const gaps = determineGaps(width, m.width, opts);
		new Path(x, y, opts).h(gaps[0]).addTo(el);
		new Path(x + gaps[0] + m.width, y + m.height, opts).h(gaps[1]).addTo(el);
		x += gaps[0];
		const text = new SvgElement('text', {x: x + m.width / 2, y: y + 5, class: 'comment'}, node.text);
		addLeafText(el, text, node.href, opts);
		if(node.title) new SvgElement('title', {}, String(node.title)).addTo(el);
		addStyle(el, node.style, opts);
		return el;
	}
	if(node instanceof Skip) {
		const el = new SvgElement('g', {class: 'skip'});
		addDebug(el, "skip", m, opts);
		new Path(x, y, opts).right(width).addTo(el);
		return el;
	}
	if(node instanceof Block) {
		const el = new SvgElement('g', {class: 'block'});
		addDebug(el, "block", m, opts);
		const gaps = determineGaps(width, m.width, opts);
		new Path(x, y, opts).h(gaps[0]).addTo(el);
		new Path(x + gaps[0] + m.width, y, opts).h(gaps[1]).addTo(el);
		x += gaps[0];
		new SvgElement('rect', {x, y: y - m.up, width: m.width, height: m.up + m.height + m.down}).addTo(el);
		addStyle(el, node.style, opts);
		return el;
	}
	throw new TypeError(`Unknown diagram item: ${node}`);
}

function renderSvg(diagram, [paddingt, paddingr, paddingb, paddingl], opts) {
	const items = diagram.items.map(item => measureNode(item, opts));
	let up = 0, down = 0, height = 0, width = 0;
	for(const item of items) {
		width += item.width + (item.needsSpace ? 20 : 0);
		up = Math.max(up, item.up - height);
		height += item.height;
		down = Math.max(down - item.height, item.down);
	}
	paddingt = unnull(paddingt, 20);
	paddingr = unnull(paddingr, paddingt, 20);
	paddingb = unnull(paddingb, paddingt, 20);
	paddingl = unnull(paddingl, paddingr, 20);
	let x = paddingl;
	let y = paddingt + up;
	const g = new SvgElement('g', opts.STROKE_ODD_PIXEL_LENGTH ? {transform: 'translate(.5 .5)'} : {});
	for(const item of items) {
		if(item.needsSpace) {
			new Path(x, y, opts).h(10).addTo(g);
			x += 10;
		}
		layoutNode(item, x, y, item.width, opts).addTo(g);
		x += item.width;
		y += item.height;
		if(item.needsSpace) {
			new Path(x, y, opts).h(10).addTo(g);
			x += 10;
		}
	}
	const totalWidth = width + paddingl + paddingr;
	const totalHeight = up + height + down + paddingt + paddingb;
	const svg = new SvgElement('svg', {
		class: opts.DIAGRAM_CLASS,
		width: totalWidth,
		height: totalHeight,
		viewBox: "0 0 " + totalWidth + " " + totalHeight,
	});
	g.addTo(svg);
	addStyle(svg, diagram.style, opts);
	return svg;
}

const TEXT_NODE_LINES = 0;
const TEXT_NODE_FILL = 1;
const TEXT_NODE_COMPOSITE = 2;
const TEXT_EMPTY_NODE = { k: TEXT_NODE_LINES, lines: [] };

function composeTextNodes(children) {
	if(children.length === 0) return TEXT_EMPTY_NODE;
	if(children.length === 3 && children[0] === 0 && children[1] === 0) return children[2];
	return { k: TEXT_NODE_COMPOSITE, children };
}

export class TextDiagram {
	constructor(entry, exit, lines) {
		// entry: The entry line for this diagram-part.
		this.entry = entry;
		// exit: The exit line for this diagram-part.
		this.exit = exit;
		// height: The height of this diagram-part, in lines.
		this.height = lines.length;
		// width: The width of this diagram-part, in character cells.
		this.width = lines.length > 0 ? lines[0].length : 0;
		const copied = Array.from(lines);
		this._node = TEXT_EMPTY_NODE;
		// Populate _lines during validation so _dump() can display invalid inputs.
		this._lines = copied;
		if(entry > copied.length) {
			throw new Error("Entry is not within diagram vertically:\n" + this._dump(false));
		}
		if(exit > copied.length) {
			throw new Error("Exit is not within diagram vertically:\n" + this._dump(false));
		}
		for(var i=0; i < copied.length; i++) {
			if(copied[0].length != copied[i].length) {
				throw new Error("Diagram data is not rectangular:\n" + this._dump(false));
			}
		}
		this._node = (this.height > 0 && this.width > 0) ? { k: TEXT_NODE_LINES, lines: copied } : TEXT_EMPTY_NODE;
		this._lines = null;
	}
	static _fromNode(entry, exit, width, height, node) {
		const td = Object.create(this.prototype);
		td.entry = entry;
		td.exit = exit;
		td.height = height;
		td.width = height > 0 ? width : 0;
		td._node = (height > 0 && width > 0) ? node : TEXT_EMPTY_NODE;
		td._lines = null;
		if(entry > height) {
			throw new Error("Entry is not within diagram vertically:\n" + td._dump(false));
		}
		if(exit > height) {
			throw new Error("Exit is not within diagram vertically:\n" + td._dump(false));
		}
		return td;
	}
	static _fromRuns(entry, exit, width, runs) {
		const children = [];
		let y = 0;
		for(const [text, count] of runs) {
			if(count <= 0) continue;
			if(text.length !== width) {
				throw new Error(`Run width ${text.length} does not match expected width ${width}: '${text}'`);
			}
			if(!/^ *$/.test(text)) {
				children.push(0, y, { k: TEXT_NODE_FILL, unit: text, count: 1, height: count });
			}
			y += count;
		}
		return this._fromNode(entry, exit, width, y, composeTextNodes(children));
	}
	_asNode() {
		if(this._lines !== null) {
			return { k: TEXT_NODE_LINES, lines: Array.from(this._lines) };
		}
		return this._node;
	}
	get lines() {
		if(this._lines === null) {
			this._lines = this._renderLines();
			this._node = TEXT_EMPTY_NODE;
		}
		return this._lines;
	}
	set lines(value) {
		this._lines = value;
		this._node = TEXT_EMPTY_NODE;
	}
	_renderLines() {
		const height = this.height;
		if(height === 0) return [];
		const width = this.width;
		if(width === 0) return new Array(height).fill("");
		const node = this._node;
		if(node.k === TEXT_NODE_LINES && node.lines.length === height && node.lines[0].length === width) {
			return Array.from(node.lines);
		}
		// Every composite stores disjoint children as flat (x, y, node) triples in
		// left-to-right order per row, so an iterative pre-order walk emits spans
		// in strictly increasing x order.
		const rows = new Array(height);
		for(let r = 0; r < height; r++) rows[r] = [];
		const stack = [0, 0, node];
		while(stack.length > 0) {
			const cur = stack.pop();
			const oy = stack.pop();
			const ox = stack.pop();
			if(cur.k === TEXT_NODE_LINES) {
				const lines = cur.lines;
				for(let dy = 0; dy < lines.length; dy++) {
					const line = lines[dy];
					if(line.length > 0) rows[oy + dy].push(ox, line, 1);
				}
			} else if(cur.k === TEXT_NODE_FILL) {
				const { unit, count, height: fillHeight } = cur;
				for(let dy = 0; dy < fillHeight; dy++) {
					rows[oy + dy].push(ox, unit, count);
				}
			} else {
				const children = cur.children;
				for(let i = children.length - 3; i >= 0; i -= 3) {
					stack.push(ox + children[i], oy + children[i + 1], children[i + 2]);
				}
			}
		}
		let blank = null;
		const out = new Array(height);
		for(let r = 0; r < height; r++) {
			const spans = rows[r];
			if(spans.length === 0) {
				if(blank === null) blank = " ".repeat(width);
				out[r] = blank;
				continue;
			}
			const parts = [];
			let cursor = 0;
			for(let j = 0; j < spans.length; j += 3) {
				const x = spans[j];
				const text = spans[j + 1];
				const repeat = spans[j + 2];
				if(x > cursor) parts.push(" ".repeat(x - cursor));
				const chunk = repeat === 1 ? text : text.repeat(repeat);
				parts.push(chunk);
				cursor = x + chunk.length;
			}
			if(cursor < width) parts.push(" ".repeat(width - cursor));
			out[r] = parts.join("");
		}
		return out;
	}
	toString() {
		return this.lines.join("\n")+"\n";
	}
	alter({entry, exit, lines}={}) {
		/*
		Create and return a new TextDiagram based on this instance, with the specified changes.
		*/
		var newEntry = entry ?? this.entry;
		var newExit = exit ?? this.exit;
		if(lines != null) {
			return new this.constructor(newEntry, newExit, Array.from(lines));
		}
		return this.constructor._fromNode(newEntry, newExit, this.width, this.height, this._asNode());
	}
	appendBelow(item, linesBetween, moveEntry=false, moveExit=false, options) {
		/*
		Create and return a new TextDiagram by appending the specified lines below this instance's data,
		and then appending the specified TextDiagram below those lines, possibly setting the resulting
		TextDiagram's entry and or exit indices to those of the appended item.
		*/
		const opts = resolveOptions(options);
		var newWidth = Math.max(this.width, item.width);
		var item1 = this.width === newWidth ? this : this.expandWidth(newWidth, opts);
		var item2 = item.width === newWidth ? item : item.expandWidth(newWidth, opts);
		const children = [];
		if(item1.height > 0 && item1.width > 0) {
			children.push(0, 0, item1._asNode());
		}
		for(let i = 0; i < linesBetween.length; i++) {
			const between = linesBetween[i];
			if(between.length > newWidth) {
				TextDiagram._padR(between, newWidth, " ");
			}
			if(between.length > 0) {
				children.push(0, this.height + i, { k: TEXT_NODE_LINES, lines: [between] });
			}
		}
		const item2Top = this.height + linesBetween.length;
		if(item2.height > 0 && item2.width > 0) {
			children.push(0, item2Top, item2._asNode());
		}
		var newHeight = item2Top + item.height;
		var newEntry = moveEntry ? item2Top + item.entry : this.entry;
		var newExit = moveExit ? item2Top + item.exit : this.exit;
		return this.constructor._fromNode(newEntry, newExit, newWidth, newHeight, composeTextNodes(children));
	}
	appendRight(item, charsBetween) {
		/*
		Create and return a new TextDiagram by appending the specified TextDiagram to the right of this instance's data,
		aligning the left-hand exit and the right-hand entry points.  The charsBetween are inserted between the left-exit
		and right-entry, and equivalent spaces on all other lines.
		*/
		var joinLine = Math.max(this.exit, item.entry);
		var newHeight = Math.max(this.height - this.exit, item.height - item.entry) + joinLine;
		var leftTopAdd = joinLine - this.exit;
		var rightTopAdd = joinLine - item.entry;
		var sepLen = charsBetween.length;
		const children = [];
		if(this.height > 0 && this.width > 0) {
			children.push(0, leftTopAdd, this._asNode());
		}
		if(sepLen > 0 && joinLine >= 0 && joinLine < newHeight) {
			children.push(this.width, joinLine, { k: TEXT_NODE_LINES, lines: [charsBetween] });
		}
		if(item.height > 0 && item.width > 0) {
			children.push(this.width + sepLen, rightTopAdd, item._asNode());
		}
		var newEntry = this.entry + leftTopAdd;
		var newExit = item.exit + rightTopAdd;
		return this.constructor._fromNode(newEntry, newExit, this.width + sepLen + item.width, newHeight, composeTextNodes(children));
	}
	expandWidth(newWidth, options) {
		if(newWidth < this.width) {
			throw new Error(`Cannot expandWidth() to a smaller width (changing ${this.width} to ${newWidth})`);
		}
		if(newWidth == this.width) {
			return this.copy();
		}
		var [leftGap, rightGap] = TextDiagram._gaps(newWidth, this.width, undefined, options);
		return this.expand(leftGap, rightGap, 0, 0, options);
	}
	expandHeight(newHeight) {
		if(newHeight < this.height) {
			throw new Error(`Cannot expandHeight() to a smaller height (changing ${this.height} to ${newHeight})`);
		}
		if(newHeight == this.height) {
			return this.copy();
		}
		var [topGap] = TextDiagram._gaps(newHeight, this.height, "center");
		const children = (this.height > 0 && this.width > 0) ? [0, topGap, this._asNode()] : [];
		return this.constructor._fromNode(this.entry + topGap, this.exit + topGap, this.width, newHeight, composeTextNodes(children));
	}
	center(width, pad) {
		/*
		Create and return a new TextDiagram by centering the data of this instance within a new, equal or larger width.
		*/
		if(width < this.width) {
			throw new Error("Cannot center into smaller width");
		}
		if(width === this.width) {
			return this.copy();
		}
		var [leftGap, rightGap] = TextDiagram._gaps(width, this.width, "center");
		if(this.height === 0) {
			return this.constructor._fromNode(this.entry, this.exit, 0, 0, TEXT_EMPTY_NODE);
		}
		const leftWidth = leftGap * pad.length;
		const rightWidth = rightGap * pad.length;
		const children = [];
		if(leftWidth > 0 && pad !== " ") {
			children.push(0, 0, { k: TEXT_NODE_FILL, unit: pad, count: leftGap, height: this.height });
		}
		if(this.width > 0) {
			children.push(leftWidth, 0, this._asNode());
		}
		if(rightWidth > 0 && pad !== " ") {
			children.push(leftWidth + this.width, 0, { k: TEXT_NODE_FILL, unit: pad, count: rightGap, height: this.height });
		}
		return this.constructor._fromNode(this.entry, this.exit, leftWidth + this.width + rightWidth, this.height, composeTextNodes(children));
	}
	_padHorizontal(left, right) {
		if(this.height === 0) {
			return this.constructor._fromNode(this.entry, this.exit, 0, 0, TEXT_EMPTY_NODE);
		}
		const children = this.width > 0 ? [left, 0, this._asNode()] : [];
		return this.constructor._fromNode(this.entry, this.exit, left + this.width + right, this.height, composeTextNodes(children));
	}
	copy() {
		/*
		Create and return a new TextDiagram by copying this instance's data.
		*/
		return this.constructor._fromNode(this.entry, this.exit, this.width, this.height, this._asNode());
	}
	expand(left, right, top, bottom, options) {
		/*
		Create and return a new TextDiagram by expanding this instance's data by the specified amount in the specified directions.
		*/
		if(left < 0 || right < 0 || top < 0 || bottom < 0) {
			throw new Error("Expansion values cannot be negative");
		}
		if(left + right + top + bottom === 0) {
			return this.copy();
		}
		const newHeight = top + this.height + bottom;
		const newWidth = this.width + left + right;
		const children = [];
		const line = (left > 0 || right > 0) ? TextDiagram._getParts(["line"], options)[0] : " ";
		if(left > 0 && this.entry >= 0 && this.entry < this.height && line !== " ") {
			children.push(0, top + this.entry, { k: TEXT_NODE_FILL, unit: line, count: left, height: 1 });
		}
		if(this.height > 0 && this.width > 0) {
			children.push(left, top, this._asNode());
		}
		if(right > 0 && this.exit >= 0 && this.exit < this.height && line !== " ") {
			children.push(left + this.width, top + this.exit, { k: TEXT_NODE_FILL, unit: line, count: right, height: 1 });
		}
		return this.constructor._fromNode(this.entry + top, this.exit + top, newWidth, newHeight, composeTextNodes(children));
	}
	static rect(item, dashed=false, options) {
		/*
		Create and return a new TextDiagram for a rectangular box.
		*/
		return TextDiagram._rectish("rect", item, dashed, options);
	}
	static roundrect(item, dashed=false, options) {
		/*
		Create and return a new TextDiagram for a rectangular box with rounded corners.
		*/
		return TextDiagram._rectish("roundrect", item, dashed, options);
	}
	_dump(show=true) {
		/*
		Dump out the data of this instance for debugging, either displaying or returning it.
		DO NOT use this for actual work, only for debugging or in assertion output.
		*/
		var nl = "\n"  // f-strings can't contain \n until Python 3.12;
		var result = "height=" + this.height + " lines.length=" + this.lines.length;
		if(this.entry > this.lines.length) {
			result += "; entry outside diagram: entry=" + this.entry;
		}
		if(this.exit > this.lines.length) {
			result += "; exit outside diagram: exit=" + this.exit;
		}
		for(var y = 0; y < Math.max(this.lines.length, this.entry + 1, this.exit + 1); y++) {
			result = result + nl + "[" + ("00" + y).slice(-3) + "]";
			if(y < this.lines.length) {
				result += (" '" + this.lines[y] + "' len=" + this.lines[y].length);
			}
			if(y === this.entry && y === this.exit) {
				result += " <- entry, exit";
			} else if(y === this.entry) {
				result += " <- entry";
			} else if(y === this.exit) {
				result += " <- exit";
			}
		}
		if(show) {
			console.log(result);
		}
		return result;
	}
	static _encloseLines(lines, lefts, rights) {
		/*
		Join the lefts, lines, and rights arrays together, line-by-line, and return the result.
		*/
		if(lines.length != lefts.length) {
			throw new Error("All arguments must be the same length");
		}
		if(lines.length != rights.length) {
			throw new Error("All arguments must be the same length");
		}
		var newLines = [];
		for(var i = 0; i < lines.length; i++) {
			newLines.push(lefts[i] + lines[i] + rights[i]);
		}
		return newLines;
	}
	static _gaps(outerWidth, innerWidth, alignment, options) {
		/*
		Return the left and right pad spacing based on the alignment configuration setting.
		*/
		var diff = outerWidth - innerWidth;
		if(diff < 0) {
			throw new RangeError(`Larger innerWidth (${innerWidth}) than outerWidth (${outerWidth})`);
		}
		alignment = unnull(alignment, resolveOptions(options).INTERNAL_ALIGNMENT);
		if(alignment === "left") {
			return [0, diff];
		} else if(alignment === "right") {
			return [diff, 0];
		} else {
			var left = Math.trunc(diff / 2);
			var right = diff - left;
			return [left, right];
		}
	}
	static _getParts(partNames, options) {
		/*
		Return a list of text diagram drawing characters for the specified character names.
		*/
		const parts = resolveOptions(options).TEXT_PARTS;
		var result = [];
		for(const name of partNames) {
			if(parts[name] == undefined) {
				throw new Error("Text diagram part " + name + " not found.");
			}
			result.push(parts[name]);
		}
		return result;
	}
	static _maxWidth(...args) {
		/*
		Return the maximum width of all of the arguments.
		*/
		var maxWidth = 0;
		for(const arg of args) {
			if(arg instanceof TextDiagram) {
				var width = arg.width;
			} else if(arg instanceof Array) {
				width = arg.length > 0 ? max(arg, e => e.length) : 0;
			} else if(Number.isInteger(arg)) {
				width = String(arg).length;
			} else {
				width = arg.length;
			}
			maxWidth = width > maxWidth ? width : maxWidth;
		}
		return maxWidth;
	}
	static _padL(string, width, pad) {
		/*
		Pad the specified string on the left to the specified width with the specified pad string and return the result.
		*/
		var gap = width - string.length;
		if(gap < 0 || gap % pad.length != 0) {
			throw new Error("Gap " + gap + " must be a non-negative multiple of pad string '" + pad + "'");
		}
		return pad.repeat(Math.trunc(gap / pad.length)) + string;
	}
	static _padR(string, width, pad) {
		/*
		Pad the specified string on the right to the specified width with the specified pad string and return the result.
		*/
		var gap = width - string.length;
		if(gap < 0 || gap % pad.length != 0) {
			throw new Error("Gap " + gap + " must be a non-negative multiple of pad string '" + pad + "'");
		}
		return string + pad.repeat(Math.trunc(gap / pad.length));
	}
	static _rectish(rectType, data, dashed=false, options) {
		/*
		Create and return a new TextDiagram for a rectangular box surrounding the specified TextDiagram, using the
		specified set of drawing characters (i.e., "rect" or "roundrect"), and possibly using dashed lines.
		*/
		const opts = resolveOptions(options);
		var lineType = dashed ? "_dashed" : "";
		var [topLeft, ctrLeft, botLeft, topRight, ctrRight, botRight, topHoriz, botHoriz, line, cross] = TextDiagram._getParts([rectType + "_top_left", rectType + "_left" + lineType, rectType + "_bot_left", rectType + "_top_right", rectType + "_right" + lineType, rectType + "_bot_right", rectType + "_top" + lineType, rectType + "_bot" + lineType, "line", "cross"], opts);
		var leftMaxWidth = TextDiagram._maxWidth(topLeft, ctrLeft, botLeft);
		var rightMaxWidth = TextDiagram._maxWidth(topRight, ctrRight, botRight);
		var leftTop = TextDiagram._padR(topLeft, leftMaxWidth, topHoriz);
		var leftMid = TextDiagram._padR(ctrLeft, leftMaxWidth, " ");
		var leftBot = TextDiagram._padR(botLeft, leftMaxWidth, botHoriz);
		var rightTop = TextDiagram._padL(topRight, rightMaxWidth, topHoriz);
		var rightMid = TextDiagram._padL(ctrRight, rightMaxWidth, " ");
		var rightBot = TextDiagram._padL(botRight, rightMaxWidth, botHoriz);
		if(!(data instanceof TextDiagram)) {
			const innerWidth = data.length + 2;
			return new TextDiagram(1, 1, [
				" " + leftTop + topHoriz.repeat(innerWidth) + rightTop + " ",
				line + leftMid + " " + data + " " + rightMid + line,
				" " + leftBot + botHoriz.repeat(innerWidth) + rightBot + " ",
			]);
		}
		const innerWidth = data.width + 2;
		const newHeight = data.height + 2;
		const entry = data.entry + 1;
		const exit = data.exit + 1;
		const innerX = 1 + leftMaxWidth;
		const rightX = innerX + innerWidth;
		const children = [1, 0, { k: TEXT_NODE_LINES, lines: [leftTop] }];
		if(entry > 1) {
			children.push(1, 1, { k: TEXT_NODE_FILL, unit: leftMid, count: 1, height: entry - 1 });
		}
		children.push(0, entry, { k: TEXT_NODE_LINES, lines: [line + cross] });
		if(entry < newHeight - 1) {
			if(newHeight - 2 > entry) {
				children.push(1, entry + 1, { k: TEXT_NODE_FILL, unit: leftMid, count: 1, height: newHeight - 2 - entry });
			}
			children.push(1, newHeight - 1, { k: TEXT_NODE_LINES, lines: [leftBot] });
		}
		children.push(innerX, 0, { k: TEXT_NODE_FILL, unit: topHoriz, count: innerWidth, height: 1 });
		if(data.height > 0) {
			const inner = data.expand(1, 1, 0, 0, opts);
			children.push(innerX, 1, inner._asNode());
		}
		children.push(innerX, newHeight - 1, { k: TEXT_NODE_FILL, unit: botHoriz, count: innerWidth, height: 1 });
		children.push(rightX, 0, { k: TEXT_NODE_LINES, lines: [rightTop] });
		if(exit > 1) {
			children.push(rightX, 1, { k: TEXT_NODE_FILL, unit: rightMid, count: 1, height: exit - 1 });
		}
		children.push(rightX, exit, { k: TEXT_NODE_LINES, lines: [cross + line] });
		if(exit < newHeight - 1) {
			if(newHeight - 2 > exit) {
				children.push(rightX, exit + 1, { k: TEXT_NODE_FILL, unit: rightMid, count: 1, height: newHeight - 2 - exit });
			}
			children.push(rightX, newHeight - 1, { k: TEXT_NODE_LINES, lines: [rightBot] });
		}
		return TextDiagram._fromNode(entry, exit, rightX + rightMaxWidth + 1, newHeight, { k: TEXT_NODE_COMPOSITE, children });
	}
	static PARTS_UNICODE = PARTS_UNICODE;
	static PARTS_ASCII = PARTS_ASCII;

}

function unnull(...args) {
	// Return the first value that isn't undefined.
	// More correct than `v1 || v2 || v3` because falsey values will be returned.
	return args.reduce(function(sofar, x) { return sofar !== undefined ? sofar : x; });
}

function addDebug(el, type, m, opts) {
	if(opts.DEBUG) {
		el.attrs['data-updown'] = m.up + " " + m.height + " " + m.down;
		el.attrs['data-type'] = type;
	}
}

function determineGaps(outer, inner, options) {
	var diff = outer - inner;
	switch(resolveOptions(options).INTERNAL_ALIGNMENT) {
		case 'left': return [0, diff];
		case 'right': return [diff, 0];
		default: return [diff/2, diff/2];
	}
}

function wrapString(value) {
		return value instanceof DiagramItem ? value : new Terminal(""+value);
}

function sum(iter, func) {
	if(!func) func = function(x) { return x; };
	return iter.map(func).reduce(function(a,b){return a+b}, 0);
}

function max(iter, func=x=>x) {
	let result = -Infinity;
	for(const x of iter) {
		result = Math.max(result, func(x));
	}
	return result;
}

function SVG(name, attrs, text) {
	attrs = attrs || {};
	text = text || '';
	var el = document.createElementNS("http://www.w3.org/2000/svg",name);
	for(const attr of Object.keys(attrs)) {
		const val = sanitizeXmlText(attrs[attr]);
		if(attr === 'xlink:href')
			el.setAttributeNS("http://www.w3.org/1999/xlink", 'href', val);
		else
			el.setAttribute(attr, val);
	}
	el.textContent = sanitizeXmlText(text);
	return el;
}

function escapeAttr(val) {
	return sanitizeXmlText(val + '')
		.replaceAll('&', '&amp;')
		.replaceAll('<', '&lt;')
		.replaceAll('>', '&gt;')
		.replaceAll('"', '&quot;');
}

function escapeHtml(string) {
	return sanitizeXmlText(string)
		.replaceAll('&', '&amp;')
		.replaceAll('<', '&lt;')
		.replaceAll('>', '&gt;');
}

function escapeStyle(string) {
	// CSS-escape `]]>` and `</` so stylesheet text cannot close the CDATA section
	// (XML / HTML5 foreign content) or a `<style>` element (HTML raw-text parsers),
	// and replace XML 1.0-illegal characters with U+FFFD.
	return sanitizeXmlText(string)
		.replaceAll(']]>', ']]\\>')
		.replaceAll('</', '<\\/');
}

const HREF_BASE_A = "https://a.invalid/";
const HREF_BASE_B = "http://b.invalid/";

function isAllowedScheme(scheme, allowedSchemes) {
	if(scheme === 'http' || scheme === 'https') return true;
	if(typeof allowedSchemes === 'string') {
		throw new TypeError("ALLOWED_SCHEMES must be an iterable of scheme strings, not a string.");
	}
	for(const s of allowedSchemes) {
		if(String(s).toLowerCase() === scheme) return true;
	}
	return false;
}

function isAllowedHref(href, allowedSchemes) {
	let a, b;
	try {
		a = new URL(href, HREF_BASE_A);
		b = new URL(href, HREF_BASE_B);
	} catch {
		return false;
	}
	// If the parsed scheme does not depend on the base, href carries an explicit scheme.
	if(a.protocol === b.protocol) {
		return isAllowedScheme(a.protocol.slice(0, -1), allowedSchemes);
	}
	// Otherwise href is scheme-less; allow relative URLs/fragments, but reject
	// protocol-relative URLs (//host, ///host, /\host, etc.) that supply an authority.
	return a.origin === "https://a.invalid" && b.origin === "http://b.invalid";
}

// The /u flag matches by code point, so valid surrogate pairs stay intact
// while lone surrogates are replaced.
const XML_ILLEGAL_RE = /[\u0000-\u0008\u000B\u000C\u000E-\u001F\uD800-\uDFFF\uFFFE\uFFFF]/gu;

function sanitizeXmlText(val) {
	return String(val).replace(XML_ILLEGAL_RE, '\uFFFD');
}

function isAsciiWhitespace(code) {
	return code === 0x09 || code === 0x0A || code === 0x0C || code === 0x0D || code === 0x20;
}

function escapeUrl(val) {
	// Strip leading/trailing ASCII whitespace (WHATWG Infra, a subset of what
	// URL parsers already trim, so non-ASCII whitespace like NBSP cannot be
	// stripped to expose a scheme), then percent-encode XML 1.0-illegal
	// characters and remaining XML-normalized whitespace (tab, LF, CR; all of
	// U+0000..U+001F). ASCII spaces and existing percent-escapes stay intact;
	// XML attribute escaping (&, <, >, ") stays in escapeAttr().
	const str = String(val);
	let start = 0;
	let end = str.length;
	while(start < end && isAsciiWhitespace(str.charCodeAt(start))) start++;
	while(end > start && isAsciiWhitespace(str.charCodeAt(end - 1))) end--;
	let out = '';
	for(const ch of str.slice(start, end)) {
		const cp = ch.codePointAt(0);
		if(cp < 0x20) out += '%' + cp.toString(16).toUpperCase().padStart(2, '0');
		else if(cp >= 0xD800 && cp <= 0xDFFF) out += '%EF%BF%BD';
		else if(cp === 0xFFFE) out += '%EF%BF%BE';
		else if(cp === 0xFFFF) out += '%EF%BF%BF';
		else out += ch;
	}
	return out;
}

function addLeafText(el, text, href, opts) {
	if(href) {
		const rawHref = String(href);
		if(isAllowedHref(rawHref, opts.ALLOWED_SCHEMES)) {
			new SvgElement('a', {'xlink:href': escapeUrl(rawHref)}, [text]).addTo(el);
			return;
		}
		text.attrs['data-bad-url'] = sanitizeXmlText(rawHref);
	}
	text.addTo(el);
}

function* enumerate(iter) {
	var count = 0;
	for(const x of iter) {
		yield [count, x];
		count++;
	}
}
