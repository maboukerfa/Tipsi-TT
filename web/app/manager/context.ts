import { createContext, useContext } from "react";

type ChosenDay = {
  /** null = today, so the page moves to the next day by itself at 05:00. */
  day: string | null;
  setDay: (day: string | null) => void;
};

/** The day the manager looks at. Kept by the layout when the tab changes. */
export const ChosenDayContext = createContext<ChosenDay | null>(null);

export function useChosenDay(): ChosenDay {
  const chosen = useContext(ChosenDayContext);
  if (!chosen) {
    throw new Error("useChosenDay works only inside the manager layout");
  }

  return chosen;
}
