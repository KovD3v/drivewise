from typing import Any
from uuid import UUID

from app.repositories.catalog_read import (
    LIKE_ESCAPE,
    contains_pattern,
    spec_columns,
    vehicle_summary_columns,
)
from app.repositories.filters import EFFECTIVE_VEHICLE_TYPE_SQL, VehicleFilters
from app.repositories.list_price import (
    LIST_PRICE_COLUMNS,
    LIST_PRICE_FACT_JOIN,
    list_price_block,
)


PROFILE_PROVENANCE_FIELDS = (
    "source_id",
    "source_key",
    "source_name",
    "source_url",
    "source_license",
    "observed_at",
)


def _sourced_columns(owner: str) -> str:
    """The PROFILE_PROVENANCE_FIELDS of the row aliased `owner`, whose source is
    joined as `source`."""
    return f"""{owner}.source_id,
              source.source_key,
              source.name AS source_name,
              {owner}.source_url,
              source.license AS source_license,
              {owner}.observed_at"""


# VehicleProvenance of a v1 vehicle_provenance or vehicle_spec_provenance row.
_PROVENANCE_COLUMNS = f"""{_sourced_columns("provenance")},
              provenance.record_observed_at,
              provenance.content_hash,
              provenance.is_current,
              COALESCE(
                provenance.metadata->'supported_metrics',
                '[]'::jsonb
              ) AS supported_metrics"""
# VehicleProvenance of a v2 source snapshot, all but supported_metrics.
_SNAPSHOT_PROVENANCE_COLUMNS = """snapshot.source_id,
              source.source_key,
              source.name AS source_name,
              snapshot.source_url,
              source.license AS source_license,
              snapshot.retrieved_at AS observed_at,
              snapshot.retrieved_at AS record_observed_at,
              snapshot.content_sha256 AS content_hash,
              true AS is_current"""


def _profile_provenance(row: dict[str, Any]) -> dict[str, Any]:
    return {field: row[field] for field in PROFILE_PROVENANCE_FIELDS}


TWO_WHEEL_TYPES = {"motorcycle", "scooter"}
# Catalog v2 metric -> two_wheel field. mass_kg counts only as wet weight.
TWO_WHEEL_METRICS = {
    "seat_height_mm": "seat_height_mm",
    "mass_kg": "wet_weight_kg",
    "fuel_tank_capacity_liters": "fuel_tank_capacity_liters",
    "underseat_storage_liters": "underseat_storage_liters",
}



def _feature_response(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "feature_key": row["feature_key"],
        "category": row["category"],
        "name": row["name"],
        "availability": row["availability"],
        "notes": row["notes"],
        "provenance": _profile_provenance(row),
    }


class VehiclesRepository:
    def __init__(self, conn) -> None:
        self.conn = conn

    def list_vehicles(self, filters: VehicleFilters) -> list[dict[str, Any]]:
        where_clauses: list[str] = []
        variant_clauses: list[str] = []
        params: list[object] = []

        if filters.make:
            where_clauses.append(f"v.make ILIKE %s {LIKE_ESCAPE}")
            params.append(contains_pattern(filters.make))
        if filters.model:
            where_clauses.append(f"v.model ILIKE %s {LIKE_ESCAPE}")
            params.append(contains_pattern(filters.model))
        if filters.fuel_type:
            variant_clauses.append("candidate.fuel_type = %s")
            params.append(filters.fuel_type)
        if filters.body_style:
            variant_clauses.append("candidate.body_style = %s")
            params.append(filters.body_style)
        if filters.max_price_eur is not None:
            variant_clauses.append("candidate.list_price_eur <= %s")
            params.append(filters.max_price_eur)
        if variant_clauses:
            where_clauses.append(
                "EXISTS ("
                "SELECT 1 FROM catalog_read_specs candidate "
                "WHERE candidate.vehicle_id = v.id AND "
                + " AND ".join(variant_clauses)
                + ")"
            )
        if filters.market:
            where_clauses.append("v.market = %s")
            params.append(filters.market)
        if filters.vehicle_type:
            where_clauses.append(f"{EFFECTIVE_VEHICLE_TYPE_SQL} = %s")
            params.append(filters.vehicle_type)

        where_sql = ""
        if where_clauses:
            where_sql = "WHERE " + " AND ".join(where_clauses)

        query = f"""
            SELECT
              v.id,{vehicle_summary_columns("default_spec")}
            FROM vehicles v
            LEFT JOIN catalog_read_specs default_spec
              ON default_spec.vehicle_id = v.id AND default_spec.is_default
            {where_sql}
            ORDER BY v.make, v.model, v.model_year
            LIMIT %s OFFSET %s
        """

        params.extend([filters.limit, filters.offset])
        return list(self.conn.execute(query, params).fetchall())

    def get_vehicle(self, vehicle_id: UUID) -> dict[str, Any] | None:
        vehicle = self.conn.execute(
            f"""
            SELECT
              v.id,{vehicle_summary_columns("s")}
            FROM vehicles v
            LEFT JOIN catalog_read_specs s
              ON s.vehicle_id = v.id AND s.is_default
            WHERE v.id = %s
            """,
            (vehicle_id,),
        ).fetchone()

        if vehicle is None:
            return None

        specs = self.conn.execute(
            """
            SELECT
              id,
              variant_key,
              catalog_version, powertrain_type, fuel, engine_code,
              valid_from, valid_to, external_references,
              is_default,
              trim,
              body_style,
              fuel_type,
              list_price_eur,
              drivetrain,
              transmission,
              engine,
              horsepower,
              battery_kwh,
              energy_consumption_kwh_100km,
              consumption_l_100km,
              consumption_l_100km_basis,
              energy_consumption_kwh_100km_basis,
              wltp_range_km,
              co2_g_km,
              euro_emission_standard,
              seats,
              cargo_volume_liters,
              generation_name,
              restyling_label,
              category,
              doors,
              length_mm,
              width_mm,
              height_mm,
              wheelbase_mm,
              curb_weight_kg,
              gross_weight_kg,
              payload_kg,
              displacement_cc,
              cylinders,
              power_kw,
              torque_nm,
              battery_usable_kwh,
              transmission_type,
              gear_count,
              differential_type,
              acceleration_0_100_s,
              top_speed_kmh,
              braking_100_0_m,
              homologation_cycle
            FROM catalog_read_specs
            WHERE vehicle_id = %s
            ORDER BY is_default DESC, trim, variant_key
            """,
            (vehicle_id,),
        ).fetchall()

        spec_ids = [spec["id"] for spec in specs]
        # v2 dimensions, displacement and power come from catalog_read_specs
        # (migration 0015), the same view the Advisor reads. Two-wheel fields are
        # read here because only the detail page shows them.
        two_wheel_by_spec: dict[UUID, dict[str, Any]] = {}
        if vehicle["vehicle_type"] in TWO_WHEEL_TYPES:
            # The scalar view keeps only eligible, single-context point values.
            for row in self.conn.execute(
                """
                SELECT spec_id, metric, value_min
                FROM catalog_scalar_facts
                WHERE spec_id = ANY(%s) AND metric = ANY(%s)
                  AND (metric <> 'mass_kg' OR context->>'method' = 'wet')
                """,
                (spec_ids, list(TWO_WHEEL_METRICS)),
            ).fetchall():
                two_wheel_by_spec.setdefault(row["spec_id"], {})[
                    TWO_WHEEL_METRICS[row["metric"]]
                ] = row["value_min"]
        maintenance_by_spec = self._spec_children(
            "vehicle_maintenance_items",
            (
                "operation_code",
                "title",
                "interval_km",
                "interval_months",
                "notes",
            ),
            spec_ids,
        )
        safety_ratings_by_spec = self._spec_children(
            "vehicle_safety_ratings",
            (
                "assessment_system",
                "assessment_year",
                "overall_stars",
                "adult_occupant_percent",
                "child_occupant_percent",
                "vulnerable_road_users_percent",
                "safety_assist_percent",
            ),
            spec_ids,
        )
        features_by_spec = self._spec_children(
            "vehicle_features",
            (
                "feature_key",
                "category",
                "name",
                "availability",
                "notes",
            ),
            spec_ids,
        )
        media_by_spec = self._spec_children(
            "vehicle_media_assets",
            (
                "asset_key",
                "asset_type",
                "title",
                "url",
                "mime_type",
                "locale",
            ),
            spec_ids,
        )

        vehicle_provenance = self.conn.execute(
            f"""
            SELECT
              {_PROVENANCE_COLUMNS}
            FROM vehicle_provenance provenance
            JOIN sources source ON source.id = provenance.source_id
            WHERE provenance.vehicle_id = %s
            ORDER BY provenance.observed_at DESC, source.source_key
            """,
            (vehicle_id,),
        ).fetchall()
        # A v2 vehicle is credited with the snapshots that establish its identity
        # (make, model, body style); v2 publication writes no vehicle_provenance.
        vehicle_provenance = [*vehicle_provenance, *self.conn.execute(
            f"""
            SELECT
              {_SNAPSHOT_PROVENANCE_COLUMNS},
              '[]'::jsonb AS supported_metrics
            FROM vehicles vehicle
            CROSS JOIN unnest(vehicle.identity_evidence) AS evidence(snapshot_id)
            JOIN source_snapshots snapshot ON snapshot.id = evidence.snapshot_id
            JOIN sources source ON source.id = snapshot.source_id
            WHERE vehicle.id = %s AND vehicle.catalog_version = 2
            ORDER BY snapshot.retrieved_at DESC, source.source_key
            """,
            (vehicle_id,),
        ).fetchall()]

        spec_provenance_rows = self.conn.execute(
            f"""
            SELECT
              provenance.spec_id,
              {_PROVENANCE_COLUMNS}
            FROM vehicle_spec_provenance provenance
            JOIN catalog_read_specs spec ON spec.id = provenance.spec_id
            JOIN sources source ON source.id = provenance.source_id
            WHERE spec.vehicle_id = %s
            ORDER BY provenance.observed_at DESC, source.source_key
            """,
            (vehicle_id,),
        ).fetchall()
        # v2 publication writes no vehicle_spec_provenance: a v2 spec is credited
        # with the snapshots behind its published facts and its identity, so every
        # value shown can name its source, licence and document.
        spec_provenance_rows = [*spec_provenance_rows, *self.conn.execute(
            f"""
            WITH evidence AS (
              SELECT fact.spec_id, observation.snapshot_id, fact.legacy_metric AS metric
              FROM catalog_scalar_facts fact
              JOIN spec_observations observation
                ON observation.id = fact.selected_observation_id
              UNION ALL
              -- Identity values are shown whatever the ranking permission, so
              -- their credit is too.
              SELECT spec.id, spec.identity_evidence[1], 'fuel_type'
              FROM vehicle_specs spec
              WHERE spec.fuel_type IS NOT NULL
              UNION ALL
              -- Body style belongs to the vehicle: the snapshot that states it is
              -- the last of the vehicle's identity evidence (migration 0014).
              SELECT spec.id,
                     vehicle.identity_evidence[cardinality(vehicle.identity_evidence)],
                     'body_style'
              FROM vehicle_specs spec
              JOIN vehicles vehicle
                ON vehicle.id = spec.vehicle_id AND vehicle.body_style IS NOT NULL
            )
            SELECT
              evidence.spec_id,
              {_SNAPSHOT_PROVENANCE_COLUMNS},
              jsonb_agg(DISTINCT evidence.metric) AS supported_metrics
            FROM evidence
            JOIN vehicle_specs spec
              ON spec.id = evidence.spec_id AND spec.catalog_version = 2
            JOIN source_snapshots snapshot ON snapshot.id = evidence.snapshot_id
            JOIN sources source ON source.id = snapshot.source_id
            WHERE spec.vehicle_id = %s
            GROUP BY evidence.spec_id, snapshot.id, source.id
            ORDER BY snapshot.retrieved_at DESC, source.source_key
            """,
            (vehicle_id,),
        ).fetchall()]
        # The terms behind each v2 list price, under the Advisor URL rule.
        list_price_by_spec = {
            row["spec_id"]: list_price_block(row)
            for row in self.conn.execute(
                """
                SELECT s.id AS spec_id,
"""
                + LIST_PRICE_COLUMNS
                + """              s.list_price_eur
                FROM catalog_read_specs s
"""
                + LIST_PRICE_FACT_JOIN
                + """                WHERE s.vehicle_id = %s
                  AND s.list_price_eur IS NOT NULL
                  AND list_price.decision_id IS NOT NULL
                  AND list_price.source_url LIKE 'https://%%'
                """,
                (vehicle_id,),
            ).fetchall()
        }
        provenance_by_spec: dict[UUID, list[dict[str, Any]]] = {}
        for row in spec_provenance_rows:
            provenance_by_spec.setdefault(row["spec_id"], []).append(
                {
                    key: value
                    for key, value in row.items()
                    if key != "spec_id"
                }
            )

        specs_with_provenance = []
        for spec in specs:
            maintenance = maintenance_by_spec.get(spec["id"], [])
            ratings = safety_ratings_by_spec.get(spec["id"], [])
            features = features_by_spec.get(spec["id"], [])
            media = media_by_spec.get(spec["id"], [])
            adas = [row for row in features if row["category"] == "adas"]
            safety_equipment = [
                row for row in features if row["category"] == "safety"
            ]
            technology_comfort = [
                row
                for row in features
                if row["category"] in {"technology", "comfort"}
            ]
            power_to_weight = None
            if spec["power_kw"] is not None and spec["curb_weight_kg"]:
                power_to_weight = round(
                    float(spec["power_kw"]) * 1000 / spec["curb_weight_kg"],
                    2,
                )

            profile_spec = {
                **spec,
                "provenance": provenance_by_spec.get(spec["id"], []),
                "identity": {
                    "generation_name": spec["generation_name"],
                    "restyling_label": spec["restyling_label"],
                    "category": spec["category"],
                    "doors": spec["doors"],
                },
                "dimensions": {
                    "length_mm": spec["length_mm"],
                    "width_mm": spec["width_mm"],
                    "height_mm": spec["height_mm"],
                    "wheelbase_mm": spec["wheelbase_mm"],
                    "curb_weight_kg": spec["curb_weight_kg"],
                    "gross_weight_kg": spec["gross_weight_kg"],
                    "payload_kg": spec["payload_kg"],
                    "seats": spec["seats"],
                    "cargo_volume_liters": spec["cargo_volume_liters"],
                },
                "powertrain": {
                    "engine_description": spec["engine"],
                    "engine_code": spec["engine_code"],
                    "displacement_cc": spec["displacement_cc"],
                    "cylinders": spec["cylinders"],
                    "horsepower": spec["horsepower"],
                    "power_kw": spec["power_kw"],
                    "torque_nm": spec["torque_nm"],
                    "fuel_type": spec["fuel_type"],
                    "battery_total_kwh": spec["battery_kwh"],
                    "battery_usable_kwh": spec["battery_usable_kwh"],
                    "wltp_range_km": spec["wltp_range_km"],
                },
                "transmission_details": {
                    "transmission": spec["transmission"],
                    "transmission_type": spec["transmission_type"],
                    "gear_count": spec["gear_count"],
                    "drivetrain": spec["drivetrain"],
                    "differential_type": spec["differential_type"],
                },
                "performance": {
                    "acceleration_0_100_s": spec["acceleration_0_100_s"],
                    "top_speed_kmh": spec["top_speed_kmh"],
                    "braking_100_0_m": spec["braking_100_0_m"],
                    "power_to_weight_kw_per_t": power_to_weight,
                },
                "official_efficiency": {
                    "homologation_cycle": spec["homologation_cycle"],
                    "consumption_l_100km": spec["consumption_l_100km"],
                    "energy_consumption_kwh_100km": spec[
                        "energy_consumption_kwh_100km"
                    ],
                    "co2_g_km": spec["co2_g_km"],
                    "euro_emission_standard": spec["euro_emission_standard"],
                },
                "maintenance_schedule": [
                    {
                        "id": row["id"],
                        "operation_code": row["operation_code"],
                        "title": row["title"],
                        "interval_km": row["interval_km"],
                        "interval_months": row["interval_months"],
                        "notes": row["notes"],
                        "provenance": _profile_provenance(row),
                    }
                    for row in maintenance
                ],
                "safety": {
                    "ratings": [
                        {
                            "id": row["id"],
                            "assessment_system": row["assessment_system"],
                            "assessment_year": row["assessment_year"],
                            "overall_stars": row["overall_stars"],
                            "adult_occupant_percent": row["adult_occupant_percent"],
                            "child_occupant_percent": row["child_occupant_percent"],
                            "vulnerable_road_users_percent": row[
                                "vulnerable_road_users_percent"
                            ],
                            "safety_assist_percent": row["safety_assist_percent"],
                            "provenance": _profile_provenance(row),
                        }
                        for row in ratings
                    ],
                    "adas": [
                        _feature_response(row) for row in adas
                    ],
                    "equipment": [
                        _feature_response(row) for row in safety_equipment
                    ],
                },
                "technology_comfort": [
                    _feature_response(row) for row in technology_comfort
                ],
                "media": [
                    {
                        "id": row["id"],
                        "asset_key": row["asset_key"],
                        "asset_type": row["asset_type"],
                        "title": row["title"],
                        "url": row["url"],
                        "mime_type": row["mime_type"],
                        "locale": row["locale"],
                        "provenance": _profile_provenance(row),
                    }
                    for row in media
                ],
                "two_wheel": two_wheel_by_spec.get(spec["id"], {}),
                "list_price": list_price_by_spec.get(spec["id"]),
            }
            for field in (
                "generation_name",
                "restyling_label",
                "category",
                "doors",
                "length_mm",
                "width_mm",
                "height_mm",
                "wheelbase_mm",
                "curb_weight_kg",
                "gross_weight_kg",
                "payload_kg",
                "displacement_cc",
                "cylinders",
                "power_kw",
                "torque_nm",
                "battery_usable_kwh",
                "transmission_type",
                "gear_count",
                "differential_type",
                "acceleration_0_100_s",
                "top_speed_kmh",
                "braking_100_0_m",
                "homologation_cycle",
            ):
                profile_spec.pop(field)
            specs_with_provenance.append(profile_spec)

        return {
            **vehicle,
            "specs": specs_with_provenance,
            "provenance": list(vehicle_provenance),
        }

    def _spec_children(
        self, table: str, columns: tuple[str, ...], spec_ids: list[UUID]
    ) -> dict[UUID, list[dict[str, Any]]]:
        """Rows of a v1 child table of the given specs, each with its provenance."""
        selected = "".join(f"\n              child.{column}," for column in columns)
        rows = self.conn.execute(
            f"""
            SELECT
              child.spec_id,
              child.id,{selected}
              {_sourced_columns("child")}
            FROM {table} child
            JOIN sources source ON source.id = child.source_id
            WHERE child.spec_id = ANY(%s)
            ORDER BY child.spec_id, child.created_at, child.id
            """,
            (spec_ids,),
        ).fetchall()
        grouped: dict[UUID, list[dict[str, Any]]] = {}
        for row in rows:
            grouped.setdefault(row["spec_id"], []).append(row)
        return grouped

    def vehicle_exists(self, vehicle_id: UUID) -> bool:
        return (
            self.conn.execute(
                "SELECT 1 FROM vehicles WHERE id = %s", (vehicle_id,)
            ).fetchone()
            is not None
        )

    def list_facts(self, vehicle_id: UUID) -> list[dict[str, Any]]:
        return list(self.conn.execute(
            """SELECT f.*, s.variant_key,
                      published.scalar_value AS published_value,
                      published.scalar_basis AS published_basis,
                      source.license AS source_license
               FROM catalog_current_facts f
               JOIN vehicle_specs s ON s.id = f.spec_id
               LEFT JOIN catalog_scalar_facts published ON published.id = f.id
               LEFT JOIN sources source ON source.source_key = f.source_key
               WHERE s.vehicle_id = %s ORDER BY s.variant_key, f.metric, f.id""",
            (vehicle_id,),
        ).fetchall())

    def list_resolve_candidates(self, market: str) -> list[dict[str, Any]]:
        return list(
            self.conn.execute(
                f"""
                SELECT
                  v.id,{vehicle_summary_columns("s")},
                  s.id AS spec_id,{spec_columns("s")}
                FROM vehicles v
                LEFT JOIN catalog_read_specs s ON s.vehicle_id = v.id
                WHERE v.market = %s
                ORDER BY v.make, v.model, v.model_year, s.trim
                """,
                [market],
            ).fetchall()
        )
