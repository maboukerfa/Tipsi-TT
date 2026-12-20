import assert from "node:assert/strict";
import { test } from "node:test";

import { formatCents, parseEuros } from "./money.ts";

test("reads typed euros as cents", () => {
  const cases: [string, number][] = [
    ["5", 500],
    ["12,50", 1250],
    ["12.50", 1250],
    ["12,5", 1250],
    ["19,99", 1999],
    ["0,07", 7],
    [" 20 ", 2000],
  ];
  for (const [text, cents] of cases) {
    assert.equal(parseEuros(text), cents, text);
  }
});

test("refuses what is not an amount", () => {
  for (const text of ["", "abc", "12,505", "12,", ",50", "-5", "1e3", "1 000", "5 €", "12,5,0"]) {
    assert.equal(parseEuros(text), null, text);
  }
});

test("shows cents as euros", () => {
  const cases: [number, string][] = [
    [0, "0,00\u00a0€"],
    [7, "0,07\u00a0€"],
    [1250, "12,50\u00a0€"],
    [50_000, "500,00\u00a0€"],
    [123_456, "1\u202f234,56\u00a0€"],
  ];
  for (const [cents, text] of cases) {
    assert.equal(formatCents(cents), text);
  }
});

test("gives back every amount it shows", () => {
  for (let cents = 0; cents <= 50_000; cents++) {
    assert.equal(parseEuros(formatCents(cents).replace("\u00a0€", "")), cents);
  }
});
