import assert from "node:assert/strict";
import { test } from "node:test";

import {
  addDays,
  addMonths,
  formatDate,
  formatDay,
  formatMonth,
  formatTime,
  formatTimeWithSeconds,
  formatWeekday,
  formatWholeMonth,
} from "./day.ts";

test("moves across months, years and clock changes", () => {
  assert.equal(addDays("2026-12-17", -1), "2026-12-16");
  assert.equal(addDays("2026-12-31", 1), "2027-01-01");
  assert.equal(addDays("2028-02-28", 1), "2028-02-29");
  assert.equal(addDays("2026-03-28", 1), "2026-03-29");
  assert.equal(addDays("2026-10-25", 1), "2026-10-26");
});

test("moves from month to month", () => {
  assert.equal(addMonths("2026-11", 1), "2026-12");
  assert.equal(addMonths("2026-12", 1), "2027-01");
  assert.equal(addMonths("2026-01", -1), "2025-12");
});

test("shows times on the Paris clock", () => {
  assert.equal(formatTime("2026-12-17T23:30:00Z"), "00:30");
  assert.equal(formatTime("2026-07-01T12:05:00+02:00"), "12:05");
});

test("shows seconds, from the API's microseconds", () => {
  assert.equal(formatTimeWithSeconds("2026-12-17T10:02:14.502000+01:00"), "10:02:14");
  assert.equal(formatTimeWithSeconds("2026-12-17T23:30:05Z"), "00:30:05");
});

test("shows days in French", () => {
  assert.equal(formatDay("2026-12-14"), "14 déc.");
  assert.equal(formatDate("2026-01-05"), "5 janv. 2026");
  assert.equal(formatWeekday("2026-12-14"), "lun. 14");
  assert.equal(formatMonth("2026-12-01"), "déc.");
  assert.equal(formatWholeMonth("2026-12"), "décembre 2026");
});
