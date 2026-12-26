# Source review draft: ACI costi chilometrici

Draft of the [catalog source review](../source-review.md). A ticked box is a fact
read from the source on the date given. An empty box waits for a person.

Do not infer permission from public availability. This draft was prepared by the
import's author on 2026-11-25. It is **not signed**: every unticked box needs a
person, and the source stays `manual_validation_only` until then.

## Source identity

- [x] `source_key`: `aci-costi-chilometrici`
- [x] Name: ACI: tabelle nazionali dei costi chilometrici (open data)
- [x] Canonical source URL:
      https://aci.gov.it/attivita-e-progetti/studi-e-ricerche/open-data/
      (section "Fringe Benefit"; the 2026 file is
      https://aci.gov.it//app/uploads/2026/09/FringeBenefit_2026_Ods.zip)
- [x] `source_type`: `public_dataset`
- [x] Market: IT (national tables, published in the Gazzetta Ufficiale)

## Licence and access review

- [x] Terms or licence URL reviewed (read 2026-11-25):
      - The open-data page says: "I dati statistici della presente sezione sono
        liberamente fruibili da chiunque nel rispetto dei termini previsti dalla
        licenza di utilizzo Creative Commons CC-BY 4.0". The Fringe Benefit zip
        is listed in that section. Page dated "Pagina aggiornata il 12 Novembre
        2026".
      - https://aci.gov.it/informazioni-per-la-navigazione/note-legali/ says
        the contents are under CC BY 4.0 "a condizione che sia citata la fonte
        e – dove possibile – riportato l'indirizzo web della pagina originale".
        It also says: "È vietata da parte dell'utente la manipolazione tramite
        IA delle informazioni testuali ... che vadano ad alterarne il senso".
        Page dated "Pagina aggiornata il 17 Luglio 2026".
- [ ] Review date:
- [ ] Reviewer name:
- [ ] The terms permit Drivewise to store reviewed snapshots.
      Draft note: CC BY 4.0 permits copying and redistribution with attribution.
- [ ] The terms permit Drivewise to create and display derived rankings.
      Draft note: CC BY 4.0 permits adaptation with attribution. The legal
      notes forbid AI manipulation that alters the meaning; the import stores
      figures as printed and never rewrites them.
- [ ] Redistribution restrictions are documented: none beyond attribution and
      the AI clause above.
- [ ] Attribution is required: yes.
- [ ] Required attribution text: proposal "Fonte: ACI - Automobile Club
      d'Italia, tabelle nazionali dei costi chilometrici 2026 (open data,
      CC BY 4.0)", with a link to the open-data page.
- [ ] UI location where attribution will appear:
- [x] If access is automated, the robots policy and terms permit the planned
      access method: https://aci.gov.it/robots.txt returned HTTP 404 on
      2026-11-25, so no robots policy applies. The import downloads one public
      file, once a year.
- [x] Automated-access notes, including rate limits: one HTTPS request per
      run, user agent `drivewise-open-data-builder/2`, no account. The
      interactive site costikm.aci.it is not used: it is behind a captcha and
      its footer says "Tutti i diritti riservati".

## Metric trust

- [x] Metrics the source may support: `running_cost_eur_km` only, for cars in
      production.
- [x] Metrics the source must not support: prices (none are printed), power,
      engine size or any identity field (the model strings are labels, not
      registry data), and anything for out-of-production cars.
- [x] Method used to match source records to Drivewise vehicle and variant keys:
      by make, model name, fuel family, engine size and printed power, not by
      type approval. See [aci-costs-import.md](../aci-costs-import.md).
- [x] Known completeness or accuracy limitations: ACI lists representative
      versions, not every engine. The figure is a national average with a
      methodology document from 2008, last changed in 2015. On 2026-11-25, 130
      of 218 catalogue variants matched; a spot check of 20 found no wrong car.

## Freshness

- [x] Planned re-observation frequency: yearly. ACI says the tables are
      published in the Gazzetta Ufficiale by 31 December and apply to the next
      year.
- [ ] Owner of re-observation:
- [ ] Expected delay between a source change and the next snapshot:
- [x] Process for marking missing or withdrawn listings inactive: not
      applicable. Each year's table is its own context (`valid_from` and
      `valid_to` span that year); a car dropped from the table keeps its old
      year's fact and gets no new one.

## Decision

- [x] Resulting `ranking_permission`: `manual_validation_only` (draft)
- [x] One-line rationale: CC BY 4.0 open data, but no person has signed the
      review, and the metric is not used for ranking.
- [ ] Reviewer name:
- [ ] Decision date:
- [ ] Next review date or trigger:
