# Catalog v2: identity and evidence foundation

Implemented on 14 September 2026: an executable contract and additive evidence
storage. [The identity and facts design](catalog-identity-and-facts-design.md)
proposes the next change to this model. The follow-up publication workflow is documented below.

## Validate a bundle

```sh
.venv/bin/python apps/api/scripts/check_catalog_v2.py \
  --path data/fixtures/catalog/catalog-v2.synthetic.json
```

This command needs no database credentials or network access. It validates a
complete bundle with 3 vehicle identities, 5 variants, 2 snapshots, 7 observations
and 3 decisions. All fixture values are synthetic, including the decision labelled
`verified`. That label represents a review outcome inside the example, not
authoritative vehicle data. Source permission is `manual_validation_only`.

The referenced synthetic HTML artifacts are now shipped under
`data/fixtures/catalog/artifacts`. This original contract-only checker neither
downloads files nor verifies their hashes, factual truth or source rights.
The new importer described below also verifies local artifact hashes. The v1 writer rejects
v2 payloads, preventing accidental publication through the existing import path.

## Contract

The executable authority is
[`catalog_v2.py`](../apps/api/app/ingestion/catalog_v2.py).
[`catalog-v2.schema.json`](catalog-v2.schema.json) is generated from its models.
The `x-metric-units` annotation documents canonical units. Cross-record and
semantic checks require the Python validator; JSON Schema alone is insufficient.

Regenerate after changing the contract:

```sh
PYTHONPATH=apps/api .venv/bin/python - <<'PY'
import json
from pathlib import Path
from app.ingestion.catalog_v2 import CatalogV2
Path('docs/catalog-v2.schema.json').write_text(
    json.dumps(CatalogV2.model_json_schema(), indent=2) + '\n'
)
PY
```

Identity keys are stable identifiers, not regenerated descriptions. Vehicle
uniqueness uses make/model (case insensitive), vehicle type, generation, phase,
body style, model year and market. Unknown attributes participate in this check;
duplicate unknown identities are not silently merged. Same-name trims can identify
different powertrains. Dates and model years can explicitly remain unknown.

Market validation checks uppercase two-letter form and excludes `EU`, `XX`, `ZZ`;
it is not a complete ISO country registry. A source's coverage can still be `EU`.
External references retain namespace and value on each variant and are not
globally unique commercial identifiers.

| Domain | Canonical metrics / units |
| --- | --- |
| Power | `engine_power_kw`, `system_power_kw`, `continuous_power_kw`: kW |
| Engine | `engine_displacement_cc`: cm3; `cylinders`: integer count |
| Battery | `battery_gross_kwh`, `battery_usable_kwh`: kWh |
| Consumption | `liquid_consumption_l_100km`: l/100km; `electric_consumption_kwh_100km`: kWh/100km |
| Range/emissions | `electric_range_km`: km; `co2_g_km`: g/km |
| Dimensions | `length_mm`, `body_width_mm`, `width_with_mirrors_mm`, `height_mm`: mm |
| Practicality | `seats`: integer count; `cargo_volume_liters`: l; `mass_kg`: kg |
| Charging | `ac_charge_power_kw`, `dc_peak_charge_power_kw`: kW |
| Two-wheel | `seat_height_mm`: mm; `fuel_tank_capacity_liters`, `underseat_storage_liters`: l |
| Price | `list_price_eur`: EUR, the public list price including VAT |
| Running cost | `running_cost_eur_km`: EUR/km, the ACI total running cost at 15,000 km a year |

`vehicle_type` is `car`, `motorcycle` or `scooter`; variant fields are shared.
Two-wheel wet weight is not a separate metric: it is `mass_kg` with
`context.method: wet` (a dry mass uses another method). An adjustable seat height
is an interval. Licence category (AM, A1, A2, A) is not in the contract because
metrics are numeric; subjective scores such as agility or comfort are never
catalog facts.

### Running cost per km

`running_cost_eur_km` is ACI's total running cost per km at 15,000 km a year,
as printed in the national table. The context says what the number is:
`method` names the ACI table and the yearly distance, and `valid_from` and
`valid_to` span the table's year. A new year's table is a new context, not a
revision. The metric is stored only: no read view, ranking or API column uses
it. See [aci-costs-import.md](aci-costs-import.md).

### List price (ADR-015)

`list_price_eur` is the manufacturer's public list price **including VAT**, not
the turnkey price. It is exact and in cents. The observation that carries it must
also carry `list_price`, the terms of the price-list row it was read from:

| Field | Meaning |
| --- | --- |
| `printed_amount_eur` | The amount as printed in the row: the list price, or the turnkey price for `turnkey` |
| `printed_basis` | `incl_vat`; `excl_vat` when the list prints the price without VAT; `turnkey` when it prints only the turnkey price |
| `vat_rate_percent` | Required exactly when a printed amount excludes VAT: the price for `excl_vat`, or the on-road charge for `turnkey` |
| `on_road_charge_eur` | Required exactly for `turnkey`: the on-road charge the price list states |
| `on_road_charge_includes_vat` | Required exactly for `turnkey`: whether that charge includes VAT |
| `trim_label` | The row's version label, as printed |
| `price_list_valid_from` | The validity date the price list prints |
| `substitute_note` | Set when the registered version is no longer listed and the nearest current row supplies the price; says which row and what differs |

The stored value is always VAT-inclusive, and the validator checks it against
the terms, rounding half up to the cent:

| `printed_basis` | Stored value | Shown as |
| --- | --- | --- |
| `incl_vat` | the printed amount | printed |
| `excl_vat` | printed x (1 + rate/100) | computed from ex-VAT |
| `turnkey` | printed - charge, or printed - charge x (1 + rate/100) when the charge excludes VAT | computed from turnkey |

The on-road charge must be below the turnkey price. Amounts are positive, below
10^10 and have at most two decimals; the rate is a percentage with at most two
decimals. The arithmetic uses its own decimal context, so the caller's context
never changes a result, and an amount out of range is a validation error.
Other metrics refuse `list_price`. The terms sit on the
observation, not in the context, because the context is part of the fact key: a
new price list adds an observation and a decision that supersedes the old one in
the same context, instead of a second current fact. Keep the context to the
market only, so the compatibility read below can project the price.

The SQL check in `0011` repeats these rules for any direct write: required keys
and their JSON types, basis, rate and charge consistency, a real calendar date,
and the same amount with the same rounding (PostgreSQL's `round()` on these
positive amounts rounds half up, like Python). A missing key fails the check
instead of passing as SQL UNKNOWN.

An observation without terms serializes without a `list_price` key, and terms
without an on-road charge serialize without its two keys. A bundle staged before
these fields existed therefore keeps its dataset hash, and staging it again
finds the published batch instead of adding a second one.

An exact measurement uses equal `value_min` and `value_max`. Intervals stay
intervals. Original value/unit, source excerpt/locator and extractor version are
retained. No implicit conversion of CV/hp, gross/usable capacity, engine/system
power or WLTP/NEDC is performed; source normalizers are not implemented here.
The file loader parses decimal measurements without binary floating-point
rounding. JSON serialization emits them as decimal strings so staging and
publication can preserve the value stored in PostgreSQL `numeric` columns.

Consumption, electric range and CO₂ require procedure and cycle. Unknown
procedures can be stored as observations but cannot be verified. PHEV verification
also requires battery operating condition. Cargo volume requires method and
seating configuration; mass requires its definition. Unknown qualifiers do not
prove equivalence: review must resolve material configuration differences.
Serialized measurement context is limited to 1800 UTF-8 bytes in both validation
and SQL so complete contexts fit the composite foreign-key indexes. Longer source
text belongs in the evidence excerpt, not in a context identifier.

An observation can identify a variant, retain candidate keys or remain unmatched.
Only resolved observations can support decisions. Definite market or
validity-period mismatches are rejected. An omitted metric has no observation and
is unknown; zero is not substituted for missing data.
Applicability is checked for decisions without observations as well, including
`unknown` and `not_applicable` states.

Decisions record `verified`, `unknown`, `not_applicable` or `conflicted`:

- `verified` selects an observation from its evidence list.
- `conflicted` retains competing observations and cannot select a winner.
- `unknown` and `not_applicable` explain missing values without inventing them.

Every supporting observation must share the decision's variant, metric and
context, and must have been acquired before the decision. Multiple corroborating
observations are allowed. Decisions are ordered oldest first in one linear chain
through `supersedes_id`. Neither validation nor SQL implements majority voting,
source independence detection, an agent or an automatic truth classifier.

## Storage and compatibility

[`0008_catalog_evidence.sql`](../apps/api/migrations/0008_catalog_evidence.sql)
adds nullable vehicle type/generation/phase and variant powertrain/validity
attributes. It does not infer them from existing labels. UUIDs, legacy values
and source permissions are preserved.
[`0010_two_wheel_metrics.sql`](../apps/api/migrations/0010_two_wheel_metrics.sql)
extends the SQL metric domain and unit check with the two-wheel metrics. The unit
check now also rejects a unit for a metric it does not list.
[`0011_list_price_metric.sql`](../apps/api/migrations/0011_list_price_metric.sql)
adds `list_price_eur` (unit `EUR`) and the nullable `spec_observations.list_price`
column, required exactly for that metric.
[`0012_list_price_read_view.sql`](../apps/api/migrations/0012_list_price_read_view.sql)
replaces `catalog_read_specs` so a v2 spec exposes `list_price_eur` from its
eligible list-price fact, and applies ADR-018 to `catalog_scalar_facts` (see
"Current facts and consumers"). It must run after `0009`, which creates those
views.
[`0013_plug_in_hybrid_fuel_type.sql`](../apps/api/migrations/0013_plug_in_hybrid_fuel_type.sql)
renames the `fuel_type` of published v2 plug-in hybrids from `phev` to the
Advisor's names (see "Identity migration and ownership").
[`0014_body_style_provenance.sql`](../apps/api/migrations/0014_body_style_provenance.sql)
replaces `catalog_read_provenance` so a filled body style is credited to the
snapshot that states it (see "Identity migration and ownership").
[`0015_catalog_v2_read_view_pivot.sql`](../apps/api/migrations/0015_catalog_v2_read_view_pivot.sql),
rewrites the read path with the same eligibility rules as
`0012`. `catalog_scalar_facts` counts the current contexts of a metric in one
window pass, and `catalog_read_specs` pivots a v2 spec's scalar facts in one
`LATERAL` aggregate instead of one correlated subquery per column. v2 specs now
also publish length, body width, height, displacement and power, so Advisor v3
(Garage Fit, TCO) reads the same reviewed values as `GET /vehicles/{id}`, and
`catalog_read_provenance` credits those facts under the read-column names
(`width_mm`, `displacement_cc`, `power_kw`). The view columns keep their names,
types and order.
[`0016_security_and_integrity_hardening.sql`](../apps/api/migrations/0016_security_and_integrity_hardening.sql)
is additive: it changes no stored row and stops with a clear error when it finds
one that breaks a new rule. Statement triggers make `TRUNCATE` hit the same
append-only rejection as update and delete on `source_snapshots`,
`spec_observations` and `fact_decisions`. Snapshot `source_url` values must be
`https://`. A decision's `valid_from` and `valid_to` context values must be real
`YYYY-MM-DD` dates (`catalog_iso_date_valid`), so the `::date` casts in the read
views cannot fail on a stored row. `catalog_current_facts` counts a fact as
eligible only when its decision's `actor_kind` is `human` or `rule`, so an agent
decision needs a human or rule sign-off before it can rank. It also adds lookup
indexes for fact reads and for the retention purge of guided decisions and
recommendation runs.

| New table | Responsibility |
| --- | --- |
| `source_snapshots` | Source, URL, dates, SHA-256, artifact reference and evidence kind. Identical bytes can be acquired again at a later time. |
| `spec_observations` | Original/normalized measurement, context, excerpt/locator, extractor version, resolved spec FK or candidate keys. |
| `fact_decisions` | State, selected observation, evidence IDs, reason/actor/policy/time and preceding decision. |

Update/delete triggers preserve history. Composite foreign keys bind selected
evidence and preceding decisions to the same fact; unique indexes prevent two
roots or competing successors. A trigger validates all evidence IDs, their scope
and chronology. SQL also rejects unknown metric names, wrong units, nonfinite
numbers, invalid intervals and missing core measurement qualifiers. Application
validation remains required for the complete contract, including candidate
references, detailed context and PHEV applicability.

PR #12 stopped at validation/storage: the legacy identity constraint and required
model year still prevented publishing overlapping generations and unknown years.
The follow-up workflow below replaces that constraint after collision checks,
adapts readers and adds explicit staging/publication. It uses `catalog_v2_batches`
for tracking; the existing v1 `import_runs` contract remains unchanged.

Never automatically assign legacy `battery_kwh` or `horsepower` to a more specific
metric. The separate Decision Engine integration and Garage Fit issue remain as
recorded in the architecture review.

## Verification

Catalog evidence uses version `0008`; versions `0005`–`0007` belong to the
knowledge-profile and Guided Decision track. The migration runner rejects duplicate
versions and mismatched ledger filenames. If this unreleased catalog migration was
already applied as `0005_catalog_evidence.sql`, the runner moves that exact ledger
entry to `0008` in the migration transaction without replaying SQL or changing data.
The same transaction moves `0006_catalog_publication.sql` to `0009` when present.
An occupied destination version fails and rolls back instead of overwriting history.

Tests use disposable PostgreSQL 18 + pgvector, matching the existing CI database.
`bun run test:api:db` starts one and runs the suite on it. To use your own, point
`TEST_DATABASE_URL` and `DATABASE_URL` only at a disposable database:

```sh
APP_ENV=test .venv/bin/python -m pytest apps/api -q
.venv/bin/ruff check apps/api
```

The evidence integration test checks fresh migration, a second migration run
without changes, and a 0004 → 0008 upgrade inside an isolated schema rolled back
at completion. It exercises preserved IDs/values, immutable revisions, invalid
evidence associations, fork rejection and every metric/unit pair.

Verified after review on 22 September 2026: **210 backend tests passed, none skipped**,
using Python **3.11.15**, frozen dependencies and PostgreSQL **16.15** with
pgvector; Ruff passed. Both the v2 validation
command and the existing v1 `--check` command passed. The disposable container
was removed after verification; no live Neon database was migrated.

The older import integration test uses `catalog-v1.import-test.synthetic.json`,
keeping its original transactional scenarios independent of the larger coverage
fixture. `catalog-v1.synthetic.json` remains the coverage suite's dataset.

The SQL uses the project's PostgreSQL 16 target;
[PostgreSQL's constraint documentation](https://www.postgresql.org/docs/16/ddl-constraints.html)
describes the foreign-key and uniqueness guarantees used here.

## Staging and publication (follow-up to PR #12)

Migration `0009_catalog_publication.sql` and `import_catalog_v2.py` complete the
local acquisition boundary. No crawler, external requests, LLM, or live database
migration is performed. The caller supplies a **reviewed, self-contained v2
bundle** and the original files under one artifact root.

Run from the repository root, using Python 3.11+ and the API dependencies:

```sh
uv run --frozen --project apps/api python apps/api/scripts/import_catalog_v2.py \
  --check data/fixtures/catalog/catalog-v2.synthetic.json \
  --artifact-root data/fixtures/catalog/artifacts

# DATABASE_URL must point to the intended local PostgreSQL database.
uv run --frozen --project apps/api python apps/api/scripts/migrate.py
uv run --frozen --project apps/api python apps/api/scripts/import_catalog_v2.py \
  --stage data/fixtures/catalog/catalog-v2.synthetic.json \
  --artifact-root data/fixtures/catalog/artifacts

# Replace BATCH_UUID with the UUID printed by --stage.
# --allow-synthetic is required because the demo fixture uses .test hosts and a synthetic licence.
uv run --frozen --project apps/api python apps/api/scripts/import_catalog_v2.py \
  --publish BATCH_UUID --artifact-root data/fixtures/catalog/artifacts --allow-synthetic
```

The artifacts of `catalog-v2.synthetic.json` are explicitly synthetic and carry
real SHA-256 hashes. They exercise storage/API behavior and **never qualify for
ranking**, even when a fixture decision says `verified`. The demo bundle below is
the one exception, and it says so in every source name. For real bundles, use the ignored
`data/private/catalog/` directory and complete the [source review](source-review.md).

`--check` is offline. `--stage` validates the contract and every artifact hash,
rejecting missing files and paths/symlinks outside the root, then stores the bundle
in `catalog_v2_batches`. It does not modify catalog identities or evidence tables.
Keep original files at their artifact paths: the database retains references,
not a separate file copy. `--publish` checks the files again and atomically writes
sources, identities, snapshots, observations, decisions and publication time.
Failure rolls back all publication writes; the staged batch remains available.

The canonical bundle hash makes staging idempotent. Republishing the same batch
returns `unchanged`. Other bundles may repeat unchanged evidence IDs, but an ID
with different content is rejected. Include complete predecessor chains and their
evidence in revision bundles. A stale bundle cannot replace a newer decision;
a competing successor is rejected by the database. Batch publishers serialize on
one transaction advisory lock. Existing sources retain their database metadata
and permissions: importing an older bundle cannot re-enable a revoked source.

### Demo catalogue (synthetic, ranks)

`data/fixtures/catalog/catalog-v2.demo.synthetic.json` feeds the demo site. It holds
10 invented cars (petrol, diesel, mild, full and plug-in hybrid, electric; list
prices from 14,900 to 47,600 EUR), 3 invented motorcycles and 3 invented scooters.
Every make, model, value and price is invented (ADR-011). Both sources end their
name in "(synthetic)", carry the licence "Synthetic fixture only" and point to
`https://example.test/demo/...`.

The demo cars rank without any SQL update, so take care where you load the bundle:

- each source declares `ranking_permission: "permitted"`, and the first
  publication writes that permission (later bundles never change it);
- each snapshot declares `evidence_kind: "sourced"`, because the read views only
  publish sourced evidence. The artifacts are still invented files.

Load it only into a local or demo database, never next to real data. From the
repository root, with `DATABASE_URL` pointing at that database:

```sh
uv run --frozen --project apps/api python apps/api/scripts/migrate.py
uv run --frozen --project apps/api python apps/api/scripts/import_catalog_v2.py \
  --stage data/fixtures/catalog/catalog-v2.demo.synthetic.json \
  --artifact-root data/fixtures/catalog/artifacts
# Replace BATCH_UUID with the UUID printed by --stage.
# --allow-synthetic is required because the demo fixture uses .test hosts and a synthetic licence.
uv run --frozen --project apps/api python apps/api/scripts/import_catalog_v2.py \
  --publish BATCH_UUID --artifact-root data/fixtures/catalog/artifacts --allow-synthetic
```

Build the site with `VITE_SYNTHETIC_DATA=true` so every page shows the demo notice.
Since `0015` the read views publish v2 length, body width and height to the
Advisor when the bundle holds reviewed facts for them, so Garage Fit depends on
those facts being in the bundle. They still do not publish v2 transmission, so a
profile with an automatic-gearbox requirement stays provisional
(`insufficient_data`). Two-wheelers are listed but never ranked.

### Identity migration and ownership

The new unique index covers case-insensitive make/model, vehicle type,
generation, phase, body style, model year and market, with `NULLS NOT DISTINCT`.
It is built **before** dropping the old constraint, so existing collisions abort
the migration. Years, body style, fuel and trim can remain unknown. No arbitrary
default variant is selected when the bundle does not name one.

New identities use stable canonical/variant keys. Existing v2 identities must
match exactly, including their identity evidence; the ingestion path cannot
silently rename, merge, split or reparent them. Such corrections require a
separately reviewed migration/mapping.

One change is allowed: a later bundle may turn an unknown body style (`null`)
into a known one. The vehicle must keep its stored identity evidence as a prefix
and append at least one snapshot, the one that states the body style; that
snapshot can come from any source. Every published v2 variant of the vehicle
must be in the bundle, and gets the same body style. Identity eligibility then
also requires the appended source to be permitted, so the fill can only make
eligibility stricter. A known body style is never overwritten, and every other
identity field stays frozen. Body style is part of the identity key, so a fill
that collides with an existing identity is rejected by the unique index.

The read provenance credits the body style to the vehicle's **last** identity
snapshot and the fuel type to the variant's first. A bundle that fills a body
style must therefore append the snapshot that states it last, and the writer
refuses a fill whose last snapshot is already in the stored evidence (for example
`[registry, coachwork, registry]` over `[registry]`). Before `0014` both
were credited to the variant's first snapshot, so a filled body style still named
the vehicle's original source.

Publication derives `fuel_type` from powertrain and fuel. A petrol plug-in
hybrid is `plug_in_hybrid_petrol`, the name the Advisor scores. A diesel plug-in
is `plug_in_hybrid_diesel`, which the Advisor counts as `unsupported_fuel_type`
because it has no diesel plug-in energy model. Any other or unknown plug-in fuel
stays `phev`. Mild and full hybrids keep their existing names.

Adopting existing v1 records requires `--adopt-legacy` at publication and the
existing canonical/variant keys as the explicit mapping. Make, model, market,
model year and variant parent must agree, and all existing variants of each
adopted vehicle must be present. UUIDs and listing references are preserved.
The original rows are saved in `legacy_record`, with old provenance marked
historical. Legacy measurements are not promoted to verified facts or reinterpreted
as system power/usable battery capacity. Database triggers prevent the v1 writer
from updating v2-owned identities/specs. Back up the database before adoption;
reverting application code alone is not a supported data rollback.

### Current facts and consumers

`GET /vehicles/{vehicle_id}/facts` returns current decisions per variant, metric
and measurement context, including state, interval, evidence IDs, selected
source URL/excerpt/hash, policy and actor. `eligible` is separate from `status`:
identity evidence and all supporting observations must come from sourced,
permitted, licensed sources. Unknown, not-applicable and conflicted decisions
have no selected value. Unobserved metrics remain absent, not zero.

Current facts are SQL views over the immutable history. They select the revision
head **before** checking eligibility. Source revocation or a new negative decision
therefore removes a fact from calculations immediately, with no cache refresh or
fallback to an older verified value.

Compatibility reads project only unambiguous values from one current context
covering the whole variant. Multiple contexts and configured measurements stay
available in the facts API but are not flattened. Intervals are not flattened
either, with one exception (ADR-018): liquid and electric consumption given as
an interval are published at the upper value. `catalog_scalar_facts` carries
the published `scalar_value` and its `scalar_basis` (`exact` or
`interval_upper`); `catalog_read_specs` exposes the basis as
`consumption_l_100km_basis` and `energy_consumption_kwh_100km_basis`, and the
facts API adds `published_value` and `published_basis` to each fact, so the
engine and the facts API read the same number. Consumption,
range and CO₂ require WLTP combined and a known non-PHEV powertrain; cargo requires
`method: VDA` and `seating_configuration: all_seats_up`. The legacy scalar mapping
covers seats, cargo, liquid/electric consumption, WLTP range, CO₂ and the list
price. A v2 `list_price_eur` therefore follows the same permitted, sourced and
licensed rule as the other metrics; v1 rows keep their stored column.
For motorcycles and scooters, `GET /vehicles/{id}` adds a `two_wheel` block per
spec from the same scalar rule: seat height, wet weight (`mass_kg` with
`method: wet`), fuel tank and underseat storage. A seat range, or a dry and a wet
mass for the same variant, therefore yields null there; the facts API keeps both.
For every v2 spec, that response also fills the legacy fields that mean the same
as a fact, from the same scalar rule: `powertrain.displacement_cc`
(`engine_displacement_cc`), `dimensions.length_mm`, `dimensions.width_mm`
(`body_width_mm`) and `dimensions.height_mm`, as whole numbers only.
`powertrain.power_kw` is the power of the whole vehicle: it takes
`system_power_kw`, or `engine_power_kw` only when the powertrain is `ICE`.
`dimensions.curb_weight_kg` stays null, because no mass method of a fact is
defined as curb weight. Battery, mirrors-included width and other metrics remain
in the facts API; ambiguous legacy horsepower/battery fields remain null for v2
records.

Advisor and Model Analysis use the shared provenance and eligible scalar views.
They, and Guided Decisions, rank cars only: rows whose `vehicle_type` is not
`car` (legacy v1 rows without a type count as cars) never become candidates, and
Recommendations count them under `unsupported_vehicle_type`.
Model Analysis now also excludes unreviewed, inactive, expired and stale offers,
and does not use an unreviewed vehicle base price. Missing age/identity inputs
produce no maintenance estimate. Recommendations persist decision/observation IDs
with their provenance and calculated evidence. Vehicle APIs, resolver and frontend
accept unknown years and trims; the API also exposes generation and powertrain
identity. The separate `decision_engine/` package is not integrated by this PR.

### Boundary for the scraping PR

The [manufacturer collection agent](scraping.md) now archives immutable provider
captures, extracts and investigates evidence in separate OpenRouter passes, and
emits this v2 bundle format. The capture hash identifies the stored representation;
it must never be presented as an original PDF hash when only parsed text was
returned. Source permissions remain operator-owned. Bundles may be staged without
publication. Publication is not itself a factual verifier: it validates the
reviewed decisions and their structural/evidence requirements.

This pilot uses complete bundles, local artifact files and read-time SQL views.
Incremental cross-bundle references, identity correction tooling, large-scale
query optimization and remote artifact storage are separate changes when needed.

Publication verification (17 September 2026): **215 backend tests passed, none
skipped**, with Python 3.11.15 and a fresh disposable PostgreSQL 16 + pgvector.
Ruff passed. Frontend: **53 tests**, typecheck and production build passed;
React Doctor reported 100/100. The shipped fixture also passed the actual CLI
sequence `--check` → `--stage` → `--publish` → repeat (`unchanged`). No live Neon
database or real source was modified.
