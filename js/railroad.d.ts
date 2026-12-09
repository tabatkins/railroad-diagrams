export type Alignment = "center" | "left" | "right";
export type DiagramType = "simple" | "complex";
export type MultipleChoiceType = "any" | "all";
export type SkipOption = boolean | "skip";
export type DiagramNode = string | DiagramItem;
export type Syntax = "auto" | "dsl" | "kdl" | "bikeshed";
export type DetectedSyntax = "dsl" | "kdl";

export declare class RailroadOptions {
	DEBUG: boolean;
	VS: number;
	AR: number;
	DIAGRAM_CLASS: string;
	STROKE_ODD_PIXEL_LENGTH: boolean;
	INTERNAL_ALIGNMENT: Alignment;
	CHAR_WIDTH: number;
	COMMENT_CHAR_WIDTH: number;
	ESCAPE_HTML: boolean;
	TEXT_PARTS: Record<string, string>;
	constructor(options?: Partial<RailroadOptions>);
}

export interface LeafOptions {
	href?: string;
	title?: string;
	cls?: string;
}

export interface StartOptions {
	type?: DiagramType;
	label?: string;
}

export interface EndOptions {
	type?: DiagramType;
}

export interface BlockOptions {
	width?: number;
	up?: number;
	height?: number;
	down?: number;
	needsSpace?: boolean;
}

export interface TextDiagramAlterOptions {
	entry?: number;
	exit?: number;
	lines?: string[];
}

export declare const Options: RailroadOptions;
export declare const DEFAULT_STYLE: string;
export declare const defaultCSS: string;

export declare class SvgElement {
	tagName: string;
	attrs: Record<string, string | number>;
	children: string | (SvgElement | Path)[];
	constructor(
		tagName: string,
		attrs?: Record<string, string | number>,
		text?: string | (SvgElement | Path)[],
	);
	addTo(parent: SvgElement): this;
	addTo(parent: Element): SVGElement;
	toSVG(): SVGElement;
	toString(): string;
	toStandalone(style?: string): string;
}

export declare class DiagramItem {
	toTextDiagram(options?: Partial<RailroadOptions>): TextDiagram;
	toText(options?: Partial<RailroadOptions>): string;
	walk(cb: (node: DiagramItem) => void): void;
}

export declare class Style extends DiagramItem {
	css: string;
	constructor(css: string);
}

export declare class Path {
	attrs: Record<string, string | number>;
	constructor(x: number, y: number, options?: Partial<RailroadOptions>);
	m(x: number, y: number): this;
	h(val: number): this;
	right(val: number): this;
	left(val: number): this;
	v(val: number): this;
	down(val: number): this;
	up(val: number): this;
	arc(sweep: string): this;
	arc_8(start: string, dir: "cw" | "ccw"): this;
	l(x: number, y: number): this;
	format(): this;
	addTo(parent: SvgElement): this;
	addTo(parent: Element): SVGElement;
	toSVG(): SVGElement;
	toString(): string;
	toTextDiagram(): TextDiagram;
}

export declare class DiagramMultiContainer extends DiagramItem {
	items: DiagramItem[];
	constructor(items: DiagramNode[]);
}

export declare class Diagram extends DiagramMultiContainer {
	constructor(...items: DiagramNode[]);
	format(
		paddingTop?: number,
		paddingRight?: number,
		paddingBottom?: number,
		paddingLeft?: number,
		options?: Partial<RailroadOptions>,
	): SvgElement;
	addTo(parent?: Element | null, options?: Partial<RailroadOptions>): SVGElement;
	toSVG(options?: Partial<RailroadOptions>): SVGSVGElement;
	toString(options?: Partial<RailroadOptions>): string;
	toStandalone(style?: string, options?: Partial<RailroadOptions>): string;
}

export declare class ComplexDiagram extends Diagram {
	constructor(...items: DiagramNode[]);
}

export declare class Sequence extends DiagramMultiContainer {
	constructor(...items: DiagramNode[]);
}

export declare class Stack extends DiagramMultiContainer {
	constructor(...items: DiagramNode[]);
}

export declare class OptionalSequence extends DiagramMultiContainer {
	constructor(...items: DiagramNode[]);
}

export declare class AlternatingSequence extends DiagramMultiContainer {
	constructor(...items: DiagramNode[]);
}

export declare class Choice extends DiagramMultiContainer {
	normal: number;
	default: number;
	constructor(normal: number, ...items: DiagramNode[]);
}

export declare class HorizontalChoice extends DiagramMultiContainer {
	constructor(...items: DiagramNode[]);
}

export declare class MultipleChoice extends DiagramMultiContainer {
	normal: number;
	default: number;
	type: MultipleChoiceType;
	constructor(normal: number, type: MultipleChoiceType, ...items: DiagramNode[]);
}

export declare class Optional extends Choice {
	constructor(item: DiagramNode, skip?: SkipOption);
}

export declare class OneOrMore extends DiagramItem {
	item: DiagramItem;
	rep: DiagramItem;
	constructor(item: DiagramNode, rep?: DiagramNode);
}

export declare class ZeroOrMore extends Choice {
	constructor(item: DiagramNode, rep?: DiagramNode, skip?: SkipOption);
}

export declare class Group extends DiagramItem {
	item: DiagramItem;
	label: DiagramItem | undefined;
	constructor(item: DiagramNode, label?: DiagramNode);
}

export declare class Start extends DiagramItem {
	type: DiagramType;
	label?: string;
	constructor(options?: StartOptions);
}

export declare class End extends DiagramItem {
	type: DiagramType;
	constructor(options?: EndOptions);
}

export declare class Terminal extends DiagramItem {
	text: string;
	href?: string;
	title?: string;
	cls: string;
	constructor(text: string, options?: LeafOptions);
}

export declare class NonTerminal extends DiagramItem {
	text: string;
	href?: string;
	title?: string;
	cls: string;
	constructor(text: string, options?: LeafOptions);
}

export declare class Comment extends DiagramItem {
	text: string;
	href?: string;
	title?: string;
	cls: string;
	constructor(text: string, options?: LeafOptions);
}

export declare class Skip extends DiagramItem {
	constructor();
}

export declare class Block extends DiagramItem {
	width: number;
	height: number;
	up: number;
	down: number;
	needsSpace: boolean;
	constructor(options?: BlockOptions);
}

export declare class TextDiagram {
	entry: number;
	exit: number;
	height: number;
	lines: string[];
	width: number;
	static PARTS_UNICODE: Record<string, string>;
	static PARTS_ASCII: Record<string, string>;
	constructor(entry: number, exit: number, lines: string[]);
	toString(): string;
	alter(options?: TextDiagramAlterOptions): TextDiagram;
	appendBelow(
		item: TextDiagram,
		linesBetween: string[],
		moveEntry?: boolean,
		moveExit?: boolean,
		options?: Partial<RailroadOptions>,
	): TextDiagram;
	appendRight(item: TextDiagram, charsBetween: string): TextDiagram;
	expandWidth(newWidth: number, options?: Partial<RailroadOptions>): TextDiagram;
	expandHeight(newHeight: number): TextDiagram;
	center(width: number, pad: string): TextDiagram;
	copy(): TextDiagram;
	expand(
		left: number,
		right: number,
		top: number,
		bottom: number,
		options?: Partial<RailroadOptions>,
	): TextDiagram;
	static rect(
		item: string | TextDiagram,
		dashed?: boolean,
		options?: Partial<RailroadOptions>,
	): TextDiagram;
	static roundrect(
		item: string | TextDiagram,
		dashed?: boolean,
		options?: Partial<RailroadOptions>,
	): TextDiagram;
}

export interface RailroadFunctions {
	Diagram(...items: DiagramNode[]): Diagram;
	ComplexDiagram(...items: DiagramNode[]): ComplexDiagram;
	Style(css: string): Style;
	Sequence(...items: DiagramNode[]): Sequence;
	Stack(...items: DiagramNode[]): Stack;
	OptionalSequence(...items: DiagramNode[]): OptionalSequence;
	AlternatingSequence(...items: DiagramNode[]): AlternatingSequence;
	Choice(normal: number, ...items: DiagramNode[]): Choice;
	HorizontalChoice(...items: DiagramNode[]): HorizontalChoice;
	MultipleChoice(normal: number, type: MultipleChoiceType, ...items: DiagramNode[]): MultipleChoice;
	Optional(item: DiagramNode, skip?: SkipOption): Choice;
	OneOrMore(item: DiagramNode, rep?: DiagramNode): OneOrMore;
	ZeroOrMore(item: DiagramNode, rep?: DiagramNode, skip?: SkipOption): Choice;
	Group(item: DiagramNode, label?: DiagramNode): Group;
	Start(options?: StartOptions): Start;
	End(options?: EndOptions): End;
	Terminal(text: string, options?: LeafOptions): Terminal;
	NonTerminal(text: string, options?: LeafOptions): NonTerminal;
	Comment(text: string, options?: LeafOptions): Comment;
	Skip(): Skip;
	Block(options?: BlockOptions): Block;
}

export declare class ParseError extends Error {
	line: number | null;
	constructor(message: string, options?: { line?: number | null });
}

export declare function detectSyntax(source: string): DetectedSyntax;
export declare function parseDsl(source: string): Diagram;
export declare function parseKdl(source: string): Diagram;
export declare function parse(source: string, syntax?: Syntax): Diagram;

declare const funcs: RailroadFunctions;
export default funcs;
