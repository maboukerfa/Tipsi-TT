// The only place that talks to the API. Pages call these functions.

export enum TipStatus {
  Pending = "PENDING",
  Confirmed = "CONFIRMED",
  Refused = "REFUSED",

  /** Confirmed by the provider for another amount: for a human to check. In no pot. */
  Held = "HELD",
}

export enum HttpStatus {
  NoContent = 204,
  Unauthorized = 401,
  Forbidden = 403,
  NotFound = 404,
}

export enum Presence {
  Present = "PUT",
  Absent = "DELETE",
}

export enum Shift {
  Morning = "MORNING",
  Evening = "EVENING",
}

export enum PayoutStatus {
  Due = "DUE",
  Pending = "PENDING",
  Confirmed = "CONFIRMED",
  Refused = "REFUSED",
}

export enum MonthState {
  Running = "RUNNING",
  Open = "OPEN",
  Closed = "CLOSED",
}

export enum TipMark {
  Paid = "PAID",
  Partly = "PARTLY",
  Due = "DUE",

  /** Confirmed after the month was closed: in no payout. */
  Late = "LATE",
}

/** What happened to a tip, as the server logged it. */
export enum EventKind {
  /** Payment asked of the provider, once per call: a customer's retry adds one. */
  Requested = "REQUESTED",

  /** The provider never got that call, or refused it: the customer saw an error. */
  Unreachable = "UNREACHABLE",

  /** Sent, but no answer came back: maybe charged, left pending. */
  Unanswered = "UNANSWERED",

  /** The provider's webhook settled the tip. */
  Webhook = "WEBHOOK",

  /** The same result again: ignored. */
  Duplicate = "DUPLICATE",

  /** Another result after the tip was settled: ignored. */
  Conflict = "CONFLICT",

  /** No webhook came: the reconciler asked the provider and settled the tip. */
  Reconciled = "RECONCILED",

  /** The reconciler refused it, unknown to the provider: nobody was charged. */
  Unknown = "UNKNOWN",

  /** Confirmed for another amount than ours: held. */
  Mismatch = "MISMATCH",
}

export type Tip = {
  id: string;
  amount_cents: number;
  status: TipStatus;
};

export type DayTip = Tip & { shift: Shift; created_at: string };

export type TipEvent = {
  kind: EventKind;

  /** The result it carried. Null = none, e.g. a payment request. */
  outcome: TipStatus | null;
  at: string;
};

export type Team = { id: number; name: string };

export type MemberDetails = {
  first_name: string;
  last_name: string;
  email: string;
  start_date: string | null;
  team: number | null;

  /** Sent only when typed: the API never gives it back. */
  iban?: string;
};

export type Member = Omit<MemberDetails, "iban"> & {
  id: number;

  /** The IBAN's last digits. Empty = none yet. */
  iban_end: string;

  /** The last day they can be planned. Null = still in the team. */
  archived_on: string | null;
};

export type Staff = { today: string; teams: Team[]; members: Member[] };

export type PlannedMember = {
  id: number;
  name: string;
  archived_on: string | null;
  team: number | null;
  planned: { day: string; shift: Shift }[];
};

export type WeekPlan = {
  first: string;
  last: string;
  today: string;
  shifts: Shift[];
  teams: Team[];
  members: PlannedMember[];

  /** Days of a month already paid. */
  locked: string[];
};

export type MemberTotal = {
  id: number;
  name: string;
  active: boolean;
  shifts: number;
  share_cents: number;
};

export type PeriodTotal = {
  first: string;
  last: string;
  pot_cents: number;
  unallocated_cents: number;
  members: MemberTotal[];
};

/** One dot of the chart: a day, or a month starting on `first`. */
export type Point = { first: string; cents: number };

export type Stats = {
  previous_day_cents: number;
  day: PeriodTotal;
  week: PeriodTotal;
  month: PeriodTotal;
  year: PeriodTotal;
  daily: Point[];
  monthly: Point[];
};

export type ShiftPot = {
  shift: Shift;
  pot_cents: number;
  unallocated_cents: number;

  /** Member ids. */
  present: number[];
};

export type DaySummary = {
  day: string;
  today: string;
  pot_cents: number;
  shifts: ShiftPot[];
  tips: DayTip[];
  stats: Stats;
};

export type Payout = {
  member: number;
  name: string;

  /** The last digits. Empty = no account yet. */
  account_end: string;
  amount_cents: number;
  status: PayoutStatus;
};

/** A tip has one share for each person on its shift, so several payouts. */
export type MarkedTip = {
  id: string;
  day: string;
  shift: Shift;
  created_at: string;
  amount_cents: number;
  mark: TipMark;

  /** Member ids. */
  paid_to: number[];
  owed_to: number[];
};

export type MonthPayouts = {
  /** "2026-11" */
  month: string;
  state: MonthState;
  pot_cents: number;
  paid_cents: number;

  /** Confirmed after the month was closed: nobody is paid for it. */
  late_cents: number;

  /** Tips that nobody shares. */
  unstaffed: { day: string; shift: Shift }[];

  /** They block paying, so 0 once closed. */
  pending_tips: number;
  payouts: Payout[];

  /** Empty until the month is closed. */
  tips: MarkedTip[];

  /** Other finished months with tips, never paid, oldest first. "2026-10" */
  unpaid_months: string[];
};

export class ApiError extends Error {
  constructor(readonly status: number) {
    super(`API answered ${status}`);
  }
}

// --- Customer

export const IDEMPOTENCY_HEADER = "Idempotency-Key";

/** Safe to call again with the same key: it stays one tip. The server makes its ID. */
export function createTip(key: string, amountCents: number, token: string): Promise<Tip> {
  return request(
    "POST",
    "/tips",
    { amount_cents: amountCents, token },
    { [IDEMPOTENCY_HEADER]: key },
  );
}

export function getTip(id: string): Promise<Tip> {
  return request("GET", `/tips/${encodeURIComponent(id)}`);
}

// --- Manager

export async function login(username: string, password: string): Promise<void> {
  // This call also sets the CSRF cookie that the login needs.
  await request("GET", "/session");
  await request("POST", "/login", { username, password });
}

export function logout(): Promise<void> {
  return request("POST", "/logout");
}

/** Without a day, the server picks the current one. */
export function getDay(day: string | null): Promise<DaySummary> {
  return request("GET", `/manager/days/${day ?? "today"}`);
}

/** Oldest first. */
export function getTipEvents(tipId: string): Promise<TipEvent[]> {
  return request("GET", `/manager/tips/${encodeURIComponent(tipId)}/events`);
}

/** The week of a day, Monday to Sunday. Without a day, the current week. */
export function getWeek(day: string | null): Promise<WeekPlan> {
  return request("GET", `/manager/weeks/${day ?? "today"}`);
}

export function setPresence(
  day: string,
  shift: Shift,
  memberId: number,
  presence: Presence,
): Promise<void> {
  return request(presence, `/manager/days/${day}/${shift}/attendance/${memberId}`);
}

export function getStaff(): Promise<Staff> {
  return request("GET", "/manager/members");
}

export function addMember(details: MemberDetails): Promise<void> {
  return request("POST", "/manager/members", details);
}

export function editMember(memberId: number, details: MemberDetails): Promise<void> {
  return request("PUT", `/manager/members/${memberId}`, details);
}

export function archiveMember(memberId: number): Promise<void> {
  return request("DELETE", `/manager/members/${memberId}`);
}

export function addTeam(name: string): Promise<void> {
  return request("POST", "/manager/teams", { name });
}

export function removeTeam(teamId: number): Promise<void> {
  return request("DELETE", `/manager/teams/${teamId}`);
}

/** Without a month, the last one that is over. */
export function getPayouts(month: string | null): Promise<MonthPayouts> {
  return request("GET", `/manager/payouts/${month ?? "last"}`);
}

/** Safe to call again: it only sends what is not paid yet. */
export function payMonth(month: string): Promise<void> {
  return request("POST", `/manager/payouts/${month}`);
}

// --- Shared

export function isLoggedOut(failure: unknown): boolean {
  return failure instanceof ApiError && failure.status === HttpStatus.Forbidden;
}

async function request<T>(
  method: string,
  path: string,
  body?: object,
  extraHeaders?: Record<string, string>,
): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    cache: "no-store",
    headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken(), ...extraHeaders },
    body: body && JSON.stringify(body),
  });

  if (!response.ok) {
    throw new ApiError(response.status);
  }
  if (response.status === HttpStatus.NoContent) {
    return undefined as T;
  }

  return response.json();
}

/** Django refuses a manager's change without it: another site cannot read it. */
function csrfToken(): string {
  return /(?:^|; )csrftoken=([^;]+)/.exec(document.cookie)?.[1] ?? "";
}
