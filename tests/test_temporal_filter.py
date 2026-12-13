from __future__ import annotations

import unittest
from datetime import date

from code.evidence_retriever import EvidenceBundle
from code.temporal_filter import EvidenceStatus, TemporalFilter


def _bundle(
    *,
    deliveries: tuple[dict, ...] = (),
    outcomes: tuple[dict, ...] = (),
    secondary: tuple[dict, ...] = (),
    ad_limits: tuple[dict, ...] = (),
    ab_tests: tuple[dict, ...] = (),
    video_segments: tuple[dict, ...] = (),
) -> EvidenceBundle:
    return EvidenceBundle(
        case_id="case_01",
        campaign_id="campaign_01",
        campaign_brief="brief",
        scopes=(),
        ads=(),
        deliveries=deliveries,
        outcomes=outcomes,
        secondary=secondary,
        ad_limits=ad_limits,
        ab_tests=ab_tests,
        video_segments=video_segments,
    )


class TemporalFilterTests(unittest.TestCase):
    def test_filters_post_cutoff_records_and_preserves_exclusions(self) -> None:
        evidence = _bundle(
            deliveries=(
                {"delivery_id": "delivery_01", "delivery_date": "2026-01-01"},
                {"delivery_id": "delivery_02", "delivery_date": "2026-01-03"},
            ),
            ab_tests=(
                {"comparison_id": "comparison_01", "reported_on": "2026-01-02"},
                {"comparison_id": "comparison_02", "reported_on": "2026-01-03"},
            ),
        )

        filtered = TemporalFilter().filter(evidence, date(2026, 1, 2))

        self.assertEqual(
            [row["delivery_id"] for row in filtered.deliveries], ["delivery_01"]
        )
        self.assertEqual(
            [row["delivery_id"] for row in filtered.excluded_deliveries],
            ["delivery_02"],
        )
        self.assertEqual(
            [row["comparison_id"] for row in filtered.ab_tests],
            ["comparison_01"],
        )

    def test_marks_pending_and_partial_window_reports(self) -> None:
        evidence = _bundle(
            outcomes=(
                {
                    "report_id": "outcome_01",
                    "reported_on": "2026-01-02",
                    "settles_on": "2026-01-03",
                    "measurement_definition": None,
                },
                {
                    "report_id": "outcome_02",
                    "reported_on": "2026-01-02",
                    "settles_on": None,
                    "measurement_definition": "Final day is a partial export.",
                },
            ),
            secondary=(
                {
                    "report_id": "secondary_01",
                    "reported_on": "2026-01-02",
                    "settles_on": "2026-01-02",
                },
            ),
        )

        filtered = TemporalFilter().filter(evidence, date(2026, 1, 2))

        self.assertEqual(
            [record.status for record in filtered.outcomes],
            [EvidenceStatus.PENDING, EvidenceStatus.PARTIAL_WINDOW],
        )
        self.assertEqual(
            filtered.secondary[0].status, EvidenceStatus.CONFIRMED
        )

    def test_incomplete_port_exclusion_is_confirmed(self) -> None:
        evidence = _bundle(
            outcomes=(
                {
                    "report_id": "outcome-report_1682",
                    "delivery_id": "delivery_837",
                    "event": "four_distinct_lines_active_and_ports_complete",
                    "count": 48,
                    "reported_on": "2026-02-23",
                    "settles_on": None,
                    "measurement_definition": (
                        "Signed review replacing the cumulative snapshot. "
                        "Exclusions include duplicate line event, incomplete port, "
                        "or fewer than four distinct active lines."
                    ),
                },
            )
        )

        filtered = TemporalFilter().filter(evidence, date(2026, 2, 23))

        self.assertEqual(
            filtered.outcomes[0].status, EvidenceStatus.CONFIRMED
        )

    def test_incomplete_export_is_partial_window(self) -> None:
        evidence = _bundle(
            outcomes=(
                {
                    "report_id": "outcome_01",
                    "reported_on": "2026-01-02",
                    "settles_on": None,
                    "measurement_definition": (
                        "The final day is incomplete for this export."
                    ),
                },
            )
        )

        filtered = TemporalFilter().filter(evidence, date(2026, 1, 2))

        self.assertEqual(
            filtered.outcomes[0].status, EvidenceStatus.PARTIAL_WINDOW
        )

    def test_excludes_post_cutoff_reports_and_ad_limits(self) -> None:
        evidence = _bundle(
            outcomes=(
                {
                    "report_id": "outcome_01",
                    "reported_on": "2026-01-03",
                    "settles_on": None,
                    "measurement_definition": None,
                },
            ),
            ad_limits=(
                {
                    "limit_id": "limit_01",
                    "effective_on": "2026-01-01",
                    "reported_on": "2026-01-03",
                },
            ),
        )

        filtered = TemporalFilter().filter(evidence, date(2026, 1, 2))

        self.assertEqual(filtered.outcomes, ())
        self.assertEqual(
            [row["report_id"] for row in filtered.excluded_outcomes],
            ["outcome_01"],
        )
        self.assertEqual(filtered.ad_limits, ())
        self.assertEqual(
            [row["limit_id"] for row in filtered.excluded_ad_limits],
            ["limit_01"],
        )

    def test_preserves_explicit_unavailable_and_projected_statuses(self) -> None:
        evidence = _bundle(
            outcomes=(
                {
                    "report_id": "outcome_01",
                    "reported_on": "2026-01-02",
                    "settles_on": None,
                    "measurement_definition": None,
                    "status": "projected",
                },
                {
                    "report_id": "outcome_02",
                    "reported_on": "2026-01-02",
                    "settles_on": None,
                    "measurement_definition": None,
                    "status": "unavailable",
                },
            )
        )

        filtered = TemporalFilter().filter(evidence, date(2026, 1, 2))

        self.assertEqual(
            [record.status for record in filtered.outcomes],
            [EvidenceStatus.PROJECTED, EvidenceStatus.UNAVAILABLE],
        )


if __name__ == "__main__":
    unittest.main()
