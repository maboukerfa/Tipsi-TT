export type Choice<T> = { value: T; label: string };

type Props<T> = {
  label: string;
  choices: Choice<T>[];
  value: T;
  onChange: (value: T) => void;
};

/** A row of buttons, one of them pressed. */
export function PeriodChoice<T extends string>({ label, choices, value, onChange }: Props<T>) {
  return (
    <div role="group" aria-label={label} className="periods">
      {choices.map((choice) => (
        <button
          key={choice.value}
          type="button"
          className="small"
          aria-pressed={choice.value === value}
          onClick={() => onChange(choice.value)}
        >
          {choice.label}
        </button>
      ))}
    </div>
  );
}
