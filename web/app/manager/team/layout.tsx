"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  { href: "/manager/team", label: "Membres" },
  { href: "/manager/team/planning", label: "Planning" },
];

export default function TeamLayout({ children }: LayoutProps<"/manager/team">) {
  const path = usePathname();

  return (
    <>
      <nav className="sub-tabs" aria-label="Équipe">
        {TABS.map(({ href, label }) => (
          <Link key={href} href={href} aria-current={href === path ? "page" : undefined}>
            {label}
          </Link>
        ))}
      </nav>
      {children}
    </>
  );
}
