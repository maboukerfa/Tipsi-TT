import { addDays } from "@/lib/day";

type Props = { day: string; today: string; onChoose: (day: string) => void };

export function DayPicker({ day, today, onChoose }: Props) {
  // The date field can be emptied, or typed past today.
  function choose(chosen: string) {
    if (chosen && chosen <= today) {
      onChoose(chosen);
    }
  }

  return (
    <div className="day">
      <button type="button" className="small" onClick={() => choose(addDays(day, -1))}>
        <span aria-hidden>←</span> <span className="hidden-on-phone">Veille</span>
      </button>
      <input
        type="date"
        aria-label="Jour"
        value={day}
        max={today}
        onChange={(event) => choose(event.target.value)}
      />
      <button
        type="button"
        className="small"
        disabled={day === today}
        onClick={() => choose(addDays(day, 1))}
      >
        <span className="hidden-on-phone">Lendemain</span> <span aria-hidden>→</span>
      </button>
    </div>
  );
}
