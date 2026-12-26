# Source review draft: Traficom open data

Draft of the [catalog source review](../source-review.md). A ticked box is a fact
read from the source on the date given. An empty box waits for a person.

Do not infer permission from public availability. This draft was prepared by the
import's author on 2026-11-25. It is **not signed**: every unticked box needs a
person, and the source stays `manual_validation_only` until then.

## Source identity

- [x] `source_key`: `traficom-open-data`
- [x] Name: Traficom open data: vehicles in the Finnish register
- [x] Canonical source URL: https://avoindata.suomi.fi/data/fi/dataset/ajoneuvojen-avoin-data
- [x] `source_type`: `public_dataset`
- [x] Market: FI (the Finnish vehicle register; values are matched to Italian
      variants by EU type-approval version)

## Licence and access review

- [x] Terms or licence URL reviewed: the dataset record
      `https://avoindata.suomi.fi/data/api/3/action/package_show?id=ajoneuvojen-avoin-data`
      (read 2026-11-25) declares `license_id: cc-by-4.0`, licence title "Creative
      Commons Attribution 4.0", maintainer "Liikenne- ja viestintävirasto
      Traficom".
- [ ] Review date:
- [ ] Reviewer name:
- [ ] The terms permit Drivewise to store reviewed snapshots.
      Draft note: CC BY 4.0 allows it, with attribution.
- [ ] The terms permit Drivewise to create and display derived rankings.
      Draft note: CC BY 4.0 allows it, with attribution.
- [ ] Redistribution restrictions are documented: none beyond attribution.
- [ ] Attribution is required: yes (CC BY 4.0).
- [ ] Required attribution text: proposal "Transmission and dimensions: Traficom open
      data, CC BY 4.0".
- [ ] UI location where attribution will appear:
- [x] If access is automated, the robots policy and terms permit the planned
      access method: `https://opendata.traficom.fi/robots.txt` returned 404 on
      2026-11-25, so no rule exists. The import downloads the one published file
      `https://opendata.traficom.fi/Content/Ajoneuvorekisteri.zip`.
- [ ] Per-vehicle rows are acceptable. Draft note: the file has one row per
      registered vehicle, with the municipality and a shortened vehicle
      identification number. The import reads neither and stores only counts per
      type-approval version, never a row.
- [x] Automated-access notes, including rate limits: one download of one file per
      run (206 MB, 956 MB unpacked). The run keeps an extract, not the file: for each wanted
      type-approval version and make, how many rows hold each value of the
      columns read. The extract records the file's URL, size, SHA-256 and
      `Last-Modified` date.

## Metric trust

- [x] Metrics the source may support: `length_mm`, `body_width_mm`, `height_mm` and `seats`, only
      where RDW has no value. It also decides one identity field, the
      transmission, from `vaihteisto`.
- [x] Metrics the source must not support: mass, power, CO2 and consumption (EEA is the Italian
      source); the driven wheels (the file has no such column:
      `voimanvalJaTehostamistapa` is the brake force transmission).
- [x] Method used to match source records to Drivewise vehicle and variant keys:
      the same approval number, variant and version as the EEA record, under the
      same make. The approval number is compared without its revision, without
      amending acts and without leading zeros. See
      [open-data-import.md](../open-data-import.md).
- [x] Known completeness or accuracy limitations: measured on the run of
      2026-11-25 (5,260,993 rows read). Of the 218 car variants, the file holds the
      exact version of 124 under the same make. The gearbox column settles 117 of
      them; the other 7 hold a code the import does not read (6, 8, 9 or Y; the
      code list of 2014 does not contain 8 and 9). The
      file supplies a dimension or the seats for 6 variants where RDW has no
      value. It has no column for the driven wheels. Most Volkswagen rows are
      written "Volkswagen, VW" (2,029 rows of the wanted versions), a spelling the
      import accepts by name. The file is encoded in Latin-1.

## Freshness

- [ ] Planned re-observation frequency: proposal: with each yearly EEA import.
      The file read was the snapshot of 2026-09-30.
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
