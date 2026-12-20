import assert from "node:assert/strict";
import { test } from "node:test";

import { axisTicks } from "./chart.ts";

test("picks round steps that cover the highest value", () => {
  assert.deepEqual(axisTicks(0), [0, 100]);
  assert.deepEqual(axisTicks(400), [0, 100, 200, 300, 400]);
  assert.deepEqual(axisTicks(401), [0, 200, 400, 600]);
  assert.deepEqual(axisTicks(7300), [0, 2000, 4000, 6000, 8000]);
  assert.deepEqual(axisTicks(123_456), [0, 50_000, 100_000, 150_000]);
});

test("always whole cents, from 0 to at least the maximum", () => {
  for (let max = 0; max < 3_000_000; max += 777) {
    const ticks = axisTicks(max);
    assert.ok(ticks.length >= 2 && ticks.length <= 5, `${max}: ${ticks}`);
    assert.ok(ticks.every(Number.isInteger) && ticks[ticks.length - 1] >= max, `${max}: ${ticks}`);
  }
});
