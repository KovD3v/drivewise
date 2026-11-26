# Source review draft: FEDRO eDatenblatt

Draft of the [catalog source review](../source-review.md). A ticked box is a fact
read from the source on the date given. An empty box waits for a person.

Do not infer permission from public availability. This draft was prepared by the
import's author on 2026-11-25. It is **not signed**: every unticked box needs a
person, and the source stays `manual_validation_only` until then.

## Source identity

- [x] `source_key`: `astra-edatenblatt`
- [x] Name: FEDRO vehicle data: electronic data sheets (eDatenblatt)
- [x] Canonical source URL: https://opendata.astra.admin.ch/ivzod/3000-eDatenblatt/
- [x] `source_type`: `public_dataset`
- [x] Market: CH (data sheets of vehicles approved for Switzerland; values are
      matched to Italian variants by EU type-approval version)

## Licence and access review

- [ ] Terms or licence URL reviewed. Draft note: no licence text exists for this
      file. The FEDRO overview of 2026-10-08 lists it as "frei verfügbar (OGD)".
      The page `https://www.astra.admin.ch/de/fahrzeugdaten` (read 2026-11-25)
      says only "Datennutzer verpflichten sich zu einem sorgsamen und
      fachgerechten Umgang mit den Dateninhalten." The
      [newsletter 1/2026](https://opendata.astra.admin.ch/ivzod/5000-Newsletter/2026_1/Newsletter_Fahrzeugdaten_1_2026_EN.pdf)
      allows free use with FEDRO cited as the source, and is written for the
      `TAS` files, not for this one. The file is not listed on opendata.swiss.
      **Commercial reuse of this file is not stated in writing.** A written
      confirmation from FEDRO would settle it; nobody has asked yet.
- [ ] Review date:
- [ ] Reviewer name:
- [ ] The terms permit Drivewise to store reviewed snapshots.
      Draft note: not stated for this file.
- [ ] The terms permit Drivewise to create and display derived rankings.
      Draft note: not stated for this file.
- [ ] Redistribution restrictions are documented: not stated.
- [ ] Attribution is required: assumed yes, as for the `TAS` files.
- [ ] Required attribution text: proposal "Transmission, driven wheels and dimensions:
      Federal Roads Office FEDRO".
- [ ] UI location where attribution will appear:
- [ ] If access is automated, the robots policy and terms permit the planned
      access method. Draft note:
      `https://opendata.astra.admin.ch/robots.txt` returned 403 on 2026-11-25, so
      no rule could be read. The host is a public directory listing. The import
      downloads the one file `eDatenblatt.csv`.
- [x] No personal data: the file has one row per data sheet of a vehicle
      type, not per registered vehicle.
- [x] Automated-access notes, including rate limits: one download of one file per
      run (871 MB). The run keeps an extract, not the file: for each wanted
      type-approval version and make, how many rows hold each value of the
      columns read. The extract records the file's URL, size, SHA-256 and
      `Last-Modified` date.

## Metric trust

- [x] Metrics the source may support: `length_mm`, `body_width_mm`, `height_mm` and `seats`, only
      where neither RDW nor Traficom has a value, and `system_power_kw` of
      electric cars, from `27.3. MaximumNetPowerElectricEngine`. It also decides
      two identity fields: the transmission, from `28. GearboxTypeCode`, and the
      driven wheels, from `N2 Antri`.
- [x] Metrics the source must not support: mass, engine power, CO2 and consumption (EEA is the
      Italian source), and the power of a hybrid: its motor power is not the
      power of the whole car.
- [x] Method used to match source records to Drivewise vehicle and variant keys:
      the same approval number, variant and version as the EEA record, under the
      same make. The approval number is compared without its revision, without
      amending acts and without leading zeros. See
      [open-data-import.md](../open-data-import.md).
- [x] Known completeness or accuracy limitations: measured on the run of
      2026-11-25 (631,129 rows read). Of the 218 car variants, the file holds the
      exact version of 127 under the same make. The gearbox column settles 122 of
      them; the other 5 hold `F` or `O`, which no published code list explains.
      The driven wheels are stated for all 127. The file supplies a dimension or
      the seats for 9 variants where RDW and Traficom have no value, and the
      motor power of 9 of the 13 electric variants, which no other source
      checks. Volkswagen is written "VW", a spelling the import accepts by name.

## Freshness

- [ ] Planned re-observation frequency: proposal: with each yearly EEA import.
      The file read was modified on 2026-11-04.
- [ ] Owner of re-observation:
- [ ] Expected delay between a source change and the next snapshot:
- [x] Process for marking missing or withdrawn listings inactive: not applicable.
      The source has registrations or approvals, not listings.

## Decision

- [x] Resulting `ranking_permission`: `manual_validation_only` (draft)
- [x] One-line rationale: the reuse terms of this file are not written down, and no
      person has signed the review.
- [ ] Reviewer name:
- [ ] Decision date:
- [ ] Next review date or trigger: before the first production publication. The
      file decides identity fields, which do not change once published. Until
      FEDRO confirms the reuse in writing, a production bundle is built with
      `--without-register astra-edatenblatt` (measured effect in
      [open-data-import.md](../open-data-import.md), third run).
