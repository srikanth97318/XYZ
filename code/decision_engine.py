"""Deterministic decision orchestration for one request."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Mapping, Sequence

from code.allocation_optimizer import AllocationOptimizer, AllocationResult
from code.case_interpreter import CaseInterpreter
from code.constraint_compiler import ConstraintCompiler
from code.comparison_analyzer import ComparisonAnalyzer
from code.creative_analyzer import CreativeAnalyzer
from code.data_loader import DatasetLoader, MarketingRequest
from code.evidence_retriever import EvidenceRetriever
from code.metric_validator import MetricRecord, MetricValidator
from code.temporal_filter import TemporalFilter


@dataclass(frozen=True)
class Decision:
    case_id: str
    allocations: tuple[Mapping[str, Any], ...]
    unallocated_budget_usd: Decimal
    decision_metrics: tuple[MetricRecord, ...]
    creative_recommendations: tuple[Mapping[str, Any], ...]
    comparisons: tuple[Mapping[str, Any], ...]
    evidence_refs: tuple[Mapping[str, Any], ...]
    rationale: str


class DecisionEngine:
    """Build one conservative decision per scored request."""

    def __init__(
        self,
        loader: DatasetLoader,
        retriever: EvidenceRetriever,
        temporal_filter: TemporalFilter,
        interpreter: CaseInterpreter,
        metric_validator: MetricValidator,
        constraint_compiler: ConstraintCompiler,
        optimizer: AllocationOptimizer,
    ) -> None:
        self.loader = loader
        self.retriever = retriever
        self.temporal_filter = temporal_filter
        self.interpreter = interpreter
        self.metric_validator = metric_validator
        self.constraint_compiler = constraint_compiler
        self.optimizer = optimizer
        self.creative_analyzer = CreativeAnalyzer()
        self.comparison_analyzer = ComparisonAnalyzer()

    def evaluate(self, request: MarketingRequest) -> Decision:
        evidence = self.retriever.retrieve(request.case_id, request.campaign_id)
        temporal = self.temporal_filter.filter(evidence, request.as_of)
        interpretation = self.interpreter.interpret(request, evidence)
        metric_result = self.metric_validator.validate(request, temporal)
        constraint_result = self.constraint_compiler.compile(request, temporal)
        allocation_result = self.optimizer.optimize(
            request, interpretation, metric_result, constraint_result
        )
        creative_recommendations = self.creative_analyzer.analyze(temporal, request)
        comparisons = self.comparison_analyzer.analyze(request, temporal)

        allocations = tuple(
            {
                "ad_variant_id": item.ad_variant_id,
                "scope": {"scope_id": item.scope_id},
                "allocation_usd": item.allocation_usd,
            }
            for item in allocation_result.items
        )
        evidence_refs = self._evidence_refs(
            request, evidence, temporal, allocation_result
        )
        evidence_refs = self._analysis_refs(
            request, evidence_refs, creative_recommendations, comparisons, temporal,
            self.creative_analyzer.restriction_citations(temporal),
        )
        rationale = self._rationale(request, allocation_result)
        return Decision(
            case_id=request.case_id,
            allocations=allocations,
            unallocated_budget_usd=allocation_result.unallocated_budget_usd,
            decision_metrics=allocation_result.metrics,
            creative_recommendations=creative_recommendations,
            comparisons=comparisons,
            evidence_refs=evidence_refs,
            rationale=rationale,
        )

    def evaluate_all(self) -> tuple[Decision, ...]:
        return tuple(
            self.evaluate(request)
            for request in self.loader.load_marketing_requests()
        )

    @staticmethod
    def _evidence_refs(
        request: MarketingRequest,
        evidence: Any,
        temporal: Any,
        allocation_result: AllocationResult,
    ) -> tuple[Mapping[str, Any], ...]:
        refs: list[Mapping[str, Any]] = [
            {
                "source_id": request.case_id,
                "detail": (
                    f"Budget {request.budget_usd}, evidence cutoff "
                    f"{request.as_of}, objective {request.objective}, "
                    f"secondary limit {request.secondary_limit_pct}"
                ),
            }
        ]
        selected = {
            (item.scope_id, item.ad_variant_id) for item in allocation_result.items
        }
        for scope in evidence.scopes:
            if selected and (scope["scope_id"], "") not in {
                (scope_id, "") for scope_id, _ in selected
            }:
                continue
            refs.append(
                {
                    "source_id": scope["scope_id"],
                    "detail": "Exact case scope and eligibility/cap record",
                }
            )
        for ad in evidence.ads:
            if selected and (ad["ad_id"], "") not in {
                (ad_id, "") for _, ad_id in selected
            }:
                continue
            refs.append(
                {
                    "source_id": ad["ad_id"],
                    "detail": "Campaign ad catalog record",
                }
            )
        for delivery in temporal.deliveries:
            if selected and (
                delivery["scope_id"],
                delivery["ad_id"],
            ) not in selected:
                continue
            refs.append(
                {
                    "source_id": delivery["delivery_id"],
                    "detail": "Delivery spend and exact scope/ad record",
                }
            )
        for record in temporal.outcomes:
            if selected and (
                record.row["delivery_id"],
                "",
            ) not in {
                (delivery_id, "") for delivery_id in {
                    delivery["delivery_id"]
                    for delivery in temporal.deliveries
                    if (delivery["scope_id"], delivery["ad_id"]) in selected
                }
            }:
                continue
            refs.append(
                {
                    "source_id": record.row["report_id"],
                    "detail": "Outcome report used by the primary metric",
                }
            )
        for record in temporal.secondary:
            if selected and (
                record.row["delivery_id"],
                "",
            ) not in {
                (delivery_id, "") for delivery_id in {
                    delivery["delivery_id"]
                    for delivery in temporal.deliveries
                    if (delivery["scope_id"], delivery["ad_id"]) in selected
                }
            }:
                continue
            refs.append(
                {
                    "source_id": record.row["report_id"],
                    "detail": "Secondary report used by the limit check",
                }
            )
        limit_ids = sorted(
            {
                limit_id
                for item in allocation_result.items
                for limit_id in item.source_limit_ids
            }
        )
        for limit_id in limit_ids:
            refs.append(
                {
                    "source_id": limit_id,
                    "detail": "Active ad/scope limit or signed quote",
                }
            )
        return tuple(refs)

    @staticmethod
    def _analysis_refs(
        request: MarketingRequest,
        refs: Sequence[Mapping[str, Any]],
        recommendations: Sequence[Mapping[str, Any]],
        comparisons: Sequence[Mapping[str, Any]],
        temporal: Any,
        creative_restriction_ids: Sequence[str] = (),
    ) -> tuple[Mapping[str, Any], ...]:
        combined = list(refs)
        known = {ref["source_id"] for ref in combined}
        for recommendation in recommendations:
            source_id = recommendation.get("source_id")
            if source_id and source_id not in known:
                combined.append({"source_id": source_id, "detail": recommendation.get("reason", "Creative engagement evidence supports a test idea.")})
                known.add(source_id)
        for limit_id in creative_restriction_ids:
            if limit_id not in known:
                combined.append({
                    "source_id": limit_id,
                    "detail": "Cutoff-valid signed creative/placement restriction reviewed before making a recommendation.",
                })
                known.add(limit_id)
        for comparison in comparisons:
            source_id = comparison.get("comparison_id")
            if source_id and source_id not in known:
                combined.append({"source_id": source_id, "detail": "Completed comparison assignment and observed arm results; descriptive evidence only."})
                known.add(source_id)
            delivery_ids = {
                row["delivery_id"] for row in temporal.ab_tests
                if row["comparison_id"] == source_id
            }
            deliveries_by_id = {row["delivery_id"]: row for row in temporal.deliveries}
            for delivery_id in sorted(delivery_ids):
                if delivery_id not in known:
                    combined.append({"source_id": delivery_id, "detail": "Delivery assigned to a completed comparison arm."})
                    known.add(delivery_id)
                ad_id = deliveries_by_id.get(delivery_id, {}).get("ad_id")
                if ad_id and ad_id not in known:
                    combined.append({"source_id": ad_id, "detail": "Catalogued ad payload for a completed comparison arm."})
                    known.add(ad_id)
            for record in (*temporal.outcomes, *temporal.secondary):
                relevant = (
                    record in temporal.outcomes and record.row["event"] == request.success_event
                ) or (
                    record in temporal.secondary and record.row["metric"] == request.secondary_metric
                )
                if (relevant and record.status.value == "confirmed"
                        and record.row["delivery_id"] in delivery_ids
                        and record.row["report_id"] not in known):
                    detail = "Settled primary outcome report for a comparison arm." if record in temporal.outcomes else "Settled secondary metric report for a comparison arm."
                    combined.append({"source_id": record.row["report_id"], "detail": detail})
                    known.add(record.row["report_id"])
        return tuple(combined)

    @staticmethod
    def _rationale(
        request: MarketingRequest, allocation_result: AllocationResult
    ) -> str:
        fixed_details = next(
            (item for item in allocation_result.diagnostics
             if item.startswith("FIXED_OPTIONS ")),
            None,
        )
        if fixed_details:
            return (
                "Book the feasible indivisible signed option selection: "
                + fixed_details.removeprefix("FIXED_OPTIONS ")
                + ". Options are not prorated; projected counts and secondary "
                "rates come from the booking terms in the request."
            )
        if not allocation_result.items:
            return (
                f"Leave the ${request.budget_usd} budget unallocated because "
                "no eligible placement has confirmed primary and secondary "
                "evidence that meets the requested limit."
            )
        allocated = sum(
            (item.allocation_usd for item in allocation_result.items),
            Decimal("0"),
        )
        return (
            f"Allocate ${allocated} across "
            f"{len(allocation_result.items)} eligible placement(s) using "
            f"confirmed evidence for {request.objective} and the "
            f"{request.secondary_metric} limit."
        )
