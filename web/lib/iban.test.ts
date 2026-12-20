import assert from "node:assert/strict";
import { test } from "node:test";

import { isIban } from "./iban.ts";

test("accepts spaces, small letters and other countries", () => {
  assert.ok(isIban("FR7699999000010000000018933"));
  assert.ok(isIban("fr76 9999 9000 0100 0000 0018 933"));
  assert.ok(isIban("GB82 WEST 1234 5698 7654 32"));
});

test("refuses typing errors", () => {
  assert.ok(!isIban("FR7699999000010000000018934"));
  assert.ok(!isIban("FR7699999000010000000019833"));
  assert.ok(!isIban("FR76"));
  assert.ok(!isIban(""));
});
