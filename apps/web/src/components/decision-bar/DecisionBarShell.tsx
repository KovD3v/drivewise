import { useId, useState } from "react";
import { motion, useReducedMotion } from "framer-motion";
import { ArrowRight, Mic } from "lucide-react";
import { cn } from "@/lib/utils";
import { EASE } from "@/lib/motion";

/** `md` sits inside the guided flow; `lg` is the landing hero bar, with its caret placeholder and live submit. */
type Size = "md" | "lg";

const sizes = {
  md: {
    glow: 0.3,
    hoverScale: 1.004,
    duration: 0.3,
    form: "p-2.5 pl-3 sm:p-3 sm:pl-6",
    mic: "size-[1.15rem]",
    submit: "h-14 px-5 sm:h-16 sm:px-8",
    chips: "mt-6",
  },
  lg: {
    glow: 0.32,
    hoverScale: 1.005,
    duration: 0.25,
    form: "p-3 pl-4 sm:p-3.5 sm:pl-7",
    mic: "size-[1.2rem]",
    submit: "btn-shine h-16 overflow-hidden px-6 sm:h-[4.5rem] sm:px-9 sm:text-[1rem]",
    chips: "mt-8",
  },
} as const;

type Props = {
  size: Size;
  value: string;
  onValueChange: (value: string) => void;
  onSubmit: () => void;
  placeholder?: string;
  disabled?: boolean;
  /** Lights the halo even while the input is not focused. */
  glow?: boolean;
  /** Freezes the bar in its submitted look while the page hands off. */
  held?: boolean;
  submitLabel?: string;
  suggestions?: readonly string[];
  suggestionsAlign?: "start" | "center";
  onSuggestion: (suggestion: string) => void;
  highlightedSuggestion?: string | null;
  id?: string;
  className?: string;
};

export function DecisionBarShell({
  size,
  value,
  onValueChange,
  onSubmit,
  placeholder,
  disabled,
  glow = false,
  held = false,
  submitLabel,
  suggestions = [],
  suggestionsAlign = "start",
  onSuggestion,
  highlightedSuggestion = null,
  id,
  className,
}: Props) {
  const inputId = useId();
  const [focused, setFocused] = useState(false);
  const reduce = useReducedMotion();
  const s = sizes[size];
  const lit = focused || held;
  const filled = !!value.trim();

  const input = (
    <input
      id={inputId}
      value={value}
      disabled={disabled}
      onChange={(e) => onValueChange(e.target.value)}
      onFocus={() => setFocused(true)}
      onBlur={() => setFocused(false)}
      placeholder={placeholder}
      className={
        size === "lg"
          ? "relative h-full w-full min-w-0 bg-transparent text-[1.0625rem] text-foreground outline-none placeholder:text-transparent sm:text-[1.25rem]"
          : "relative z-10 h-14 min-w-0 flex-1 bg-transparent text-[0.98rem] text-foreground outline-none placeholder:text-foreground/45 sm:h-16 sm:text-[1.05rem]"
      }
    />
  );

  return (
    <div id={id} className={cn("relative", className)}>
      <motion.div
        aria-hidden
        animate={{ opacity: lit || glow ? s.glow : 0 }}
        transition={{ duration: 0.9, ease: EASE }}
        className="pointer-events-none absolute inset-x-10 -inset-y-5 rounded-[4rem] bg-primary/12 blur-[60px]"
      />
      <motion.form
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit();
        }}
        {...(size === "lg" ? { animate: { scale: held && !reduce ? 1.006 : 1 } } : {})}
        whileHover={{ scale: reduce ? 1 : s.hoverScale }}
        transition={{ duration: s.duration, ease: EASE }}
        role="search"
        className={cn(
          "relative flex items-center gap-2 rounded-full border bg-card transition-[border-color,box-shadow] duration-700 sm:gap-3",
          s.form,
          "before:pointer-events-none before:absolute before:inset-px before:rounded-full before:bg-gradient-to-b before:from-background/70 before:to-transparent before:opacity-60",
          lit
            ? "border-primary/40 shadow-[var(--shadow-focus),var(--shadow-object)]"
            : "border-border/55 shadow-[var(--shadow-object)] hover:border-border/80",
          disabled && "opacity-60",
        )}
      >
        <button
          type="button"
          aria-label="Parla con DriveWise"
          onClick={() => window.alert("Demo: input vocale non ancora disponibile.")}
          className="relative z-10 grid size-11 shrink-0 place-items-center rounded-full text-muted-foreground transition-colors duration-300 hover:bg-muted hover:text-foreground"
        >
          <Mic className={s.mic} />
        </button>
        <label htmlFor={inputId} className="sr-only">
          Raccontami cosa stai cercando
        </label>
        {size === "lg" ? (
          <div className="relative z-10 flex h-16 min-w-0 flex-1 items-center sm:h-[4.5rem]">
            <div className="relative flex h-full w-full min-w-0 items-center">
              {!value && !lit && (
                <span
                  aria-hidden
                  className="pointer-events-none absolute inset-y-0 left-0 flex items-center text-[1.0625rem] text-muted-foreground sm:text-[1.25rem]"
                >
                  {placeholder}
                  <span className="caret-blink ml-[3px] inline-block h-[1.1em] w-[2px] translate-y-[0.05em] bg-primary" />
                </span>
              )}
              {input}
            </div>
          </div>
        ) : (
          input
        )}
        <motion.button
          type="submit"
          aria-label={submitLabel}
          disabled={disabled}
          {...(size === "lg"
            ? {
                animate: {
                  opacity: filled ? 1 : 0.9,
                  scale: held && !reduce ? 0.985 : filled && !reduce ? 1.02 : 1,
                },
              }
            : {})}
          whileTap={{ scale: reduce ? 1 : 0.98 }}
          transition={{ duration: 0.3, ease: EASE }}
          className={cn(
            "relative z-10 inline-flex shrink-0 items-center gap-2 rounded-full bg-primary text-sm font-medium text-primary-foreground transition-[background-color,box-shadow] duration-300 hover:bg-primary-hover",
            s.submit,
            (filled || held) && "shadow-[var(--shadow-lift)]",
            held && "bg-primary-hover",
          )}
        >
          <span className="hidden sm:inline">Inizia</span>
          {size === "lg" ? (
            <motion.span
              animate={held && !reduce ? { x: 5 } : filled && !reduce ? { x: [0, 3, 0] } : { x: 0 }}
              transition={{ duration: 0.5, ease: EASE }}
              className="inline-flex"
            >
              <ArrowRight className="size-4" />
            </motion.span>
          ) : (
            <ArrowRight className="size-4" />
          )}
        </motion.button>
      </motion.form>

      {suggestions.length > 0 && (
        <div
          className={cn(
            s.chips,
            "flex flex-wrap gap-2.5",
            suggestionsAlign === "center" && "justify-center",
          )}
        >
          {suggestions.map((suggestion, i) => (
            <motion.button
              key={suggestion}
              type="button"
              onClick={() => onSuggestion(suggestion)}
              {...(size === "lg"
                ? {
                    initial: false,
                    whileTap: { scale: reduce ? 1 : 0.98 },
                    transition: { duration: 0.35, ease: EASE },
                  }
                : {
                    initial: { opacity: 0, y: 8 },
                    transition: { delay: 0.25 + i * 0.07, duration: 0.6, ease: EASE },
                  })}
              animate={{ opacity: 1, y: 0 }}
              className={cn(
                "rounded-full border bg-card/70 px-4 py-2 text-[0.8125rem] backdrop-blur transition-all duration-300 hover:-translate-y-px hover:border-primary/40 hover:text-foreground",
                highlightedSuggestion === suggestion
                  ? "border-primary/60 text-foreground shadow-[var(--shadow-focus)]"
                  : "border-border/70 text-muted-foreground",
              )}
            >
              {suggestion}
            </motion.button>
          ))}
        </div>
      )}
    </div>
  );
}
