"""Deterministic exact allocation for the three challenge modes."""

from __future__ import annotations

from itertools import combinations
import re
from dataclasses import dataclass, replace
from decimal import Decimal, ROUND_DOWN
from typing import Mapping, Sequence

from code.case_interpreter import AllocationMode, CaseInterpretation
from code.constraint_compiler import CompiledConstraint, ConstraintCompilationResult
from code.data_loader import MarketingRequest
from code.metric_validator import (
    MetricRecord,
    MetricStatus,
    MetricValidationResult,
    MetricValue,
)


@dataclass(frozen=True)
class AllocationItem:
    ad_variant_id: str
    scope_id: str
    allocation_usd: Decimal
    source_limit_ids: tuple[str, ...]


@dataclass(frozen=True)
class AllocationResult:
    items: tuple[AllocationItem, ...]
    unallocated_budget_usd: Decimal
    metrics: tuple[MetricRecord, ...]
    diagnostics: tuple[str, ...]


class AllocationOptimizer:
    """Optimize standard, full-block, and full-budget allocation modes."""

    def optimize(
        self,
        request: MarketingRequest,
        interpretation: CaseInterpretation,
        metric_result: MetricValidationResult,
        constraint_result: ConstraintCompilationResult,
    ) -> AllocationResult:
        if interpretation.mode == AllocationMode.FIXED_OPTIONS:
            return self._optimize_fixed_options(
                request, interpretation, metric_result, constraint_result
            )
        if interpretation.mode == AllocationMode.STANDARD:
            return self._optimize_standard(
                request, interpretation, metric_result, constraint_result
            )
        if interpretation.mode == AllocationMode.FULL_BLOCK:
            return self._optimize_full_block(
                request, metric_result, constraint_result
            )
        return self._optimize_full_budget(
            request, metric_result, constraint_result
        )

    def _optimize_fixed_options(
        self,
        request: MarketingRequest,
        interpretation: CaseInterpretation,
        metric_result: MetricValidationResult,
        constraint_result: ConstraintCompilationResult,
    ) -> AllocationResult:
        """Choose a feasible set of indivisible, explicitly sourced menu options."""
        if request.objective != "max_confirmed_outcomes" or not interpretation.fixed_booking_options:
            return AllocationResult(
                items=(), unallocated_budget_usd=request.budget_usd,
                metrics=metric_result.records,
                diagnostics=("No parseable supported fixed booking option",),
            )

        constraints = self._constraint_map(constraint_result)
        feasible: list[tuple[int, Decimal, tuple[str, ...], tuple[tuple[object, ...], ...], str]] = []
        options = interpretation.fixed_booking_options
        # The signed menu is small; enumerate combinations to apply cross-option
        # overlap and pooled/account and per-market secondary rules exactly.
        for size in range(1, len(options) + 1):
            for selected in combinations(options, size):
                placements = tuple(p for option in selected for p in option.placements)
                identities = [(p.market.casefold(), p.ad_variant_id) for p in placements]
                if len(set(identities)) != len(identities):
                    continue
                total_spend = sum((p.spend_usd for p in placements), Decimal(0))
                if total_spend > request.budget_usd:
                    continue
                by_scope: dict[str, Decimal] = {}
                by_pair: dict[tuple[str, str], Decimal] = {}
                resolved: list[tuple[object, ...]] = []
                valid = True
                for placement in placements:
                    scope_id = interpretation.scope_by_market.get(placement.market.casefold())
                    constraint = constraints.get((scope_id, placement.ad_variant_id)) if scope_id else None
                    if (not scope_id or constraint is None or constraint.hard_block
                            or constraint.eligible is not True
                            or placement.spend_usd <= 0
                            or placement.spend_usd > constraint.max_allocatable_usd):
                        valid = False
                        break
                    by_scope[scope_id] = by_scope.get(scope_id, Decimal(0)) + placement.spend_usd
                    by_pair[(scope_id, placement.ad_variant_id)] = by_pair.get(
                        (scope_id, placement.ad_variant_id), Decimal(0)
                    ) + placement.spend_usd
                    resolved.append((placement, scope_id, constraint))
                if not valid:
                    continue
                for scope_id, amount in by_scope.items():
                    scope_caps = [c.scope_max_spend_usd for c in constraints.values()
                                  if c.scope_id == scope_id and c.scope_max_spend_usd is not None]
                    if scope_caps and amount > min(scope_caps):
                        valid = False
                        break
                if not valid:
                    continue
                if any(amount > constraints[pair].ad_max_spend_usd
                       for pair, amount in by_pair.items()
                       if constraints[pair].ad_max_spend_usd is not None):
                    continue

                numerator = sum(p.secondary_numerator for p in placements)
                denominator = sum(p.secondary_denominator for p in placements)
                if (denominator <= 0 or numerator < 0 or numerator > denominator
                        or any(p.secondary_denominator <= 0
                               or p.secondary_numerator < 0
                               or p.secondary_numerator > p.secondary_denominator
                               for p in placements)):
                    continue
                pooled_pct = Decimal(numerator) * 100 / Decimal(denominator)
                if not self._meets_limit(pooled_pct, request.secondary_operator,
                                         request.secondary_limit_pct):
                    continue
                market_totals: dict[str, list[int]] = {}
                for placement in placements:
                    totals = market_totals.setdefault(placement.market.casefold(), [0, 0])
                    totals[0] += placement.secondary_numerator
                    totals[1] += placement.secondary_denominator
                if interpretation.market_secondary_limit_pct is not None and any(
                    Decimal(count) * 100 / Decimal(installs)
                    > interpretation.market_secondary_limit_pct
                    for count, installs in market_totals.values()
                ):
                    continue
                outcomes = sum(p.projected_outcomes for p in placements)
                ids = tuple(sorted(option.option_id for option in selected))
                detail = "; ".join(
                    f"{option.option_id}: " + ", ".join(
                        f"{p.market} {p.ad_variant_id} ${p.spend_usd} / {p.projected_outcomes} projected outcomes"
                        for p in option.placements
                    ) for option in selected
                )
                market_detail = ", ".join(
                    f"{market} {values[0]}/{values[1]}"
                    for market, values in sorted(market_totals.items())
                )
                detail += (
                    f"; pooled {request.secondary_metric} {numerator}/{denominator} "
                    f"({pooled_pct:.2f}%)"
                )
                if interpretation.market_secondary_limit_pct is not None:
                    detail += f"; market {request.secondary_metric} counts {market_detail}"
                feasible.append((outcomes, total_spend, ids, tuple(resolved), detail))

        if not feasible:
            return AllocationResult(
                items=(), unallocated_budget_usd=request.budget_usd,
                metrics=metric_result.records,
                diagnostics=("No fixed booking option set satisfies budget, scope/ad caps, and projected secondary limits",),
            )

        # Maximize the request's projected primary count, then preserve cash,
        # then use lexical option names for a deterministic tie break.
        outcomes, spend, _, resolved, detail = min(
            feasible, key=lambda item: (-item[0], item[1], item[2])
        )
        items = tuple(
            AllocationItem(
                ad_variant_id=placement.ad_variant_id,
                scope_id=scope_id,
                allocation_usd=placement.spend_usd,
                source_limit_ids=constraint.source_limit_ids,
            )
            for placement, scope_id, constraint in resolved
        )
        return AllocationResult(
            items=items,
            unallocated_budget_usd=request.budget_usd - spend,
            metrics=metric_result.records,
            diagnostics=(f"FIXED_OPTIONS {outcomes} projected outcomes; {detail}",),
        )

    @staticmethod
    def _meets_limit(value: Decimal, operator: str, limit: Decimal) -> bool:
        if operator == "<=": return value <= limit
        if operator == "<": return value < limit
        if operator == ">=": return value >= limit
        if operator == ">": return value > limit
        if operator in {"=", "=="}: return value == limit
        return False

    def _optimize_standard(
        self,
        request: MarketingRequest,
        interpretation: CaseInterpretation,
        metric_result: MetricValidationResult,
        constraint_result: ConstraintCompilationResult,
    ) -> AllocationResult:
        constraints = self._constraint_map(constraint_result)
        candidates: list[tuple[Decimal, str, str, MetricRecord, CompiledConstraint]] = []
        updated_metrics: dict[tuple[str, str], MetricRecord] = {}

        for metric in metric_result.records:
            metric_for_output = metric
            if (
                request.objective == "net_value"
                and metric.primary.status != MetricStatus.CONFIRMED
                and metric.ad_variant_id in interpretation.outcome_value_by_ad
                and metric.qualifying_outcomes is not None
                and metric.spend_usd is not None
            ):
                net_value = (
                    interpretation.outcome_value_by_ad[metric.ad_variant_id]
                    * Decimal(metric.qualifying_outcomes)
                    - metric.spend_usd
                )
                metric_for_output = replace(
                    metric,
                    primary=MetricValue(
                        name=request.objective,
                        value=net_value,
                        unit="USD",
                        status=MetricStatus.CONFIRMED,
                    ),
                )
                updated_metrics[
                    (metric.scope_id, metric.ad_variant_id)
                ] = metric_for_output

            constraint = constraints[(metric.scope_id, metric.ad_variant_id)]
            if constraint.hard_block:
                continue
            if metric.secondary.status != MetricStatus.CONFIRMED:
                continue
            if metric.secondary.meets_limit is not True:
                continue

            utility = self._standard_utility(
                request, interpretation, metric_for_output
            )
            if utility is None:
                continue
            candidates.append(
                (
                    utility,
                    metric.scope_id,
                    metric.ad_variant_id,
                    metric_for_output,
                    constraint,
                )
            )

        candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
        remaining = request.budget_usd
        scope_remaining: dict[str, Decimal] = {}
        items: list[AllocationItem] = []

        for _, scope_id, ad_id, metric, constraint in candidates:
            if remaining <= 0:
                break
            scope_cap = constraint.scope_max_spend_usd
            if scope_id not in scope_remaining:
                scope_remaining[scope_id] = (
                    scope_cap if scope_cap is not None else request.budget_usd
                )
            amount = min(
                remaining,
                constraint.max_allocatable_usd,
                scope_remaining[scope_id],
            )
            if amount <= 0:
                continue
            items.append(
                AllocationItem(
                    ad_variant_id=ad_id,
                    scope_id=scope_id,
                    allocation_usd=amount,
                    source_limit_ids=constraint.source_limit_ids,
                )
            )
            remaining -= amount
            scope_remaining[scope_id] -= amount

        return AllocationResult(
            items=tuple(items),
            unallocated_budget_usd=remaining,
            metrics=tuple(
                updated_metrics.get(
                    (metric.scope_id, metric.ad_variant_id), metric
                )
                for metric in metric_result.records
            ),
            diagnostics=(),
        )

    def _optimize_full_block(
        self,
        request: MarketingRequest,
        metric_result: MetricValidationResult,
        constraint_result: ConstraintCompilationResult,
    ) -> AllocationResult:
        constraints = self._constraint_map(constraint_result)
        candidates: list[
            tuple[int, str, str, MetricRecord, CompiledConstraint]
        ] = []

        for metric in metric_result.records:
            constraint = constraints[(metric.scope_id, metric.ad_variant_id)]
            if constraint.hard_block:
                continue
            if "signed indivisible booking" not in (
                constraint.reason or ""
            ).lower():
                continue
            if metric.primary.status != MetricStatus.CONFIRMED:
                continue
            if metric.secondary.status != MetricStatus.CONFIRMED:
                continue
            if metric.secondary.meets_limit is not True:
                continue
            quote = constraint.ad_max_spend_usd
            if quote is None or quote > request.budget_usd:
                continue
            if (
                constraint.scope_max_spend_usd is not None
                and quote > constraint.scope_max_spend_usd
            ):
                continue
            projected = self._projected_count(metric, quote)
            if projected is None:
                continue
            candidates.append(
                (projected, metric.scope_id, metric.ad_variant_id, metric, constraint)
            )

        metrics = metric_result.records
        if not candidates:
            return AllocationResult(
                items=(),
                unallocated_budget_usd=request.budget_usd,
                metrics=metrics,
                diagnostics=("No feasible full-block candidate",),
            )

        candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
        projected, scope_id, ad_id, metric, constraint = candidates[0]
        quote = constraint.ad_max_spend_usd
        if quote is None:
            raise ValueError("Selected full-block candidate has no quote")

        projected_metrics = {
            (candidate.scope_id, candidate.ad_variant_id): replace(
                candidate,
                primary=MetricValue(
                    name=request.objective,
                    value=projected_count,
                    unit="count",
                    status=MetricStatus.PROJECTED,
                ),
            )
            for projected_count, _, _, candidate, _ in candidates
        }
        metrics = tuple(
            projected_metrics.get(
                (row.scope_id, row.ad_variant_id), row
            )
            for row in metrics
        )
        return AllocationResult(
            items=(
                AllocationItem(
                    ad_variant_id=ad_id,
                    scope_id=scope_id,
                    allocation_usd=quote,
                    source_limit_ids=constraint.source_limit_ids,
                ),
            ),
            unallocated_budget_usd=request.budget_usd - quote,
            metrics=metrics,
            diagnostics=(),
        )

    def _optimize_full_budget(
        self,
        request: MarketingRequest,
        metric_result: MetricValidationResult,
        constraint_result: ConstraintCompilationResult,
    ) -> AllocationResult:
        constraints = self._constraint_map(constraint_result)
        candidates: list[
            tuple[Decimal, str, str, MetricRecord, CompiledConstraint]
        ] = []

        for metric in metric_result.records:
            constraint = constraints[(metric.scope_id, metric.ad_variant_id)]
            if constraint.hard_block:
                continue
            if metric.primary.status not in {
                MetricStatus.CONFIRMED,
                MetricStatus.UNAVAILABLE,
            }:
                continue
            if metric.secondary.status != MetricStatus.CONFIRMED:
                continue
            if metric.secondary.meets_limit is not True:
                continue
            contribution = self._parse_contribution(constraint.reason)
            quote = constraint.ad_max_spend_usd
            if contribution is None or quote is None:
                continue
            if quote > request.budget_usd:
                continue
            projected = self._projected_count(metric, quote)
            if projected is None:
                continue
            net_value = (
                (contribution - (request.incentive_cost_usd or Decimal("0")))
                * Decimal(projected)
                - quote
            )
            candidates.append(
                (net_value, metric.scope_id, metric.ad_variant_id, metric, constraint)
            )

        metrics = metric_result.records
        positive_candidates = [
            candidate for candidate in candidates if candidate[0] > 0
        ]
        projected_metrics = {
            (candidate.scope_id, candidate.ad_variant_id): replace(
                candidate,
                primary=MetricValue(
                    name=request.objective,
                    value=candidate_net_value,
                    unit="USD",
                    status=MetricStatus.PROJECTED,
                ),
            )
            for candidate_net_value, _, _, candidate, _ in candidates
        }
        metrics = tuple(
            projected_metrics.get(
                (row.scope_id, row.ad_variant_id), row
            )
            for row in metrics
        )
        if not positive_candidates:
            return AllocationResult(
                items=(),
                unallocated_budget_usd=request.budget_usd,
                metrics=metrics,
                diagnostics=("No positive full-budget alternative",),
            )

        positive_candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
        net_value, scope_id, ad_id, metric, constraint = positive_candidates[0]
        quote = constraint.ad_max_spend_usd
        if quote is None:
            raise ValueError("Selected full-budget candidate has no quote")

        return AllocationResult(
            items=(
                AllocationItem(
                    ad_variant_id=ad_id,
                    scope_id=scope_id,
                    allocation_usd=quote,
                    source_limit_ids=constraint.source_limit_ids,
                ),
            ),
            unallocated_budget_usd=request.budget_usd - quote,
            metrics=metrics,
            diagnostics=(),
        )

    def _standard_utility(
        self,
        request: MarketingRequest,
        interpretation: CaseInterpretation,
        metric: MetricRecord,
    ) -> Decimal | None:
        if metric.primary.status != MetricStatus.CONFIRMED:
            if (
                request.objective != "net_value"
                or metric.ad_variant_id not in interpretation.outcome_value_by_ad
            ):
                return None
            if metric.qualifying_outcomes is None or metric.spend_usd is None:
                return None
            value = (
                interpretation.outcome_value_by_ad[metric.ad_variant_id]
                * Decimal(metric.qualifying_outcomes)
                - metric.spend_usd
            )
            return value / metric.spend_usd

        value = metric.primary.value
        if value is None or metric.spend_usd is None or metric.spend_usd <= 0:
            return None
        if request.objective == "cost_per_outcome":
            decimal_value = Decimal(value)
            if decimal_value <= 0:
                return None
            return Decimal("1") / decimal_value
        if request.objective == "max_confirmed_outcomes":
            return Decimal(int(value)) / metric.spend_usd
        if request.objective == "net_value":
            return Decimal(value) / metric.spend_usd
        return None

    @staticmethod
    def _projected_count(
        metric: MetricRecord, quote: Decimal
    ) -> int | None:
        if metric.qualifying_outcomes is None or metric.spend_usd is None:
            return None
        if metric.spend_usd <= 0:
            return None
        return int(
            (quote * Decimal(metric.qualifying_outcomes) / metric.spend_usd)
            .to_integral_value(rounding=ROUND_DOWN)
        )

    @staticmethod
    def _parse_contribution(reason: str | None) -> Decimal | None:
        if reason is None:
            return None
        match = re.search(
            r"Contribution is \$([0-9]+(?:\.[0-9]+)?)",
            reason,
            re.IGNORECASE,
        )
        return Decimal(match.group(1)) if match else None

    @staticmethod
    def _constraint_map(
        constraint_result: ConstraintCompilationResult,
    ) -> Mapping[tuple[str, str], CompiledConstraint]:
        return {
            (constraint.scope_id, constraint.ad_variant_id): constraint
            for constraint in constraint_result.constraints
        }
