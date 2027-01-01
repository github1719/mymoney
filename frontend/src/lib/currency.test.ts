import { describe, expect, it } from "vitest";
import { formatInrFromPaise } from "./currency";

describe("formatInrFromPaise", () => {
  it("formats INR values using Indian numbering", () => {
    expect(formatInrFromPaise(30000)).toBe("₹300.00");
    expect(formatInrFromPaise(9500000)).toBe("₹95,000.00");
    expect(formatInrFromPaise(123456789)).toBe("₹12,34,567.89");
    expect(formatInrFromPaise(-50025)).toBe("-₹500.25");
  });
});
