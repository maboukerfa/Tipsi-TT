import assert from "node:assert/strict";
import { test } from "node:test";

import { pageOf, sortRows } from "./table.ts";

test("sorts numbers by value, not as text", () => {
  const cents = [1000, 350, 20_000];

  assert.deepEqual(sortRows(cents, (n) => n, "ascending"), [350, 1000, 20_000]);
  assert.deepEqual(sortRows(cents, (n) => n, "descending"), [20_000, 1000, 350]);
  assert.deepEqual(cents, [1000, 350, 20_000]);
});

test("sorts French text", () => {
  assert.deepEqual(sortRows(["Zoé", "Éric", "Ana"], (name) => name, "ascending"), [
    "Ana",
    "Éric",
    "Zoé",
  ]);
});

test("keeps the order of equal rows", () => {
  const rows = [
    { id: "a", cents: 500 },
    { id: "b", cents: 200 },
    { id: "c", cents: 500 },
  ];
  const ids = (direction: "ascending" | "descending") =>
    sortRows(rows, (row) => row.cents, direction).map((row) => row.id);

  assert.deepEqual(ids("ascending"), ["b", "a", "c"]);
  assert.deepEqual(ids("descending"), ["a", "c", "b"]);
});

test("cuts rows into pages", () => {
  const rows = [1, 2, 3, 4, 5];

  assert.deepEqual(pageOf(rows, 0, 2), { page: 0, last: 2, start: 0, rows: [1, 2] });
  assert.deepEqual(pageOf(rows, 2, 2), { page: 2, last: 2, start: 4, rows: [5] });
  assert.equal(pageOf([1, 2, 3, 4], 0, 2).last, 1);
});

test("goes back to the last page when rows leave", () => {
  assert.deepEqual(pageOf([1, 2, 3], 4, 2), { page: 1, last: 1, start: 2, rows: [3] });
  assert.deepEqual(pageOf([], 4, 2), { page: 0, last: 0, start: 0, rows: [] });
});
