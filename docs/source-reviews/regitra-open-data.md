# Source review draft: Regitra open data

Draft of the [catalog source review](../source-review.md). A ticked box is a fact
read from the source on the date given. An empty box waits for a person.

Do not infer permission from public availability. This draft was prepared by the
import's author on 2026-11-25. It is **not signed**: every unticked box needs a
person, and the source stays `manual_validation_only` until then.

## Source identity

- [x] `source_key`: `regitra-open-data`
- [x] Name: Regitra open data: vehicles in the Lithuanian register
- [x] Canonical source URL: https://data.gov.lt/datasets/1211/
- [x] `source_type`: `public_dataset`
- [x] Market: LT (the Lithuanian vehicle register; values are matched to Italian
      variants by EU type-approval version)

## Licence and access review

- [x] Terms or licence URL reviewed: the dataset page
      `https://data.gov.lt/datasets/1211/` (read 2026-11-25) states "Licencija:
      Creative Commons Attribution 4.0" and access rights "Vieši" (public).
- [ ] Review date:
- [ ] Reviewer name:
- [ ] The terms permit Drivewise to store reviewed snapshots.
      Draft note: CC BY 4.0 allows it, with attribution.
- [ ] The terms permit Drivewise to create and display derived rankings.
      Draft note: CC BY 4.0 allows it, with attribution.
- [ ] Redistribution restrictions are documented: none beyond attribution.
- [ ] Attribution is required: yes (CC BY 4.0).
- [ ] Required attribution text: proposal "Transmission: Regitra open data, CC BY
      4.0".
- [ ] UI location where attribution will appear:
- [ ] If access is automated, the robots policy and terms permit the planned
      access method. Draft note: the file is
      `https://www.regitra.lt/wp-content/uploads/failai/Atviri_TP_parko_duomenys.zip`.
      On 2026-11-25 the host answered a client named `python-urllib` or `curl`
      with a JavaScript challenge page, also for `robots.txt`, and served the file
      to a client that names the project and its repository. The import uses that
      name and solves no challenge. The robots file could not be read. The
      distribution link on data.gov.lt answered 429.
- [ ] Per-vehicle rows are acceptable. Draft note: the file has one row per
      registered vehicle, without plate or identification number. Regitra
      replaces make, type, variant, version and approval with "Nuasmeninta" when
      a privately owned car is the only one of its model in a municipality. The
      import stores only counts per type-approval version, never a row.
- [x] Automated-access notes, including rate limits: one download of one file per
      run (168 MB). The run keeps an extract, not the file: for each wanted
      type-approval version and make, how many rows hold each value of the
      columns read. The extract records the file's URL, size, SHA-256 and
      `Last-Modified` date.

## Metric trust

- [x] Metrics the source may support: none. It decides one identity field, the transmission, from
      `PAVARU_DEZES_TIPAS`.
- [x] Metrics the source must not support: electric motor power and electric range (`GALIA_ELEKTR` is
      6100 on nearly every car, combustion cars included, and the WLTP range of
      some electric cars equals their consumption); mass, power, CO2 and
      consumption (EEA is the Italian source).
- [x] Method used to match source records to Drivewise vehicle and variant keys:
      the same approval number, variant and version as the EEA record, under the
      same make. The approval number is compared without its revision, without
      amending acts and without leading zeros. See
      [open-data-import.md](../open-data-import.md).
- [x] Known completeness or accuracy limitations: measured on the run of
      2026-11-25 (2,502,084 rows read). Of the 218 car variants, the file holds the
      exact version of 154 under the same make. The gearbox column settles 129 of
      them; 17 hold only `NTST` (not stated), 6 hold both a manual and an
      automatic gearbox, and 2 hold a code the import does not read. The electric
      power and electric range columns hold wrong values and are not read. Most
      Volkswagen rows are written "VOLKSWAGEN. VW" (1,031 rows of the wanted
      versions), a spelling the import accepts by name. The server answers a
      challenge page to the default `python-urllib` and `curl` user agents; the
      import names itself in its user agent and gets the file.

## Freshness

- [ ] Planned re-observation frequency: proposal: with each yearly EEA import.
      The dataset page says "Atnaujinama: Kas ketvirtį" (updated each quarter);
      the file read was modified on 2026-10-21.
- [ ] Owner of re-observation:
- [ ] Expected delay between a source change and the next snapshot:
- [x] Process for marking missing or withdrawn listings inactive: not applicable.
      The source has registrations or approvals, not listings.

## Decision

- [x] Resulting `ranking_permission`: `manual_validation_only` (draft)
- [x] One-line rationale: licensed for commercial reuse, but no person has signed the
      review.
- [ ] Reviewer name:
- [ ] Decision date:
- [ ] Next review date or trigger:
