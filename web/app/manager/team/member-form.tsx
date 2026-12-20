import { type FormEvent, useState } from "react";

import {
  addMember,
  editMember,
  type Member,
  type MemberDetails,
  type Staff,
} from "@/lib/api";
import { isIban } from "@/lib/iban";

type Props = {
  /** null = someone new. */
  member: Member | null;
  staff: Staff;
  change: (action: () => Promise<void>) => Promise<void>;
  onDone: () => void;
};

export function MemberForm({ member, staff, change, onDone }: Props) {
  const [saving, setSaving] = useState(false);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const details = readDetails(new FormData(form));

    setSaving(true);
    await change(async () => {
      await (member ? editMember(member.id, details) : addMember(details));

      // Only after a success: an error must not empty the form.
      form.reset();
      onDone();
    });
    setSaving(false);
  }

  return (
    <section className="card member-form">
      <h2>{member ? "Modifier" : "Ajouter une personne"}</h2>

      <form onSubmit={save}>
        <div className="pair">
          <label className="field">
            Prénom
            <input
              name="first_name"
              maxLength={80}
              defaultValue={member?.first_name}
              // Below the list on a phone: this scrolls to it.
              autoFocus={member !== null}
              required
            />
          </label>
          <label className="field">
            Nom
            <input name="last_name" maxLength={80} defaultValue={member?.last_name} required />
          </label>
        </div>
        <label className="field">
          Email (facultatif)
          <input name="email" type="email" maxLength={254} defaultValue={member?.email} />
        </label>
        <label className="field">
          IBAN (pour verser ses pourboires)
          <input
            name="iban"
            maxLength={50}
            autoComplete="off"
            // Never sent back by the API: empty keeps the saved one.
            placeholder={member?.iban_end ? `•••• ${member.iban_end}, vide = inchangé` : undefined}
            onChange={(event) => checkIban(event.currentTarget)}
          />
        </label>
        <div className="pair">
          <label className="field">
            Équipe
            <select name="team" defaultValue={member?.team ?? ""}>
              <option value="">Sans équipe</option>
              {staff.teams.map((team) => (
                <option key={team.id} value={team.id}>
                  {team.name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Date de début
            <input
              name="start_date"
              type="date"
              defaultValue={member ? (member.start_date ?? "") : staff.today}
              required
            />
          </label>
        </div>

        <div className="actions">
          <button type="submit" disabled={saving}>
            {member ? "Enregistrer" : "Ajouter"}
          </button>
          {member && (
            <button type="button" className="small" onClick={onDone}>
              Annuler
            </button>
          )}
        </div>
      </form>
    </section>
  );
}

/** The browser shows this message, and does not send the form. */
function checkIban(input: HTMLInputElement) {
  const ok = input.value.trim() === "" || isIban(input.value);
  input.setCustomValidity(ok ? "" : "IBAN incorrect : vérifiez les chiffres.");
}

function readDetails(data: FormData): MemberDetails {
  const text = (name: string) => String(data.get(name));
  const details: MemberDetails = {
    first_name: text("first_name"),
    last_name: text("last_name"),
    email: text("email"),
    start_date: text("start_date"),
    team: Number(text("team")) || null,
  };

  // Left empty: the API keeps the IBAN it has.
  const iban = text("iban").trim();
  if (iban !== "") {
    details.iban = iban;
  }

  return details;
}
