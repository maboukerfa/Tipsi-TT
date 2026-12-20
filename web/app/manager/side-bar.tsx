import Link from "next/link";

import { PayoutIcon, StatsIcon, TeamIcon } from "./icons";

const TABS = [
  { href: "/manager", label: "Statistiques", Icon: StatsIcon },
  { href: "/manager/team", label: "Équipe", Icon: TeamIcon },
  { href: "/manager/payouts", label: "Versements", Icon: PayoutIcon },
];

/** The last match: "/manager/team/planning" also starts with "/manager". */
export function findTab(path: string) {
  return TABS.findLast((tab) => path.startsWith(tab.href));
}

/** On the left of a computer, on top of a phone. */
export function SideBar({ path }: { path: string }) {
  return (
    <nav className="side-bar" aria-label="Espace gérant">
      {TABS.map(({ href, label, Icon }) => (
        <Link
          key={href}
          href={href}
          className="icon"
          aria-current={href === findTab(path)?.href ? "page" : undefined}
        >
          <Icon /> {label}
        </Link>
      ))}
    </nav>
  );
}
