import type { ReactNode } from "react";

import type { DaySummary } from "@/lib/api";
import { formatCents } from "@/lib/money";

import { SHIFT_LABELS } from "./shift-labels";

export function KeyFigures({ summary }: { summary: DaySummary }) {
  const { shifts } = summary;
  const perShift = shifts.map(
    (pot) => `${SHIFT_LABELS[pot.shift]}\u00a0${formatCents(pot.pot_cents)}`,
  );

  return (
    <section className="figures">
      <h2>Chiffres clés</h2>
      <Figure
        label="Pourboires du jour"
        cents={summary.pot_cents}
        detail={shifts.length > 1 ? perShift.join(" · ") : undefined}
      >
        <circle cx="12" cy="12" r="8" />
        <path d="M14.5 9.5a3.5 3.5 0 1 0 0 5M8 11h4M8 13h4" />
      </Figure>
      <Figure label="De la veille" cents={summary.stats.previous_day_cents}>
        <circle cx="12" cy="12" r="8" />
        <path d="M12 8v4l-3 2" />
      </Figure>
      <Figure label="Du mois" cents={summary.stats.month.pot_cents}>
        <rect x="4" y="6" width="16" height="14" rx="2" />
        <path d="M4 11h16M8 4v4M16 4v4" />
      </Figure>
    </section>
  );
}

type FigureProps = { label: string; cents: number; detail?: string; children: ReactNode };

function Figure({ label, cents, detail, children }: FigureProps) {
  return (
    <p className="card figure">
      <svg viewBox="0 0 24 24" aria-hidden>
        {children}
      </svg>
      <span>
        <span className="hint">{label}</span>
        <strong>{formatCents(cents)}</strong>
        {detail && <span className="hint">{detail}</span>}
      </span>
    </p>
  );
}
