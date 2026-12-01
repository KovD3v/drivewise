"""Applicability-first official recall penalty adapter."""

from collections.abc import Mapping, Sequence
from typing import Any

from app.services.advisor.decision import ModuleAssessment
from app.services.advisor.issues import issue_applicability

RECALLS_VERSION = "recalls-v1"


def recall_penalty(candidate: dict[str, Any], recalls: Sequence[Mapping[str, Any]]) -> ModuleAssessment:
    if not recalls:
        return ModuleAssessment(status="insufficient_data", version=RECALLS_VERSION, missing_data=("recalls",))
    penalty = 0.0
    unknown = False
    unknown_status = False
    evidence = []
    for recall in recalls:
        applicability = str(recall.get("applicability") or "").lower()
        if applicability == "unknown":
            unknown = True
            continue
        state = issue_applicability(candidate, recall)
        if state == "unknown":
            unknown = True
        elif state == "match":
            status = str(recall.get("status") or "").strip().lower()
            item = dict(recall)
            if status in {"open", "action_required", "action-required"}:
                penalty += float(recall.get("penalty") or 6.0)
                evidence.append(item)
            elif status in {"resolved", "closed", "remediated"}:
                evidence.append(item)
            else:
                unknown_status = True
                evidence.append({**item, "status": "unknown"})
    missing = tuple(name for name, flag in (("recall_applicability", unknown), ("recall_status", unknown_status)) if flag)
    return ModuleAssessment(status="available", version=RECALLS_VERSION, value=min(6.0, penalty), evidence=tuple(evidence), missing_data=missing)
