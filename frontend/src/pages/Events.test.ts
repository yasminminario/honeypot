import { expect, test } from "vitest";
import { outcome } from "./Events";

test("distinguishes simulated login outcomes from connection events", () => {
  expect(outcome(true)).toBe("Simulated success");
  expect(outcome(false)).toBe("Failed");
  expect(outcome(null)).toBe("—");
});
