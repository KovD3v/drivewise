import type { ReactNode } from "react";
import { AppHeader } from "@/components/app/AppHeader";

export const messageButtonClass =
  "inline-flex h-12 items-center rounded-full bg-primary px-7 text-[0.95rem] font-medium text-primary-foreground transition-colors hover:bg-primary-hover";
export const messageActionClass = `mt-8 ${messageButtonClass}`;

/** A full page that only says one thing: a missing page, an empty state or a failed load. */
export function MessagePage({
  label,
  headerMaxWidth,
  title,
  body,
  bodyRole,
  children,
}: {
  label: string;
  headerMaxWidth?: string;
  title: string;
  body: string;
  bodyRole?: "alert";
  children?: ReactNode;
}) {
  return (
    <div className="min-h-screen bg-background">
      <AppHeader label={label} maxWidth={headerMaxWidth} />
      <main className="mx-auto w-full max-w-[46rem] px-6 py-24 text-center sm:px-8">
        <h1 className="font-heading text-[2rem] font-extrabold tracking-[-0.03em]">{title}</h1>
        <p role={bodyRole} className="mt-4 text-[0.95rem] text-muted-foreground">{body}</p>
        {children}
      </main>
    </div>
  );
}
