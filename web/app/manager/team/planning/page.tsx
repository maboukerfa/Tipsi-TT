"use client";

import { useCallback, useState } from "react";

import { getWeek } from "@/lib/api";
import { addDays, formatDate, formatDay } from "@/lib/day";

import { useChosenDay } from "../../context";
import { ErrorMessage, Loading } from "../../messages";
import { useLive } from "../../use-live";
import { PlanningTable } from "./planning-table";

const WEEK = 7;

export default function PlanningPage() {
  // Opens on the week of the statistics, then moves alone: it can go to the future.
  const { day } = useChosenDay();
  const [weekDay, setWeekDay] = useState(day);
  const {
    data: week,
    error,
    change,
  } = useLive(useCallback(() => getWeek(weekDay), [weekDay]));

  if (!week) {
    return <Loading error={error} />;
  }

  return (
    <>
      <div className="day">
        <button
          type="button"
          className="small"
          aria-label="Semaine précédente"
          onClick={() => setWeekDay(addDays(week.first, -WEEK))}
        >
          ←
        </button>
        <h2>
          {formatDay(week.first)} – {formatDate(week.last)}
        </h2>
        <button
          type="button"
          className="small"
          aria-label="Semaine suivante"
          onClick={() => setWeekDay(addDays(week.first, WEEK))}
        >
          →
        </button>
      </div>

      <ErrorMessage text={error} />
      <PlanningTable week={week} change={change} />
      <p className="hint">
        Coché = présent : la personne partage les pourboires du service. Décochez-la si elle
        n&apos;est pas venue.
        {week.locked.length > 0 && " Les jours d'un mois déjà versé sont bloqués."}
      </p>
    </>
  );
}
