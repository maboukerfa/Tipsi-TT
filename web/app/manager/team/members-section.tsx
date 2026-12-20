import { useState } from "react";

import { archiveMember, type Member, type Staff } from "@/lib/api";
import { formatDate } from "@/lib/day";

import { type Column, DataTable } from "../data-table";

const ACTIVE = "Actif";
const ARCHIVED = "Archivé";

type Props = {
  staff: Staff;
  change: (action: () => Promise<void>) => Promise<void>;
  onEdit: (memberId: number) => void;
};

export function MembersSection({ staff, change, onEdit }: Props) {
  // Archiving has no undo, so it takes two clicks.
  const [confirmingId, setConfirmingId] = useState<number | null>(null);

  async function archive(memberId: number) {
    if (confirmingId !== memberId) {
      setConfirmingId(memberId);
      return;
    }

    setConfirmingId(null);
    await change(() => archiveMember(memberId));
  }

  const fullName = (member: Member) => `${member.first_name} ${member.last_name}`.trim();
  const teamName = (member: Member) =>
    staff.teams.find((team) => team.id === member.team)?.name ?? "–";

  const columns: Column<Member>[] = [
    {
      id: "name",
      label: "Nom",
      value: fullName,
      // Archived people too: without an IBAN, their last tips cannot be paid.
      cell: (member) => (
        <button
          type="button"
          className="link"
          title="Modifier"
          onClick={() => onEdit(member.id)}
        >
          {fullName(member)}
        </button>
      ),
    },
    {
      id: "team",
      label: "Équipe",
      value: teamName,
      cell: teamName,
      options: staff.teams.map((team) => team.name),
    },
    {
      id: "email",
      label: "Email",
      className: "hidden-on-phone",
      value: (member) => member.email,
      cell: (member) => member.email || "–",
    },
    {
      id: "start",
      label: "Début",
      className: "hidden-on-phone",
      value: (member) => member.start_date ?? "",
      cell: (member) => (member.start_date ? formatDate(member.start_date) : "–"),
    },
    {
      id: "status",
      label: "Statut",
      value: (member) => (member.archived_on ? ARCHIVED : ACTIVE),
      cell: (member) =>
        member.archived_on ? (
          <span className="archived">
            {ARCHIVED} le {formatDate(member.archived_on)}
          </span>
        ) : (
          <button
            type="button"
            className="small"
            aria-label={`Archiver ${fullName(member)}`}
            onClick={() => archive(member.id)}
            onBlur={() => setConfirmingId(null)}
          >
            {confirmingId === member.id ? "Confirmer ?" : "Archiver"}
          </button>
        ),
      options: [ACTIVE, ARCHIVED],
    },
  ];

  return (
    <section className="card members">
      <h2>Membres</h2>
      {staff.members.length === 0 ? (
        <p className="hint">Personne dans l&apos;équipe.</p>
      ) : (
        <DataTable
          rows={staff.members}
          columns={columns}
          initialSort={{ id: "name", direction: "ascending" }}
        />
      )}
    </section>
  );
}
