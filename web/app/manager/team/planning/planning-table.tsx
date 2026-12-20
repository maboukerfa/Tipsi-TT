import { useEffect, useRef, useState } from "react";

import { type PlannedMember, Presence, setPresence, type Shift, type WeekPlan } from "@/lib/api";
import { addDays, formatWeekday } from "@/lib/day";

import { SHIFT_LABELS } from "../../shift-labels";

const DAYS = [0, 1, 2, 3, 4, 5, 6];

/** One box of a row. */
type Slot = { key: string; day: string; shift: Shift; startsDay: boolean };

type Props = {
  week: WeekPlan;
  change: (action: () => Promise<void>) => Promise<void>;
};

/**
 *            | lun. 14 | mar. 15 | ...
 *            | M    S  | M    S  |
 *   Cuisine
 *   David    | x       |      x  |
 */
export function PlanningTable({ week, change }: Props) {
  // Several boxes can be clicked before the first answer.
  const [saving, setSaving] = useState<string[]>([]);

  // A phone shows two days at once: start on today.
  const todayCell = useRef<HTMLTableCellElement>(null);
  useEffect(() => {
    todayCell.current?.scrollIntoView({ inline: "center", block: "nearest" });
  }, [week.first]);

  const { shifts, today } = week;
  const days = DAYS.map((offset) => addDays(week.first, offset));
  const slots: Slot[] = days.flatMap((day) =>
    shifts.map((shift, index) => ({ key: `${day} ${shift}`, day, shift, startsDay: index === 0 })),
  );

  const groups = [...week.teams, { id: null, name: "Sans équipe" }]
    .map((team) => ({
      ...team,
      members: week.members.filter((member) => member.team === team.id),
    }))
    .filter((team) => team.members.length > 0);

  async function toggle(member: PlannedMember, slot: Slot) {
    const presence = isPlanned(member, slot) ? Presence.Absent : Presence.Present;
    const box = `${member.id} ${slot.key}`;

    setSaving((boxes) => [...boxes, box]);
    await change(() => setPresence(slot.day, slot.shift, member.id, presence));
    setSaving((boxes) => boxes.filter((other) => other !== box));
  }

  const look = (slot: Slot) =>
    [slot.startsDay && "starts-day", slot.day === today && "today"].filter(Boolean).join(" ");

  if (groups.length === 0) {
    return <p className="hint">Personne dans l&apos;équipe.</p>;
  }

  return (
    <div className="card planning">
      <table>
        <thead>
          <tr>
            <th className="who" rowSpan={shifts.length > 1 ? 2 : 1}>
              Nom
            </th>
            {days.map((day) => (
              <th
                key={day}
                ref={day === today ? todayCell : undefined}
                colSpan={shifts.length}
                className={day === today ? "starts-day today" : "starts-day"}
                aria-current={day === today ? "date" : undefined}
              >
                {formatWeekday(day)}
              </th>
            ))}
          </tr>
          {shifts.length > 1 && (
            <tr>
              {slots.map((slot) => (
                <th key={slot.key} className={look(slot)}>
                  <abbr title={SHIFT_LABELS[slot.shift]}>{SHIFT_LABELS[slot.shift][0]}</abbr>
                </th>
              ))}
            </tr>
          )}
        </thead>
        {groups.map((team) => (
          <tbody key={team.id}>
            <tr>
              <th className="who group">{team.name}</th>
              <td colSpan={slots.length} />
            </tr>
            {team.members.map((member) => (
              <tr key={member.id}>
                <th scope="row" className="who">
                  {member.name}
                  {member.archived_on && <span className="hint"> (archivé)</span>}
                </th>
                {slots.map((slot) => (
                  <td key={slot.key} className={look(slot)}>
                    <label>
                      <input
                        type="checkbox"
                        aria-label={`${member.name}, ${formatWeekday(slot.day)}, ${SHIFT_LABELS[slot.shift]}`}
                        checked={isPlanned(member, slot)}
                        disabled={
                          saving.includes(`${member.id} ${slot.key}`) ||
                          hasLeft(member, slot) ||
                          week.locked.includes(slot.day)
                        }
                        onChange={() => toggle(member, slot)}
                      />
                    </label>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        ))}
      </table>
    </div>
  );
}

/** Nobody can be planned after the day they were archived. */
function hasLeft(member: PlannedMember, { day }: Slot): boolean {
  return member.archived_on !== null && day > member.archived_on;
}

function isPlanned(member: PlannedMember, { day, shift }: Slot): boolean {
  return member.planned.some((planned) => planned.day === day && planned.shift === shift);
}
