# Open-data import: cars from EEA, dimensions and two-wheelers from RDW

This is the zero-cost way to fill the catalog. It reads two public registries
through their APIs, the bulk files of three more national registers and one open
motorcycle dataset. It keeps every raw response, or an extract of each bulk file,
as evidence and builds [catalog v2](catalog-v2.md) bundles. It needs no account,
no API key and no paid service.

What it cannot fill is tracked in the generated register
[`open-data-gaps.md`](open-data-gaps.md) (machine-readable copy:
[`open-data-gaps.json`](open-data-gaps.json)).

## Why these sources

The decision came from two research rounds (11 researchers) in November 2026.
A third round on 2026-11-25 added the candidates from FEDRO down; three of them
are read since the same day. All three rounds worked under three constraints set
by the project owners:

1. No spending until a budget is agreed.
2. Commercial use must stay possible, because advertising or affiliate links are
   not excluded yet. A source that forbids commercial reuse is out.
3. Empty fields are acceptable. A missing value is better than a guessed one.

| Option | Outcome | Reason |
| --- | --- | --- |
| EEA CO2 monitoring of new cars | **Used** | Official, free reuse with attribution, covers every car registered in Italy. |
| RDW open data (Netherlands) | **Used** | Official, public domain, has dimensions and two-wheelers by EU type approval. |
| Manufacturer price lists and brochures | Not used here | No reuse permission found; Fiat's `robots.txt` disallows PDFs; Stellantis press terms say "not for commercial use". Using them is a legal decision for the owners. A private collection, stored and not ranked, is in [manufacturer-price-lists.md](manufacturer-price-lists.md). |
| Italian price databases (for example Motornet) | Not used | Paid; needs a quote and a budget. |
| Car2DB | Not used | Paid (95 USD seen). |
| MotoSpecDB | **Used** for two-wheelers (since 2026-11-24) | Free, CC BY 4.0: commercial reuse allowed with attribution. Its values cite owner's manuals and are not otherwise verified, so only measured fields of an entry that fits one model are imported. |
| FEDRO (Switzerland), `TAS` and `eDatenblatt` files | **Used** (since 2026-11-25) | Free with FEDRO cited as the source ([newsletter 1/2026](https://opendata.astra.admin.ch/ivzod/5000-Newsletter/2026_1/Newsletter_Fahrzeugdaten_1_2026_EN.pdf), written for the `TAS` files). Knows 146 of the 216 versions. Has transmission, driven axles, electric motor power and dimensions. No licence text names the `eDatenblatt` file. |
| Traficom (Finland) | **Used** (since 2026-11-25) | [CC BY 4.0](https://avoindata.suomi.fi/data/fi/dataset/ajoneuvojen-avoin-data). Knows 124 of the 216 versions. Has transmission and dimensions in millimetres. No driven axles. |
| Regitra (Lithuania) | **Used** (since 2026-11-25) | [CC BY 4.0](https://data.gov.lt/datasets/1211/). Knows 154 of the 216 versions. Has transmission. Its electric power and electric range columns hold wrong values, so they are not read. |
| ACI running cost per kilometre, 2026 tables | **Used** (since 2026-11-26, [aci-costs-import.md](aci-costs-import.md)) | [CC BY 4.0](https://aci.gov.it/attivita-e-progetti/studi-e-ricerche/open-data/). 1,150 versions in production, written as free text, so the match is by name and not by approval. |
| ACI registrations by model and engine, 2025 | Not used yet | Same licence. Ranks the 2025 Italian registrations. 15 of its first 100 models are missing from the 2024 list used here. |
| Wikidata | Not used | CC0. Names the generation on sale for 80 of the 100 models, gives a production start year for 17, and had wrong dimensions in 4 of 10 models checked. |
| Official fuel-consumption guides (MIMIT, IDAE, ADEME, VCA) | Not used | MIMIT is a PDF without Kia, MG and the hybrid Toyotas. IDAE forbids commercial use. The ADEME models date from 2021 and 2022. VCA has no approval number. |
| Registers of Denmark, Estonia, Czechia, Spain and Poland | Not used | None publishes approval number, variant and version together for recent cars. The Czech file stops at February 2023. |
| Statens vegvesen (Norway) | Not used | The bulk file is offline, and the API key needs a Norwegian electronic identity. |

A third round on 2026-11-25 (8 researchers) measured the rows from FEDRO down.
"Knows" means an exact match on approval number without revision, variant and
version, against the 216 distinct versions of the 2026-11-24 bundle. Together
FEDRO, Traficom and Regitra give the transmission of 185 versions and the driven
axles of 146. They recover dimensions for 13 of the 37 versions that RDW does not
know. The match tables and the scripts that produced them are in the git-ignored
`data/private/catalog/source-research-2026-11-25/`.

The same round read the Italian sites of 28 brands. None declares a
machine-readable reservation against text and data mining. Most forbid
commercial reuse in their terms of use, and five Stellantis brands disallow PDFs
in `robots.txt`. Use of manufacturer documents stays a decision for the owners.

No open source was found for Italian list prices, boot volume, width with
mirrors or under-seat storage. Seat height and fuel tank size come only from
MotoSpecDB, for the few two-wheelers it describes without ambiguity.

## The sources

| | EEA | RDW | MotoSpecDB |
| --- | --- | --- | --- |
| `source_key` | `eea-co2-cars` | `rdw-open-data` | `motospecdb` |
| What it is | One record per new car registered in the EU, reported by each country | The Dutch vehicle register and its type-approval tables | A worldwide dataset of 1,000 motorcycles and scooters by Campdal Studio, said to be cross-checked against owner's manuals |
| Licence | Free reuse, commercial included, with attribution to the EEA ([legal notice](https://www.eea.europa.eu/en/legal-notice)) | Public domain, declared in each dataset's metadata | [CC BY 4.0](https://motospecdb.com/en/open-data/): credit "MotoSpecDB (https://motospecdb.com)" with a link to the model page |
| Endpoint | `https://co2cars.apps.eea.europa.eu/tools/api` (Elasticsearch query in the URL) | `https://opendata.rdw.nl/resource/<dataset>.json` (Socrata) | `https://motospecdb.com/api/v1/bikes.json`, one file |
| Datasets | Italy, registration year 2024, final status | `m9d7-ebf2` registered vehicles; `gr7t-qfnb` type-approval engine data; `8ys7-d773` fuel and motor data per registered vehicle | The `bikes` array |
| Used for | Which cars sell in Italy, mass, engine power, displacement, CO2, consumption, electric range | Car length, width, height, seats and body style (sedan only); mild or full hybrid; everything for two-wheelers | Seat height, wet weight and fuel tank of two-wheelers |
| Access rule | No robots file | `robots.txt` asks for one request per second | `robots.txt` allows the API; one request per run |

Three more registers are read from their bulk files. Each file has one row per
registered vehicle, or per approved type in the `TAS` file, and is replaced in
place by its publisher.

| | Traficom | Regitra | FEDRO `eDatenblatt` | FEDRO `TAS` |
| --- | --- | --- | --- | --- |
| `source_key` | `traficom-open-data` | `regitra-open-data` | `astra-edatenblatt` | `astra-tas` |
| What it is | The Finnish vehicle register | The Lithuanian vehicle register | Swiss data sheets of vehicles registered on an EU certificate of conformity | Swiss type approvals of cars |
| Licence | [CC BY 4.0](https://avoindata.suomi.fi/data/fi/dataset/ajoneuvojen-avoin-data) | [CC BY 4.0](https://data.gov.lt/datasets/1211/) | Not written down for this file | Free with FEDRO cited as the source |
| File | `https://opendata.traficom.fi/Content/Ajoneuvorekisteri.zip` | `https://www.regitra.lt/wp-content/uploads/failai/Atviri_TP_parko_duomenys.zip` | `https://opendata.astra.admin.ch/ivzod/3000-eDatenblatt/eDatenblatt.csv` | `https://opendata.astra.admin.ch/ivzod/4000-Typengenehmigungen_TAS/4300-Datensaetze/TAS_Automobil.csv` |
| Used for | Transmission; length, width, height and seats where RDW has none | Transmission | Transmission, driven wheels; dimensions and seats where RDW and Traficom have none; motor power of electric cars | Transmission, driven wheels |

All seven sources stay `manual_validation_only` until a person signs their review:
[`eea-co2-cars.md`](source-reviews/eea-co2-cars.md),
[`rdw-open-data.md`](source-reviews/rdw-open-data.md),
[`motospecdb.md`](source-reviews/motospecdb.md),
[`traficom-open-data.md`](source-reviews/traficom-open-data.md),
[`regitra-open-data.md`](source-reviews/regitra-open-data.md),
[`astra-edatenblatt.md`](source-reviews/astra-edatenblatt.md) and
[`astra-tas.md`](source-reviews/astra-tas.md). Until then their facts are stored
and visible, but `eligible` is false and the Advisor ignores them.

The EEA year is fixed to 2024 because it is the latest year with final data
(1,555,580 Italian records). The 2025 data is provisional.

## Run it

All commands run from the repository root. Runs sit side by side in the
git-ignored `data/private/catalog/`, one folder per download. That common folder
is the artifact root: evidence paths in a bundle start with the run's folder name,
so never rename a run folder after its bundle is published.

```sh
ROOT=data/private/catalog
RUN=$ROOT/open-data-2026-11-23

# 1. Download. About 800 requests, then the four bulk files (1.6 GB).
#    Safe to repeat: it resumes. --no-bulk skips the bulk files.
uv run --frozen --project apps/api python apps/api/scripts/build_open_data_catalog.py \
  fetch --run-dir "$RUN"

# 2. Build, offline. Also refreshes the committed gap register in docs/.
uv run --frozen --project apps/api python apps/api/scripts/build_open_data_catalog.py \
  build --run-dir "$RUN" --register-dir docs

# 3. Check the bundle against its evidence, offline.
uv run --frozen --project apps/api python apps/api/scripts/import_catalog_v2.py \
  --check "$RUN/cars.catalog-v2.json" --artifact-root "$ROOT"

# 4. Stage, then publish, on the database in DATABASE_URL.
uv run --frozen --project apps/api python apps/api/scripts/import_catalog_v2.py \
  --stage "$RUN/cars.catalog-v2.json" --artifact-root "$ROOT"
uv run --frozen --project apps/api python apps/api/scripts/import_catalog_v2.py \
  --publish <BATCH_ID> --artifact-root "$ROOT"
```

The run directory holds:

| File | Content |
| --- | --- |
| `artifacts/` | Every raw response, unchanged, and one extract per bulk file |
| `manifest.json` | For each response or extract: URL, retrieval time, SHA-256 |
| `bulk/` | The downloaded bulk files. A cache: delete it after the fetch, or point `--bulk-dir` elsewhere |
| `cars.catalog-v2.json` | The car bundle |
| `two-wheelers.catalog-v2.json` | The motorcycle and scooter bundle |
| `report.json` | Per model: registrations, chosen versions, gaps |
| `open-data-gaps.md`, `.json` | The gap register for this run |

A bulk file is too large to keep as evidence and holds one row per vehicle. The
run keeps an extract instead (`artifacts/<register>/versions-<hash>.json`): for
each type-approval version the run asks about and each make spelling, how many
rows hold each value of the columns read. The extract also records the file's
URL, size, SHA-256, `Last-Modified` date and retrieval time, and the number of
rows read. Nothing that identifies one vehicle is stored. A run fetched with
`--no-bulk` still builds; the fields the registers decide stay empty with the
reason `registries_not_fetched`. `build --without-register <source_key>` builds
the cars as if one register had not been fetched, and `report.json` names it.

`fetch` is the only step that uses the network. `build` reads only the run
directory and checks each file against its hash, so the same run directory always
gives the same bundle, byte for byte. Keep every published run directory: each
publication verifies its bundle against the stored responses, and a later run
continues the earlier bundle.

## How cars are chosen

1. **Names.** EEA writes commercial names as each dealer typed them (`X1 SDRIVE18I`,
   `TUCSON IX35`). The hand-reviewed table
   [`data/open-data/car-names.it.json`](../data/open-data/car-names.it.json) maps
   each `(make, name)` to one model. An exact name wins over a prefix. A name
   without a rule is never imported; it is listed in the register.
   Some names cover two models: Italy registers the Corolla, the Corolla Touring
   Sports and the Corolla Cross all as `TOYOTA COROLLA`, and RDW does the same.
   A rule may then list `type_approvals` (approval numbers without the revision,
   for example `E6*2018/858*00186`, the Corolla Cross). That model takes only
   those approvals; the rule without the list keeps the rest. The names list
   does not count approvals, so before ranking the builder asks EEA for the
   exact number of registrations of each part (`eea/partition-*.json`, an exact
   document count; an approximate count stops the build). That number ranks the
   part and is the denominator of its powertrain shares, so registrations
   without a fuel or fuel mode still count. A model without a split is asked
   exactly what it was asked before.
2. **Top 100.** Models are ranked by 2024 Italian registrations after the mapping.
   The first 100 are imported (1,345,260 registrations, 86% of the year).
3. **Powertrains.** Inside a model, EEA counts the registrations per fuel and fuel
   mode. These totals are exact. A group is kept when it holds at least 5% of the
   model's registrations, up to four groups. Methane and E85 are skipped because
   the catalog has no code for them.
4. **One version per powertrain.** A group's variant is its most-registered
   EU type-approval version (approval number, variant, version). Among the three
   most-registered, the first one that RDW knows completely is preferred.

So a variant is not a trim. It is "the best-selling approved version of this
powertrain". Its key ends with a hash of the three approval codes, which are also
stored as `external_references`.

One version can be a small slice. Volkswagen-group cars spread one powertrain
over hundreds of approval versions: the best-selling diesel Audi Q3 Sportback
version has 377 of 5,796 registrations. A version under 10% of its powertrain is
flagged `version_covers_small_share` in the register. Its values are real, but
other versions of the same powertrain can differ.

## How values are decided

Registries hold typing errors. In one real version, 8 of 1,034 cars are recorded
at twice the engine power. The rule is the same for both sources:

1. Count the registrations per value, for one version.
2. Drop every value held by fewer than 2% of them. It stays in the evidence
   excerpt but does not shape the result.
3. One value left: it is exact. Several left: the fact is an interval from the
   lowest to the highest.
4. For values that should be one number per version (mass, power, displacement,
   length, width, height, seats), an interval wider than 5% is not published. The
   field goes to the register as `registry_values_disagree`.
5. If too many different values exist to apply step 2, the field is not published
   (`too_many_values`).

Every published value gets one `verified` decision with `actor_kind: rule`,
`actor_id: open-data-builder` and `policy_version: open-data-v2`.

| Metric | Source field | Notes |
| --- | --- | --- |
| `mass_kg` | EEA `m (kg)` | Context `method: mass_in_running_order` |
| `engine_power_kw` | EEA `ep (KW)` | Not for electric cars: EEA does not say which power it is |
| `system_power_kw` | `eDatenblatt` `27.3. MaximumNetPowerElectricEngine` | Electric cars only: the motor's maximum net power, entry 27.3 of the certificate of conformity. The continuous rated power (entry 27.4) is not read |
| `engine_displacement_cc` | EEA `ec (cm3)` | |
| `co2_g_km` | EEA `Ewltp (g/km)` | WLTP combined. Usually an interval: it changes with wheels and options |
| `liquid_consumption_l_100km` | EEA `Fc` | WLTP combined, rounded to 0.1 (EEA stores a 32-bit float) |
| `electric_consumption_kwh_100km` | EEA `z (Wh/km)` | Electric cars only, divided by 10 |
| `electric_range_km` | EEA `Zr` | Electric cars only |
| `length_mm`, `body_width_mm`, `height_mm` | RDW `lengte`, `breedte`, `hoogte_voertuig` | Whole centimetres, multiplied by 10; the raw value and unit are kept |
| `seats` | RDW `aantal_zitplaatsen` | |
| The same four, where RDW has no value | Traficom `ajonKokPituus`, `ajonLeveys`, `ajonKorkeus`, `istumapaikkojenLkm`, then `eDatenblatt` `5. Length`, `6. Width`, `7. Height`, `42. NrOfSeatingPositions` | Millimetres. The first register that settles the value supplies it |

CO2 and fuel consumption of plug-in hybrids use `cycle: weighted_combined` and
`battery_condition: weighted`: their values (16 to 43 g/km) are the weighted ones.

RDW dimensions were checked against one manufacturer document only, the Toyota
Yaris Cross price list: length 4,167 mm against 4,170 from RDW, width 1,765
against 1,770, height 1,595 against 1,600. That fits a rounding up to the next
centimetre. The other models are **not** checked against manufacturer documents.

RDW values are used only when RDW has registrations of the **same** approval
number, variant and version, under the same make. A match on the approval number
alone is not enough, because one approval covers several bodies and engines.

### Transmission and driven wheels

Neither EEA nor RDW names the gearbox or the driven wheels. The bulk registers
do, as codes. Both are identity fields of a variant, not facts with a decision.

A register is asked about every candidate version of every kept powertrain, and
it answers for a variant only with rows of the **same** approval number, variant
and version under the same make. The approval number is compared in lower case,
without its revision, without amending acts and without leading zeros. A make
matches after the usual normalisation; the builder also accepts the spellings it
found on most rows of one make ("Volkswagen, VW", "VW", "MG, Roewe"). Rows under
any other make are left out.

| Field | Register column | Reads as |
| --- | --- | --- |
| Transmission | Traficom `vaihteisto` | 1 manual; 2, 3 and 5 automatic |
| | Regitra `PAVARU_DEZES_TIPAS` | `MCHNCT` manual; `ATMTCT` and `CVT` automatic; `NTST` is "not stated" |
| | `eDatenblatt` `28. GearboxTypeCode` | `M` manual; `A` and `C` automatic |
| | `TAS` `gearboxEmissions1..4.chGearboxType` | `m6` manual; `a8`, `m7a` (automated manual) and `s` (stepless) automatic |
| Driven wheels | `eDatenblatt` `N2 Antri`, `TAS` `driveType` | `V` front, `H` rear, `A` all |

Inside one register the rule is the one used for numbers: a code held by fewer
than 2% of the filled rows is an entry error. Then:

- a code the table does not explain decides nothing (`registry_code_unexplained`).
  That is Finland's 4 ("manual or automatic"), 6 ("variable ratio") and `Y`
  ("other"), its 8 and 9, which its code list of 2014 does not contain, and the
  Swiss `F` and `O`, which no list read explains;
- two meanings left in one register decide nothing (`registry_codes_disagree`).
  That is a version sold with both gearboxes;
- registers that state a value must agree, or the field stays empty
  (`registries_disagree`). A register that knows the version but states nothing
  usable does not block another that does.

Every register that states the chosen value is cited as evidence of the variant.

A published variant keeps its identity. A later run that could add the
transmission to a variant already published without one leaves it as it is and
lists it in `report.json` under `update.identity_differs`.

### Mild or full hybrid

Type approval has one class for every hybrid without a plug, and EEA marks them
all `H`. RDW records the net power of the electric motor of each registered
vehicle (`8ys7-d773`, field `netto_max_vermogen_elektrisch`). The builder reads it
for up to five registered vehicles of the exact version and applies a rule:

- every motor **below 20 kW**: mild hybrid (`MHEV`);
- every motor **30 kW or more**: full hybrid (`HEV`);
- anything else, or no value: `powertrain_type` stays unknown.

The limits are a judgement, not a regulation, and they were chosen on the same
cars they classify. On the first run the 68 hybrids with a value have a motor of
17 kW or less (51 variants, 12 V and 48 V systems) or of 32 kW or more (17
variants), and none lies between. `report.json` lists the motor power of every
hybrid under `electric_motor_kw`, so a person can check the rule.

Two things to know when checking it:

- **The registered power is not the brochure power.** The Stellantis 48 V hybrids
  (Peugeot 208, Jeep Avenger, Fiat 600 and others, 14.6 to 15.6 kW in the register)
  are advertised with a 21 kW motor and can move on electricity for about one
  kilometre at low speed. The rule calls them mild, as Italian catalogues do
  (checked for the Peugeot 208 and the Jeep Avenger on 2026-11-23).
- **Licence plates.** The stored responses and their URLs contain the plates of
  the sampled Dutch vehicles, which RDW publishes as open data. Publication copies
  those URLs into the database.

The approval table `gr7t-qfnb` was tried first and rejected: it has the motor's
30-minute power for 45 of the 73 hybrids only, and that value does not separate
the two kinds (a mild Mercedes GLC has 10.0 kW, a full Hyundai Kona 10.1 kW).

### Electric motor power

EEA does not say whether its power figure for an electric car is the peak or the
30-minute value, so it is not used. The Swiss `eDatenblatt` file names the
certificate entry: column `27.3. MaximumNetPowerElectricEngine`, next to
`27.4. MaximumContinuousRatedPowerVeh`. An electric car whose exact version is in
that file takes its `system_power_kw` from column 27.3, when every row of the
version states the same value. A hybrid keeps only its engine power: the file's
motor power is not the power of the whole car.

No second register checks this value. The reason of a variant without it is
`bev_power_definition_unknown`.

### What is left empty on purpose

- **Hybrid kind without a Dutch registration.** The rule above needs a registered
  vehicle of the exact version. Without one, `powertrain_type` stays unknown.
- **LPG cars.** A bi-fuel car has one CO2 and one consumption value per fuel. EEA
  gives one number without naming the fuel, so neither is published.
- **Plug-in electric consumption and range.** EEA does not say whether they are
  weighted or pure-electric values.
- **Trim, generation, model year.** No source names them.
- **Transmission and driven wheels without an exact register match.** See
  "Transmission and driven wheels". The driven wheels come only from the two
  Swiss files.
- **Body style, except sedan.** See below.

### Body style

RDW records the body of every registered car as an EU bodywork code
(`inrichting` in `m9d7-ebf2`). The builder reads it for the exact version, with
the same 2% rule as for values, and only from rows of the same make. A vehicle
gets a body style when every variant has an exact RDW version, each version has
one code, and all variants agree. Otherwise it stays unknown, with a reason in
the register; a vehicle is never split by guess.

Every variant of a vehicle inherits its body style, and a filled body style is
frozen. So a later run (`--previous`) fills a published vehicle's body style only
when it checked every variant the bundle keeps for that vehicle; a published
variant that the run did not select blocks the fill
(`rdw_body_unconfirmed_for_kept_variants`). A new variant whose registry code
contradicts the body style a vehicle already has is held back and listed
(`rdw_body_conflicts_published`). A new variant without any registry code is
added and inherits the body style.

The code is a legal class, not the body a buyer means, so only `sedan` maps
(to `sedan`). On the 2024 top 100 the registry writes `stationwagen` for the
Volkswagen Golf, Mercedes-Benz A-Class and Volkswagen T-Roc, `MPV` for the Fiat
Panda, Kia Picanto and Tesla Model Y, and `hatchback` for the Toyota Corolla
Cross, Suzuki Vitara and Dacia Duster. Mapping those codes would label crossovers
as hatchbacks and city cars as MPVs, and a filled body style is frozen. No new
catalogue value was invented for them.

The separate bodywork dataset `vezc-m2t6` (`carrosserietype` with a European
description) was considered and not used: it is keyed by licence plate, while
the import links RDW to EEA by approval number, variant and version, which
`m9d7-ebf2` filters directly.

## Two-wheelers

EEA covers cars only, so the list of two-wheelers is hand-made:
[`data/open-data/two-wheelers.it.json`](../data/open-data/two-wheelers.it.json)
holds 20 popular models with the exact RDW make, commercial name and displacement.
It is not an official sales ranking.

For each entry the builder takes the approval version with the most Dutch
registrations since 2024, then reads displacement, mass in running order, length,
width, height and seats from `m9d7-ebf2`, and net engine power from the
type-approval table `gr7t-qfnb` (latest revision). The approval table writes
version codes without leading zeros (`0` for `00`), so codes are compared without
them. Fuel is read from the approval's energy code, never assumed.

RDW proves that the version is approved in the EU. It does not prove that the same
version is the one sold in Italy.

Seat height, wet weight (`mass_kg` with `method: wet`) and fuel tank come from
MotoSpecDB. A person links each two-wheeler to one entry with the `motospecdb`
field of the two-wheeler table. The link records the entry's slug and what the
entry said when it was checked: model name, years and chassis codes (taken from
the file retrieved on 2026-11-24). The builder refuses the entry when the link
records only a slug (`motospecdb_link_unbound`), when the entry no longer says
what the link records (`motospecdb_link_changed`: review it again and update the
link), when its make differs, when it joins variants or generations (a model
named "A / B" or more than one chassis code), when its years do not cover the
Dutch registrations read (from 2024 to the download year), or when it lacks its
model page or its owner's manual citation (`motospecdb_attribution_missing`: the
CC BY credit needs the page). A chassis code equal to the Dutch commercial name
no longer overrides the years. Only those three measured fields enter; the
publisher's estimates (`est_*`, `seat_arch_factor`) never do (ADR-016). Each
value keeps the entry's citation and model page in its evidence excerpt.

The registry's mass in running order stays next to the wet weight. The detail
response shows `wet_weight_kg` only when a variant has one mass context, so for
these scooters the wet weight is readable only in `GET /vehicles/{id}/facts`.

## Before publishing to production

Nothing is frozen before publication: the bundles can be rebuilt as often as
needed. After publication, catalog v2 treats three kinds of data differently:

- **Values** (mass, power, consumption and so on) can be corrected. A later bundle
  adds a new decision that supersedes the old one, and the old one stays in the
  history.
- **Identity** (make, model, generation, phase, body, year, market, powertrain,
  fuel, transmission, drivetrain, type-approval references and the evidence the
  identity rests on) cannot be changed by the import, not even from "unknown" to a
  value. The one exception is body style: a later bundle may fill an unknown body
  style, appending the snapshot that states it, and never overwrite a known one
  (see [catalog v2](catalog-v2.md), "Identity migration and ownership"). Any
  other correction needs a hand-written, reviewed migration. "Frozen" means
  only this: the automatic import refuses the change, and a person makes it.
  Tried on a disposable local database (2026-11-24) for one published hybrid,
  from `MHEV` to `HEV`: the import of a bundle with the new kind was rejected and
  published nothing; a plain `UPDATE` was rejected by the trigger; one transaction
  that sets `drivewise.catalog_writer` to `v2` and updates `powertrain_type` and
  the derived `fuel_type` succeeded; the bundle with the same edit then published
  and a repeat returned `unchanged`. The same held for an empty generation and
  model year filled later on `vehicles`. The bundle must carry every edit made by
  hand: a bundle that still said `MHEV` was rejected with
  `Published identity differs at powertrain_type`. Not tried: splitting one
  vehicle into two generations, which moves variants instead of editing a column.
  Evidence rows are different: a `DELETE` on `fact_decisions` was rejected even
  by hand, so what is stored as evidence stays.
- **Evidence** (stored responses, observations, decisions) is append-only.
  Database triggers reject updates and deletions. A wrong value is retracted by a
  superseding decision. A wrong vehicle or variant row needs a reviewed migration
  or a backup restore.

**A later download must continue the published bundle, not replace it.** Every
download gives new evidence: an EEA response carries its own timing, and RDW counts
change daily. Measured on a disposable local database (2026-11-23): after
publishing the car bundle, a bundle rebuilt alone from a later download was
rejected with `Published identity differs at identity_evidence`. Built with
`--previous` (see "Updating"), the same download published: 1 changed value became
a superseding decision, 1,759 unchanged values added no rows, and a repeat returned
`unchanged`.

Things to settle before the first production publication, as measured on a
disposable local database (2026-11-23):

1. **Sources are not reviewed.** Until the two reviews are signed, facts have
   `eligible: false` and `GET /vehicles/{id}` shows none of their values.
   **Signing does not make the Advisor rank these cars.** The Advisor and the
   Guided Decision preview rank listings (an offer with a price, from a permitted
   Italian source), and this import creates vehicles and variants, not listings.
   Measured on a disposable local database (2026-11-24): with the 218 car
   variants published and both sources marked `permitted`, the Advisor had 0
   candidates, the same as before. Production also has 0: its 5 seed listings
   are excluded (2 `non_it_market`, 3 `source_not_permitted`).
2. **The detail response needs the branch `feat/vehicle-detail-facts`.** On `main`
   a v2 vehicle shows only seats and exact consumption, CO2 and range. That branch
   (on top of pull request #19) also fills length, width, height, displacement
   and, for cars with one engine, power. With the sources marked reviewed on the
   local database only, it showed for the 218 car variants: width 181, length
   179, height 178, displacement 205 (every car with an engine), power 108 (every
   car that is not a hybrid or electric), consumption 63 and CO2 57. A hybrid
   shows no power, because EEA gives the engine's power and not the system's.
   These counts are historical: they were measured on 2026-11-23, before ADR-018,
   and were not measured again.
3. **Ranges in the detail response.** The legacy fields hold one number. In the
   first run consumption is a range for 110 of 181 variants and CO2 for 138 of
   203 (measured 2026-11-23). Consumption and CO2 are now treated differently:
   - **Consumption** (liquid and electric): since ADR-018 (migration 0012) an
     eligible WLTP combined interval is published at its upper value, and
     `consumption_l_100km_basis` (or `energy_consumption_kwh_100km_basis`) says
     `interval_upper`; a single value says `exact`. How many variants now show a
     consumption was not measured.
   - **CO2** and every other interval (power, dimensions, range) stay empty in
     the legacy fields and are readable only in `GET /vehicles/{id}/facts`.
     Showing those ranges is a product and contract decision.
   - **Plug-in hybrids** show neither consumption nor CO2 in the legacy fields,
     because their values are weighted.
4. **Generation and model year are empty.** Neither source names them. They are
   identity fields, so publishing freezes them empty until a reviewed migration.
5. **16 models may mix two generations.** Their variants come from different type
   approvals (for example the old and the new Lancia Ypsilon). They are flagged
   `several_type_approvals` in the register and need a person to decide.
6. **The synthetic seed overlaps.** Production holds five synthetic seed vehicles;
   Dacia Sandero, Fiat Panda, Tesla Model 3 and Volkswagen Golf would appear twice.
7. **Five hybrids have no kind.** They read as plain `diesel` (4) or `petrol` (1)
   and show no consumption or CO2 in the legacy fields. The 8 diesel mild hybrids
   also read `diesel`, because the legacy `fuel_type` has no value for them;
   their `powertrain_type` is `MHEV`.
8. **`eDatenblatt` decides identity without written reuse terms.** The driven
   wheels of 100 variants and the transmission of 18 rest on that file alone, and
   both are part of the identity, which does not change after publication. Before
   the first production publication, either FEDRO confirms the reuse in writing
   or the bundle is built with `--without-register astra-edatenblatt`. Nobody has
   asked FEDRO yet. Development and local databases use the file meanwhile.

The two-wheeler bundle published on the local database as it is. In production
it should wait for the two-wheeler work in pull request #19, which adds the
filters and metrics the product needs for motorcycles and scooters.

## First run: 2026-11-23

| | Cars | Two-wheelers |
| --- | --- | --- |
| Models | 100 | 20 (12 scooters, 8 motorcycles) |
| Variants | 218 | 20 |
| Values in the bundle | 1,760 | 140 |
| Evidence files | 415 | 60 |

Share of the 218 car variants with each value: mass 100%, engine power and
displacement 94%, CO2 93%, consumption, width and seats 83%, length and height
82%. The 13 electric cars have electric consumption and range. All 20
two-wheelers have all seven values.

Of the 218 car variants, 181 have an exact RDW match and 37 have none. Of the 73
hybrids without a plug, 51 are mild, 17 are full and 5 have no kind. The kept powertrains cover 98.5% of the registrations of
the 100 models; the imported versions themselves are 26.7% of them.

Local proof on a disposable PostgreSQL 18: `--check`, `--stage` and `--publish`
succeeded for both bundles, and a second `--publish` returned `unchanged`.

## Third run: 2026-11-25

The EEA API was still down, so the run folder `open-data-2026-11-25` started as a
copy of the second run. The builder fetched 136 RDW responses (the hybrid queries
changed after the second run) and the four bulk files:

| File | Snapshot | Size | Rows read |
| --- | --- | --- | --- |
| Traficom | 2026-09-30 | 206 MB zipped, 956 MB unpacked | 5,260,993 |
| Regitra | modified 2026-10-21 | 168 MB zipped, 961 MB unpacked | 2,502,084 |
| FEDRO `eDatenblatt` | modified 2026-11-04 | 871 MB | 631,129 |
| FEDRO `TAS` | modified 2026-10-29 | 355 MB | 211,789 |

The registers were asked about 526 versions: every candidate version of every
kept powertrain. The bundle was built with the earlier name table, as the second
run was, and without `--previous`.

| | Second run | Third run |
| --- | --- | --- |
| Car variants with a transmission | 0 of 218 | 180 (135 automatic, 45 manual) |
| Car variants with the driven wheels | 0 of 218 | 156 (126 front, 26 all, 4 rear) |
| Car variants with length, width, height and seats | 180 | 194 |
| Car values | 1,760 | 1,814, none revised |

Of the 218 variants, 186 have their exact version in at least one register:
Regitra knows 154, `eDatenblatt` 127, Traficom 124 and `TAS` 56. Six of the 186
have no transmission: two versions are registered with both gearboxes (Renault
Captur LPG, Kia Sportage diesel hybrid), two have an empty field (Hyundai i20,
Opel Mokka) and two electric cars have a code no list explains (Volvo EX30, Dacia
Spring). The driven wheels are known for the 156 variants the Swiss files hold.
No two registers disagreed on any variant.

The 54 new values are dimensions and seats of 14 variants: Traficom supplies 6
variants and `eDatenblatt` 9, one of them shared. Thirteen of the 37 variants
without an exact RDW match now have all four values; 24 still have none.

One check against another source: the manufacturer price lists collected the
same day ([manufacturer-price-lists.md](manufacturer-price-lists.md)). For 24
variants a price-list row of the same model, fuel, powertrain and power names
the gearbox, and for 14 it names the driven wheels. The register value is among
the listed ones for 22 and for all 14. In the other two the list names only the
automatic version of that engine and leaves the manual one unnamed; the
register has the manual. No row contradicts a register.

The run was rebuilt on 2026-11-26 to read the electric motor power from the
extract it already held. Nothing was fetched. Nine of the 13 electric variants
gained a `system_power_kw`; the other four (Peugeot 3008, Hyundai Kona, Citroën
C4, Renault Twingo) have no exact version in `eDatenblatt`. The car values went
from 1,814 to 1,823, none revised, and no identity changed. The price lists
print a motor power for six of the nine. Four have a row at the registered value
(Jeep Avenger, Fiat 500 and 600, Mini Cooper). The Mini Countryman is listed at
230 kW against the register's 225, and the Dacia Spring only at 60 kW against
48.

The reuse terms of `eDatenblatt` are not written down (see its
[review draft](source-reviews/astra-edatenblatt.md)). The same run built with
`--without-register astra-edatenblatt` shows what rests on that file:

| | With `eDatenblatt` | Without |
| --- | --- | --- |
| Car variants with a transmission | 180 | 162 |
| Car variants with the driven wheels | 156 | 56 |
| Car variants with length, width, height and seats | 194 | 185 |
| Electric variants with a motor power | 9 | 0 |

Local proof on a disposable PostgreSQL 18: both bundles published on an empty
database and a repeat returned `unchanged`. On a database that holds the second
run, the same car bundle is refused (`UniqueViolation`, nothing published),
because a published identity does not change. A build with
`--previous open-data-2026-11-24` publishes there: it adds the 54 values and
lists 182 variants under `update.identity_differs`, without a transmission.
Production holds no publication yet, so the bundle built without `--previous` is
the one to publish first.

## Second run: 2026-11-24

The EEA API did not answer on 2026-11-24 (one try, timed out). The run folder
`open-data-2026-11-24` therefore started as a copy of the first run's
`artifacts/` and `manifest.json`, and the builder fetched only what was missing:
179 RDW responses (the body-style queries) and the MotoSpecDB file. All 101 EEA
responses and 517 RDW responses are the ones retrieved on 2026-11-23; the gap
register dates every response by host and day.

The bundles were built with `--previous open-data-2026-11-23`:

| | Before | After |
| --- | --- | --- |
| Car vehicles with a body style | 0 of 100 | 1 (Tesla Model 3, sedan) |
| Car values | 1,760 | 1,760, none revised |
| Two-wheelers with seat height, wet weight and fuel tank | 0 of 20 | 3 (Honda SH 125i, SH 150i, SH 350i) |
| Two-wheeler values | 140 | 149 |

Of the 100 car vehicles, 65 have one EU code that is not a catalogue body style,
30 lack an exact RDW version for some variant, and 4 have variants with
different codes. Of the 20 two-wheelers, 11 MotoSpecDB entries were refused
because they join variants or generations, and 6 models have no entry.

Local proof on a disposable PostgreSQL 16: the first run's bundles and then the
second run's bundles published, and a repeat returned `unchanged`. The Model 3
body style is credited to the RDW body-style response.

### The Corolla that is a Corolla Cross

The first run's `Toyota Corolla` is a Corolla Cross: its best-selling version
(approval `E6*2018/858*00186`, ZVG13, 4,460 mm) belongs to the Corolla Cross,
because Italy and RDW both register it as `TOYOTA COROLLA`. The name table now
splits the name by approval (see "How cars are chosen"). The split needs two
partition counts and two new EEA family responses
(`eea/family-toyota-corolla.json` and `eea/family-toyota-corolla-cross.json`), so
it waits for the EEA API, and the second run was built with the earlier table.
When it is applied:

- the published `it-toyota-corolla` keeps its Corolla Cross version, identity
  and values, and gains the true Corolla versions next to it. The Corolla Cross
  version that the split moves to the new model is held back, with the new model
  if it has no other version: the register lists it as
  `approval_published_under_other_model` with the published and the new variant
  keys, and `report.json` under `update.identity_review`. Retiring or moving the
  published version needs a reviewed identity correction;
- each model enters the ranking at its own exact count, which is not known yet
  (the name has 8,591 registrations in all), so which model becomes the 100th is
  decided only by the run that fetches the counts;
- fetch into a new run folder: a run that holds the unsplit Corolla response
  refuses to build (`Missing count eea/partition-...; fetch first.`) until the
  counts and both new responses are stored. A fetch refuses to replace a response
  that the run folder's own bundle cites, and `build` refuses the same folder for
  `--run-dir` and `--previous`.

The other Italian Corolla versions (ZWE219, 4,650 mm, `stationwagen` in RDW) are
the Corolla Touring Sports. They are registered in Italy in 2024 but not in the
bundle, because the import keeps one version per powertrain. The 4,790 mm Tesla
Model Y is first registered in RDW on 2025-01-31, so it is not in the 2024 EEA
year; the bundle's Model Y is the earlier 4,750 mm version.

No other model in the top 100 merges two different models under one name. Some
names join body variants (Ford Focus, Peugeot 308, Mini 3 and 5 doors) or two
generations (for example Peugeot 3008, Hyundai Kona, BMW X3); the register flags
those that have several type approvals.

## Updating

Before anything is published, rebuild freely. After a publication, download into a
new run folder next to the published one and build with `--previous`:

```sh
NEW=$ROOT/open-data-2027-06-01
uv run --frozen --project apps/api python apps/api/scripts/build_open_data_catalog.py \
  fetch --run-dir "$NEW"
uv run --frozen --project apps/api python apps/api/scripts/build_open_data_catalog.py \
  build --run-dir "$NEW" --previous "$RUN" --register-dir docs
```

The new bundles then contain the whole history:

- **Published vehicles and variants** are kept exactly as they are, with the
  evidence they were published on.
- **A changed value** becomes a new decision that supersedes the old one.
- **An unchanged value** adds nothing.
- **A value the new run cannot decide** keeps its published decision.
- **New models and new versions** are added next to the published ones.
- **A response copied from the published run** (same URL, retrieval time and
  hash) keeps the snapshot it was published with, also when a new model cites
  it; only responses fetched again get new snapshots.

`report.json` lists all of this under `update`. An entry under `identity_differs`
means the new run would describe a published vehicle or variant differently (for
example after a change to the name table). The published identity stays; changing
it needs a reviewed migration. An entry under `identity_review` is a new variant
held back because it contradicts a published identity: its approval version is
published under another model of the same make, or its registry body code
contradicts the vehicle's body style. It is also a line of the gap register, with
both keys. `withheld_vehicles` lists new vehicles held back because all their
variants were, and `body_style_withheld` the fills blocked as described in "Body
style". Publish the new bundles with the same import
commands and the same `--artifact-root`. The gap register describes the new run
only.

What to change for each kind of update:

- **New EEA year.** Change `EEA_YEAR` in
  [`open_data.py`](../apps/api/app/ingestion/open_data.py) when the year has final
  data, and review the unmapped names. A model whose best-selling version changed
  gets a new variant key; the old variant stays published.
- **More models.** Raise `TOP_FAMILIES`, or add rules to the name table.
- **Newer bulk files.** Nothing to change: each fetch downloads the files as
  they are that day, and the extract records which snapshot it read. A layout
  change (a renamed column) stops the fetch.
- **A new make spelling.** Add it to `REGISTRY_MAKES` only when it is on most rows
  of one make in a file you read.
- **More two-wheelers.** Add entries to the two-wheeler table. Check the exact RDW
  name and displacement first, because one name can cover a 50 cc and a 125 cc.
- **A changed rule.** Bump `VERSION`. It is part of every evidence ID, so the
  values of the new rule become new decisions instead of rewriting old ones.

The name list reads the 450 most-registered `(make, name)` pairs. Names below that
rank (22,729 registrations in 2024, 1.5%) are neither mapped nor listed.
