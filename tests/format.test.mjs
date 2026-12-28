// Run with: node --test tests/*.mjs

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  decimalsOf,
  fromWallClock,
  parseDecimal,
  toDecimal,
  toWallClock,
} from "../frontend/format.js";

test("money converts to the smallest unit and back", () => {
  for (const [text, decimals, units] of [
    ["1.15", 2, 115], // 1.15 * 100 is not exactly 115
    ["0.07", 2, 7],
    ["1000000000.00", 2, 100000000000], // the most the API accepts
    ["500", 0, 500],
    ["1.005", 3, 1005],
  ]) {
    assert.equal(parseDecimal(text, decimals), units);
    assert.equal(toDecimal(units, decimals), text);
  }
  assert.equal(parseDecimal(" 12.5 ", 2), 1250);
});

test("anything unclear is refused instead of guessed", () => {
  for (const text of ["", "-5", "1,50", "1,000", "1.234", "1e3", ".5", "5.", "abc"]) {
    assert.throws(() => parseDecimal(text, 2), /Write it like 12\.50/);
  }
  assert.throws(() => parseDecimal("1.5", 0), /Write it like 12\./);
});

test("currencies have different numbers of decimals", () => {
  assert.deepEqual(["INR", "JPY", "KWD"].map(decimalsOf), [2, 0, 3]);
});

test("times are read in the trip's timezone", () => {
  for (const [text, zone, moment] of [
    ["2027-01-05T09:00", "Asia/Kolkata", "2027-01-05T03:30:00.000Z"],
    ["2027-01-05T00:00", "Asia/Tokyo", "2027-01-04T15:00:00.000Z"],
    ["2027-01-15T09:00", "America/New_York", "2027-01-15T14:00:00.000Z"],
    ["2027-07-15T09:00", "America/New_York", "2027-07-15T13:00:00.000Z"],
  ]) {
    assert.equal(fromWallClock(text, zone), moment);
    assert.equal(toWallClock(moment, zone), text);
  }
});

test("times survive there and back around every clock change", () => {
  // Between them: both hemispheres, a 30 minute change and offsets of 45 minutes
  for (const [zone, ...days] of [
    ["America/New_York", "2027-03-14", "2027-11-07"],
    ["Europe/London", "2027-03-28", "2027-10-31"],
    ["Australia/Lord_Howe", "2027-04-04", "2027-10-03"],
    ["Pacific/Chatham", "2027-04-04", "2027-09-26"],
  ]) {
    for (const day of days) {
      // Every half hour from the day before until the day after
      for (let hours = -24; hours < 48; hours += 0.5) {
        const moment = Date.parse(`${day}T00:00Z`) + hours * 60 * 60 * 1000;
        const shown = toWallClock(moment, zone);
        // When clocks go back, one time happens twice. Either moment is right then, so
        // this compares what the clock shows.
        assert.equal(toWallClock(fromWallClock(shown, zone), zone), shown);
      }
    }
  }
});
