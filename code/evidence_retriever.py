"""Retrieve exact-scope evidence for a single marketing request."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from code.data_loader import DatasetLoader


class EvidenceError(ValueError):
    """Raised when exact evidence retrieval is ambiguous or incomplete."""


@dataclass(frozen=True)
class EvidenceBundle:
    case_id: str
    campaign_id: str
    campaign_brief: str
    scopes: tuple[dict[str, Any], ...]
    ads: tuple[dict[str, Any], ...]
    deliveries: tuple[dict[str, Any], ...]
    outcomes: tuple[dict[str, Any], ...]
    secondary: tuple[dict[str, Any], ...]
    ad_limits: tuple[dict[str, Any], ...]
    ab_tests: tuple[dict[str, Any], ...]
    video_segments: tuple[dict[str, Any], ...]


class EvidenceRetriever:
    """Join challenge evidence by exact case, campaign, scope, and delivery keys."""

    def __init__(self, loader: DatasetLoader) -> None:
        self.loader = loader
        self._cache: dict[tuple[str, str], EvidenceBundle] = {}

    def retrieve(self, case_id: str, campaign_id: str) -> EvidenceBundle:
        cache_key = (case_id, campaign_id)
        if cache_key in self._cache:
            return self._cache[cache_key]

        scopes = self._filter_exact(
            self.loader.load_table("case_scopes.sqlite", "case_scopes"),
            "case_id",
            case_id,
        )
        ads = self._filter_exact(
            self.loader.load_table("ads.sqlite", "ads"),
            "campaign_id",
            campaign_id,
        )
        if not scopes:
            raise EvidenceError(f"No scopes found for case {case_id}")
        if not ads:
            raise EvidenceError(f"No ads found for campaign {campaign_id}")

        scope_ids = self._unique_ids(scopes, "scope_id", "case scope")
        ad_ids = self._unique_ids(ads, "ad_id", "campaign ad")

        deliveries = tuple(
            dict(row)
            for row in self.loader.load_table(
                "delivery_report.sqlite", "delivery_report"
            )
            if row["scope_id"] in scope_ids and row["ad_id"] in ad_ids
        )
        delivery_ids = self._unique_ids(deliveries, "delivery_id", "delivery")

        outcomes = self._filter_by_values(
            self.loader.load_table("outcome_reports.sqlite", "outcome_reports"),
            "delivery_id",
            delivery_ids,
        )
        self._unique_ids(outcomes, "report_id", "outcome report")
        secondary = self._filter_by_values(
            self.loader.load_table("secondary_reports.sqlite", "secondary_reports"),
            "delivery_id",
            delivery_ids,
        )
        self._unique_ids(secondary, "report_id", "secondary report")
        ad_limits = tuple(
            row
            for row in self.loader.load_table("ad_limits.sqlite", "ad_limits")
            if row["scope_id"] in scope_ids and row["ad_id"] in ad_ids
        )
        self._unique_ids(ad_limits, "limit_id", "ad limit")
        ab_tests = self._filter_by_values(
            self.loader.load_table("ab_tests.sqlite", "ab_tests"),
            "delivery_id",
            delivery_ids,
        )
        self._unique_composite(
            ab_tests,
            ("comparison_id", "arm_id", "delivery_id"),
            "A/B test assignment",
        )
        video_segments = self._filter_by_values(
            self.loader.load_table(
                "video_segment_metrics.sqlite", "video_segment_metrics"
            ),
            "delivery_id",
            delivery_ids,
        )
        self._unique_ids(
            video_segments, "segment_report_id", "video segment report"
        )

        bundle = EvidenceBundle(
            case_id=case_id,
            campaign_id=campaign_id,
            campaign_brief=self.loader.load_campaign_brief(campaign_id),
            scopes=scopes,
            ads=ads,
            deliveries=deliveries,
            outcomes=outcomes,
            secondary=secondary,
            ad_limits=ad_limits,
            ab_tests=ab_tests,
            video_segments=video_segments,
        )
        self._cache[cache_key] = bundle
        return bundle

    @staticmethod
    def _filter_exact(
        rows: Sequence[Mapping[str, Any]], key: str, value: str
    ) -> tuple[dict[str, Any], ...]:
        return tuple(dict(row) for row in rows if row[key] == value)

    @staticmethod
    def _filter_by_values(
        rows: Sequence[Mapping[str, Any]], key: str, values: set[str]
    ) -> tuple[dict[str, Any], ...]:
        return tuple(dict(row) for row in rows if row[key] in values)

    @staticmethod
    def _unique_ids(
        rows: Sequence[Mapping[str, Any]], key: str, label: str
    ) -> set[str]:
        ids = [row[key] for row in rows]
        if len(ids) != len(set(ids)):
            duplicates = sorted(value for value in set(ids) if ids.count(value) > 1)
            raise EvidenceError(f"Duplicate {label} IDs: {duplicates}")
        return set(ids)

    @staticmethod
    def _unique_composite(
        rows: Sequence[Mapping[str, Any]],
        keys: tuple[str, ...],
        label: str,
    ) -> None:
        values = [tuple(row[key] for key in keys) for row in rows]
        if len(values) != len(set(values)):
            duplicates = sorted(
                value for value in set(values) if values.count(value) > 1
            )
            raise EvidenceError(f"Duplicate {label} keys: {duplicates}")
