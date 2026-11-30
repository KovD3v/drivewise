# ACI running-cost import

The ACI import adds one fact per car variant: `running_cost_eur_km`, the total
running cost in EUR per km that ACI publishes for that car. It reads ACI's open
data tables and writes a catalog v2 overlay bundle. The bundle adds facts to the
variants of an open-data car bundle; it defines no new cars.

The metric is stored only. No read view, ranking, API response or Advisor rule
uses it.

## What the number is

ACI (Automobile Club d'Italia) publishes the "tabelle nazionali dei costi
chilometrici" each year. The Agenzia delle Entrate publishes them in the
Gazzetta Ufficiale by 31 December, and they apply to the next year. Employers
use them to value a company car's private use (fringe benefit).

Each row is one representative version of a car still in production. The
column `COSTO KM 15.000 KM` is the total cost per km for a car driven
15,000 km a year. The 2026 table is in force from 1 January to 31 December 2026.

The number includes, by ACI's methodology:

- depreciation of the purchase price over the car's technical life in km,
  and interest on that capital;
- the regional car tax (tassa automobilistica);
- third-party insurance, at a standard Rome tariff, merit class 14;
- fuel or energy, from specific consumption and current fuel prices;
- tyres;
- servicing and repairs.

Limits:

- ACI publishes only the total. The breakdown by component is not in the
  tables.
- The methodology document (`Metodologia_web.pdf`, "Considerazioni
  metodologiche") was created in 2008 and last changed in 2015. Some figures
  in it, such as the hourly labour rate of EUR 25.82, are old. Whether ACI still
  uses those exact parameters is unknown.
- The purchase price feeds the formula, but the tables print no price.
- It is a national average for a reference driver, not the cost of a given
  owner.
- ACI picks representative versions, not every engine. A catalogue variant
  with no row of the same fuel, power and size gets no value.

## Source and licence

- Listing: https://aci.gov.it/attivita-e-progetti/studi-e-ricerche/open-data/
  ("Fringe Benefit").
- 2026 file: https://aci.gov.it//app/uploads/2026/09/FringeBenefit_2026_Ods.zip,
  16 ODS files, one per fuel family, in and out of production, plus camper vans
  and motorcycles.
- Licence: CC BY 4.0. Cite ACI as the source and, where possible, the page.
  The aci.gov.it legal notes also forbid AI manipulation that distorts the
  information, so figures are stored as printed.
- Do not use costikm.aci.it. It sits behind a captcha and says "Tutti i diritti
  riservati".

The source record is `aci-costi-chilometrici`, `manual_validation_only`. The
review draft is [source-reviews/aci-costi-chilometrici.md](source-reviews/aci-costi-chilometrici.md).

## How to run it

The run folder sits directly under the artifact root, next to the open-data run:

    uv run --frozen --project apps/api python apps/api/scripts/build_aci_costs.py \
      fetch --dir data/private/catalog/aci-costs-2026-11-25
    uv run --frozen --project apps/api python apps/api/scripts/build_aci_costs.py \
      build --dir data/private/catalog/aci-costs-2026-11-25 \
      --cars data/private/catalog/open-data-2026-11-25/cars.catalog-v2.json
    uv run --frozen --project apps/api python apps/api/scripts/import_catalog_v2.py \
      --check data/private/catalog/aci-costs-2026-11-25/aci.catalog-v2.json \
      --artifact-root data/private/catalog

`fetch` downloads the zip once, over HTTPS, from aci.gov.it only, with the user
agent `drivewise-open-data-builder/2`. It refuses a file over 20 MB or one the
reader cannot parse. It writes `manifest.json` with the URL, retrieval time,
SHA-256 and size. Run again, it keeps an intact file and changes nothing.

`build` is offline and deterministic. It writes `aci.catalog-v2.json` and
`report.json`. The stored zip is the snapshot's evidence artifact. Each
observation quotes every row it used, with sheet and row number, and keeps the
printed figure (`0,4862`) in `raw_value`.

The reader uses only the standard library. It caps the zip, the number of
files, each ODS and each `content.xml`, and refuses XML with a DTD. It stops on
an unknown in-production sheet, a missing sheet, a row before the header, or a
printed cost that differs from the cell's stored value.

## How rows are matched

Matching is by name, not by type approval. It is the weak point, so every rule
prefers an empty field to a guess. A row fits a variant when all of these hold:

1. **Make.** The same make, upper case without accents. The hand-written
   [aci-names.it.json](../data/open-data/aci-names.it.json) maps the rest:
   Mercedes-Benz is `MERCEDES`, DR is `DR AUTOMOBILES`.
2. **Model.** The model string starts with the catalogue model name on a word
   boundary. Among all names that fit, the longest wins, so `C3 AIRCROSS ...`
   goes to C3 Aircross, not C3, and `500X ...` never goes to the 500. The same
   file lists other spellings (the Panda is `PANDINA`, BMW's Serie 1 is `118D`,
   `120` ...) and names of other models that must take their rows away from a
   shorter catalogue name (`COROLLA CROSS`, `C4 X`, `T-ROC CABRIO`).
3. **Fuel family.** In-production sheets only. The sheet, and in the LPG and
   plug-in sheets the sub-header, must agree with the variant's fuel and
   powertrain. An unknown powertrain matches the combustion and hybrid sheets
   of its fuel.
4. **Engine size.** A size printed after the model name (`1.5`, `1.6D`) must be
   within 0.08 litres of the registered displacement.
5. **Power.** A printed power (`116CV`, or `36KW`) is converted at
   1 CV = 0.73549875 kW and compared with the registered engine power, with
   2 kW of tolerance for rounding:

   | Variant | Printed power may be |
   | --- | --- |
   | Combustion | the registered power |
   | Petrol-LPG | 0.9 to 1.12 times it: ACI may print the LPG power |
   | Mild hybrid | 1 to 1.075 times it: ACI may print system power |
   | Full or plug-in hybrid | 1 to 2.5 times it: the register gives the engine, ACI the system |
   | Electric | the registered motor power (`system_power_kw`, ±2 kW) when every electric ACI row for the model prints a power; a sole row printing no power still matches, while mixed powered/unpowered multi-row models stay ambiguous |

   A row that prints no power never fits a variant with a registered power.
6. **One version.** When several rows fit, they must sit in one sheet section
   and print powers within 6 kW of each other: the same car in another body or
   drivetrain (Golf and Golf Variant, 2WD and 4WD). The value is then their
   range, and the excerpt lists every row. Otherwise the variant is ambiguous
   and gets no value. An electric car with no registered power takes a value
   only when the model has a single electric row.

The ratios were measured on the 2026 table against the 2026-11-24 car bundle.
The mild-hybrid bound separates Stellantis's 1.2 (110 CV on a 74 kW engine,
which fits) from a 175 CV Tonale on a 117 kW engine (another tune). A looser
first draft matched a Golf eTSI 96 kW to the 150 CV row and a Puma 92 kW to the
155 CV row; the bounds and the one-version rule now exclude both.

## Measured coverage

Run of 2026-11-25 on the 2026 table (measured). The 2026-11-24 car bundle and
the 2026-11-25 one, which adds the transmission and the driven wheels, give the
same counts:

- 1,154 in-production rows read; 378 belong to a catalogue model.
- 130 of 218 variants have a cost; 74 of 100 models have at least one.
- 16 of the 130 are a range from several rows of one version.
- No value for 88 variants:

  | Reason | Variants |
  | --- | --- |
  | `no_row_for_fuel_and_powertrain`: the model has rows, none of this fuel | 26 |
  | `no_row_with_registered_power`: rows of this fuel, none with this power | 23 |
  | `ambiguous_several_versions`: rows of different versions fit | 18 |
  | `model_not_in_table`: no in-production row for the model | 15 |
  | `no_row_with_registered_displacement`: rows of this fuel, another engine size | 6 |

- Electric cars: 2 of 13 have a value. Most electric models with several rows
  are ambiguous, and the motor power does not settle them: ACI prints none on
  20 of the 24 rows of the nine cars that have one.
- Models with no in-production row: Fiat 500X and Tipo, Suzuki Ignis, Audi Q3
  Sportback and Q5 Sportback, Renault Twingo, Opel Crossland.

A spot check of 20 matched variants, drawn with a fixed seed, found no wrong
car. The run folder keeps it as `spot-check.txt`, next to `report.json`, which
lists for every variant its rows and its reason.

## Each December

ACI publishes the next year's table by 31 December. For the 2027 table:

1. Find the new zip on the open-data page. Set `TABLE_YEAR` and `ZIP_URL` in
   `apps/api/app/ingestion/aci_costs.py`.
2. Fetch into a new run folder, `aci-costs-<date>`, and build against the
   latest car bundle. The reader stops if a sheet name, sub-header or column
   changed; update `SECTIONS` or `HEADER` only after reading the new file.
3. Compare `report.json` with the previous run. New makes or spellings go in
   `aci-names.it.json`. Redo the spot check of 20 variants.
4. The 2027 facts have a 2027 context. They sit next to the 2026 ones and do
   not supersede them.
5. Re-check the licence on the open-data page and update the source review.
