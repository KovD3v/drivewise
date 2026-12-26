/**
 * Simulated contact submission. The Lovable design saved requests to Supabase
 * through a server function; this repo has no Supabase, so the form validates
 * and shows the receipt without sending or storing anything.
 */
import { responseDate } from "./contact-intelligence";
import { contactPayload, type ContactRequest } from "./contact-validation";

type ContactReceipt = ReturnType<typeof contactPayload> & { code: string; responseDate: string };

export function submitContactDemo(data: ContactRequest): ContactReceipt {
  const code = `DEMO-${Math.random().toString(36).slice(2, 10).toUpperCase()}`;
  return { code, responseDate: responseDate(data.reason, new Date()), ...contactPayload(data) };
}
