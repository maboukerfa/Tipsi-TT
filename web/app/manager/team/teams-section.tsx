import { type FormEvent, useState } from "react";

import { addTeam, removeTeam, type Staff } from "@/lib/api";

type Props = {
  staff: Staff;
  change: (action: () => Promise<void>) => Promise<void>;
};

export function TeamsSection({ staff, change }: Props) {
  const [name, setName] = useState("");

  async function add(event: FormEvent) {
    event.preventDefault();
    await change(async () => {
      await addTeam(name);
      setName("");
    });
  }

  const sizeOf = (teamId: number) =>
    staff.members.filter((member) => !member.archived_on && member.team === teamId).length;

  return (
    <section className="card teams">
      <h2>Équipes</h2>
      <ul>
        {staff.teams.map((team) => (
          <li key={team.id}>
            {team.name}
            {sizeOf(team.id) > 0 ? (
              <span className="hint">{sizeOf(team.id)} pers.</span>
            ) : (
              <button
                type="button"
                className="link"
                aria-label={`Supprimer ${team.name}`}
                onClick={() => change(() => removeTeam(team.id))}
              >
                Supprimer
              </button>
            )}
          </li>
        ))}
      </ul>

      <form className="add" onSubmit={add}>
        <input
          aria-label="Nouvelle équipe"
          placeholder="Nouvelle équipe"
          maxLength={80}
          value={name}
          onChange={(event) => setName(event.target.value)}
          required
        />
        <button type="submit" className="small">
          Ajouter
        </button>
      </form>
    </section>
  );
}
