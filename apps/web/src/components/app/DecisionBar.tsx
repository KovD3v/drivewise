import { useEffect, useState } from "react";
import { DecisionBarShell } from "@/components/decision-bar/DecisionBarShell";

type Props = {
  suggestions?: string[];
  placeholder?: string;
  disabled?: boolean;
  /** Testo che arriva dalla Decision Bar della Landing: mantiene la continuità visiva. */
  initialValue?: string;
  onSubmit: (value: string) => void;
};

export function DecisionBar({ suggestions, placeholder, disabled, initialValue = "", onSubmit }: Props) {
  const [value, setValue] = useState(initialValue);

  // Il testo ereditato dalla Landing resta visibile finché la conversazione non lo assorbe.
  useEffect(() => {
    if (initialValue) setValue(initialValue);
  }, [initialValue]);

  useEffect(() => {
    if (disabled) setValue("");
  }, [disabled]);

  const submit = (v: string) => {
    const text = v.trim();
    if (!text || disabled) return;
    setValue("");
    onSubmit(text);
  };

  return (
    <DecisionBarShell
      size="md"
      value={value}
      onValueChange={setValue}
      onSubmit={() => submit(value)}
      placeholder={placeholder}
      disabled={disabled}
      glow={!!initialValue && !disabled}
      submitLabel="Invia risposta"
      suggestions={suggestions}
      onSuggestion={submit}
    />
  );
}
