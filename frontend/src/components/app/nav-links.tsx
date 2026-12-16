"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Plus, Settings2 } from "lucide-react";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/", label: "New analysis", icon: Plus, match: (p: string) => p === "/" || p.startsWith("/projects") },
  { href: "/knowledge", label: "Settings", icon: Settings2, match: (p: string) => ["/knowledge", "/evaluations", "/settings"].some((x) => p.startsWith(x)) },
];

export function NavLinks({ pathname }: { pathname?: string }) {
  return (
    <nav className="flex min-w-0 items-center gap-1 overflow-x-auto text-sm">
      {NAV.map(({ href, label, icon: Icon, match }) => (
        <Link
          key={href}
          href={href}
          title={label}
          aria-label={label}
          className={cn(
            "flex items-center gap-1.5 whitespace-nowrap rounded-md px-2.5 py-1.5 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground",
            pathname && match(pathname) && "bg-muted text-foreground font-medium",
          )}
        >
          <Icon className="size-4 shrink-0" />
          <span className="hidden md:inline">{label}</span>
        </Link>
      ))}
    </nav>
  );
}

export function ActiveNavLinks() {
  return <NavLinks pathname={usePathname()} />;
}
