from __future__ import annotations

import unittest
from datetime import date
from decimal import Decimal

from code.constraint_compiler import ConstraintCompilationError, ConstraintCompiler
from code.data_loader import MarketingRequest
from code.temporal_filter import TemporalEvidence


def _request(budget: Decimal = Decimal("100")) -> MarketingRequest:
    return MarketingRequest(
        case_id="case_01",
        campaign_id="campaign_01",
        question="question",
        as_of=date(2026, 1, 2),
        decision_deadline=date(2026, 1, 3),
        budget_usd=budget,
        objective="cost_per_outcome",
        success_event="success",
        outcome_value_usd=None,
        incentive_cost_usd=None,
        secondary_metric="secondary",
        secondary_operator="<=",
        secondary_limit_pct=Decimal("10"),
    )


def _evidence(
    *,
    scope: dict | None = None,
    ad_limits: tuple[dict, ...] = (),
) -> TemporalEvidence:
    return TemporalEvidence(
        cutoff=date(2026, 1, 2),
        scopes=(scope or {
            "scope_id": "scope_01",
            "eligible": 1,
            "max_spend_usd": 100,
        },),
        ads=({"ad_id": "ad_01"},),
        deliveries=(
            {
                "delivery_id": "delivery_01",
                "scope_id": "scope_01",
                "ad_id": "ad_01",
            },
        ),
        outcomes=(),
        secondary=(),
        ad_limits=ad_limits,
        ab_tests=(),
        video_segments=(),
        excluded_deliveries=(),
        excluded_outcomes=(),
        excluded_secondary=(),
        excluded_ad_limits=(),
        excluded_ab_tests=(),
        excluded_video_segments=(),
    )


class ConstraintCompilerTests(unittest.TestCase):
    def test_compiles_minimum_of_budget_scope_and_ad_caps(self) -> None:
        evidence = _evidence(
            ad_limits=(
                {
                    "limit_id": "limit_01",
                    "scope_id": "scope_01",
                    "ad_id": "ad_01",
                    "max_spend_usd": 50,
                    "remaining_capacity": None,
                    "effective_on": "2026-01-01",
                    "reported_on": "2026-01-01",
                    "reason": "ad cap",
                },
            )
        )

        result = ConstraintCompiler().compile(_request(), evidence)

        constraint = result.constraints[0]
        self.assertEqual(constraint.max_allocatable_usd, Decimal("50"))
        self.assertFalse(constraint.hard_block)
        self.assertEqual(constraint.source_limit_ids, ("limit_01",))

    def test_ineligible_scope_is_hard_block(self) -> None:
        evidence = _evidence(
            scope={
                "scope_id": "scope_01",
                "eligible": 0,
                "max_spend_usd": 100,
            }
        )

        constraint = ConstraintCompiler().compile(_request(), evidence).constraints[0]

        self.assertFalse(constraint.eligible)
        self.assertTrue(constraint.hard_block)
        self.assertEqual(constraint.max_allocatable_usd, Decimal("0"))

    def test_zero_remaining_capacity_is_hard_block(self) -> None:
        evidence = _evidence(
            ad_limits=(
                {
                    "limit_id": "limit_01",
                    "scope_id": "scope_01",
                    "ad_id": "ad_01",
                    "max_spend_usd": 50,
                    "remaining_capacity": 0,
                    "effective_on": "2026-01-01",
                    "reported_on": "2026-01-01",
                    "reason": "blocked",
                },
            )
        )

        constraint = ConstraintCompiler().compile(_request(), evidence).constraints[0]

        self.assertTrue(constraint.hard_block)
        self.assertEqual(constraint.max_allocatable_usd, Decimal("0"))

    def test_negative_remaining_capacity_is_rejected(self) -> None:
        evidence = _evidence(
            ad_limits=(
                {
                    "limit_id": "limit_01",
                    "scope_id": "scope_01",
                    "ad_id": "ad_01",
                    "max_spend_usd": 50,
                    "remaining_capacity": -1,
                    "effective_on": "2026-01-01",
                    "reported_on": "2026-01-01",
                    "reason": "invalid",
                },
            )
        )

        with self.assertRaises(ConstraintCompilationError):
            ConstraintCompiler().compile(_request(), evidence)

    def test_latest_ad_limit_is_selected(self) -> None:
        evidence = _evidence(
            ad_limits=(
                {
                    "limit_id": "limit_01",
                    "scope_id": "scope_01",
                    "ad_id": "ad_01",
                    "max_spend_usd": 70,
                    "remaining_capacity": None,
                    "effective_on": "2026-01-01",
                    "reported_on": "2026-01-01",
                    "reason": "old",
                },
                {
                    "limit_id": "limit_02",
                    "scope_id": "scope_01",
                    "ad_id": "ad_01",
                    "max_spend_usd": 40,
                    "remaining_capacity": None,
                    "effective_on": "2026-01-02",
                    "reported_on": "2026-01-02",
                    "reason": "latest",
                },
            )
        )

        constraint = ConstraintCompiler().compile(_request(), evidence).constraints[0]

        self.assertEqual(constraint.ad_max_spend_usd, Decimal("40"))
        self.assertEqual(constraint.effective_on, date(2026, 1, 2))
        self.assertEqual(constraint.reason, "latest")
        self.assertEqual(constraint.source_limit_ids, ("limit_02",))

    def test_conflicting_latest_limits_are_rejected(self) -> None:
        evidence = _evidence(
            ad_limits=(
                {
                    "limit_id": "limit_01",
                    "scope_id": "scope_01",
                    "ad_id": "ad_01",
                    "max_spend_usd": 40,
                    "remaining_capacity": None,
                    "effective_on": "2026-01-02",
                    "reported_on": "2026-01-02",
                    "reason": "one",
                },
                {
                    "limit_id": "limit_02",
                    "scope_id": "scope_01",
                    "ad_id": "ad_01",
                    "max_spend_usd": 50,
                    "remaining_capacity": None,
                    "effective_on": "2026-01-02",
                    "reported_on": "2026-01-02",
                    "reason": "two",
                },
            )
        )

        with self.assertRaises(ConstraintCompilationError):
            ConstraintCompiler().compile(_request(), evidence)


if __name__ == "__main__":
    unittest.main()
