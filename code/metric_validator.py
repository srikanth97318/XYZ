"""Validate and calculate primary and secondary metrics."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from enum import Enum
from typing import Any, Mapping, Sequence

from code.data_loader import MarketingRequest
from code.temporal_filter import EvidenceStatus, TemporalEvidence, TemporalRecord


TWO_DECIMAL_PLACES = Decimal("0.01")
SUPPORTED_OBJECTIVES = {
    "cost_per_outcome",
    "max_confirmed_outcomes",
    "net_value",
}
SUPPORTED_OPERATORS = {"<=", ">=", "<", ">", "==", "="}


class MetricValidationError(ValueError):
    """Raised when metric definitions cannot be validated."""


class MetricStatus(str, Enum):
    CONFIRMED = "confirmed"
    PENDING = "pending"
    UNAVAILABLE = "unavailable"
    PARTIAL_WINDOW = "partial_window"
    PROJECTED = "projected"


@dataclass(frozen=True)
class MetricValue:
    name: str
    value: Decimal | int | None
    unit: str
    status: MetricStatus
    operator: str | None = None
    limit: Decimal | None = None
    meets_limit: bool | None = None


@dataclass(frozen=True)
class MetricRecord:
    ad_variant_id: str
    scope_id: str
    spend_usd: Decimal | None
    qualifying_outcomes: int | None
    primary: MetricValue
    secondary: MetricValue


@dataclass(frozen=True)
class MetricValidationResult:
    records: tuple[MetricRecord, ...]


class MetricValidator:
    """Calculate metrics only from exact-scope, cutoff-valid evidence."""

    def validate(
        self,
        request: MarketingRequest,
        evidence: TemporalEvidence,
    ) -> MetricValidationResult:
        if request.objective not in SUPPORTED_OBJECTIVES:
            raise MetricValidationError(
                f"Unsupported objective: {request.objective}"
            )
        if request.secondary_operator not in SUPPORTED_OPERATORS:
            raise MetricValidationError(
                f"Unsupported secondary operator: {request.secondary_operator}"
            )

        scope_ids = {row["scope_id"] for row in evidence.scopes}
        ad_ids = {row["ad_id"] for row in evidence.ads}
        pairs = {
            (row["scope_id"], row["ad_id"])
            for row in evidence.deliveries
            if row["scope_id"] in scope_ids and row["ad_id"] in ad_ids
        }

        records = tuple(
            self._validate_pair(request, evidence, scope_id, ad_id)
            for scope_id, ad_id in sorted(pairs)
        )
        return MetricValidationResult(records=records)

    def _validate_pair(
        self,
        request: MarketingRequest,
        evidence: TemporalEvidence,
        scope_id: str,
        ad_id: str,
    ) -> MetricRecord:
        deliveries = tuple(
            row
            for row in evidence.deliveries
            if row["scope_id"] == scope_id and row["ad_id"] == ad_id
        )
        delivery_ids = {row["delivery_id"] for row in deliveries}
        spend_usd = self._sum_spend(deliveries)

        outcome_records = self._latest_snapshots(
            record
            for record in evidence.outcomes
            if record.row["delivery_id"] in delivery_ids
            and record.row["event"] == request.success_event
        )
        secondary_records = self._latest_snapshots(
            record
            for record in evidence.secondary
            if record.row["delivery_id"] in delivery_ids
            and record.row["metric"] == request.secondary_metric
        )

        primary = self._validate_primary(
            request=request,
            outcome_records=outcome_records,
            spend_usd=spend_usd,
        )
        secondary = self._validate_secondary(
            request=request,
            records=secondary_records,
        )
        return MetricRecord(
            ad_variant_id=ad_id,
            scope_id=scope_id,
            spend_usd=spend_usd,
            qualifying_outcomes=primary.qualifying_outcomes,
            primary=primary.metric,
            secondary=secondary,
        )

    def _validate_primary(
        self,
        request: MarketingRequest,
        outcome_records: Sequence[TemporalRecord],
        spend_usd: Decimal | None,
    ) -> "_PrimaryValidation":
        if not outcome_records:
            return _PrimaryValidation(
                qualifying_outcomes=None,
                metric=MetricValue(
                    name=request.objective,
                    value=None,
                    unit=self._primary_unit(request.objective),
                    status=MetricStatus.UNAVAILABLE,
                ),
            )

        status = self._aggregate_status(outcome_records)
        if status in {
            MetricStatus.PENDING,
            MetricStatus.UNAVAILABLE,
            MetricStatus.PROJECTED,
        }:
            if status == MetricStatus.PROJECTED:
                count = self._sum_counts(outcome_records)
                value = self._calculate_primary(
                    request=request,
                    count=count,
                    spend_usd=spend_usd,
                )
                return _PrimaryValidation(
                    qualifying_outcomes=count,
                    metric=MetricValue(
                        name=request.objective,
                        value=value,
                        unit=self._primary_unit(request.objective),
                        status=MetricStatus.PROJECTED,
                    ),
                )
            return _PrimaryValidation(
                qualifying_outcomes=None,
                metric=MetricValue(
                    name=request.objective,
                    value=None,
                    unit=self._primary_unit(request.objective),
                    status=status,
                ),
            )

        count = self._sum_counts(outcome_records)
        if count is None:
            return _PrimaryValidation(
                qualifying_outcomes=None,
                metric=MetricValue(
                    name=request.objective,
                    value=None,
                    unit=self._primary_unit(request.objective),
                    status=MetricStatus.UNAVAILABLE,
                ),
            )

        value = self._calculate_primary(
            request=request,
            count=count,
            spend_usd=spend_usd,
        )
        if value is None:
            return _PrimaryValidation(
                qualifying_outcomes=count,
                metric=MetricValue(
                    name=request.objective,
                    value=None,
                    unit=self._primary_unit(request.objective),
                    status=MetricStatus.UNAVAILABLE,
                ),
            )
        return _PrimaryValidation(
            qualifying_outcomes=count,
            metric=MetricValue(
                name=request.objective,
                value=value,
                unit=self._primary_unit(request.objective),
                status=status,
            ),
        )

    def _validate_secondary(
        self,
        request: MarketingRequest,
        records: Sequence[TemporalRecord],
    ) -> MetricValue:
        if not records:
            return MetricValue(
                name=request.secondary_metric,
                value=None,
                unit="percent",
                status=MetricStatus.UNAVAILABLE,
                operator=request.secondary_operator,
                limit=request.secondary_limit_pct,
                meets_limit=None,
            )

        status = self._aggregate_status(records)
        if status in {
            MetricStatus.PENDING,
            MetricStatus.UNAVAILABLE,
            MetricStatus.PROJECTED,
        }:
            if status == MetricStatus.PROJECTED:
                value = self._calculate_secondary(records)
                if value is not None:
                    return MetricValue(
                        name=request.secondary_metric,
                        value=value,
                        unit="percent",
                        status=MetricStatus.PROJECTED,
                        operator=request.secondary_operator,
                        limit=request.secondary_limit_pct,
                        meets_limit=self._meets_limit(
                            value, request.secondary_operator, request.secondary_limit_pct
                        ),
                    )
            return MetricValue(
                name=request.secondary_metric,
                value=None,
                unit="percent",
                status=status,
                operator=request.secondary_operator,
                limit=request.secondary_limit_pct,
                meets_limit=None,
            )

        value = self._calculate_secondary(records)
        if value is None:
            return MetricValue(
                name=request.secondary_metric,
                value=None,
                unit="percent",
                status=MetricStatus.UNAVAILABLE,
                operator=request.secondary_operator,
                limit=request.secondary_limit_pct,
                meets_limit=None,
            )
        return MetricValue(
            name=request.secondary_metric,
            value=value,
            unit="percent",
            status=status,
            operator=request.secondary_operator,
            limit=request.secondary_limit_pct,
            meets_limit=self._meets_limit(
                value, request.secondary_operator, request.secondary_limit_pct
            ),
        )

    @staticmethod
    def _aggregate_status(records: Sequence[TemporalRecord]) -> MetricStatus:
        statuses = {record.status for record in records}
        if EvidenceStatus.UNAVAILABLE in statuses:
            return MetricStatus.UNAVAILABLE
        if EvidenceStatus.PROJECTED in statuses:
            return MetricStatus.PROJECTED
        if EvidenceStatus.PARTIAL_WINDOW in statuses:
            return MetricStatus.PARTIAL_WINDOW
        if EvidenceStatus.PENDING in statuses:
            return MetricStatus.PENDING
        return MetricStatus.CONFIRMED

    @staticmethod
    def _latest_snapshots(
        records: Sequence[TemporalRecord],
    ) -> tuple[TemporalRecord, ...]:
        grouped: dict[tuple[str, str], list[TemporalRecord]] = {}
        for record in records:
            key = (
                str(record.row["delivery_id"]),
                str(record.row.get("event") or record.row.get("metric")),
            )
            grouped.setdefault(key, []).append(record)

        latest: list[TemporalRecord] = []
        for snapshots in grouped.values():
            reported_dates = {
                str(record.row["reported_on"]) for record in snapshots
            }
            latest_date = max(reported_dates)
            latest_snapshots = tuple(
                record
                for record in snapshots
                if str(record.row["reported_on"]) == latest_date
            )
            if len(latest_snapshots) > 1:
                values = {
                    tuple(
                        (key, value)
                        for key, value in record.row.items()
                        if key not in {"report_id", "reported_on"}
                    )
                    for record in latest_snapshots
                }
                if len(values) > 1:
                    raise MetricValidationError(
                        "Conflicting metric snapshots for "
                        f"{latest_snapshots[0].row['delivery_id']}"
                    )
            latest.append(latest_snapshots[0])
        return tuple(latest)

    @staticmethod
    def _sum_spend(deliveries: Sequence[Mapping[str, Any]]) -> Decimal | None:
        if not deliveries:
            return None
        try:
            amounts = tuple(Decimal(str(row["spend_usd"])) for row in deliveries)
            if any(not amount.is_finite() or amount < 0 for amount in amounts):
                raise MetricValidationError("Spend must be finite and non-negative")
            return sum(amounts, Decimal("0"))
        except (InvalidOperation, KeyError, TypeError):
            return None

    @staticmethod
    def _sum_counts(records: Sequence[TemporalRecord]) -> int | None:
        if any(record.row.get("count") is None for record in records):
            return None
        counts = tuple(int(record.row["count"]) for record in records)
        if any(count < 0 for count in counts):
            raise MetricValidationError("Outcome counts must be non-negative")
        return sum(counts)

    @staticmethod
    def _calculate_primary(
        request: MarketingRequest,
        count: int | None,
        spend_usd: Decimal | None,
    ) -> Decimal | int | None:
        if count is None:
            return None
        if request.objective == "max_confirmed_outcomes":
            return count
        if spend_usd is None:
            return None
        if request.objective == "cost_per_outcome":
            if count == 0:
                return None
            return _round_decimal(spend_usd / Decimal(count))
        if request.objective == "net_value":
            if request.outcome_value_usd is None:
                return None
            value = request.outcome_value_usd * Decimal(count) - spend_usd
            return _round_decimal(value)
        return None

    @staticmethod
    def _calculate_secondary(
        records: Sequence[TemporalRecord],
    ) -> Decimal | None:
        if any(
            record.row.get("numerator") is None
            or record.row.get("denominator") is None
            for record in records
        ):
            return None
        numerator = sum(int(record.row["numerator"]) for record in records)
        denominator = sum(int(record.row["denominator"]) for record in records)
        if numerator < 0 or denominator < 0:
            raise MetricValidationError(
                "Secondary metric counts must be non-negative"
            )
        if denominator == 0:
            return None
        if numerator > denominator:
            raise MetricValidationError(
                "Secondary metric numerator exceeds denominator"
            )
        return _round_decimal(
            Decimal(numerator) * Decimal(100) / Decimal(denominator)
        )

    @staticmethod
    def _meets_limit(
        value: Decimal, operator: str, limit: Decimal
    ) -> bool:
        if operator == "<=":
            return value <= limit
        if operator == ">=":
            return value >= limit
        if operator == "<":
            return value < limit
        if operator == ">":
            return value > limit
        if operator in {"=", "=="}:
            return value == limit
        raise MetricValidationError(f"Unsupported secondary operator: {operator}")

    @staticmethod
    def _primary_unit(objective: str) -> str:
        if objective == "max_confirmed_outcomes":
            return "count"
        return "USD"


@dataclass(frozen=True)
class _PrimaryValidation:
    qualifying_outcomes: int | None
    metric: MetricValue


def _round_decimal(value: Decimal) -> Decimal:
    return value.quantize(TWO_DECIMAL_PLACES, rounding=ROUND_HALF_EVEN)
