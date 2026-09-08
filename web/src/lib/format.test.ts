import { describe, expect, it } from "vitest";

import { formatDate, formatDateTime, todayLocal } from "./dates";
import { composePlate, formatPhone } from "./format";

describe("format", () => {
  it("formats Tunisian phones", () => {
    expect(formatPhone("+21620123456")).toBe("+216 20 123 456");
    expect(formatPhone(null)).toBe("—");
  });
  it("composes a structured plate with the Arabic token", () => {
    expect(composePlate(" 123 ", "4567")).toBe("123 تونس 4567");
  });
  it("renders dates in Africa/Tunis", () => {
    expect(formatDate("2026-09-12")).toContain("2026");
    // 23:30 UTC = 00:30 le lendemain à Tunis (UTC+1).
    expect(formatDateTime("2026-09-12T23:30:00Z")).toContain("13");
    expect(todayLocal()).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });
});
