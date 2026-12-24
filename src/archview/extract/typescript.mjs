// archview: what the TypeScript compiler knows about a project's imports (ADR 0010).
//
//   node typescript.mjs <repo> <tsconfig>
//
// Loads the analysed repo's own `typescript` package, reads the tsconfig (following
// `extends` and `references`) and prints {"files": [...]} as JSON; the format is
// documented on `read_facts` in typescript.py, which builds the model from it. The
// source is parsed, never executed. Any problem is one line on stderr and exit code 2.

import fs from "node:fs";
import path from "node:path";
import { builtinModules, createRequire } from "node:module";

const CODE = /\.(ts|tsx|mts|cts|js|jsx|mjs|cjs)$/;
const DECLARATION = /\.d\.(ts|mts|cts)$/;
const NO_INPUTS = 18003; // a solution-style tsconfig lists no files of its own
const STATEMENT = 200; // the evidence line in `check`, `why` and the viewer; never a whole file

function fail(message) {
  process.stderr.write(`${message}\n`);
  process.exit(2);
}

// An unreadable file or a throw out of the compiler is a failure like any other: one
// line, exit 2 - never a stack trace for read_facts to hand to the user.
process.on("uncaughtException", (error) => fail(error.message));

const [repoArg, tsconfigArg] = process.argv.slice(2);
if (!repoArg || !tsconfigArg) fail("usage: node typescript.mjs <repo> <tsconfig>");
if (!fs.existsSync(repoArg)) fail(`no such directory: ${repoArg}`);
const repo = fs.realpathSync(path.resolve(repoArg));
const rel = (file) => path.relative(repo, file).split(path.sep).join("/");
const real = (file) => {
  try {
    return fs.realpathSync(file);
  } catch {
    return file;
  }
};

// The repo's own typescript, or one hoisted to a parent folder's node_modules, as tsc
// would find it. Node's own lookup also tries NODE_PATH and global folders, which would
// read the repo with whatever compiler the machine happens to have.
function loadTypeScript() {
  for (let dir = repo; ; dir = path.dirname(dir)) {
    const candidate = path.join(dir, "node_modules", "typescript");
    if (fs.existsSync(path.join(candidate, "package.json"))) {
      return createRequire(path.join(repo, "package.json"))(candidate);
    }
    if (path.dirname(dir) === dir) break;
  }
  return fail(`typescript not found in ${path.join(repo, "node_modules")}; run npm install`);
}

const ts = loadTypeScript();
const message = (diagnostic) => ts.flattenDiagnosticMessageText(diagnostic.messageText, " ");

function parseConfig(configPath) {
  const host = {
    ...ts.sys,
    onUnRecoverableConfigFileDiagnostic: (d) => fail(`${rel(configPath)}: ${message(d)}`),
  };
  const parsed = ts.getParsedCommandLineOfConfigFile(configPath, {}, host);
  const errors = parsed.errors.filter(
    (d) => d.category === ts.DiagnosticCategory.Error && d.code !== NO_INPUTS,
  );
  if (errors.length > 0) fail(`${rel(configPath)}: ${message(errors[0])}`);
  return parsed;
}

function projects(configPath, found = new Map()) {
  if (found.has(configPath)) return found;
  const parsed = parseConfig(configPath);
  found.set(configPath, parsed);
  for (const reference of parsed.projectReferences ?? []) {
    projects(real(ts.resolveProjectReferencePath(reference)), found);
  }
  return found;
}

// What the `*` in a tsconfig `paths` pattern stands for in this specifier: "" when the
// pattern has none, null when it does not match.
function starIn(specifier, pattern) {
  const star = pattern.indexOf("*");
  if (star < 0) return specifier === pattern ? "" : null;
  const prefix = pattern.slice(0, star);
  const suffix = pattern.slice(star + 1);
  const matches =
    specifier.length >= prefix.length + suffix.length &&
    specifier.startsWith(prefix) &&
    specifier.endsWith(suffix);
  return matches ? specifier.slice(prefix.length, specifier.length - suffix.length) : null;
}

function insideRepo(file) {
  const where = rel(file);
  return !where.startsWith("..") && !where.split("/").includes("node_modules");
}

function aliasInsideRepo(specifier, options) {
  const base = options.baseUrl ?? options.pathsBasePath ?? repo;
  for (const [pattern, targets] of Object.entries(options.paths ?? {})) {
    const star = starIn(specifier, pattern);
    if (star === null) continue;
    return targets.some((target) => insideRepo(path.resolve(base, target.replace("*", star))));
  }
  return false;
}

function resolver(options) {
  const cache = ts.createModuleResolutionCache(repo, (name) => name, options);
  return (specifier, containingFile, mode) => {
    const found = ts.resolveModuleName(
      specifier, containingFile, options, ts.sys, cache, undefined, mode,
    ).resolvedModule;
    return found ? rel(real(found.resolvedFileName)) : null;
  };
}

const hasModifier = (node, kind) => (node.modifiers ?? []).some((m) => m.kind === kind);

function isImportCall(node) {
  return (
    ts.isCallExpression(node) &&
    (node.expression.kind === ts.SyntaxKind.ImportKeyword ||
      (ts.isIdentifier(node.expression) && node.expression.text === "require"))
  );
}

function allTypeOnly(clause) {
  if (!clause) return false;
  if (clause.isTypeOnly) return true;
  const named = clause.namedBindings;
  return (
    !clause.name &&
    !!named &&
    ts.isNamedImports(named) &&
    named.elements.length > 0 &&
    named.elements.every((element) => element.isTypeOnly)
  );
}

// The whole statement on one line: a wrapped `import {\n  one,\n  two,\n} from "./b";`
// reads as `import { one, two } from "./b";`, truncated so one pathological statement
// cannot bloat the JSON.
function statementText(node, source) {
  const text = source.text.slice(node.getStart(source), node.end).replace(/\s+/g, " ").trim();
  return text.length > STATEMENT ? `${text.slice(0, STATEMENT - 1)}…` : text;
}

// What each kind of import says: the string that names the module (null when it is worked
// out at run time), whether it is for types only, and whether it is lazy, so it runs later
// than the file's own top level. Null for a node that is not of that kind.

// `import a from "./b"`, `export { a } from "./b"`
function fromStatement(node) {
  const isImport = ts.isImportDeclaration(node);
  if (!isImport && !ts.isExportDeclaration(node)) return null;
  const literal = node.moduleSpecifier;
  if (!literal || !ts.isStringLiteral(literal)) return null;
  return { literal, typeOnly: isImport ? allTypeOnly(node.importClause) : node.isTypeOnly, lazy: false };
}

// `import a = require("./b")`
function fromImportEquals(node, inFunction) {
  if (!ts.isImportEqualsDeclaration(node) || !ts.isExternalModuleReference(node.moduleReference)) return null;
  const { expression } = node.moduleReference;
  return { literal: ts.isStringLiteral(expression) ? expression : null, typeOnly: node.isTypeOnly, lazy: inFunction };
}

// `import("./b")`, `require("./b")`
function fromCall(node, inFunction) {
  if (!isImportCall(node)) return null;
  const [argument] = node.arguments;
  return {
    literal: argument && ts.isStringLiteralLike(argument) ? argument : null,
    typeOnly: false,
    lazy: node.expression.kind === ts.SyntaxKind.ImportKeyword || inFunction,
  };
}

const importIn = (node, inFunction) =>
  fromStatement(node) ?? fromImportEquals(node, inFunction) ?? fromCall(node, inFunction);

const DEFINITIONS = [
  ts.isClassDeclaration, ts.isEnumDeclaration, ts.isFunctionDeclaration, ts.isInterfaceDeclaration,
];
const DEFAULT = "default"; // the name of an export that has none of its own

const isAbstract = (node) =>
  ts.isInterfaceDeclaration(node) || hasModifier(node, ts.SyntaxKind.AbstractKeyword);

const isCode = (value) =>
  Boolean(value) && (ts.isArrowFunction(value) || ts.isFunctionExpression(value) || ts.isClassExpression(value));

// The classes, enums, interfaces and functions a top-level statement defines, by name.
function definitionsIn(statement) {
  if (ts.isVariableStatement(statement)) {
    const named = statement.declarationList.declarations.filter((d) => isCode(d.initializer));
    return named.map((d) => ({ name: d.name.text, abstract: false }));
  }
  if (ts.isExportAssignment(statement) && isCode(statement.expression)) return [{ name: DEFAULT, abstract: false }];
  if (!DEFINITIONS.some((is) => is(statement))) return [];
  return [{ name: statement.name?.text ?? DEFAULT, abstract: isAbstract(statement) }];
}

// The names of its own that a top-level statement exports; what it re-exports is not here.
function exportedBy(statement) {
  if (ts.isExportDeclaration(statement)) {
    const own = !statement.moduleSpecifier && statement.exportClause;
    return own ? own.elements.map((e) => (e.propertyName ?? e.name).text) : [];
  }
  if (ts.isExportAssignment(statement)) {
    return [ts.isIdentifier(statement.expression) ? statement.expression.text : DEFAULT];
  }
  const exported = hasModifier(statement, ts.SyntaxKind.ExportKeyword);
  return exported ? definitionsIn(statement).map((d) => d.name) : [];
}

// How many definitions a file exports, and how many are abstract (ADR 0045). A name that is
// declared several times counts once, and is abstract only when every declaration is.
function countDefinitions(source) {
  const exported = new Set(source.statements.flatMap(exportedBy));
  const found = new Map();
  for (const { name, abstract } of source.statements.flatMap(definitionsIn)) {
    if (exported.has(name)) found.set(name, abstract && (found.get(name) ?? true));
  }
  return { definitions: found.size, abstractions: [...found.values()].filter(Boolean).length };
}

function scan(file, options, resolve) {
  const text = fs.readFileSync(file, "utf8");
  const source = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true);
  const imports = [];

  const add = (node, { literal, typeOnly, lazy }) => {
    const line = source.getLineAndCharacterOfPosition(node.getStart(source)).line + 1;
    const common = { line, text: statementText(node, source), type_only: typeOnly, lazy };
    if (!literal) {
      imports.push({ specifier: null, resolved: null, ...common, dynamic: true, builtin: false, alias: false });
      return;
    }
    const specifier = literal.text;
    const mode = ts.getModeForUsageLocation?.(source, literal, options);
    const resolved = resolve(specifier, file, mode);
    const builtin =
      specifier.startsWith("node:") || (!resolved && builtinModules.includes(specifier.split("/")[0]));
    const alias = !resolved && aliasInsideRepo(specifier, options);
    imports.push({ specifier, resolved, ...common, dynamic: false, builtin, alias });
  };

  const visit = (node, inFunction) => {
    const found = importIn(node, inFunction);
    if (found) add(node, found);
    const nested = inFunction || ts.isFunctionLike(node);
    ts.forEachChild(node, (child) => visit(child, nested));
  };
  ts.forEachChild(source, (child) => visit(child, false));

  return { file: rel(file), ...countDefinitions(source), imports };
}

const configPath = path.resolve(tsconfigArg);
if (!fs.existsSync(configPath)) fail(`no ${rel(configPath)} in ${repo}`);

const owners = new Map(); // file -> the compiler options of the first tsconfig listing it
for (const parsed of projects(real(configPath)).values()) {
  for (const name of parsed.fileNames) {
    const file = real(name);
    // A `references` entry can point at a sibling package (`{"path": "../core"}`); its
    // files are outside the repo, and an import of one is an external, not a module.
    const outside = rel(file).startsWith("../");
    const skipped =
      outside ||
      !CODE.test(file) ||
      DECLARATION.test(file) ||
      file.split(path.sep).includes("node_modules");
    if (!skipped && !owners.has(file)) owners.set(file, parsed.options);
  }
}

const resolvers = new Map();
const files = [...owners.keys()]
  .sort((a, b) => (rel(a) < rel(b) ? -1 : rel(a) > rel(b) ? 1 : 0))
  .map((file) => {
    const options = owners.get(file);
    if (!resolvers.has(options)) resolvers.set(options, resolver(options));
    return scan(file, options, resolvers.get(options));
  });
process.stdout.write(`${JSON.stringify({ files })}\n`);
