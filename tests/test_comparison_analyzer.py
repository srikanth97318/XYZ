from __future__ import annotations

import unittest
from decimal import Decimal
from types import SimpleNamespace

from code.comparison_analyzer import ComparisonAnalyzer
from code.temporal_filter import EvidenceStatus, TemporalRecord
from code.allocation_optimizer import AllocationOptimizer
from code.case_interpreter import CaseInterpreter
from code.constraint_compiler import ConstraintCompiler
from code.data_loader import DatasetLoader
from code.decision_engine import DecisionEngine
from code.evidence_retriever import EvidenceRetriever
from code.metric_validator import MetricValidator
from code.temporal_filter import TemporalFilter


class ComparisonAnalyzerTests(unittest.TestCase):
    def test_reports_observed_randomized_arms_descriptively(self):
        assignments = (
            {"comparison_id": "ab_1", "arm_id": "control", "delivery_id": "d1", "assignment_method": "Random assignment", "changed_element": "Control arm; attachment changed from video to text only.", "held_fixed": "Both arms shared copy, CTA, offer, audience, placement."},
            {"comparison_id": "ab_1", "arm_id": "variant", "delivery_id": "d2", "assignment_method": "Random assignment", "changed_element": "Treatment arm; attachment changed from video to text only.", "held_fixed": "Both arms shared copy, CTA, offer, audience, placement."},
        )
        def rec(row):
            return TemporalRecord(row, EvidenceStatus.CONFIRMED)
        evidence = SimpleNamespace(
            ab_tests=assignments,
            deliveries=({"delivery_id": "d1", "scope_id": "s1", "ad_id": "a1", "spend_usd": 20, "delivery_date": "2026-01-01"},
                        {"delivery_id": "d2", "scope_id": "s1", "ad_id": "a2", "spend_usd": 18, "delivery_date": "2026-01-01"}),
            outcomes=(rec({"delivery_id": "d1", "event": "order", "stage": "confirmed", "count": 2, "reported_on": "2026-01-03", "report_id": "o1"}),
                      rec({"delivery_id": "d2", "event": "order", "stage": "confirmed", "count": 3, "reported_on": "2026-01-03", "report_id": "o2"})),
            secondary=(rec({"delivery_id": "d1", "metric": "returns", "numerator": 1, "denominator": 10, "window_days": 7, "reported_on": "2026-01-03", "report_id": "s1"}),
                       rec({"delivery_id": "d2", "metric": "returns", "numerator": 1, "denominator": 10, "window_days": 7, "reported_on": "2026-01-03", "report_id": "s2"})),
        )
        request = SimpleNamespace(success_event="order", secondary_metric="returns", objective="cost_per_outcome",
                                  outcome_value_usd=None, secondary_operator="<=", secondary_limit_pct=Decimal("10"))
        result = ComparisonAnalyzer().analyze(request, evidence)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["status"], "analyzed")
        self.assertIn("10.00 USD primary", result[0]["finding"])
        self.assertIn("descriptive only", result[0]["finding"])
        self.assertNotIn("significant", result[0]["finding"].lower())

    def test_skips_nonrandom_assignment(self):
        evidence = SimpleNamespace(ab_tests=({"comparison_id": "ab_1", "arm_id": "a", "delivery_id": "d1", "assignment_method": "audience expansion", "changed_element": "copy", "held_fixed": "audience"},
                                             {"comparison_id": "ab_1", "arm_id": "b", "delivery_id": "d2", "assignment_method": "audience expansion", "changed_element": "copy", "held_fixed": "audience"}),
                                  deliveries=({"delivery_id": "d1", "scope_id": "s", "spend_usd": 1, "delivery_date": "2026-01-01"}, {"delivery_id": "d2", "scope_id": "s", "spend_usd": 1, "delivery_date": "2026-01-01"}), outcomes=(), secondary=())
        self.assertEqual(ComparisonAnalyzer().analyze(SimpleNamespace(), evidence), ())

    def test_six_generic_assignments_use_catalog_variants_and_explicit_controls(self):
        loader = DatasetLoader("dataset")
        engine = DecisionEngine(
            loader=loader,
            retriever=EvidenceRetriever(loader),
            temporal_filter=TemporalFilter(),
            interpreter=CaseInterpreter(),
            metric_validator=MetricValidator(),
            constraint_compiler=ConstraintCompiler(),
            optimizer=AllocationOptimizer(),
        )
        expected = {
            "case_78": ("ab-test_78", "air-monarch-work", "air-monarch-on-and-off-field", {"ad_218", "ad_219"}),
            "case_93": ("ab-test_93", "android-trade-in", "iphone-trade-in", {"ad_214", "ad_215"}),
            "case_305": ("ab-test_305", "free-kit-family-context", "wall-anchoring-general", {"ad_213", "ad_212"}),
            "case_409": ("ab-test_409", "free-kit-family-context", "wall-anchoring-general", {"ad_213", "ad_212"}),
            "case_454": ("ab-test_454", "iphone-trade-in", "android-trade-in", {"ad_215", "ad_214"}),
            "case_588": ("ab-test_588", "air-monarch-work", "air-monarch-on-and-off-field", {"ad_218", "ad_219"}),
        }
        requests = {r.case_id: r for r in loader.load_marketing_requests()}
        for case_id, (comparison_id, arm_01_asset, arm_02_asset, ad_ids) in expected.items():
            with self.subTest(case_id=case_id):
                decision = engine.evaluate(requests[case_id])
                result = next(x for x in decision.comparisons if x["comparison_id"] == comparison_id)
                self.assertEqual(result["status"], "analyzed")
                varied = result["varied"]
                self.assertEqual(len(varied), 1)
                self.assertIn(arm_01_asset, varied[0])
                self.assertIn(arm_02_asset, varied[0])
                self.assertEqual(result["held_fixed"], [
                    "ad copy", "cta", "delivery dates", "destination",
                    "eligible randomized audience", "offer", "placement", "qualifying cohort",
                    "spend control unspecified",
                ])
                self.assertIn("descriptive only", result["finding"])
                self.assertIn("no significance", result["finding"])
                self.assertIn("no significance or causal uplift inferred", result["finding"])
                cited = {item["source_id"] for item in decision.evidence_refs}
                self.assertTrue(ad_ids.issubset(cited))


if __name__ == "__main__":
    unittest.main()
