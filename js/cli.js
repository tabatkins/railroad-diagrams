#!/usr/bin/env node
import fs from "node:fs";
import { pathToFileURL } from "node:url";
import rr, { Diagram, TextDiagram } from "./railroad.js";

const MODES = new Set(["svg", "standalone", "unicode", "ascii"]);

function printUsage(stream = process.stderr) {
	stream.write(
		"Usage: railroad-diagrams [svg|standalone|unicode|ascii] [-e EXPR]\n" +
			"\n" +
			"Render a JavaScript railroad diagram expression to SVG or text.\n" +
			"Reads the expression from stdin if -e/--expr is omitted.\n",
	);
}

export function runCli(argv = process.argv.slice(2), stdin = null) {
	let mode = "svg";
	let expr = null;
	let modeSet = false;

	for (let i = 0; i < argv.length; i++) {
		const arg = argv[i];
		if (arg === "-h" || arg === "--help") {
			printUsage(process.stdout);
			return 0;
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
	const argNames = Object.keys(rr);
	const argValues = Object.values(rr);
	const fn = new Function(...argNames, `"use strict"; return (${source});`);
	const diagram = fn(...argValues);

	if (!(diagram instanceof Diagram)) {
		throw new TypeError("Expression must evaluate to a Diagram.");
	}

	if (mode === "svg") {
		process.stdout.write(diagram.toString());
	} else if (mode === "standalone") {
		process.stdout.write(diagram.toStandalone());
	} else if (mode === "ascii") {
		TextDiagram.setFormatting(TextDiagram.PARTS_ASCII);
		process.stdout.write(diagram.toText());
	} else if (mode === "unicode") {
		TextDiagram.setFormatting(TextDiagram.PARTS_UNICODE);
		process.stdout.write(diagram.toText());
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
