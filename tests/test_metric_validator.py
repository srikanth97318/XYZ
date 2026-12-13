from __future__ import annotations

import unittest
from datetime import date
from decimal import Decimal

from code.data_loader import MarketingRequest
from code.metric_validator import MetricStatus, MetricValidationError, MetricValidator
from code.temporal_filter import EvidenceStatus, TemporalEvidence, TemporalRecord


def _request(
    *,
    objective: str = "cost_per_outcome",
    outcome_value_usd: Decimal | None = None,
    secondary_operator: str = "<=",
    secondary_limit_pct: Decimal = Decimal("10"),
) -> MarketingRequest:
    return MarketingRequest(
        case_id="case_01",
        campaign_id="campaign_01",
        question="question",
        as_of=date(2026, 1, 2),
        decision_deadline=date(2026, 1, 3),
        budget_usd=Decimal("100"),
        objective=objective,
        success_event="success",
        outcome_value_usd=outcome_value_usd,
        incentive_cost_usd=None,
        secondary_metric="secondary",
        secondary_operator=secondary_operator,
        secondary_limit_pct=secondary_limit_pct,
    )


def _evidence(
    *,
    outcomes: tuple[TemporalRecord, ...] = (),
    secondary: tuple[TemporalRecord, ...] = (),
    deliveries: tuple[dict, ...] | None = None,
) -> TemporalEvidence:
    return TemporalEvidence(
        cutoff=date(2026, 1, 2),
        scopes=({"scope_id": "scope_01"},),
        ads=({"ad_id": "ad_01"},),
        deliveries=deliveries or (
            {
                "delivery_id": "delivery_01",
                "scope_id": "scope_01",
                "ad_id": "ad_01",
                "spend_usd": 100,
            },
        ),
        outcomes=outcomes,
        secondary=secondary,
        ad_limits=(),
        ab_tests=(),
        video_segments=(),
        excluded_deliveries=(),
        excluded_outcomes=(),
        excluded_secondary=(),
        excluded_ad_limits=(),
        excluded_ab_tests=(),
        excluded_video_segments=(),
    )


def _record(
    *,
    status: EvidenceStatus,
    count: int | None = 10,
    numerator: int | None = None,
    denominator: int | None = None,
) -> TemporalRecord:
    return TemporalRecord(
        row={
            "delivery_id": "delivery_01",
            "event": "success",
            "metric": "secondary",
            "count": count,
            "numerator": numerator,
            "denominator": denominator,
            "reported_on": "2026-01-02",
        },
        status=status,
    )


class MetricValidatorTests(unittest.TestCase):
    def test_cost_per_outcome_and_secondary_limit_pass(self) -> None:
        result = MetricValidator().validate(
            _request(),
            _evidence(
                outcomes=(_record(status=EvidenceStatus.CONFIRMED, count=10),),
                secondary=(
                    _record(
                        status=EvidenceStatus.CONFIRMED,
                        numerator=1,
                        denominator=10,
                    ),
                ),
            ),
        )

        record = result.records[0]
        self.assertEqual(record.primary.value, Decimal("10.00"))
        self.assertEqual(record.primary.status, MetricStatus.CONFIRMED)
        self.assertEqual(record.secondary.value, Decimal("10.00"))
        self.assertTrue(record.secondary.meets_limit)

    def test_tie_rounding_matches_published_worked_plans(self) -> None:
        evidence = _evidence(
            deliveries=(
                {
                    "delivery_id": "delivery_01",
                    "scope_id": "scope_01",
                    "ad_id": "ad_01",
                    "spend_usd": 2.425,
                },
            ),
            outcomes=(
                _record(status=EvidenceStatus.CONFIRMED, count=1),
            ),
        )

        record = MetricValidator().validate(_request(), evidence).records[0]

        self.assertEqual(record.primary.value, Decimal("2.42"))

    def test_pending_secondary_preserves_null_and_unknown_limit(self) -> None:
        result = MetricValidator().validate(
            _request(),
            _evidence(
                outcomes=(_record(status=EvidenceStatus.CONFIRMED, count=10),),
                secondary=(
                    _record(
                        status=EvidenceStatus.PENDING,
                        numerator=None,
                        denominator=10,
                    ),
                ),
            ),
        )

        secondary = result.records[0].secondary
        self.assertIsNone(secondary.value)
        self.assertEqual(secondary.status, MetricStatus.PENDING)
        self.assertIsNone(secondary.meets_limit)

    def test_zero_count_is_unavailable_for_cost_per_outcome(self) -> None:
        result = MetricValidator().validate(
            _request(),
            _evidence(
                outcomes=(_record(status=EvidenceStatus.CONFIRMED, count=0),),
            ),
        )

        primary = result.records[0].primary
        self.assertIsNone(primary.value)
        self.assertEqual(primary.status, MetricStatus.UNAVAILABLE)

    def test_zero_denominator_is_unavailable_for_secondary(self) -> None:
        result = MetricValidator().validate(
            _request(),
            _evidence(
                outcomes=(_record(status=EvidenceStatus.CONFIRMED, count=10),),
                secondary=(
                    _record(
                        status=EvidenceStatus.CONFIRMED,
                        numerator=0,
                        denominator=0,
                    ),
                ),
            ),
        )

        secondary = result.records[0].secondary
        self.assertIsNone(secondary.value)
        self.assertEqual(secondary.status, MetricStatus.UNAVAILABLE)

    def test_partial_window_status_is_preserved(self) -> None:
        result = MetricValidator().validate(
            _request(),
            _evidence(
                outcomes=(
                    _record(status=EvidenceStatus.PARTIAL_WINDOW, count=10),
                ),
                secondary=(
                    _record(
                        status=EvidenceStatus.PARTIAL_WINDOW,
                        numerator=1,
                        denominator=10,
                    ),
                ),
            ),
        )

        record = result.records[0]
        self.assertEqual(record.primary.status, MetricStatus.PARTIAL_WINDOW)
        self.assertEqual(record.secondary.status, MetricStatus.PARTIAL_WINDOW)

    def test_net_value_uses_outcome_value_and_spend(self) -> None:
        result = MetricValidator().validate(
            _request(
                objective="net_value",
                outcome_value_usd=Decimal("26"),
            ),
            _evidence(
                outcomes=(_record(status=EvidenceStatus.CONFIRMED, count=19),),
            ),
        )

        self.assertEqual(result.records[0].primary.value, Decimal("394.00"))

    def test_max_confirmed_outcomes_preserves_measured_zero(self) -> None:
        result = MetricValidator().validate(
            _request(objective="max_confirmed_outcomes"),
            _evidence(
                outcomes=(_record(status=EvidenceStatus.CONFIRMED, count=0),),
            ),
        )

        primary = result.records[0].primary
        self.assertEqual(primary.value, 0)
        self.assertEqual(primary.status, MetricStatus.CONFIRMED)

    def test_projected_status_is_distinct(self) -> None:
        result = MetricValidator().validate(
            _request(),
            _evidence(
                outcomes=(_record(status=EvidenceStatus.PROJECTED, count=10),),
            ),
        )

        primary = result.records[0].primary
        self.assertEqual(primary.value, Decimal("10.00"))
        self.assertEqual(primary.status, MetricStatus.PROJECTED)

    def test_unsupported_objective_is_rejected(self) -> None:
        with self.assertRaises(MetricValidationError):
            MetricValidator().validate(
                _request(objective="unknown"),
                _evidence(),
            )

    def test_latest_outcome_snapshot_replaces_cumulative_snapshot(self) -> None:
        result = MetricValidator().validate(
            _request(),
            _evidence(
                outcomes=(
                    TemporalRecord(
                        row={
                            "report_id": "outcome_01",
                            "delivery_id": "delivery_01",
                            "event": "success",
                            "count": 140,
                            "reported_on": "2026-01-01",
                        },
                        status=EvidenceStatus.CONFIRMED,
                    ),
                    TemporalRecord(
                        row={
                            "report_id": "outcome_02",
                            "delivery_id": "delivery_01",
                            "event": "success",
                            "count": 70,
                            "reported_on": "2026-01-02",
                        },
                        status=EvidenceStatus.CONFIRMED,
                    ),
                ),
            ),
        )

        record = result.records[0]
        self.assertEqual(record.qualifying_outcomes, 70)
        self.assertEqual(record.primary.value, Decimal("1.43"))

    def test_latest_confirmed_secondary_replaces_older_pending_snapshot(self) -> None:
        result = MetricValidator().validate(
            _request(),
            _evidence(
                outcomes=(
                    _record(status=EvidenceStatus.CONFIRMED, count=10),
                ),
                secondary=(
                    TemporalRecord(
                        row={
                            "report_id": "secondary_01",
                            "delivery_id": "delivery_01",
                            "metric": "secondary",
                            "numerator": None,
                            "denominator": 28,
                            "reported_on": "2026-01-01",
                        },
                        status=EvidenceStatus.PENDING,
                    ),
                    TemporalRecord(
                        row={
                            "report_id": "secondary_02",
                            "delivery_id": "delivery_01",
                            "metric": "secondary",
                            "numerator": 0,
                            "denominator": 28,
                            "reported_on": "2026-01-02",
                        },
                        status=EvidenceStatus.CONFIRMED,
                    ),
                ),
            ),
        )

        secondary = result.records[0].secondary
        self.assertEqual(secondary.status, MetricStatus.CONFIRMED)
        self.assertEqual(secondary.value, Decimal("0.00"))
        self.assertTrue(secondary.meets_limit)

    def test_latest_secondary_snapshot_replaces_old_confirmed_snapshot(self) -> None:
        result = MetricValidator().validate(
            _request(),
            _evidence(
                outcomes=(
                    _record(status=EvidenceStatus.CONFIRMED, count=10),
                ),
                secondary=(
                    TemporalRecord(
                        row={
                            "report_id": "secondary_01",
                            "delivery_id": "delivery_01",
                            "metric": "secondary",
                            "numerator": 107,
                            "denominator": 120,
                            "reported_on": "2026-01-01",
                        },
                        status=EvidenceStatus.CONFIRMED,
                    ),
                    TemporalRecord(
                        row={
                            "report_id": "secondary_02",
                            "delivery_id": "delivery_01",
                            "metric": "secondary",
                            "numerator": 98,
                            "denominator": 120,
                            "reported_on": "2026-01-02",
                        },
                        status=EvidenceStatus.CONFIRMED,
                    ),
                ),
            ),
        )

        secondary = result.records[0].secondary
        self.assertEqual(secondary.value, Decimal("81.67"))

    def test_conflicting_same_date_snapshots_are_rejected(self) -> None:
        with self.assertRaises(MetricValidationError):
            MetricValidator().validate(
                _request(),
                _evidence(
                    outcomes=(
                        TemporalRecord(
                            row={
                                "report_id": "outcome_01",
                                "delivery_id": "delivery_01",
                                "event": "success",
                                "count": 10,
                                "reported_on": "2026-01-02",
                            },
                            status=EvidenceStatus.CONFIRMED,
                        ),
                        TemporalRecord(
                            row={
                                "report_id": "outcome_02",
                                "delivery_id": "delivery_01",
                                "event": "success",
                                "count": 20,
                                "reported_on": "2026-01-02",
                            },
                            status=EvidenceStatus.CONFIRMED,
                        ),
                    ),
                ),
            )

    def test_negative_outcome_count_is_rejected(self) -> None:
        with self.assertRaises(MetricValidationError):
            MetricValidator().validate(
                _request(),
                _evidence(
                    outcomes=(
                        _record(status=EvidenceStatus.CONFIRMED, count=-1),
                    ),
                ),
            )

    def test_negative_spend_is_rejected(self) -> None:
        with self.assertRaises(MetricValidationError):
            MetricValidator().validate(
                _request(),
                _evidence(
                    deliveries=(
                        {
                            "delivery_id": "delivery_01",
                            "scope_id": "scope_01",
                            "ad_id": "ad_01",
                            "spend_usd": -1,
                        },
                    ),
                    outcomes=(
                        _record(status=EvidenceStatus.CONFIRMED, count=10),
                    ),
                ),
            )

    def test_secondary_numerator_cannot_exceed_denominator(self) -> None:
        with self.assertRaises(MetricValidationError):
            MetricValidator().validate(
                _request(),
                _evidence(
                    outcomes=(
                        _record(status=EvidenceStatus.CONFIRMED, count=10),
                    ),
                    secondary=(
                        _record(
                            status=EvidenceStatus.CONFIRMED,
                            numerator=11,
                            denominator=10,
                        ),
                    ),
                ),
            )


if __name__ == "__main__":
    unittest.main()
