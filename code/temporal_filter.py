"""Apply evidence cutoff and temporal validity rules."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Any, Mapping, Sequence

from code.evidence_retriever import EvidenceBundle


class EvidenceStatus(str, Enum):
    CONFIRMED = "confirmed"
    PENDING = "pending"
    PARTIAL_WINDOW = "partial_window"
    UNAVAILABLE = "unavailable"
    PROJECTED = "projected"


@dataclass(frozen=True)
class TemporalRecord:
    row: dict[str, Any]
    status: EvidenceStatus


@dataclass(frozen=True)
class TemporalEvidence:
    cutoff: date
    scopes: tuple[dict[str, Any], ...]
    ads: tuple[dict[str, Any], ...]
    deliveries: tuple[dict[str, Any], ...]
    outcomes: tuple[TemporalRecord, ...]
    secondary: tuple[TemporalRecord, ...]
    ad_limits: tuple[dict[str, Any], ...]
    ab_tests: tuple[dict[str, Any], ...]
    video_segments: tuple[dict[str, Any], ...]
    excluded_deliveries: tuple[dict[str, Any], ...]
    excluded_outcomes: tuple[dict[str, Any], ...]
    excluded_secondary: tuple[dict[str, Any], ...]
    excluded_ad_limits: tuple[dict[str, Any], ...]
    excluded_ab_tests: tuple[dict[str, Any], ...]
    excluded_video_segments: tuple[dict[str, Any], ...]


class TemporalFilter:
    """Keep only evidence valid at the request cutoff."""

    def filter(self, evidence: EvidenceBundle, cutoff: date) -> TemporalEvidence:
        deliveries, excluded_deliveries = self._filter_date(
            evidence.deliveries, "delivery_date", cutoff
        )
        outcomes, excluded_outcomes = self._filter_reports(
            evidence.outcomes, cutoff
        )
        secondary, excluded_secondary = self._filter_reports(
            evidence.secondary, cutoff
        )
        ad_limits, excluded_ad_limits = self._filter_ad_limits(
            evidence.ad_limits, cutoff
        )
        ab_tests, excluded_ab_tests = self._filter_date(
            evidence.ab_tests, "reported_on", cutoff
        )
        video_segments, excluded_video_segments = self._filter_date(
            evidence.video_segments, "reported_on", cutoff
        )

        return TemporalEvidence(
            cutoff=cutoff,
            scopes=evidence.scopes,
            ads=evidence.ads,
            deliveries=deliveries,
            outcomes=outcomes,
            secondary=secondary,
            ad_limits=ad_limits,
            ab_tests=ab_tests,
            video_segments=video_segments,
            excluded_deliveries=excluded_deliveries,
            excluded_outcomes=excluded_outcomes,
            excluded_secondary=excluded_secondary,
            excluded_ad_limits=excluded_ad_limits,
            excluded_ab_tests=excluded_ab_tests,
            excluded_video_segments=excluded_video_segments,
        )

    @staticmethod
    def _filter_date(
        rows: Sequence[Mapping[str, Any]], field: str, cutoff: date
    ) -> tuple[tuple[dict[str, Any], ...], tuple[dict[str, Any], ...]]:
        available: list[dict[str, Any]] = []
        excluded: list[dict[str, Any]] = []
        for row in rows:
            value = date.fromisoformat(row[field])
            (available if value <= cutoff else excluded).append(dict(row))
        return tuple(available), tuple(excluded)

    @classmethod
    def _filter_reports(
        cls,
        rows: Sequence[Mapping[str, Any]],
        cutoff: date,
    ) -> tuple[tuple[TemporalRecord, ...], tuple[dict[str, Any], ...]]:
        available: list[TemporalRecord] = []
        excluded: list[dict[str, Any]] = []
        for row in rows:
            reported_on = date.fromisoformat(row["reported_on"])
            if reported_on > cutoff:
                excluded.append(dict(row))
                continue
            available.append(
                TemporalRecord(row=dict(row), status=cls._report_status(row, cutoff))
            )
        return tuple(available), tuple(excluded)

    @staticmethod
    def _report_status(row: Mapping[str, Any], cutoff: date) -> EvidenceStatus:
        explicit_status = str(row.get("status") or "").lower()
        if explicit_status in {status.value for status in EvidenceStatus}:
            return EvidenceStatus(explicit_status)

        definition = str(row.get("measurement_definition") or "").lower()
        partial_window_markers = (
            "partial export",
            "partial window",
            "partial measurement",
            "final day is incomplete",
            "incomplete export",
            "incomplete window",
        )
        if any(marker in definition for marker in partial_window_markers):
            return EvidenceStatus.PARTIAL_WINDOW

        settles_on = row.get("settles_on")
        if settles_on is not None and date.fromisoformat(settles_on) > cutoff:
            return EvidenceStatus.PENDING
        return EvidenceStatus.CONFIRMED

    @staticmethod
    def _filter_ad_limits(
        rows: Sequence[Mapping[str, Any]], cutoff: date
    ) -> tuple[tuple[dict[str, Any], ...], tuple[dict[str, Any], ...]]:
        available: list[dict[str, Any]] = []
        excluded: list[dict[str, Any]] = []
        for row in rows:
            effective_on = date.fromisoformat(row["effective_on"])
            reported_on = date.fromisoformat(row["reported_on"])
            if effective_on <= cutoff and reported_on <= cutoff:
                available.append(dict(row))
            else:
                excluded.append(dict(row))
        return tuple(available), tuple(excluded)
