// Product driver: walks a named journey against the built package through its public exports,
// the way a consumer would, and reports every step. See docs/features.md for the journeys.
//
//   node tools/driver/drive.mjs --list
//   node tools/driver/drive.mjs smoke [--out DIR]
//   node tools/driver/drive.mjs <journey> [--out DIR]
//   node tools/driver/drive.mjs --all [--out DIR]
import { mkdir, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { createBus } from "tilekit/bus";
import { createRenderer } from "tilekit/render";
import { createUi } from "tilekit/ui";

/** Wires the three modules the way a consumer does and returns them with a teardown. */
function product() {
  const bus = createBus();
  const renderer = createRenderer(bus);
  const ui = createUi(bus);
  return {
    bus,
    ui,
    close() {
      renderer.dispose();
      ui.dispose();
    },
  };
}

function expectStatus(ui, expected) {
  const observed = ui.status();
  if (observed !== expected) {
    throw new Error(`status is "${observed}", expected "${expected}"`);
  }
  return observed;
}

const journeys = {
  // Start-up check every driver has: the package loads and the modules wire and dispose cleanly.
  smoke: [
    {
      name: "load the package and wire the three modules",
      run: ({ ui }) => expectStatus(ui, "no frame yet"),
    },
  ],
  "move-view": [
    {
      name: "read the status before anything is drawn",
      run: ({ ui }) => expectStatus(ui, "no frame yet"),
    },
    {
      name: "move the view to zoom 2",
      async run({ ui }) {
        await ui.moveTo({ x: 0, y: 0, zoom: 2 });
        return expectStatus(ui, "frame 1: 16 tile(s) at zoom 2");
      },
    },
    {
      name: "move the view again to zoom 3",
      async run({ ui }) {
        await ui.moveTo({ x: 4, y: 4, zoom: 3 });
        return expectStatus(ui, "frame 2: 64 tile(s) at zoom 3");
      },
    },
  ],
  "stop-reacting": [
    {
      name: "move the view to zoom 1",
      async run({ ui }) {
        await ui.moveTo({ x: 0, y: 0, zoom: 1 });
        return expectStatus(ui, "frame 1: 4 tile(s) at zoom 1");
      },
    },
    {
      name: "dispose the ui, then move the view through the bus",
      async run({ ui, bus }) {
        ui.dispose();
        await bus.publish("viewport.changed", { x: 0, y: 0, zoom: 5 });
        return expectStatus(ui, "frame 1: 4 tile(s) at zoom 1");
      },
    },
  ],
};

async function walk(journey, out) {
  const wired = product();
  const steps = [];
  const captures = [];
  let failed = false;
  for (const [index, step] of journeys[journey].entries()) {
    const entry = { name: step.name, status: "passed" };
    if (failed) {
      entry.status = "not run";
    } else {
      try {
        entry.observed = await step.run(wired);
      } catch (error) {
        failed = true;
        entry.status = "failed";
        entry.observed = error instanceof Error ? error.message : String(error);
      }
    }
    if (out && entry.status !== "not run") {
      entry.capture = `${journey}-${String(index + 1).padStart(2, "0")}.txt`;
      await writeFile(
        join(out, entry.capture),
        `${entry.name}\n${entry.status}: ${entry.observed}\n`,
      );
      captures.push(entry.capture);
    }
    steps.push(entry);
  }
  wired.close();
  return { journey, status: failed ? "failed" : "passed", steps, captures };
}

const args = process.argv.slice(2);
const outIndex = args.indexOf("--out");
const out = outIndex === -1 ? undefined : args[outIndex + 1];
const names = args.filter(
  (arg, index) =>
    !arg.startsWith("--") && (outIndex === -1 || index !== outIndex + 1),
);

if (args.includes("--list")) {
  console.log(Object.keys(journeys).join("\n"));
} else {
  const wanted = args.includes("--all") ? Object.keys(journeys) : names;
  const unknown = wanted.filter((name) => !(name in journeys));
  if (wanted.length === 0 || unknown.length > 0 || (outIndex !== -1 && !out)) {
    console.error(
      unknown.length > 0
        ? `unknown journey: ${unknown.join(", ")}`
        : "usage: drive.mjs --list | <journey> [--out DIR] | --all [--out DIR]",
    );
    process.exit(2);
  }
  if (out) {
    await mkdir(out, { recursive: true });
  }
  for (const name of wanted) {
    const result = await walk(name, out);
    console.log(JSON.stringify(result));
    if (result.status !== "passed") {
      process.exitCode = 1;
    }
  }
}
