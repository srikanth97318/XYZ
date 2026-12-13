"""Serialize decisions to the exact challenge output contract."""

from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path
from typing import Any, Mapping, Sequence

from code.decision_engine import Decision
from code.metric_validator import MetricRecord


OUTPUT_COLUMNS = (
    "case_id",
    "allocations_json",
    "unallocated_budget_usd",
    "decision_metrics_json",
    "creative_recommendations_json",
    "comparisons_json",
    "evidence_refs_json",
    "rationale",
)


class OutputSerializer:
    """Write exact eight-column CSV rows."""

    def write(self, decisions: Sequence[Decision], output_path: str | Path) -> None:
        path = Path(output_path)
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=OUTPUT_COLUMNS,
                lineterminator="\n",
            )
            writer.writeheader()
            for decision in decisions:
                writer.writerow(self._row(decision))

    def _row(self, decision: Decision) -> dict[str, Any]:
        return {
            "case_id": decision.case_id,
            "allocations_json": self._json(decision.allocations),
            "unallocated_budget_usd": self._number(
                decision.unallocated_budget_usd
            ),
            "decision_metrics_json": self._json(
                tuple(self._metric(record) for record in decision.decision_metrics)
            ),
            "creative_recommendations_json": self._json(
                decision.creative_recommendations
            ),
            "comparisons_json": self._json(decision.comparisons),
            "evidence_refs_json": self._json(decision.evidence_refs),
            "rationale": decision.rationale,
        }

    @staticmethod
    def _metric(record: MetricRecord) -> Mapping[str, Any]:
        return {
            "ad_variant_id": record.ad_variant_id,
            "scope": {"scope_id": record.scope_id},
            "spend_usd": OutputSerializer._number(record.spend_usd),
            "qualifying_outcomes": record.qualifying_outcomes,
            "primary": {
                "name": record.primary.name,
                "value": OutputSerializer._number(record.primary.value),
                "unit": record.primary.unit,
                "status": record.primary.status.value,
            },
            "secondary": {
                "name": record.secondary.name,
                "value": OutputSerializer._number(record.secondary.value),
                "unit": record.secondary.unit,
                "status": record.secondary.status.value,
                "operator": record.secondary.operator,
                "limit": OutputSerializer._number(record.secondary.limit),
                "meets_limit": record.secondary.meets_limit,
            },
        }

    @staticmethod
    def _number(value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, Decimal):
            if value == value.to_integral_value():
                return int(value)
            return float(value)
        return value

    @staticmethod
    def _json(value: Any) -> str:
        return json.dumps(
            value,
            ensure_ascii=False,
            separators=(",", ":"),
            default=OutputSerializer._number,
        )
