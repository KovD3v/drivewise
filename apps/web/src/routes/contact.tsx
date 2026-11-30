import { createFileRoute } from "@tanstack/react-router";
import { Header } from "@/components/landing/Header";
import { Footer } from "@/components/landing/Footer";
import { ContactForm } from "@/components/legal/ContactForm";
import { safeContactSource } from "@/components/legal/contact-intelligence";
import { isUuid } from "@/lib/uuid";
import { pageHead } from "@/lib/page-head";

const title = "Contatti | DriveWise";
const description =
  "Scrivi al team DriveWise per domande, partnership, stampa o richieste privacy. Rispondiamo entro 48 ore lavorative.";

export const Route = createFileRoute("/contact")({
  validateSearch: (search: Record<string, unknown>): { from?: string; analysis?: string } => {
    const from = safeContactSource(search['from']);
    const analysis = isUuid(search['analysis']) ? search['analysis'] : "";
    return { ...(from ? { from } : {}), ...(analysis ? { analysis } : {}) };
  },
  head: () => pageHead({ title, description }),
  component: ContactPage,
});

function ContactPage() {
  const { from, analysis } = Route.useSearch();
  return (
    <div className="min-h-screen bg-background">
      <Header homeNavigation />
      <main className="mx-auto max-w-6xl px-6 pt-28 pb-16 sm:px-8 sm:pt-32">
      <ContactForm email="hello@drivewise-italia.com" from={from ?? ""} analysisId={analysis ?? ""} />
      </main>
      <Footer />
    </div>
  );
}
