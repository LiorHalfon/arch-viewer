// The complexity and coverage of each JavaScript function, for scripts/crap.py (ADR 0040).
//
//   node scripts/crap.mjs <coverage folder> <folder>...
//
// ESLint's own `complexity` rule counts the branches, each function on its own. The repo's
// ESLint config says which files are third-party and are left out. V8 says what ran, in any
// of the Node processes that wrote to the coverage folder (NODE_V8_COVERAGE). A function's
// coverage is the share of its own tokens that ran, so comments count for nothing and a
// long piece of text counts like a name; the functions inside it count for themselves.
// Prints [{file, line, name, complexity, coverage}].

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { ESLint } from "eslint";
import { builtinRules } from "eslint/use-at-your-own-risk";

const [folder, ...sources] = process.argv.slice(2);
const root = fs.realpathSync(process.cwd());

// ---------- what ran ----------

// Every run of each file under the root: V8's ranges, an outer one before those inside it.
function runsByFile() {
  const runs = new Map();
  for (const report of fs.readdirSync(folder)) {
    for (const { url, functions } of JSON.parse(fs.readFileSync(path.join(folder, report), "utf8")).result) {
      if (!url.startsWith("file:")) continue;
      const file = fileURLToPath(url);
      const ranges = functions.flatMap((f) => f.ranges)
        .sort((a, b) => a.startOffset - b.startOffset || b.endOffset - a.endOffset);
      runs.set(file, [...(runs.get(file) ?? []), ranges]);
    }
  }
  return runs;
}

// Whether each character of a file `length` long ran, in any of its runs.
function ranAt(length, runs) {
  const ran = new Uint8Array(length);
  for (const ranges of runs) {
    const once = new Uint8Array(length);
    for (const r of ranges) once.fill(r.count ? 1 : 0, r.startOffset, r.endOffset);
    once.forEach((hit, i) => { ran[i] |= hit; });
  }
  return ran;
}

// ---------- the functions ----------

const isFunction = (node) => /Function/.test(node.type);
const inside = (item, node) => item.range[0] >= node.range[0] && item.range[1] <= node.range[1];

// What a function is called by: its own name, or what it is assigned to.
function ownName(node, code) {
  const { parent } = node;
  if (node.id) return node.id.name;
  if (parent.type === "VariableDeclarator") return code.getText(parent.id);
  if (parent.type === "AssignmentExpression") return code.getText(parent.left);
  return parent.key ? code.getText(parent.key) : "(anonymous)";
}

// "openRules.card": the names of the functions and objects around it come first.
function fullName(node, code) {
  const names = [ownName(node, code)];
  for (let outer = node.parent; outer; outer = outer.parent) {
    if (isFunction(outer)) names.unshift(ownName(outer, code));
    else if (outer.type === "VariableDeclarator" && outer.init !== node && !isFunction(outer.init)) names.unshift(code.getText(outer.id));
  }
  return names.join(".");
}

function coverageOf(node, nested, tokens, ran) {
  const own = tokens.filter((t) => inside(t, node) && !nested.some((f) => inside(t, f)));
  return own.filter((t) => ran[t.range[0]]).length / own.length;
}

// ---------- ESLint ----------

const runs = runsByFile();
const scored = [];

// The built-in rule with its reports caught: they name the function and its complexity.
const measure = {
  create(context) {
    const code = context.sourceCode;
    const found = [];
    const listening = Object.create(context, {
      options: { value: [0] },
      report: { value: ({ node, data }) => found.push({ node, complexity: data.complexity }) },
    });
    return {
      ...builtinRules.get("complexity").create(listening),
      "Program:exit"() {
        const ran = ranAt(code.text.length, runs.get(fs.realpathSync(context.filename)) ?? []);
        for (const { node, complexity } of found) {
          const nested = found.map((f) => f.node).filter((other) => other !== node && inside(other, node));
          scored.push({
            file: path.relative(root, context.filename).split(path.sep).join("/"),
            line: node.loc.start.line,
            name: fullName(node, code),
            complexity,
            coverage: coverageOf(node, nested, code.ast.tokens, ran),
          });
        }
      },
    };
  },
};

const eslint = new ESLint({
  cwd: root,
  overrideConfig: { plugins: { crap: { rules: { measure } } }, rules: { "crap/measure": "error" } },
});
const unread = (await eslint.lintFiles(sources)).flatMap((r) => r.messages.filter((m) => m.fatal).map((m) => `${r.filePath}:${m.line}: ${m.message}`));
if (unread.length) throw new Error(unread.join("\n"));
process.stdout.write(JSON.stringify(scored));
