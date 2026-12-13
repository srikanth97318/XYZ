from __future__ import annotations

import unittest
from datetime import date
from decimal import Decimal

from code.allocation_optimizer import AllocationOptimizer
from code.case_interpreter import AllocationMode, CaseInterpretation
from code.constraint_compiler import (
    CompiledConstraint,
    ConstraintCompilationResult,
)
from code.data_loader import MarketingRequest
from code.metric_validator import (
    MetricRecord,
    MetricStatus,
    MetricValidationResult,
    MetricValue,
)


def _request(
    *,
    objective: str = "cost_per_outcome",
    budget: Decimal = Decimal("100"),
    incentive: Decimal | None = None,
) -> MarketingRequest:
    return MarketingRequest(
        case_id="case_01",
        campaign_id="campaign_01",
        question="question",
        as_of=date(2026, 1, 2),
        decision_deadline=date(2026, 1, 3),
        budget_usd=budget,
        objective=objective,
        success_event="success",
        outcome_value_usd=None,
        incentive_cost_usd=incentive,
        secondary_metric="secondary",
        secondary_operator="<=",
        secondary_limit_pct=Decimal("10"),
    )


def _interpretation(mode: AllocationMode) -> CaseInterpretation:
    return CaseInterpretation(
        mode=mode,
        outcome_value_by_ad={},
        test_requested=False,
        creative_requested=False,
        peer_requested=False,
    )


def _metric(
    ad_id: str,
    scope_id: str,
    *,
    primary_value: Decimal | int,
    primary_status: MetricStatus = MetricStatus.CONFIRMED,
    spend: Decimal = Decimal("100"),
    count: int = 10,
) -> MetricRecord:
    return MetricRecord(
        ad_variant_id=ad_id,
        scope_id=scope_id,
        spend_usd=spend,
        qualifying_outcomes=count,
        primary=MetricValue(
            name="primary",
            value=primary_value,
            unit="USD",
            status=primary_status,
        ),
        secondary=MetricValue(
            name="secondary",
            value=Decimal("5"),
            unit="percent",
            status=MetricStatus.CONFIRMED,
            operator="<=",
            limit=Decimal("10"),
            meets_limit=True,
        ),
    )


def _constraint(
    ad_id: str,
    scope_id: str,
    *,
    scope_cap: Decimal = Decimal("100"),
    ad_cap: Decimal = Decimal("100"),
    reason: str | None = None,
) -> CompiledConstraint:
    return CompiledConstraint(
        ad_variant_id=ad_id,
        scope_id=scope_id,
        eligible=True,
        scope_max_spend_usd=scope_cap,
        ad_max_spend_usd=ad_cap,
        remaining_capacity=None,
        effective_on=date(2026, 1, 1),
        hard_block=False,
        max_allocatable_usd=min(scope_cap, ad_cap),
        source_limit_ids=("limit_01",),
        reason=reason,
    )


class AllocationOptimizerTests(unittest.TestCase):
    def test_standard_allocation_respects_shared_scope_capacity(self) -> None:
        request = _request(budget=Decimal("100"))
        metrics = MetricValidationResult(
            records=(
                _metric("ad_01", "scope_01", primary_value=Decimal("5")),
                _metric("ad_02", "scope_01", primary_value=Decimal("10")),
            )
        )
        constraints = ConstraintCompilationResult(
            available_budget_usd=Decimal("100"),
            constraints=(
                _constraint("ad_01", "scope_01", scope_cap=Decimal("50")),
                _constraint("ad_02", "scope_01", scope_cap=Decimal("50")),
            ),
        )

        result = AllocationOptimizer().optimize(
            request,
            _interpretation(AllocationMode.STANDARD),
            metrics,
            constraints,
        )

        self.assertEqual(len(result.items), 1)
        self.assertEqual(result.items[0].ad_variant_id, "ad_01")
        self.assertEqual(result.items[0].allocation_usd, Decimal("50"))
        self.assertEqual(result.unallocated_budget_usd, Decimal("50"))

    def test_standard_per_ad_net_value_replaces_unavailable_primary(self) -> None:
        request = _request(objective="net_value", budget=Decimal("100"))
        interpretation = CaseInterpretation(
            mode=AllocationMode.STANDARD,
            outcome_value_by_ad={"ad_01": Decimal("2")},
            test_requested=False,
            creative_requested=False,
            peer_requested=False,
        )
        metrics = MetricValidationResult(
            records=(
                _metric(
                    "ad_01",
                    "scope_01",
                    primary_value=Decimal("0"),
                    primary_status=MetricStatus.UNAVAILABLE,
                    spend=Decimal("100"),
                    count=100,
                ),
            )
        )
        constraints = ConstraintCompilationResult(
            available_budget_usd=Decimal("100"),
            constraints=(
                _constraint("ad_01", "scope_01", scope_cap=Decimal("100")),
            ),
        )

        result = AllocationOptimizer().optimize(
            request,
            interpretation,
            metrics,
            constraints,
        )

        self.assertEqual(result.items[0].allocation_usd, Decimal("100"))
        self.assertEqual(result.metrics[0].primary.status, MetricStatus.CONFIRMED)
        self.assertEqual(result.metrics[0].primary.value, Decimal("100"))

    def test_full_block_enumerates_signed_blocks(self) -> None:
        request = _request(
            objective="max_confirmed_outcomes",
            budget=Decimal("100"),
        )
        metrics = MetricValidationResult(
            records=(
                _metric(
                    "ad_01",
                    "scope_01",
                    primary_value=100,
                    count=100,
                ),
                _metric(
                    "ad_02",
                    "scope_01",
                    primary_value=80,
                    count=80,
                ),
            )
        )
        constraints = ConstraintCompilationResult(
            available_budget_usd=Decimal("100"),
            constraints=(
                _constraint(
                    "ad_01",
                    "scope_01",
                    ad_cap=Decimal("60"),
                    reason="Signed indivisible booking for the next flight.",
                ),
                _constraint(
                    "ad_02",
                    "scope_01",
                    ad_cap=Decimal("40"),
                    reason="Signed indivisible booking for the next flight.",
                ),
            ),
        )

        result = AllocationOptimizer().optimize(
            request,
            _interpretation(AllocationMode.FULL_BLOCK),
            metrics,
            constraints,
        )

        self.assertEqual(len(result.items), 1)
        self.assertEqual(result.items[0].ad_variant_id, "ad_01")
        self.assertEqual(result.items[0].allocation_usd, Decimal("60"))
        self.assertEqual(result.metrics[0].primary.status, MetricStatus.PROJECTED)
        self.assertEqual(result.metrics[1].primary.status, MetricStatus.PROJECTED)

    def test_full_budget_selects_highest_positive_net_value(self) -> None:
        request = _request(
            objective="net_value",
            budget=Decimal("50"),
            incentive=Decimal("0.50"),
        )
        metrics = MetricValidationResult(
            records=(
                _metric(
                    "ad_01",
                    "scope_01",
                    primary_value=Decimal("100"),
                    primary_status=MetricStatus.UNAVAILABLE,
                    count=100,
                    spend=Decimal("100"),
                ),
                _metric(
                    "ad_02",
                    "scope_01",
                    primary_value=Decimal("80"),
                    primary_status=MetricStatus.UNAVAILABLE,
                    count=80,
                    spend=Decimal("100"),
                ),
            )
        )
        constraints = ConstraintCompilationResult(
            available_budget_usd=Decimal("50"),
            constraints=(
                _constraint(
                    "ad_01",
                    "scope_01",
                    scope_cap=Decimal("50"),
                    ad_cap=Decimal("50"),
                    reason="Contribution is $2.00 before incentive.",
                ),
                _constraint(
                    "ad_02",
                    "scope_01",
                    scope_cap=Decimal("50"),
                    ad_cap=Decimal("50"),
                    reason="Contribution is $3.00 before incentive.",
                ),
            ),
        )

        result = AllocationOptimizer().optimize(
            request,
            _interpretation(AllocationMode.FULL_BUDGET),
            metrics,
            constraints,
        )

        self.assertEqual(result.items[0].ad_variant_id, "ad_02")
        self.assertEqual(result.items[0].allocation_usd, Decimal("50"))
        self.assertEqual(result.unallocated_budget_usd, Decimal("0"))
        self.assertEqual(result.metrics[0].primary.status, MetricStatus.PROJECTED)
        self.assertEqual(result.metrics[1].primary.status, MetricStatus.PROJECTED)

    def test_full_budget_leaves_budget_unallocated_when_no_positive_value(self) -> None:
        request = _request(
            objective="net_value",
            budget=Decimal("50"),
            incentive=Decimal("1"),
        )
        metrics = MetricValidationResult(
            records=(
                _metric(
                    "ad_01",
                    "scope_01",
                    primary_value=Decimal("100"),
                    count=100,
                ),
            )
        )
        constraints = ConstraintCompilationResult(
            available_budget_usd=Decimal("50"),
            constraints=(
                _constraint(
                    "ad_01",
                    "scope_01",
                    scope_cap=Decimal("50"),
                    ad_cap=Decimal("50"),
                    reason="Contribution is $1.00 before incentive.",
                ),
            ),
        )

        result = AllocationOptimizer().optimize(
            request,
            _interpretation(AllocationMode.FULL_BUDGET),
            metrics,
            constraints,
        )

        self.assertEqual(result.items, ())
        self.assertEqual(result.unallocated_budget_usd, Decimal("50"))
        self.assertEqual(result.metrics[0].primary.status, MetricStatus.PROJECTED)
        self.assertEqual(result.metrics[0].primary.value, Decimal("-50"))


if __name__ == "__main__":
    unittest.main()
