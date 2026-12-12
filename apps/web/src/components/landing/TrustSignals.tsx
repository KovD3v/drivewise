import { SectionAurora, RevealText } from "@/components/motion/DesignEffects";
import { RiseOnScroll } from "./RiseOnScroll";
import { WeightsVignette } from "./WeightsVignette";
import { MotionPause } from "@/components/motion/MotionPause";
import { Section, Eyebrow } from "./Section";
import { RevealItem } from "@/components/motion/Reveal";
import { HOME_SECTION } from "@/components/site/home-sections";

export function TrustSignals() {
  return (
    <Section
      id={HOME_SECTION.choice}
      className="dw-band dw-band-card relative isolate pt-20 pb-10 md:pt-24 md:pb-10 lg:pt-28 lg:pb-10"
    >
      <SectionAurora variant="mint" />
      <div>
        <RevealItem>
          <Eyebrow>Capitolo 1 · La scelta</Eyebrow>
        </RevealItem>
        <RevealItem>
          <h2 className="mt-7 max-w-3xl text-4xl leading-[1.08] font-bold sm:text-5xl">
            <RevealText text="Tu hai le domande. Noi verifichiamo ogni risposta." />
          </h2>
        </RevealItem>
        <RevealItem>
          <p className="mt-6 max-w-[40rem] text-[1.0625rem] leading-relaxed text-muted-foreground">
            Cambia profilo per vedere come budget, spazio e abitudini influenzano la scelta.
            Questa simulazione usa dati e punteggi di esempio. La scelta guidata calcola
            il Decision Score solo per le auto.
          </p>
        </RevealItem>
      </div>

      <RiseOnScroll className="mt-12">
        <MotionPause>
          <WeightsVignette />
        </MotionPause>
      </RiseOnScroll>
    </Section>
  );
}
