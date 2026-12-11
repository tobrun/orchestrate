// Boundary checker: turns architecture.json into a gate (D-0013).
//
// It parses every file under the contract's source roots with the TypeScript compiler,
// resolves each import to a file and then to a module, and fails on any dependency the
// contract does not allow. architecture.json is the only policy input: no module name,
// path, rule, or exception is written in this file.
//
// Usage: node tools/boundaries/check.ts [--root <project root>]

import { existsSync, readdirSync, readFileSync, realpathSync } from "node:fs";
import { isBuiltin } from "node:module";
import path from "node:path";
import ts from "typescript";

const CONTRACT_FILE = "architecture.json";
const CONTRACT_SCHEMA = "orchestrate-architecture/v1";
const LEDGER = "docs/decisions.md";
const CODE_FILE = /\.[cm]?[jt]sx?$/;

interface ModuleSpec {
  paths: string[];
  public_entry?: string;
  may_depend_on: string[];
  decisions: string[];
  planned?: boolean;
}

interface Rule {
  id: string;
  from: string;
  to: string;
  why: string;
  instead: string;
  decision: string;
}

interface Exception {
  file: string;
  to: string;
}

interface Contract {
  source_roots: string[];
  ignore: string[];
  modules: Record<string, ModuleSpec>;
  rules: Rule[];
  exceptions: Exception[];
}

export interface Diagnostic {
  file: string;
  line: number;
  ruleId: string;
  message: string;
  why?: string;
  instead?: string;
  decision?: string;
  /** Set on violations an entry under `exceptions` may cover. */
  targetModule?: string;
}

export interface Summary {
  filesScanned: number;
  modulesSeen: string[];
  rulesLoaded: number;
  importsChecked: number;
  exceptionsHonored: number;
}

export interface Result {
  diagnostics: Diagnostic[];
  summary: Summary;
}

export function formatDiagnostic(d: Diagnostic): string {
  const lines = [`${d.file}:${d.line}: ${d.ruleId}: ${d.message}`];
  if (d.why) lines.push(`  why:      ${d.why}`);
  if (d.instead) lines.push(`  instead:  ${d.instead}`);
  if (d.decision) lines.push(`  decision: ${d.decision} in ${LEDGER}`);
  return lines.join("\n");
}

class ContractError extends Error {}

function isStringArray(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((v) => typeof v === "string");
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Reads and validates the parts of the contract this tool relies on. */
function loadContract(root: string): Contract {
  const file = path.join(root, CONTRACT_FILE);
  let raw: unknown;
  try {
    raw = JSON.parse(readFileSync(file, "utf8"));
  } catch (error) {
    throw new ContractError(`cannot read the contract: ${String(error)}`);
  }
  const fail = (message: string): never => {
    throw new ContractError(message);
  };
  if (!isRecord(raw)) return fail("the contract is not a JSON object");
  if (raw.schema !== CONTRACT_SCHEMA) {
    fail(`"schema" must be "${CONTRACT_SCHEMA}"`);
  }
  if (raw.default_dependency_policy !== "deny") {
    fail(`"default_dependency_policy" must be "deny"`);
  }
  const sourceRoots = raw.source_roots;
  if (!isStringArray(sourceRoots) || sourceRoots.length === 0) {
    return fail(`"source_roots" must be a non-empty list of directories`);
  }
  const ignore = raw.ignore ?? [];
  if (!isStringArray(ignore)) return fail(`"ignore" must be a list of strings`);
  if (!isRecord(raw.modules) || Object.keys(raw.modules).length === 0) {
    return fail(`"modules" must declare at least one module`);
  }

  const modules: Record<string, ModuleSpec> = {};
  for (const [name, value] of Object.entries(raw.modules)) {
    if (!isRecord(value)) return fail(`module "${name}" is not an object`);
    const { paths, public_entry, may_depend_on, decisions, planned } = value;
    if (!isStringArray(paths) || paths.length === 0) {
      return fail(`module "${name}" needs a non-empty "paths" list`);
    }
    if (!isStringArray(may_depend_on)) {
      return fail(`module "${name}" needs a "may_depend_on" list`);
    }
    if (public_entry !== undefined && typeof public_entry !== "string") {
      return fail(`module "${name}" has a "public_entry" that is not a string`);
    }
    modules[name] = {
      paths: paths.map(trimSlashes),
      may_depend_on,
      decisions: isStringArray(decisions) ? decisions : [],
      planned: planned === true,
      ...(public_entry === undefined
        ? {}
        : { public_entry: trimSlashes(public_entry) }),
    };
  }
  for (const [name, spec] of Object.entries(modules)) {
    for (const dependency of spec.may_depend_on) {
      if (!(dependency in modules)) {
        fail(`module "${name}" may depend on unknown module "${dependency}"`);
      }
    }
  }

  const rules: Rule[] = [];
  for (const value of Array.isArray(raw.rules) ? raw.rules : []) {
    if (!isRecord(value)) return fail("a rule is not an object");
    const { id, from, to, why, instead, decision } = value;
    if (
      typeof id !== "string" ||
      typeof from !== "string" ||
      typeof to !== "string" ||
      typeof why !== "string" ||
      typeof instead !== "string" ||
      typeof decision !== "string"
    ) {
      return fail(
        `rule ${JSON.stringify(id)} needs string fields id, from, to, why, instead, decision`,
      );
    }
    const source = modules[from];
    if (source === undefined || !(to in modules)) {
      return fail(`rule ${id} names an unknown module`);
    }
    if (source.may_depend_on.includes(to)) {
      fail(`rule ${id} forbids ${from} -> ${to}, which may_depend_on allows`);
    }
    rules.push({ id, from, to, why, instead, decision });
  }

  const exceptions: Exception[] = [];
  for (const value of Array.isArray(raw.exceptions) ? raw.exceptions : []) {
    if (
      !isRecord(value) ||
      typeof value.file !== "string" ||
      typeof value.to !== "string"
    ) {
      return fail(`an exception needs a "file" and a "to" module`);
    }
    exceptions.push({ file: trimSlashes(value.file), to: value.to });
  }

  return {
    source_roots: sourceRoots.map(trimSlashes),
    ignore,
    modules,
    rules,
    exceptions,
  };
}

function trimSlashes(p: string): string {
  return p.replace(/^\.\//, "").replace(/\/+$/, "");
}

function isInside(file: string, directory: string): boolean {
  return file === directory || file.startsWith(`${directory}/`);
}

/** `*` matches any run of characters, including `/`. */
function globToRegExp(pattern: string): RegExp {
  const escaped = pattern
    .split("*")
    .map((part) => part.replace(/[.+?^${}()|[\]\\]/g, "\\$&"));
  return new RegExp(`^${escaped.join(".*")}$`);
}

function listFiles(directory: string): string[] {
  const files: string[] = [];
  for (const entry of readdirSync(directory, { withFileTypes: true })) {
    const full = path.join(directory, entry.name);
    if (entry.isDirectory()) files.push(...listFiles(full));
    else files.push(full);
  }
  return files.sort();
}

function loadCompilerOptions(root: string): ts.CompilerOptions {
  let options: ts.CompilerOptions = {
    module: ts.ModuleKind.NodeNext,
    moduleResolution: ts.ModuleResolutionKind.NodeNext,
  };
  const configPath = path.join(root, "tsconfig.json");
  if (existsSync(configPath)) {
    const read = ts.readConfigFile(configPath, ts.sys.readFile);
    if (read.error) {
      throw new ContractError(
        `cannot read tsconfig.json: ${ts.flattenDiagnosticMessageText(read.error.messageText, " ")}`,
      );
    }
    options = ts.parseJsonConfigFileContent(read.config, ts.sys, root).options;
  }
  // Only parsing, resolution, and alias lookup are needed: skip libraries and type roots.
  return {
    ...options,
    allowJs: true,
    checkJs: false,
    allowImportingTsExtensions: true,
    noEmit: true,
    noLib: true,
    types: [],
  };
}

interface ImportSite {
  /** The node that carries the specifier; used for the line number. */
  node: ts.Node;
  /** The string literal holding the specifier, or undefined when it is not static. */
  literal: ts.StringLiteralLike | undefined;
}

function collectImports(sourceFile: ts.SourceFile): ImportSite[] {
  const sites: ImportSite[] = [];
  const literalOf = (node: ts.Node | undefined) =>
    node !== undefined && ts.isStringLiteralLike(node) ? node : undefined;

  const visit = (node: ts.Node): void => {
    if (ts.isImportDeclaration(node)) {
      sites.push({ node, literal: literalOf(node.moduleSpecifier) });
    } else if (ts.isExportDeclaration(node) && node.moduleSpecifier) {
      sites.push({ node, literal: literalOf(node.moduleSpecifier) });
    } else if (
      ts.isImportEqualsDeclaration(node) &&
      ts.isExternalModuleReference(node.moduleReference)
    ) {
      sites.push({ node, literal: literalOf(node.moduleReference.expression) });
    } else if (ts.isImportTypeNode(node)) {
      const argument = node.argument;
      sites.push({
        node,
        literal: ts.isLiteralTypeNode(argument)
          ? literalOf(argument.literal)
          : undefined,
      });
    } else if (
      ts.isCallExpression(node) &&
      (node.expression.kind === ts.SyntaxKind.ImportKeyword ||
        (ts.isIdentifier(node.expression) &&
          node.expression.text === "require"))
    ) {
      sites.push({ node, literal: literalOf(node.arguments[0]) });
    }
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  return sites;
}

export function checkBoundaries(projectRoot: string): Result {
  const diagnostics: Diagnostic[] = [];
  const summary: Summary = {
    filesScanned: 0,
    modulesSeen: [],
    rulesLoaded: 0,
    importsChecked: 0,
    exceptionsHonored: 0,
  };
  const contractProblem = (message: string): Result => ({
    diagnostics: [
      { file: CONTRACT_FILE, line: 1, ruleId: "BOUNDARY-CONTRACT", message },
    ],
    summary,
  });

  if (!existsSync(projectRoot)) {
    return contractProblem(`project root ${projectRoot} does not exist`);
  }
  const root = realpathSync(projectRoot);
  let contract: Contract;
  let options: ts.CompilerOptions;
  try {
    contract = loadContract(root);
    options = loadCompilerOptions(root);
  } catch (error) {
    if (error instanceof ContractError) return contractProblem(error.message);
    throw error;
  }
  summary.rulesLoaded = contract.rules.length;

  const relative = (absolute: string) =>
    path.relative(root, absolute).split(path.sep).join("/");
  const ignored = contract.ignore.map(globToRegExp);
  const isIgnored = (file: string) => ignored.some((re) => re.test(file));
  const inSourceRoots = (file: string) =>
    contract.source_roots.some((sourceRoot) => isInside(file, sourceRoot));
  const moduleOf = (file: string): string | undefined =>
    Object.entries(contract.modules).find(([, spec]) =>
      spec.paths.some((p) => isInside(file, p)),
    )?.[0];
  const decisionsOf = (name: string) =>
    contract.modules[name]?.decisions.join(", ") || undefined;

  // 1. Every file under a source root belongs to a module.
  const codeFiles: string[] = [];
  const filesPerModule = new Map<string, number>();
  for (const sourceRoot of contract.source_roots) {
    const directory = path.join(root, sourceRoot);
    if (!existsSync(directory)) {
      return contractProblem(`source root "${sourceRoot}" does not exist`);
    }
    for (const absolute of listFiles(directory)) {
      const file = relative(absolute);
      if (isIgnored(file)) continue;
      const owner = moduleOf(file);
      if (owner === undefined) {
        diagnostics.push({
          file,
          line: 1,
          ruleId: "BOUNDARY-UNCLASSIFIED",
          message: "file under a source root belongs to no module",
          why: `Every file under ${contract.source_roots.join(", ")} must be owned by exactly one module.`,
          instead: `Move it into a module directory (${Object.values(
            contract.modules,
          )
            .flatMap((spec) => spec.paths)
            .join(", ")}).`,
        });
        continue;
      }
      if (CODE_FILE.test(file)) {
        codeFiles.push(absolute);
        filesPerModule.set(owner, (filesPerModule.get(owner) ?? 0) + 1);
      }
    }
  }
  summary.filesScanned = codeFiles.length;
  summary.modulesSeen = [...filesPerModule.keys()].sort();
  if (codeFiles.length === 0 && diagnostics.length === 0) {
    return contractProblem("no source files were found to scan");
  }
  for (const [name, spec] of Object.entries(contract.modules)) {
    if (!spec.planned && !filesPerModule.has(name)) {
      diagnostics.push({
        file: CONTRACT_FILE,
        line: 1,
        ruleId: "BOUNDARY-EMPTY-MODULE",
        message: `module ${name} has no source files under ${spec.paths.join(", ")}`,
        why: "A module without files is usually a mistyped path, which would make its rules check nothing.",
        instead: `Fix the path, or mark the module "planned": true until its code exists.`,
      });
    }
  }

  // 2. Parse and resolve with the compiler.
  const program = ts.createProgram({ rootNames: codeFiles, options });
  const checker = program.getTypeChecker();
  const resolutionCache = ts.createModuleResolutionCache(
    root,
    (fileName) => fileName,
    options,
  );

  /** Modules that own the declarations a cross-module import actually binds to. */
  const originsOf = (site: ImportSite): Map<string, string> => {
    const origins = new Map<string, string>();
    if (site.literal === undefined) return origins;
    const moduleSymbol = checker.getSymbolAtLocation(site.literal);
    if (moduleSymbol === undefined) return origins;

    const { node } = site;
    let symbols: (ts.Symbol | undefined)[];
    const named =
      ts.isImportDeclaration(node) &&
      node.importClause?.namedBindings !== undefined &&
      ts.isNamedImports(node.importClause.namedBindings)
        ? node.importClause.namedBindings.elements
        : ts.isExportDeclaration(node) &&
            node.exportClause !== undefined &&
            ts.isNamedExports(node.exportClause)
          ? node.exportClause.elements
          : undefined;
    if (ts.isImportDeclaration(node) && node.importClause === undefined) {
      symbols = []; // Side-effect import: binds nothing.
    } else if (named !== undefined) {
      symbols = named.map((element) =>
        checker.getSymbolAtLocation(element.propertyName ?? element.name),
      );
      if (ts.isImportDeclaration(node) && node.importClause?.name) {
        symbols.push(checker.getSymbolAtLocation(node.importClause.name));
      }
    } else if (
      ts.isImportDeclaration(node) &&
      node.importClause?.namedBindings === undefined
    ) {
      symbols = [
        node.importClause?.name &&
          checker.getSymbolAtLocation(node.importClause.name),
      ];
    } else {
      // Namespace import, `export *`, import(), require(): everything the target exports.
      symbols = checker.getExportsOfModule(moduleSymbol);
    }

    for (const symbol of symbols) {
      if (symbol === undefined) continue;
      const target =
        symbol.flags & ts.SymbolFlags.Alias
          ? checker.getAliasedSymbol(symbol)
          : symbol;
      for (const declaration of target.declarations ?? []) {
        const file = relative(declaration.getSourceFile().fileName);
        const owner = moduleOf(file);
        if (owner !== undefined && !origins.has(owner)) {
          origins.set(owner, file);
        }
      }
    }
    return origins;
  };

  const edgeViolation = (
    file: string,
    line: number,
    from: string,
    to: string,
    detail: string,
  ): Diagnostic => {
    const rule = contract.rules.find((r) => r.from === from && r.to === to);
    if (rule !== undefined) {
      return {
        file,
        line,
        ruleId: rule.id,
        message: `${from} imports ${to} (${detail})`,
        why: rule.why,
        instead: rule.instead,
        decision: rule.decision,
        targetModule: to,
      };
    }
    const allowed = contract.modules[from]?.may_depend_on ?? [];
    const decision = decisionsOf(from);
    return {
      file,
      line,
      ruleId: "BOUNDARY-DENY",
      message: `${from} imports ${to} (${detail})`,
      why: `The contract denies every dependency it does not list. ${from} may depend on: ${allowed.join(", ") || "nothing"}.`,
      instead: `Remove the import, or record a decision and then add ${to} to ${from}.may_depend_on in ${CONTRACT_FILE}.`,
      ...(decision === undefined ? {} : { decision }),
      targetModule: to,
    };
  };

  for (const absolute of codeFiles) {
    const file = relative(absolute);
    const from = moduleOf(file);
    const sourceFile = program.getSourceFile(absolute);
    if (sourceFile === undefined || from === undefined) {
      diagnostics.push({
        file,
        line: 1,
        ruleId: "BOUNDARY-PARSE",
        message: "the compiler did not load this file",
      });
      continue;
    }
    const lineOf = (node: ts.Node) =>
      sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile)).line +
      1;

    const syntaxErrors = program.getSyntacticDiagnostics(sourceFile);
    const firstError = syntaxErrors[0];
    if (firstError !== undefined) {
      diagnostics.push({
        file,
        line:
          sourceFile.getLineAndCharacterOfPosition(firstError.start ?? 0).line +
          1,
        ruleId: "BOUNDARY-PARSE",
        message: `cannot parse: ${ts.flattenDiagnosticMessageText(firstError.messageText, " ")}`,
        why: "Imports in a file that does not parse cannot be checked.",
        instead: "Fix the syntax error.",
      });
      continue;
    }

    for (const site of collectImports(sourceFile)) {
      const line = lineOf(site.node);
      if (site.literal === undefined) {
        diagnostics.push({
          file,
          line,
          ruleId: "BOUNDARY-DYNAMIC",
          message: "import with a specifier that is not a string literal",
          why: "A computed specifier cannot be resolved statically, so the boundary cannot be checked.",
          instead:
            "Import with a string literal, or choose between statically imported modules at run time.",
        });
        continue;
      }
      summary.importsChecked += 1;
      const specifier = site.literal.text;
      const resolved = ts.resolveModuleName(
        specifier,
        absolute,
        options,
        ts.sys,
        resolutionCache,
        undefined,
        ts.getModeForUsageLocation(sourceFile, site.literal, options),
      ).resolvedModule;

      if (resolved === undefined) {
        if (isBuiltin(specifier)) continue;
        diagnostics.push({
          file,
          line,
          ruleId: "BOUNDARY-UNRESOLVED",
          message: `cannot resolve "${specifier}"`,
          why: "An import that does not resolve to a file cannot be assigned to a module.",
          instead:
            "Fix the path, or install the package if it is an external dependency.",
        });
        continue;
      }
      if (
        resolved.isExternalLibraryImport ||
        resolved.resolvedFileName.split(/[\\/]/).includes("node_modules")
      ) {
        continue;
      }
      const target = relative(resolved.resolvedFileName);
      if (target.startsWith("../") || !inSourceRoots(target)) {
        diagnostics.push({
          file,
          line,
          ruleId: "BOUNDARY-OUTSIDE",
          message: `${from} imports ${target}, which is outside the source roots`,
          why: `Project files outside ${contract.source_roots.join(", ")} belong to no module, so the contract cannot govern them.`,
          instead:
            "Move the code into a module, or depend on it as an external package.",
        });
        continue;
      }
      if (isIgnored(target)) continue;
      const to = moduleOf(target);
      if (to === undefined || to === from) continue;

      const spec = contract.modules[from];
      const allowed = spec?.may_depend_on.includes(to) ?? false;
      if (!allowed) {
        diagnostics.push(edgeViolation(file, line, from, to, target));
        continue;
      }
      const entry = contract.modules[to]?.public_entry;
      if (entry !== undefined && !isInside(target, entry)) {
        const decision = decisionsOf(to);
        diagnostics.push({
          file,
          line,
          ruleId: "BOUNDARY-ENTRY",
          message: `${from} imports ${to} past its public entry (${target})`,
          why: `Other modules may import ${to} only through ${entry}.`,
          instead: `Import from ${entry}, and export what you need from there.`,
          ...(decision === undefined ? {} : { decision }),
          targetModule: to,
        });
      }
      // An allowed module can still hand over bindings that live in a forbidden one.
      for (const [origin, originFile] of originsOf(site)) {
        if (origin === from || origin === to) continue;
        if (spec?.may_depend_on.includes(origin)) continue;
        diagnostics.push(
          edgeViolation(
            file,
            line,
            from,
            origin,
            `${originFile}) re-exported through ${to} (${target}`,
          ),
        );
      }
    }
  }

  // 3. Exceptions: exact, and never stale.
  const remaining: Diagnostic[] = [];
  const used = new Set<Exception>();
  for (const diagnostic of diagnostics) {
    const exception = contract.exceptions.find(
      (e) => e.file === diagnostic.file && e.to === diagnostic.targetModule,
    );
    if (exception === undefined) remaining.push(diagnostic);
    else used.add(exception);
  }
  summary.exceptionsHonored = used.size;
  for (const exception of contract.exceptions) {
    if (used.has(exception)) continue;
    remaining.push({
      file: CONTRACT_FILE,
      line: 1,
      ruleId: "BOUNDARY-STALE-EXCEPTION",
      message: `exception for ${exception.file} -> ${exception.to} matches no current violation`,
      why: "The list of exceptions may only shrink; an unused entry would silently permit a future violation.",
      instead: `Remove the entry from "exceptions" in ${CONTRACT_FILE}.`,
    });
  }

  return { diagnostics: remaining, summary };
}

function main(argv: string[]): number {
  let root = process.cwd();
  for (let i = 0; i < argv.length; i += 1) {
    const value = argv[i + 1];
    if (argv[i] === "--root" && value !== undefined) {
      root = path.resolve(value);
      i += 1;
    } else {
      console.error(`usage: check.ts [--root <project root>]`);
      return 2;
    }
  }

  const { diagnostics, summary } = checkBoundaries(root);
  for (const diagnostic of diagnostics) {
    console.log(`${formatDiagnostic(diagnostic)}\n`);
  }
  console.log(
    `boundaries: ${summary.filesScanned} files scanned, ` +
      `${summary.modulesSeen.length} modules seen (${summary.modulesSeen.join(", ")}), ` +
      `${summary.rulesLoaded} rules loaded, ${summary.importsChecked} imports checked, ` +
      `${summary.exceptionsHonored} exceptions honored`,
  );
  if (diagnostics.length > 0) {
    console.log(`boundaries: FAILED with ${diagnostics.length} problem(s)`);
    return 1;
  }
  console.log("boundaries: ok");
  return 0;
}

if (import.meta.main) {
  process.exitCode = main(process.argv.slice(2));
}
