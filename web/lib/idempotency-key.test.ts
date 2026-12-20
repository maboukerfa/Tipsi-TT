import assert from "node:assert/strict";
import { test } from "node:test";

import { forgetKey, keyFor, newKey } from "./idempotency-key.ts";

const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

test("makes distinct version 4 UUIDs", () => {
  const keys = Array.from({ length: 1000 }, newKey);

  keys.forEach((key) => assert.match(key, UUID_V4));
  assert.equal(new Set(keys).size, keys.length);
});

/** Stands in for a tab's sessionStorage, which outlives a refresh. */
function tabStorage() {
  const items = new Map<string, string>();
  return {
    getItem: (key: string) => items.get(key) ?? null,
    setItem: (key: string, value: string) => {
      items.set(key, value);
    },
    removeItem: (key: string) => {
      items.delete(key);
    },
  };
}

test("keeps the key across a refresh", () => {
  const tab = tabStorage();
  const sent = keyFor(500, tab);

  // The page reloads: its memory is gone, the tab's storage is not.
  assert.equal(keyFor(500, tab), sent);
});

test("gives another amount another key", () => {
  const tab = tabStorage();

  assert.notEqual(keyFor(500, tab), keyFor(1000, tab));
});

test("gives a new key once the tip is sent", () => {
  const tab = tabStorage();
  const sent = keyFor(500, tab);

  forgetKey(tab);
  assert.notEqual(keyFor(500, tab), sent);
});

test("gives another tab another key", () => {
  // Known limit: a new tab knows nothing of the first one.
  assert.notEqual(keyFor(500, tabStorage()), keyFor(500, tabStorage()));
});
