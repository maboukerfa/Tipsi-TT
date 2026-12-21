import { TipStatus } from "@/lib/api";

/** A tip's status. Payouts have their own. */
export const STATUS_LABELS: Record<TipStatus, string> = {
  [TipStatus.Pending]: "En attente",
  [TipStatus.Confirmed]: "Confirmé",
  [TipStatus.Refused]: "Refusé",
  [TipStatus.Held]: "À vérifier",
};
