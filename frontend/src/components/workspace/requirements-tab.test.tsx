import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import fixture from "@/test/fixtures/payments-assessment.json";
import type { Assessment } from "@/lib/types";
import { renderWithProviders } from "@/test/render";
import { RequirementsTab } from "./requirements-tab";

// Fixture: an assessment produced by a real deterministic run of the payments demo (not hand-written).
const a = fixture as unknown as Assessment;

describe("RequirementsTab", () => {
  it("renders one row per requirement with its classification", () => {
    renderWithProviders(<RequirementsTab a={a} projectId="p" runId="r" runStartedAt="2026-01-01" reviews={{}} />, a);
    const cancel = a.capability_mapping.find((m) => m.requirement.toLowerCase().includes("cancel"))!;
    const row = screen.getByTestId(`mapping-${cancel.requirement_id}`);
    expect(within(row).getByText("Not documented")).toBeInTheDocument();
    expect(within(row).getAllByText(/No cancellation endpoint/).length).toBeGreaterThan(0);
    expect(screen.getAllByTestId(/^mapping-REQ-/)).toHaveLength(a.capability_mapping.length);
  });

  it("opens the evidence drawer with resolvable sources", async () => {
    renderWithProviders(<RequirementsTab a={a} projectId="p" runId="r" runStartedAt="2026-01-01" reviews={{}} />, a);
    const initiate = a.capability_mapping.find((m) => m.requirement.toLowerCase().includes("initiate"))!;
    const row = screen.getByTestId(`mapping-${initiate.requirement_id}`);
    await userEvent.click(within(row).getByRole("button", { name: /sources?/i }));
    const firstId = initiate.evidence_ids[0];
    expect(await screen.findByText(firstId)).toBeInTheDocument();
  });
});
