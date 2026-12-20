"use client";

import { usePathname } from "next/navigation";
import { useState } from "react";

import { ChosenDayContext } from "./context";
import { Header } from "./header";
import { findTab, SideBar } from "./side-bar";

/**
 * What the tabs share. It stays in place when the tab changes, and so does the
 * chosen day.
 *
 *   +----------+---------------------------+
 *   | Stats    | title              icons  |
 *   | Équipe   |                           |
 *   |          | the tab                   |
 *   +----------+---------------------------+
 */
export default function ManagerLayout({ children }: LayoutProps<"/manager">) {
  const path = usePathname();
  const [day, setDay] = useState<string | null>(null);

  return (
    <div className="shell">
      <SideBar path={path} />

      <main className="wide-page">
        {/* Another page means another header, so an old error goes away. */}
        <Header key={path} title={findTab(path)?.label} />

        <ChosenDayContext value={{ day, setDay }}>{children}</ChosenDayContext>
      </main>
    </div>
  );
}
