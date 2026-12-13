from __future__ import annotations

import unittest
from types import SimpleNamespace

from code.creative_analyzer import CreativeAnalyzer
from code.allocation_optimizer import AllocationOptimizer
from code.case_interpreter import CaseInterpreter
from code.constraint_compiler import ConstraintCompiler
from code.data_loader import DatasetLoader
from code.decision_engine import DecisionEngine
from code.evidence_retriever import EvidenceRetriever
from code.metric_validator import MetricValidator
from code.temporal_filter import TemporalFilter


class CreativeAnalyzerTests(unittest.TestCase):
    def test_recommends_traceable_segment_as_test_not_performance_claim(self):
        evidence = SimpleNamespace(
            ads=({"ad_id": "ad_1", "media_path": "media/x.mp4"},),
            deliveries=({"delivery_id": "delivery_1", "ad_id": "ad_1"},),
            video_segments=({"segment_report_id": "segment_1", "delivery_id": "delivery_1",
                             "segment_start_ms": 3500, "segment_end_ms": 7800,
                             "playbacks_at_start": 100, "playbacks_at_end": 45, "cta_clicks": 8},),
        )
        result = CreativeAnalyzer().analyze(evidence)
        self.assertEqual(result[0]["reference"], "00:03.5–00:07.8")
        self.assertEqual(result[0]["source_id"], "segment_1")
        self.assertIn("engagement evidence only", result[0]["reason"])
        self.assertIn("Test opening", result[0]["proposed_change"])

    def test_skips_missing_or_non_video_creatives(self):
        evidence = SimpleNamespace(ads=({"ad_id": "ad_1", "media_path": ""},),
                                   deliveries=({"delivery_id": "delivery_1", "ad_id": "ad_1"},),
                                   video_segments=({"segment_report_id": "segment_1", "delivery_id": "delivery_1",
                                                    "segment_start_ms": 0, "segment_end_ms": 3000,
                                                    "playbacks_at_start": 100, "playbacks_at_end": 50, "cta_clicks": 8},))
        self.assertEqual(CreativeAnalyzer().analyze(evidence), ())

    def test_caption_only_clearance_blocks_video_and_is_citable(self):
        evidence = SimpleNamespace(
            ads=({"ad_id": "ad_1", "media_path": "media/x.mp4"},),
            deliveries=({"delivery_id": "delivery_1", "scope_id": "scope_1", "ad_id": "ad_1"},),
            video_segments=({"segment_report_id": "segment_1", "delivery_id": "delivery_1",
                             "segment_start_ms": 0, "segment_end_ms": 3000,
                             "playbacks_at_start": 100, "cta_clicks": 8},),
            ad_limits=({"limit_id": "ad-limit-caption", "scope_id": "scope_1", "ad_id": "ad_1",
                        "effective_on": "2026-01-01", "reported_on": "2026-01-01",
                        "reason": "Caption-only placement; no attached image or video."},),
        )
        request = SimpleNamespace(question="Suggest a video test.")
        self.assertEqual(CreativeAnalyzer().analyze(evidence, request), ())
        self.assertEqual(CreativeAnalyzer().restriction_citations(evidence), ("ad-limit-caption",))

    def test_video_slot_duration_cap_filters_out_of_slot_segment(self):
        evidence = SimpleNamespace(
            ads=({"ad_id": "ad_1", "media_path": "media/x.mp4"},),
            deliveries=({"delivery_id": "delivery_1", "scope_id": "scope_1", "ad_id": "ad_1"},),
            video_segments=({"segment_report_id": "segment_1", "delivery_id": "delivery_1",
                             "segment_start_ms": 0, "segment_end_ms": 5000,
                             "playbacks_at_start": 100, "cta_clicks": 8},),
            ad_limits=({"limit_id": "ad-limit-slot", "scope_id": "scope_1", "ad_id": "ad_1",
                        "effective_on": "2026-01-01", "reported_on": "2026-01-01",
                        "reason": "Maximum 4-second video slot."},),
        )
        self.assertEqual(CreativeAnalyzer().analyze(evidence), ())

    def test_static_image_only_clearance_blocks_video_recommendation(self):
        evidence = SimpleNamespace(
            ads=({"ad_id": "ad_1", "media_path": "media/x.mp4"},),
            deliveries=({"delivery_id": "delivery_1", "scope_id": "scope_1", "ad_id": "ad_1"},),
            video_segments=({"segment_report_id": "segment_1", "delivery_id": "delivery_1",
                             "segment_start_ms": 0, "segment_end_ms": 3000,
                             "playbacks_at_start": 100, "cta_clicks": 8},),
            ad_limits=({"limit_id": "ad-limit-image", "scope_id": "scope_1", "ad_id": "ad_1",
                        "effective_on": "2026-01-01", "reported_on": "2026-01-01",
                        "reason": "This paid unit accepts exactly one image."},),
        )
        self.assertEqual(CreativeAnalyzer().analyze(evidence), ())

    def test_specific_required_visual_is_not_assumed_from_engagement_counts(self):
        evidence = SimpleNamespace(
            ads=({"ad_id": "ad_1", "media_path": "media/x.mp4"},),
            deliveries=({"delivery_id": "delivery_1", "scope_id": "scope_1", "ad_id": "ad_1"},),
            video_segments=({"segment_report_id": "segment_1", "delivery_id": "delivery_1",
                             "segment_start_ms": 0, "segment_end_ms": 3000,
                             "playbacks_at_start": 100, "cta_clicks": 8},),
            ad_limits=({"limit_id": "ad-limit-visual", "scope_id": "scope_1", "ad_id": "ad_1",
                        "effective_on": "2026-01-01", "reported_on": "2026-01-01",
                        "reason": "The video must show a working pickup-time choice."},),
        )
        self.assertEqual(CreativeAnalyzer().analyze(evidence), ())

    def test_reserved_proposition_must_not_be_assumed_from_segment_counts(self):
        evidence = SimpleNamespace(
            ads=({"ad_id": "ad_1", "media_path": "media/x.mp4"},),
            deliveries=({"delivery_id": "delivery_1", "scope_id": "scope_1", "ad_id": "ad_1"},),
            video_segments=({"segment_report_id": "segment_1", "delivery_id": "delivery_1",
                             "segment_start_ms": 0, "segment_end_ms": 3000,
                             "playbacks_at_start": 100, "cta_clicks": 8},),
            ad_limits=({"limit_id": "ad-limit-reserved", "scope_id": "scope_1", "ad_id": "ad_1",
                        "effective_on": "2026-01-01", "reported_on": "2026-01-01",
                        "reason": "Reserve only the creative with the Same phones proposition visible."},),
        )
        self.assertEqual(CreativeAnalyzer().analyze(evidence), ())

    def test_case_570_returns_no_media_edit_and_cites_cutoff_valid_clearance(self):
        loader = DatasetLoader("dataset")
        request = next(r for r in loader.load_marketing_requests() if r.case_id == "case_570")
        engine = DecisionEngine(
            loader=loader,
            retriever=EvidenceRetriever(loader),
            temporal_filter=TemporalFilter(),
            interpreter=CaseInterpreter(),
            metric_validator=MetricValidator(),
            constraint_compiler=ConstraintCompiler(),
            optimizer=AllocationOptimizer(),
        )
        decision = engine.evaluate(request)
        cited = {item["source_id"] for item in decision.evidence_refs}
        self.assertEqual(decision.creative_recommendations, ())
        self.assertIn("ad-limit_635", cited)
        self.assertNotIn("ad-limit_636", cited)


if __name__ == "__main__":
    unittest.main()
