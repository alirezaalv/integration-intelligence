import Link from "next/link";
import { Database, FlaskConical, SlidersHorizontal } from "lucide-react";
import { cn } from "@/lib/utils";
import { Evaluations } from "./evaluations";
import { KnowledgeBase } from "./knowledge-base";
import { SettingsView } from "./settings-view";

const TABS = [
  { key: "knowledge", href: "/knowledge", label: "Knowledge base", icon: Database, hint: "The internal documents the agent searches." },
  { key: "evaluations", href: "/evaluations", label: "Evaluations", icon: FlaskConical, hint: "How well the agent matches answers written by hand." },
  { key: "settings", href: "/settings", label: "Configuration", icon: SlidersHorizontal, hint: "How the app is set up. Read-only: edit .env and restart the backend to change it." },
] as const;

type TabKey = (typeof TABS)[number]["key"];

/** Knowledge base, evaluations and configuration on one page. Each tab has its own URL. */
export function SettingsPage({ tab }: { tab: TabKey }) {
  const current = TABS.find((t) => t.key === tab)!;
  return (
    <div className="mx-auto w-full max-w-6xl space-y-4 px-4 py-6">
      <div>
        <h1 className="text-xl font-semibold">Settings</h1>
        <p className="text-sm text-muted-foreground">{current.hint}</p>
      </div>
      <nav aria-label="Settings sections" className="flex w-fit max-w-full gap-1 overflow-x-auto rounded-lg bg-muted p-[3px] text-sm">
        {TABS.map(({ key, href, label, icon: Icon }) => (
          <Link
            key={key}
            href={href}
            aria-current={key === tab ? "page" : undefined}
            className={cn(
              "flex items-center gap-1.5 rounded-md px-3 py-1 font-medium whitespace-nowrap text-foreground/60 hover:text-foreground",
              key === tab && "bg-background text-foreground shadow-sm",
            )}
          >
            <Icon className="size-4" /> {label}
          </Link>
        ))}
      </nav>
      {tab === "knowledge" && <KnowledgeBase />}
      {tab === "evaluations" && <Evaluations />}
      {tab === "settings" && <SettingsView />}
    </div>
  );
}
