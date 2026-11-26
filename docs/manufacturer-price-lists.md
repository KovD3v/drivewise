# Manufacturer price lists: private collection and join

No open source publishes Italian list prices (see
[open-data-import.md](open-data-import.md)). The official price lists of the
manufacturers do. This page describes how Drivewise collects them, checks them
and joins them to the car variants of the open-data bundle as `list_price_eur`
facts ([ADR-015](DECISIONS.md)).

The collection is private. It lives in the git-ignored
`data/private/catalog/manufacturer-prices-<date>/` and is never committed. Most
manufacturers forbid commercial reuse of their site content without written
consent, so every source stays `manual_validation_only`: the facts are stored, no
ranking reads them, and nothing here is permission to show them in a commercial
product. The review that could change that is step 2 of
[first-cars-curation.md](first-cars-curation.md).

## The collection

One folder per brand, written by hand or by a collecting agent:

| File | Content |
| --- | --- |
| `models.json` | The wanted models (make, model), at the top of the collection |
| `<brand>/manifest.json` | One entry per document: URL, final URL, retrieval time, SHA-256, access method, whether `robots.txt` allows the path, the validity date and the line that prints it |
| `<brand>/<id>.pdf`, `.html` or `.json` | The document exactly as retrieved |
| `<brand>/<id>.txt` | Its text. Every excerpt is checked against this file |
| `<brand>/rows.jsonl` | One price row per line: one engine in one trim |
| `<brand>/facts.jsonl` | Optional: boot volume and width with mirrors. Not joined yet |
| `<brand>/notes.md` | The terms of use read, the robots rules, and per model what was found |

The exact fields are the models `Document`, `PriceRow` and `FactRow` in
[`price_lists.py`](../apps/api/app/ingestion/price_lists.py). The collection's
`README.md` holds the rules for whoever collects:

- only public pages of the manufacturer's official Italian site or press site;
- `robots.txt` read first, and a disallowed path never fetched on purpose;
- no login, no captcha, no paid service, at most one request per second;
- no promotional, financed or discounted price;
- a field the document does not state stays empty.

A row records the amount as printed and its basis: `incl_vat`, `excl_vat`, or
`turnkey` with the on-road charge printed in the same document. A turnkey price
without that charge is not recorded, because it cannot be brought back to the
list price.

An amount is read in the notation it is printed in: Italian (`25.013,70`),
English (`40,900` or `35,803.28`), or a plain number of a data file
(`19713.11`). The form tells them apart, except for `25.013`, which is 25,013
euro in Italian and 25 in English. So the checker refuses a document whose rows
print some amounts with a point between thousands and others in English
notation.

## Check and build

```sh
DIR=data/private/catalog/manufacturer-prices-2026-11-25
CARS=data/private/catalog/open-data-2026-11-25/cars.catalog-v2.json

# 1. Check the collection: schema, hashes, and every amount and excerpt in the text.
uv run --frozen --project apps/api python apps/api/scripts/check_price_lists.py --dir "$DIR"

# 2. Join. Refuses a collection with errors. Writes prices.catalog-v2.json and
#    prices.report.json into the collection folder.
uv run --frozen --project apps/api python apps/api/scripts/build_price_bundle.py \
  --dir "$DIR" --cars "$CARS"

# 3. Check the bundle against its evidence.
uv run --frozen --project apps/api python apps/api/scripts/import_catalog_v2.py \
  --check "$DIR/prices.catalog-v2.json" --artifact-root data/private/catalog
```

The collection and the open-data run must sit in the same folder: it is the
artifact root, and evidence paths start with the folder names.

The bundle is an overlay. It repeats the identity of each priced vehicle and
variant from the car bundle, with the snapshots that identity cites, and adds one
source per brand (`<brand>-it-documents`, `curated_internal`), one snapshot per
document, and one observation and one decision per priced variant. Build it
against the car bundle that is published, because a published identity does not
change.

## How a price is chosen

A variant is the best-selling approved version of one powertrain, not a trim. Its
price is the cheapest list row of its engine: the entry price of that engine.

1. **Same engine.** A row fits when nothing it states contradicts the variant's
   fuel, powertrain, transmission or driven wheels, and its printed power is the
   registered one: within 0.5 kW, or within 1 CV when the row prints only CV.
   The registered power is the engine's. For an electric car it is the motor
   power of the Swiss register (`system_power_kw`), and a car without one
   matches no row.
2. **Substitute.** When no row fits, a row may stand in if it states the
   variant's own fuel and powertrain and contradicts nothing else. The nearest
   power wins, then the lowest price. The observation carries a
   `substitute_note` that names the registered and the printed power. A register
   gives a hybrid's engine power and a price list its system power, so most
   hybrids are priced this way. For a combustion engine, mild hybrids included,
   and for an electric car, the row must print a power within 15% of the
   registered one. Nearer than that it is a retune of the same engine or motor;
   farther it is another one, and the variant keeps no price.
3. A list row is preferred to a "from" price of a model page.
4. Rows of a document that `robots.txt` disallows stay in the collection and are
   never used.

The value is always the price with 22% VAT and without on-road costs. A row
without VAT gains the 22% VAT, and a turnkey row loses its printed on-road
charge. A page without a printed validity date takes the retrieval day, and the
decision says so.

A variant without a price has one of three reasons in `prices.report.json`:
`no_document` (no usable row for the model), `robots_disallowed`, or
`no_row_for_this_engine`.

## Run of 2026-11-25

The collection covers the 115 models wanted for the 2025 list, in 36 brand
folders: 167 documents, 1,280 price rows from 24 brands, and 69 fact rows. The
checker reports 0 errors. A second check, independent of it, sampled 70 rows
across the 24 brands: the amount is in a fresh text extraction of the saved
file, and the file hash equals the manifest's, for all 70.

Joined on 2026-11-26 to the 218 car variants of the open-data bundle of the same
run:

| Outcome | Variants |
| --- | --- |
| Priced at the registered power | 45 |
| Priced by a substitute row | 22 |
| `no_row_for_this_engine` | 64 |
| `no_document` | 71 |
| `robots_disallowed` | 16 |

The 67 prices come from 17 brands and reach 42 of the 100 models. They run from
19,800 to 66,770 EUR, with a median of 37,640. `import_catalog_v2.py --check`
accepts the bundle. No database holds it.

Five of the 67 are electric cars, priced since the car bundle states their motor
power: Jeep Avenger, Fiat 500 and 600 and Mini Cooper at the registered power,
and Mini Countryman by a substitute row (230 kW printed, 225 registered).

Local proof on a disposable PostgreSQL 18: the car bundle, this overlay and the
ACI cost overlay were staged and published in that order on an empty database.
`catalog_current_facts` then held 67 `list_price_eur` rows, none of them
eligible.

Why 64 variants have rows for the model and none that fits:

| Cause | Variants |
| --- | --- |
| The rows that could fit leave the fuel or the powertrain unstated, and none prints the registered power | 50 |
| Every row states another fuel, powertrain, gearbox or driven wheels | 8 |
| Rows of the same fuel and powertrain exist, all more than 15% away in power | 4 |
| Battery-electric without a registered motor power | 2 |

Two reasons sit behind the first cause. One is age, though it was not counted:
the variants come from the 2024 registrations and the lists from November 2026,
so an engine that left the range has no row. The other is what a price page
prints. The Peugeot pages name an engine "Hybrid 145" or "BlueHDI 130", with no
unit and no fuel, so the 68 rows of the 308, 3008 and 5008 price none of their
11 variants. The technical sheet in the same PDF prints the engine's own power:
100 kW for the Hybrid 145, which is the registered power of the hybrid 308, 2008,
3008 and 5008. A row has no field for that figure yet.

Why 71 variants have no document, by brand: Audi 17, Mercedes-Benz 8, Citroën 6,
Fiat 5, and four or fewer for 13 other brands. The causes found:

- The site prints only a turnkey price and no on-road amount: Audi, DR, EVO,
  Mazda, MG, Nissan, Opel, and Citroën C3 and C4, whose price table is an image.
- The site refuses automated access: DS, Mercedes-Benz, Tesla, Volvo XC60 and
  EX30. Nothing was done to get around it.
- No list was found, or the model has left the range: Fiat 500X and Tipo,
  Renault Captur, Hyundai i10, Ford Focus, Suzuki Ignis.

The 16 `robots_disallowed` variants are Renault (7) and Dacia (9). Their price
lists sit on a path the robots file disallows.

### Choices taken on 2026-11-26

| Question | Choice | Reason |
| --- | --- | --- |
| A site prints only a turnkey price, without the on-road amount | Not stored | ADR-015 defines the value as the price with VAT and without on-road costs. The charge runs from 744 to 1,250 EUR across the brands whose documents state it, so subtracting one would be a guess |
| Rows read from a path `robots.txt` disallows (Renault and Dacia, 81 rows, 16 variants) | Kept in the collection, never used | The collection rules forbid fetching such a path, and a price that came from one cannot be defended in a commercial product |
| Lists printed in English notation (Peugeot 308, 3008, 5008) | Read | The form of an amount tells its notation, and a document that mixes the two is refused |
| Electric cars, whose register power was unknown | Matched by the motor power of the Swiss register | It is the certificate's entry 27.3. Of the six such cars whose list prints a motor power, four have a row at exactly the registered one |

The first two can be revisited without touching the join. A brand document that
prints the on-road amount makes its turnkey rows valid. Written permission from
Renault and Dacia is the only thing that would free their rows.

### Fiat, Jeep, Lancia and Alfa Romeo

Their pages print only prices with VAT and on-road costs included, and the
robots file disallows their PDFs. The data file their configurator loads states
a price without VAT for each version, at the index it names
(`"PriceNoVatIndex": "2"`). 133 rows come from it, as `excl_vat`.

That this price also leaves out the on-road costs is measured, not stated. In
all 133 rows, the price at `PriceIndex` equals the one at `PriceNoVatIndex`
times 1.22 plus one amount per model line, within two cents: 1,100 for Fiat,
950 for Jeep Avenger and Renegade, 1,210 for Jeep Compass, 1,000 for Lancia and
Alfa Romeo.

The Fiat file for the Pandina names the model only as Pandina, so it gives no
row for the Panda.
