import re
from datetime import datetime, timezone
from typing import get_args

from app.repositories.advisor import AdvisorRepository
from app.services.advisor.policy import ExclusionReason, ordered_exclusion_counts


class _RecordingConnection:
    def __init__(self) -> None:
        self.statements: list[str] = []

    def execute(self, sql, params=None):
        self.statements.append(sql)
        return self

    def fetchall(self):
        return []


def test_every_sql_exclusion_reason_is_a_known_code():
    conn = _RecordingConnection()
    AdvisorRepository(conn).count_excluded_candidates(as_of=datetime(2026, 7, 1, tzinfo=timezone.utc))
    codes = {code for sql in conn.statements for code in re.findall(r"THEN '([a-z_]+)'", sql)}
    assert codes
    assert codes <= set(get_args(ExclusionReason))


def test_counts_follow_the_reason_table_then_unknown_codes_alphabetically():
    counts = {"zz_unknown": 1, "unsupported_vehicle_type": 2, "missing_price": 0, "aa_unknown": 3, "non_it_market": 4}
    assert list(ordered_exclusion_counts(counts).items()) == [
        ("non_it_market", 4),
        ("unsupported_vehicle_type", 2),
        ("aa_unknown", 3),
        ("zz_unknown", 1),
    ]
