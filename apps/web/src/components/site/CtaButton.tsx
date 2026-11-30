import { type ComponentPropsWithoutRef } from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { type LinkProps } from "@tanstack/react-router";
import { cn } from "@/lib/utils";
import { AppTransitionLink } from "@/components/transition/AppTransitionLink";

export const ctaVariants = cva(
  "group inline-flex items-center justify-center gap-2 rounded-full font-medium transition-all duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] will-change-transform disabled:opacity-50 motion-safe:hover:scale-[1.02] motion-safe:active:scale-[0.98] [&_svg]:transition-transform [&_svg]:duration-300 motion-safe:hover:[&_svg]:translate-x-[3px]",
  {
    variants: {
      variant: {
        primary:
          "bg-primary text-primary-foreground shadow-[var(--shadow-soft)] hover:bg-primary-hover hover:shadow-[var(--shadow-lift)]",
        ghost:
          "border border-border bg-card text-foreground hover:border-foreground/25 hover:shadow-[var(--shadow-soft)]",
        quiet: "text-muted-foreground hover:text-foreground",
      },
      size: {
        sm: "h-10 px-4 text-sm",
        md: "h-12 px-6 text-[0.95rem]",
        lg: "h-14 px-8 text-base",
      },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

type Props = ComponentPropsWithoutRef<"a"> &
  VariantProps<typeof ctaVariants> & { to?: LinkProps["to"] };

export function CtaButton({ className, variant, size, to, ...props }: Props) {
  const classes = cn(ctaVariants({ variant, size }), className);
  if (to) return <AppTransitionLink to={to} className={classes} showPending {...props} />;
  return <a className={classes} {...props} />;
}
