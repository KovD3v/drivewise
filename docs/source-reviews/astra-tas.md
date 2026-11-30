# Source review draft: FEDRO type approvals (TAS)

Draft of the [catalog source review](../source-review.md). A ticked box is a fact
read from the source on the date given. An empty box waits for a person.

Do not infer permission from public availability. This draft was prepared by the
import's author on 2026-11-25. It is **not signed**: every unticked box needs a
person, and the source stays `manual_validation_only` until then.

## Source identity

- [x] `source_key`: `astra-tas`
- [x] Name: FEDRO vehicle data: Swiss type approvals (TAS)
- [x] Canonical source URL: https://opendata.astra.admin.ch/ivzod/4000-Typengenehmigungen_TAS/
- [x] `source_type`: `public_dataset`
- [x] Market: CH (type approvals valid in Switzerland; values are matched to
      Italian variants by EU type-approval version)

## Licence and access review

- [x] Terms or licence URL reviewed: the
      [newsletter 1/2026](https://opendata.astra.admin.ch/ivzod/5000-Newsletter/2026_1/Newsletter_Fahrzeugdaten_1_2026_EN.pdf)
      (read 2026-11-25) allows free use of the `TAS` files with FEDRO cited as the
      source. The FEDRO overview of 2026-10-08 lists them as "frei verfügbar
      (OGD)". No named licence such as CC BY is given.
- [ ] Review date:
- [ ] Reviewer name:
- [ ] The terms permit Drivewise to store reviewed snapshots.
      Draft note: the newsletter allows free use with the source cited.
- [ ] The terms permit Drivewise to create and display derived rankings.
      Draft note: the newsletter allows free use with the source cited; it
      does not name commercial use.
- [ ] Redistribution restrictions are documented: none stated beyond citing the source.
- [ ] Attribution is required: yes: FEDRO must be cited as the source.
- [ ] Required attribution text: proposal "Transmission and driven wheels: Federal Roads
      Office FEDRO".
- [ ] UI location where attribution will appear:
- [ ] If access is automated, the robots policy and terms permit the planned
      access method. Draft note:
      `https://opendata.astra.admin.ch/robots.txt` returned 403 on 2026-11-25, so
      no rule could be read. The host is a public directory listing. The import
      downloads the one file `TAS_Automobil.csv`.
- [x] No personal data: the file has one row per type approval, not per
      registered vehicle.
- [x] Automated-access notes, including rate limits: one download of one file per
      run (355 MB). The run keeps an extract, not the file: for each wanted
      type-approval version and make, how many rows hold each value of the
      columns read. The extract records the file's URL, size, SHA-256 and
      `Last-Modified` date.

## Metric trust

- [x] Metrics the source may support: none. It decides two identity fields: the transmission, from
      the four `gearboxEmissions*.chGearboxType` columns, and the driven wheels,
      from `driveType`.
- [x] Metrics the source must not support: anything else.
- [x] Method used to match source records to Drivewise vehicle and variant keys:
      the same approval number, variant and version as the EEA record, under the
      same make. The approval number is compared without its revision, without
      amending acts and without leading zeros. See
      [open-data-import.md](../open-data-import.md).
- [x] Known completeness or accuracy limitations: measured on the run of
      2026-11-25 (211,789 rows read). Of the 218 car variants, the file holds the
      exact version of 56 under the same make. The gearbox columns settle 55 of
      them, and one holds two kinds of gearbox. The driven wheels are stated for
      all 56. One cell can name several versions ("03B, -/03D"); only exact codes
      count, never a pattern or another variant's entry.

## Freshness

- [ ] Planned re-observation frequency: proposal: with each yearly EEA import.
      The file read was modified on 2026-10-29.
- [ ] Owner of re-observation:
- [ ] Expected delay between a source change and the next snapshot:
- [x] Process for marking missing or withdrawn listings inactive: not applicable.
      The source has registrations or approvals, not listings.

## Decision

- [x] Resulting `ranking_permission`: `manual_validation_only` (draft)
- [x] One-line rationale: free use with the source cited, but no person has signed the
      review.
- [ ] Reviewer name:
- [ ] Decision date:
- [ ] Next review date or trigger:
