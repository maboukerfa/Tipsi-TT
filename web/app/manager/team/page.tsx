"use client";

import { useState } from "react";

import { getStaff } from "@/lib/api";

import { ErrorMessage, Loading } from "../messages";
import { useLive } from "../use-live";
import { MemberForm } from "./member-form";
import { MembersSection } from "./members-section";
import { TeamsSection } from "./teams-section";

export default function MembersPage() {
  const { data: staff, error, change } = useLive(getStaff);

  // null = the form adds someone new.
  const [editedId, setEditedId] = useState<number | null>(null);

  if (!staff) {
    return <Loading error={error} />;
  }

  const edited = staff.members.find((member) => member.id === editedId) ?? null;
  return (
    <>
      <ErrorMessage text={error} />

      <div className="columns wide-list">
        <div className="column">
          <MembersSection staff={staff} change={change} onEdit={setEditedId} />
        </div>
        <div className="column">
          {/* Another person means another form. */}
          <MemberForm
            key={edited?.id}
            member={edited}
            staff={staff}
            change={change}
            onDone={() => setEditedId(null)}
          />
          <TeamsSection staff={staff} change={change} />
        </div>
      </div>
    </>
  );
}
