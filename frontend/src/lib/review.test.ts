import { describe, expect, it } from "vitest";
import { isPending, latestReviews, requirementKey } from "./review";
import type { ReviewRecord } from "./types";

describe("requirementKey", () => {
  // Expected values produced by backend/app/analysis/builder.py::requirement_key
  it.each([
    ["Customers can cancel a pending transfer", "req:customers-can-cancel-a-pending-transfer"],
    ["  Prevent DUPLICATE transfers!! ", "req:prevent-duplicate-transfers"],
    ["Support multi-tenant (per-tenant) config", "req:support-multi-tenant-per-tenant-config"],
  ])("matches the backend for %j", (text, key) => {
    expect(requirementKey(text)).toBe(key);
  });
});

const review = (key: string, action: string, at: string): ReviewRecord =>
  ({ id: at, finding_key: key, finding_type: "mapping", action, value: null, comment: "", run_id: null, created_at: at }) as ReviewRecord;

describe("latestReviews / isPending", () => {
  it("keeps the most recent review per finding", () => {
    const out = latestReviews([review("REQ-1", "reject", "2026-01-02"), review("REQ-1", "approve", "2026-01-01")]);
    expect(out["REQ-1"].action).toBe("reject");
  });
  it("marks reviews made after the run started as pending", () => {
    expect(isPending(review("REQ-1", "approve", "2026-01-02T10:00"), "2026-01-02T09:00")).toBe(true);
    expect(isPending(review("REQ-1", "approve", "2026-01-02T08:00"), "2026-01-02T09:00")).toBe(false);
    expect(isPending(undefined, "2026-01-02T09:00")).toBe(false);
  });
});
