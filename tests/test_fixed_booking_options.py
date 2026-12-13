from __future__ import annotations

import unittest
from dataclasses import replace
from decimal import Decimal

from code.allocation_optimizer import AllocationOptimizer
from code.case_interpreter import AllocationMode, CaseInterpreter
from code.constraint_compiler import ConstraintCompiler
from code.data_loader import DatasetLoader, MarketingRequest
from code.evidence_retriever import EvidenceRetriever
from code.metric_validator import MetricValidator
from code.temporal_filter import TemporalFilter


class FixedBookingOptionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.loader = DatasetLoader("dataset")
        cls.requests = {r.case_id: r for r in cls.loader.load_marketing_requests()}
        cls.retriever = EvidenceRetriever(cls.loader)

    def _plan(self, case_id: str, *, budget: Decimal | None = None,
              cap_override: tuple[str, str, Decimal] | None = None):
        request = self.requests[case_id]
        if budget is not None:
            request = replace(request, budget_usd=budget)
        evidence = self.retriever.retrieve(request.case_id, request.campaign_id)
        temporal = TemporalFilter().filter(evidence, request.as_of)
        interpretation = CaseInterpreter().interpret(request, evidence)
        metrics = MetricValidator().validate(request, temporal)
        constraints = ConstraintCompiler().compile(request, temporal)
        if cap_override:
            scope_id, ad_id, cap = cap_override
            constraints = replace(
                constraints,
                constraints=tuple(
                    replace(item, max_allocatable_usd=cap)
                    if item.scope_id == scope_id and item.ad_variant_id == ad_id
                    else item
                    for item in constraints.constraints
                ),
            )
        result = AllocationOptimizer().optimize(
            request, interpretation, metrics, constraints
        )
        return request, interpretation, result

    def test_interpreter_reads_fixed_menu_and_market_scope(self) -> None:
        request = self.requests["case_442"]
        evidence = self.retriever.retrieve(request.case_id, request.campaign_id)
        parsed = CaseInterpreter().interpret(request, evidence)
        self.assertEqual(parsed.mode, AllocationMode.FIXED_OPTIONS)
        self.assertEqual(len(parsed.fixed_booking_options), 3)
        bundle = next(x for x in parsed.fixed_booking_options if "bundle" in x.option_id.lower())
        self.assertEqual(len(bundle.placements), 2)
        self.assertEqual(parsed.market_secondary_limit_pct, Decimal("12"))
        self.assertEqual(parsed.scope_by_market["seattle"], "scope_293")
        self.assertEqual(parsed.scope_by_market["boston"], "scope_294")

    def test_case_293_selects_two_standalones_over_bundle(self) -> None:
        _, _, result = self._plan("case_293")
        self.assertEqual(
            [(x.ad_variant_id, x.scope_id, x.allocation_usd) for x in result.items],
            [("ad_13", "scope_291", Decimal("60")),
             ("ad_12", "scope_292", Decimal("60"))],
        )
        self.assertEqual(result.unallocated_budget_usd, Decimal("0"))
        self.assertIn("20 projected outcomes", result.diagnostics[0])

    def test_case_442_rejects_market_violation_and_selects_bundle(self) -> None:
        _, _, result = self._plan("case_442")
        self.assertEqual(
            [(x.ad_variant_id, x.scope_id, x.allocation_usd) for x in result.items],
            [("ad_13", "scope_293", Decimal("42")),
             ("ad_12", "scope_294", Decimal("58"))],
        )
        self.assertEqual(result.unallocated_budget_usd, Decimal("20"))
        self.assertIn("17 projected outcomes", result.diagnostics[0])
        self.assertIn("1/12", result.diagnostics[0])
        self.assertIn("1/18", result.diagnostics[0])

    def test_budget_below_every_fixed_option_leaves_cash_unallocated(self) -> None:
        _, _, result = self._plan("case_293", budget=Decimal("59"))
        self.assertEqual(result.items, ())
        self.assertEqual(result.unallocated_budget_usd, Decimal("59"))

    def test_pair_cap_blocks_bundle_but_allows_feasible_competing_option(self) -> None:
        _, _, result = self._plan(
            "case_293", cap_override=("scope_291", "ad_13", Decimal("41"))
        )
        self.assertEqual(
            [(x.ad_variant_id, x.scope_id, x.allocation_usd) for x in result.items],
            [("ad_12", "scope_292", Decimal("60"))],
        )
        self.assertEqual(result.unallocated_budget_usd, Decimal("60"))


if __name__ == "__main__":
    unittest.main()
