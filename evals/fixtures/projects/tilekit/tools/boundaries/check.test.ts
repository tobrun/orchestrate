import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { cpSync, mkdtempSync, readdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { after, test } from "node:test";
import { checkBoundaries, formatDiagnostic } from "./check.ts";

const here = import.meta.dirname;
const fixtures = path.join(here, "fixtures");
const scratch = mkdtempSync(path.join(tmpdir(), "tilekit-boundary-fixtures-"));
after(() => rmSync(scratch, { recursive: true, force: true }));

/** Every invalid fixture and the exact set of rule ids it must be rejected with. */
const invalid: Record<string, string[]> = {
  "direct-forbidden": ["BOUNDARY-001"],
  "reverse-forbidden": ["BOUNDARY-002"],
  "type-only-forbidden": ["BOUNDARY-001"],
  "unlisted-edge": ["BOUNDARY-DENY"],
  "past-public-entry": ["BOUNDARY-ENTRY"],
  "alias-forbidden": ["BOUNDARY-001"],
  "reexport-leak": ["BOUNDARY-001", "BOUNDARY-DENY"],
  "reexport-star-leak": ["BOUNDARY-001", "BOUNDARY-DENY"],
  "dynamic-import-forbidden": ["BOUNDARY-001"],
  "dynamic-import-computed": ["BOUNDARY-DYNAMIC"],
  "require-forbidden": ["BOUNDARY-001"],
  "unclassified-file": ["BOUNDARY-UNCLASSIFIED"],
  "unresolved-import": ["BOUNDARY-UNRESOLVED"],
  "outside-source-roots": ["BOUNDARY-OUTSIDE"],
  "parse-error": ["BOUNDARY-PARSE"],
  "stale-exception": ["BOUNDARY-STALE-EXCEPTION"],
  "empty-module": ["BOUNDARY-EMPTY-MODULE"],
};

/** Near misses that must be accepted. */
const valid = [
  "allowed-public-entry",
  "lookalike-name",
  "string-and-comment",
  "exception-honored",
  "builtin-import",
];

function materialize(kind: "invalid" | "valid" | "base", name = ""): string {
  const root = path.join(scratch, kind, name);
  cpSync(path.join(fixtures, "base"), root, { recursive: true });
  if (kind !== "base") {
    cpSync(path.join(fixtures, kind, name), root, { recursive: true });
  }
  return root;
}

function ruleIds(root: string): string[] {
  const ids = checkBoundaries(root).diagnostics.map((d) => d.ruleId);
  return [...new Set(ids)].sort();
}

test("every fixture directory is listed in this test", () => {
  assert.deepEqual(
    readdirSync(path.join(fixtures, "invalid")).sort(),
    Object.keys(invalid).sort(),
  );
  assert.deepEqual(
    readdirSync(path.join(fixtures, "valid")).sort(),
    [...valid].sort(),
  );
});

test("the base fixture is accepted and the summary is derived from the run", () => {
  const result = checkBoundaries(materialize("base"));
  assert.deepEqual(result.diagnostics, []);
  assert.deepEqual(result.summary, {
    filesScanned: 4,
    modulesSeen: ["bus", "render", "ui"],
    rulesLoaded: 2,
    importsChecked: 3,
    exceptionsHonored: 0,
  });
});

for (const [name, expected] of Object.entries(invalid)) {
  test(`invalid/${name} is rejected with ${expected.join(" and ")}`, () => {
    assert.deepEqual(ruleIds(materialize("invalid", name)), expected.sort());
  });
}

for (const name of valid) {
  test(`valid/${name} is accepted`, () => {
    const result = checkBoundaries(materialize("valid", name));
    assert.deepEqual(result.diagnostics.map(formatDiagnostic), []);
  });
}

test("an honored exception is counted in the summary", () => {
  const result = checkBoundaries(materialize("valid", "exception-honored"));
  assert.equal(result.summary.exceptionsHonored, 1);
});

test("a diagnostic names the file, line, rule, modules, reason, route, and decision", () => {
  const result = checkBoundaries(materialize("invalid", "direct-forbidden"));
  assert.equal(result.diagnostics.length, 1);
  const [diagnostic] = result.diagnostics;
  assert.ok(diagnostic);
  assert.equal(
    formatDiagnostic(diagnostic),
    [
      "src/ui/toolbar.ts:2: BOUNDARY-001: ui imports render (src/render/index.ts)",
      "  why:      Fixture reason one.",
      "  instead:  Publish a message through src/bus/index.ts and let render subscribe.",
      "  decision: D-0005 in docs/decisions.md",
    ].join("\n"),
  );
});

test("a re-export leak is reported at the importing file and names the route it took", () => {
  const result = checkBoundaries(materialize("invalid", "reexport-leak"));
  const leak = result.diagnostics.find((d) => d.ruleId === "BOUNDARY-001");
  assert.ok(leak);
  assert.equal(leak.file, "src/ui/toolbar.ts");
  assert.match(leak.message, /ui imports render .* re-exported through bus/);
});

test("a forbidden edge without a named rule lists what the module may depend on", () => {
  const result = checkBoundaries(materialize("invalid", "unlisted-edge"));
  const [diagnostic] = result.diagnostics;
  assert.ok(diagnostic);
  assert.equal(
    formatDiagnostic(diagnostic),
    [
      "src/bus/spy.ts:2: BOUNDARY-DENY: bus imports ui (src/ui/index.ts)",
      "  why:      The contract denies every dependency it does not list. bus may depend on: nothing.",
      "  instead:  Remove the import, or record a decision and then add ui to bus.may_depend_on in architecture.json.",
      "  decision: D-0004 in docs/decisions.md",
    ].join("\n"),
  );
});

test("an unreadable contract and an empty source tree are failures, not passes", () => {
  const empty = path.join(scratch, "no-contract");
  cpSync(path.join(fixtures, "base", "src"), path.join(empty, "src"), {
    recursive: true,
  });
  assert.deepEqual(ruleIds(empty), ["BOUNDARY-CONTRACT"]);

  const noFiles = materialize("base", "no-files");
  rmSync(path.join(noFiles, "src"), { recursive: true });
  assert.deepEqual(ruleIds(noFiles), ["BOUNDARY-CONTRACT"]);
});

test("the command exits 1 with the rule id on a violation and 0 on a clean tree", () => {
  const script = path.join(here, "check.ts");
  const run = (root: string) =>
    spawnSync(process.execPath, [script, "--root", root], { encoding: "utf8" });

  const bad = run(materialize("invalid", "direct-forbidden"));
  assert.equal(bad.status, 1);
  assert.match(bad.stdout, /BOUNDARY-001/);
  assert.match(bad.stdout, /FAILED/);

  const good = run(materialize("base", "cli"));
  assert.equal(good.status, 0, good.stdout + good.stderr);
  assert.match(
    good.stdout,
    /4 files scanned, 3 modules seen \(bus, render, ui\), 2 rules loaded/,
  );
});
