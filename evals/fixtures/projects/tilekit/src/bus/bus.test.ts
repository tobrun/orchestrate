import assert from "node:assert/strict";
import { test } from "node:test";
import { createBus } from "./bus.ts";

interface TestMessages {
  ping: number;
  other: string;
}

test("publish never calls a handler before it returns", async () => {
  const bus = createBus<TestMessages>();
  const seen: number[] = [];
  bus.subscribe("ping", (n) => {
    seen.push(n);
  });

  const delivered = bus.publish("ping", 1);
  assert.deepEqual(seen, []);

  await delivered;
  assert.deepEqual(seen, [1]);
});

test("publish delivers in subscription order and only to the topic's handlers", async () => {
  const bus = createBus<TestMessages>();
  const calls: string[] = [];
  bus.subscribe("ping", () => {
    calls.push("first");
  });
  bus.subscribe("other", () => {
    calls.push("wrong topic");
  });
  bus.subscribe("ping", () => {
    calls.push("second");
  });

  await bus.publish("ping", 1);
  assert.deepEqual(calls, ["first", "second"]);
});

test("publish resolves only after asynchronous handlers settle", async () => {
  const bus = createBus<TestMessages>();
  let finished = false;
  bus.subscribe("ping", async () => {
    await new Promise((resolve) => setImmediate(resolve));
    finished = true;
  });

  await bus.publish("ping", 1);
  assert.equal(finished, true);
});

test("an unsubscribed handler receives nothing", async () => {
  const bus = createBus<TestMessages>();
  let calls = 0;
  const unsubscribe = bus.subscribe("ping", () => {
    calls += 1;
  });

  await bus.publish("ping", 1);
  unsubscribe();
  await bus.publish("ping", 2);
  assert.equal(calls, 1);
});

test("a failing handler does not stop the others and publish rejects with every error", async () => {
  const bus = createBus<TestMessages>();
  let reached = false;
  bus.subscribe("ping", () => {
    throw new Error("sync failure");
  });
  bus.subscribe("ping", async () => {
    throw new Error("async failure");
  });
  bus.subscribe("ping", () => {
    reached = true;
  });

  await assert.rejects(bus.publish("ping", 1), (error) => {
    assert.ok(error instanceof AggregateError);
    assert.deepEqual(
      error.errors.map((e: Error) => e.message),
      ["sync failure", "async failure"],
    );
    return true;
  });
  assert.equal(reached, true);
});

test("publishing to a topic without subscribers resolves", async () => {
  const bus = createBus<TestMessages>();
  await bus.publish("other", "nobody listens");
});
