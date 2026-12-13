from __future__ import annotations

import unittest
from datetime import date
from decimal import Decimal

from code.allocation_optimizer import AllocationItem, AllocationResult
from code.data_loader import MarketingRequest
from code.decision_engine import DecisionEngine


class _Evidence:
    scopes = ()
    ads = ()


class _Temporal:
    deliveries = ()
    outcomes = ()
    secondary = ()


class DecisionEngineTests(unittest.TestCase):
    def test_evidence_refs_sort_limit_ids_deterministically(self) -> None:
        request = MarketingRequest(
            case_id="case_01",
            campaign_id="campaign_01",
            question="question",
            as_of=date(2026, 1, 2),
            decision_deadline=date(2026, 1, 3),
            budget_usd=Decimal("100"),
            objective="cost_per_outcome",
            success_event="success",
            outcome_value_usd=None,
            incentive_cost_usd=None,
            secondary_metric="secondary",
            secondary_operator="<=",
            secondary_limit_pct=Decimal("10"),
        )
        allocation_result = AllocationResult(
            items=(
                AllocationItem(
                    ad_variant_id="ad_01",
                    scope_id="scope_01",
                    allocation_usd=Decimal("50"),
                    source_limit_ids=("limit_02", "limit_01"),
                ),
            ),
            unallocated_budget_usd=Decimal("50"),
            metrics=(),
            diagnostics=(),
        )

        refs = DecisionEngine._evidence_refs(
            request,
            _Evidence(),
            _Temporal(),
            allocation_result,
        )

        self.assertEqual(
            [ref["source_id"] for ref in refs[-2:]],
            ["limit_01", "limit_02"],
        )


if __name__ == "__main__":
    unittest.main()
