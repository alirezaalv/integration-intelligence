import Link from "next/link";
import { Suspense } from "react";
import { Boxes } from "lucide-react";
import { ActiveNavLinks, NavLinks } from "./nav-links";

export function AppHeader() {
  return (
    <header className="sticky top-0 z-40 border-b bg-background/95 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-[1600px] items-center gap-6 px-4">
        <Link href="/" className="flex shrink-0 items-center gap-2 whitespace-nowrap font-semibold tracking-tight">
          <span className="flex size-7 items-center justify-center rounded-md bg-primary text-primary-foreground">
            <Boxes className="size-4" />
          </span>
          <span className="hidden sm:inline">Integration Intelligence</span>
        </Link>
        <Suspense fallback={<NavLinks />}>
          <ActiveNavLinks />
        </Suspense>
      </div>
    </header>
  );
}

