#!/usr/bin/env node
import fs from "node:fs";
import { pathToFileURL } from "node:url";
import { RailroadOptions, TextDiagram, parse } from "./index.js";

const MODES = new Set(["svg", "standalone", "unicode", "ascii"]);
const SYNTAXES = new Set(["auto", "dsl", "kdl"]);
const TERMINAL_CONTROL_RE = /[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F-\u009F]/g;

function printUsage(stream = process.stderr) {
	stream.write(
		"Usage: railroad-diagrams [svg|standalone|unicode|ascii] [-s auto|dsl|kdl] [-e SOURCE] [options]\n" +
			"\n" +
			"Render a Bikeshed DSL or KDL 2.0 railroad diagram to SVG or text.\n" +
			"Reads from stdin if -e/--expr is omitted.\n" +
			"\n" +
			"Options:\n" +
			"  -s, --syntax SYNTAX      Input syntax (default: auto).\n" +
			"  -e, --expr SOURCE        Diagram source string (reads from stdin if omitted).\n" +
			"  --allow-style            Emit inline <style> elements for node styles (wrapped in @scope; trusted input only).\n" +
			"  --allow-scheme SCHEME    Allow an extra href URL scheme without trailing ':' (repeatable; http/https always allowed).\n" +
			"  --max-text-cells N|none  Maximum text diagram cells (width * height), or 'none' to disable (default: 1000000).\n" +
			"  -V, --version            Show version and exit.\n" +
			"  -h, --help               Show this help message and exit.\n",
	);
}

function parseMaxTextCells(value) {
	if (value === "none") {
		return null;
	}
	if (!/^[0-9]+$/.test(value)) {
		throw new Error(`Invalid --max-text-cells value '${value}'; expected a non-negative integer or 'none'.`);
	}
	const parsed = Number(value);
	if (!Number.isSafeInteger(parsed)) {
		throw new Error("Invalid --max-text-cells value; value is too large (use 'none' to disable the limit).");
	}
	return parsed;
}

export function runCli(argv = process.argv.slice(2), stdin = null) {
	let mode = "svg";
	let syntax = "auto";
	let expr = null;
	let modeSet = false;
	let allowStyle = false;
	const allowedSchemes = [];
	let maxTextCells;

	for (let i = 0; i < argv.length; i++) {
		const arg = argv[i];
		if (arg === "-h" || arg === "--help") {
			printUsage(process.stdout);
			return 0;
		} else if (arg === "-V" || arg === "--version") {
			const { version } = JSON.parse(fs.readFileSync(new URL("./package.json", import.meta.url), "utf8"));
			process.stdout.write(`railroad-diagrams ${version}\n`);
			return 0;
		} else if (arg === "-s" || arg === "--syntax") {
			if (i + 1 >= argv.length) {
				throw new Error(`${arg} requires a syntax argument.`);
			}
			syntax = argv[++i];
			if (!SYNTAXES.has(syntax)) {
				throw new Error(`Unknown syntax '${syntax}'; expected auto, dsl, or kdl.`);
			}
		} else if (arg === "-e" || arg === "--expr") {
			if (i + 1 >= argv.length) {
				throw new Error(`${arg} requires a source argument.`);
			}
			expr = argv[++i];
		} else if (arg === "--allow-style") {
			allowStyle = true;
		} else if (arg === "--allow-scheme") {
			if (i + 1 >= argv.length) {
				throw new Error(`${arg} requires a scheme argument.`);
			}
			const scheme = argv[++i];
			if (scheme === "") {
				throw new Error("--allow-scheme must not be empty.");
			}
			allowedSchemes.push(scheme);
		} else if (arg === "--max-text-cells") {
			if (i + 1 >= argv.length) {
				throw new Error(`${arg} requires an integer or 'none' argument.`);
			}
			maxTextCells = parseMaxTextCells(argv[++i]);
		} else if (!modeSet && MODES.has(arg)) {
			mode = arg;
			modeSet = true;
		} else {
			throw new Error(`Unknown argument: ${arg}`);
		}
	}

	const source = expr !== null ? expr : (stdin !== null ? stdin : fs.readFileSync(0, "utf8"));
	const diagram = parse(source, syntax);

	const options = new RailroadOptions({
		TEXT_PARTS: mode === "ascii" ? TextDiagram.PARTS_ASCII : TextDiagram.PARTS_UNICODE,
		ALLOWED_SCHEMES: allowedSchemes,
		ALLOW_STYLE: allowStyle,
		MAX_TEXT_CELLS: maxTextCells,
	});

	if (mode === "svg") {
		process.stdout.write(diagram.toString(options));
	} else if (mode === "standalone") {
		process.stdout.write(diagram.toStandalone(undefined, options));
	} else if (mode === "ascii" || mode === "unicode") {
		process.stdout.write(diagram.toText(options).replace(TERMINAL_CONTROL_RE, "\uFFFD"));
	}
	return 0;
}

const isMain = process.argv[1] && import.meta.url === pathToFileURL(fs.realpathSync(process.argv[1])).href;
if (isMain) {
	try {
		process.exitCode = runCli();
	} catch (err) {
		process.stderr.write(`${err.message}\n`);
		process.exitCode = 1;
	}
}
