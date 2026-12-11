// Self-test of the installed boundary gate (D-0013).
//
// The fixture tests prove the checker's logic. This proves the wiring: it copies the real
// project, plants a forbidden import for every rule in the real architecture.json, runs the
// same command CI runs, and asserts that the command fails with that rule's id and then
// passes again once the planted file is removed.
//
// Usage: node tools/boundaries/self-test.ts

import { spawnSync } from "node:child_process";
import {
  cpSync,
  mkdtempSync,
  readFileSync,
  realpathSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

/** The command under test: the one in package.json that verify and CI call. */
const COMMAND = ["npm", "run", "--silent", "boundaries"] as const;
const SKIP = new Set([".git", "node_modules", "dist"]);
const PLANTED = "__planted_boundary_violation__.ts";

interface Contract {
  modules: Record<string, { paths: string[]; public_entry?: string }>;
  rules: { id: string; from: string; to: string }[];
}

const projectRoot = path.resolve(import.meta.dirname, "../..");
const workRoot = path.join(
  realpathSync(mkdtempSync(path.join(tmpdir(), "tilekit-boundary-self-test-"))),
  "project",
);

function runGate(): { status: number | null; output: string } {
  const [command, ...args] = COMMAND;
  const run = spawnSync(command, args, { cwd: workRoot, encoding: "utf8" });
  if (run.error) throw run.error;
  return { status: run.status, output: `${run.stdout}${run.stderr}` };
}

function fail(message: string, output: string): never {
  console.error(`boundaries self-test: FAILED: ${message}`);
  console.error(output.trimEnd());
  process.exit(1);
}

try {
  cpSync(projectRoot, workRoot, {
    recursive: true,
    filter: (source) =>
      !SKIP.has(path.relative(projectRoot, source).split(path.sep)[0] ?? ""),
  });
  // The copy needs the same toolchain; dependencies are shared, not reinstalled.
  symlinkSync(
    path.join(projectRoot, "node_modules"),
    path.join(workRoot, "node_modules"),
    "dir",
  );

  const contract = JSON.parse(
    readFileSync(path.join(workRoot, "architecture.json"), "utf8"),
  ) as Contract;
  if (contract.rules.length === 0) {
    fail("architecture.json has no rules to test", "");
  }

  const clean = runGate();
  if (clean.status !== 0) {
    fail("the gate does not pass on the unmodified copy", clean.output);
  }

  for (const rule of contract.rules) {
    const fromDirectory = contract.modules[rule.from]?.paths[0];
    const targetEntry = contract.modules[rule.to]?.public_entry;
    if (fromDirectory === undefined || targetEntry === undefined) {
      fail(`rule ${rule.id} names a module without a path or public entry`, "");
    }
    const planted = path.join(fromDirectory, PLANTED);
    const specifier = path.posix.relative(fromDirectory, targetEntry);
    writeFileSync(
      path.join(workRoot, planted),
      `import * as forbidden from "${specifier}";\n\nexport const planted = forbidden;\n`,
    );

    const rejected = runGate();
    if (rejected.status === 0) {
      fail(`${rule.id}: the gate accepted ${planted}`, rejected.output);
    }
    const expected = `${planted}:1: ${rule.id}:`;
    if (!rejected.output.includes(expected)) {
      fail(
        `${rule.id}: the gate failed without reporting "${expected}"`,
        rejected.output,
      );
    }
    console.log(
      `boundaries self-test: planted ${rule.from} -> ${rule.to} in ${planted}; ` +
        `rejected with ${rule.id} (exit ${rejected.status})`,
    );

    rmSync(path.join(workRoot, planted));
    const restored = runGate();
    if (restored.status !== 0) {
      fail(
        `${rule.id}: the gate still fails after removing ${planted}`,
        restored.output,
      );
    }
    console.log(
      `boundaries self-test: removed ${planted}; accepted (exit ${restored.status})`,
    );
  }
  console.log(
    `boundaries self-test: ok (${contract.rules.length} rule(s) proven through "${COMMAND.join(" ")}")`,
  );
} finally {
  rmSync(path.dirname(workRoot), { recursive: true, force: true });
}
