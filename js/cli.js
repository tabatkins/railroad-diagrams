#!/usr/bin/env node
import fs from "node:fs";
import { pathToFileURL } from "node:url";
import rr, { Diagram, TextDiagram, parse } from "./index.js";

const MODES = new Set(["svg", "standalone", "unicode", "ascii"]);
const SYNTAXES = new Set(["expr", "auto", "dsl", "kdl"]);

function printUsage(stream = process.stderr) {
	stream.write(
		"Usage: railroad-diagrams [svg|standalone|unicode|ascii] [-s expr|auto|dsl|kdl] [-e SOURCE]\n" +
			"\n" +
			"Render a railroad diagram expression, Bikeshed DSL, or KDL 2.0 source to SVG or text.\n" +
			"Reads from stdin if -e/--expr is omitted.\n" +
			"\n" +
			"Options:\n" +
			"  -s, --syntax SYNTAX  Input syntax (default: expr).\n" +
			"  -e, --expr SOURCE    Diagram source string (reads from stdin if omitted).\n" +
			"  -V, --version        Show version and exit.\n" +
			"  -h, --help           Show this help message and exit.\n",
	);
}

export function runCli(argv = process.argv.slice(2), stdin = null) {
	let mode = "svg";
	let syntax = "expr";
	let expr = null;
	let modeSet = false;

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
				throw new Error(`Unknown syntax '${syntax}'; expected expr, auto, dsl, or kdl.`);
			}
		} else if (arg === "-e" || arg === "--expr") {
			if (i + 1 >= argv.length) {
				throw new Error(`${arg} requires an expression argument.`);
			}
			expr = argv[++i];
		} else if (!modeSet && MODES.has(arg)) {
			mode = arg;
			modeSet = true;
		} else {
			throw new Error(`Unknown argument: ${arg}`);
		}
	}

	const source = expr !== null ? expr : (stdin !== null ? stdin : fs.readFileSync(0, "utf8"));
	let diagram;
	if (syntax === "expr") {
		const argNames = Object.keys(rr);
		const argValues = Object.values(rr);
		const fn = new Function(...argNames, `"use strict"; return (${source});`);
		diagram = fn(...argValues);
		if (!(diagram instanceof Diagram)) {
			throw new TypeError("Expression must evaluate to a Diagram.");
		}
	} else {
		diagram = parse(source, syntax);
	}

	if (mode === "svg") {
		process.stdout.write(diagram.toString());
	} else if (mode === "standalone") {
		process.stdout.write(diagram.toStandalone());
	} else if (mode === "ascii") {
		process.stdout.write(diagram.toText({ TEXT_PARTS: TextDiagram.PARTS_ASCII }));
	} else if (mode === "unicode") {
		process.stdout.write(diagram.toText({ TEXT_PARTS: TextDiagram.PARTS_UNICODE }));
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
