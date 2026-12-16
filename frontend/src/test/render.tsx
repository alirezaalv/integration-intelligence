import type { ReactElement } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { TooltipProvider } from "@/components/ui/tooltip";
import { EvidenceProvider } from "@/components/app/evidence";
import type { Assessment } from "@/lib/types";

export function renderWithProviders(ui: ReactElement, assessment?: Assessment) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <TooltipProvider>{assessment ? <EvidenceProvider assessment={assessment}>{ui}</EvidenceProvider> : ui}</TooltipProvider>
    </QueryClientProvider>,
  );
}
