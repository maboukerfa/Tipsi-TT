const NOON = "T12:00:00Z";
const RESTAURANT_ZONE = "Europe/Paris";

/** "2026-12-31", 1 -> "2027-01-01" */
export function addDays(day: string, count: number): string {
  // Noon in UTC: no clock change can move it to another day.
  const date = new Date(day + NOON);
  date.setUTCDate(date.getUTCDate() + count);

  return date.toISOString().slice(0, 10);
}

/** "2026-12", 1 -> "2027-01" */
export function addMonths(month: string, count: number): string {
  const date = new Date(`${month}-01${NOON}`);
  date.setUTCMonth(date.getUTCMonth() + count);

  return date.toISOString().slice(0, 7);
}

/** "2026-12-14" -> "14 déc." */
export function formatDay(day: string): string {
  return format(day, { day: "numeric", month: "short" });
}

/** "2026-01-05" -> "5 janv. 2026" */
export function formatDate(day: string): string {
  return format(day, { day: "numeric", month: "short", year: "numeric" });
}

/** "2026-12-14" -> "lun. 14" */
export function formatWeekday(day: string): string {
  return format(day, { weekday: "short", day: "numeric" });
}

/** "2026-12-01" -> "déc." */
export function formatMonth(day: string): string {
  return format(day, { month: "short" });
}

/** "2026-12" -> "décembre 2026" */
export function formatWholeMonth(month: string): string {
  return format(`${month}-01`, { month: "long", year: "numeric" });
}

function format(day: string, options: Intl.DateTimeFormatOptions): string {
  return new Date(day + NOON).toLocaleDateString("fr-FR", { ...options, timeZone: "UTC" });
}

/** An API time -> "23:30", on the restaurant's clock. */
export function formatTime(moment: string): string {
  return new Date(moment).toLocaleTimeString("fr-FR", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: RESTAURANT_ZONE,
  });
}

/** An API time -> "23:30:05": events of a tip can be a second apart. */
export function formatTimeWithSeconds(moment: string): string {
  return new Date(moment).toLocaleTimeString("fr-FR", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    timeZone: RESTAURANT_ZONE,
  });
}
