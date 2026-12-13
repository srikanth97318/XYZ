from __future__ import annotations

import csv
import json
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from code.data_loader import MarketingRequest
from code.decision_engine import Decision
from code.metric_validator import (
    MetricRecord,
    MetricStatus,
    MetricValue,
)
from code.output_serializer import OUTPUT_COLUMNS, OutputSerializer


class OutputSerializerTests(unittest.TestCase):
    def test_exact_header_and_valid_json_fields(self) -> None:
        metric = MetricRecord(
            ad_variant_id="ad_01",
            scope_id="scope_01",
            spend_usd=Decimal("100"),
            qualifying_outcomes=10,
            primary=MetricValue(
                name="cost_per_outcome",
                value=Decimal("10.00"),
                unit="USD",
                status=MetricStatus.CONFIRMED,
            ),
            secondary=MetricValue(
                name="secondary",
                value=Decimal("5.00"),
                unit="percent",
                status=MetricStatus.CONFIRMED,
                operator="<=",
                limit=Decimal("10"),
                meets_limit=True,
            ),
        )
        decision = Decision(
            case_id="case_01",
            allocations=(
                {
                    "ad_variant_id": "ad_01",
                    "scope": {"scope_id": "scope_01"},
                    "allocation_usd": Decimal("100"),
                },
            ),
            unallocated_budget_usd=Decimal("0"),
            decision_metrics=(metric,),
            creative_recommendations=(),
            comparisons=(),
            evidence_refs=(
                {"source_id": "case_01", "detail": "Budget and cutoff"},
            ),
            rationale="Test rationale",
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "output.csv"
            OutputSerializer().write((decision,), path)
            with path.open(encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                rows = list(reader)
                self.assertEqual(tuple(reader.fieldnames or()), OUTPUT_COLUMNS)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["case_id"], "case_01")
        for field in (
            "allocations_json",
            "decision_metrics_json",
            "creative_recommendations_json",
            "comparisons_json",
            "evidence_refs_json",
        ):
            self.assertIsInstance(json.loads(rows[0][field]), list)


if __name__ == "__main__":
    unittest.main()
