import { useState } from "react";

import type { Stats } from "@/lib/api";
import { formatMonth, formatWeekday } from "@/lib/day";
import { formatCents } from "@/lib/money";

import { LineChart } from "./line-chart";
import { type Choice, PeriodChoice } from "./period-choice";

type Scale = "daily" | "monthly";

const SCALES: Choice<Scale>[] = [
  { value: "daily", label: "Semaine" },
  { value: "monthly", label: "Année" },
];

const LABELS: Record<Scale, (first: string) => string> = {
  daily: formatWeekday,
  monthly: formatMonth,
};

export function HistorySection({ stats, today }: { stats: Stats; today: string }) {
  const [scale, setScale] = useState<Scale>("daily");

  // Days to come keep their place on the axis, but have no value: not zero.
  const points = stats[scale].map((point) => ({
    label: LABELS[scale](point.first),
    cents: point.first <= today ? point.cents : null,
  }));

  return (
    <section className="card">
      <h2>Historique</h2>
      <PeriodChoice label="Échelle" choices={SCALES} value={scale} onChange={setScale} />

      <LineChart points={points} />

      <details>
        <summary>Voir les chiffres</summary>
        <table>
          <tbody>
            {points.map((point) => (
              <tr key={point.label}>
                <td>{point.label}</td>
                <td className="amount">
                  {point.cents === null ? "–" : formatCents(point.cents)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  );
}
