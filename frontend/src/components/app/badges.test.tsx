import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ClassificationBadge, ReadinessBadge } from "./badges";

describe("badges", () => {
  it("labels missing documentation distinctly from explicit unsupported", () => {
    render(
      <>
        <ClassificationBadge value="NOT_DOCUMENTED" />
        <ClassificationBadge value="EXPLICITLY_UNSUPPORTED" />
      </>,
    );
    expect(screen.getByText("Not documented")).toBeInTheDocument();
    expect(screen.getByText(/unsupported/i)).toBeInTheDocument();
    expect(screen.getByText("Not documented").className).not.toEqual(screen.getByText(/unsupported/i).className);
  });
  it("renders readiness state", () => {
    render(<ReadinessBadge value="Needs clarification" />);
    expect(screen.getByText("Needs clarification")).toBeInTheDocument();
  });
});
