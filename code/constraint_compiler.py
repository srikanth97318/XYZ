"""Compile exact-scope eligibility and allocation constraints."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence

from code.data_loader import MarketingRequest
from code.temporal_filter import TemporalEvidence


class ConstraintCompilationError(ValueError):
    """Raised when allocation constraints are contradictory or invalid."""


@dataclass(frozen=True)
class CompiledConstraint:
    ad_variant_id: str
    scope_id: str
    eligible: bool | None
    scope_max_spend_usd: Decimal | None
    ad_max_spend_usd: Decimal | None
    remaining_capacity: int | None
    effective_on: date | None
    hard_block: bool
    max_allocatable_usd: Decimal
    source_limit_ids: tuple[str, ...]
    reason: str | None


@dataclass(frozen=True)
class ConstraintCompilationResult:
    available_budget_usd: Decimal
    constraints: tuple[CompiledConstraint, ...]


class ConstraintCompiler:
    """Compile hard constraints before any allocation optimization."""

    def compile(
        self,
        request: MarketingRequest,
        evidence: TemporalEvidence,
    ) -> ConstraintCompilationResult:
        scopes = self._index_by_id(evidence.scopes, "scope_id", "scope")
        ads = self._index_by_id(evidence.ads, "ad_id", "ad")
        pairs = {
            (row["scope_id"], row["ad_id"])
            for row in evidence.deliveries
            if row["scope_id"] in scopes and row["ad_id"] in ads
        }

        constraints = tuple(
            self._compile_pair(
                request=request,
                scope=scopes[scope_id],
                ad_id=ad_id,
                ad_limits=evidence.ad_limits,
            )
            for scope_id, ad_id in sorted(pairs)
        )
        return ConstraintCompilationResult(
            available_budget_usd=request.budget_usd,
            constraints=constraints,
        )

    def _compile_pair(
        self,
        request: MarketingRequest,
        scope: Mapping[str, Any],
        ad_id: str,
        ad_limits: Sequence[Mapping[str, Any]],
    ) -> CompiledConstraint:
        scope_id = str(scope["scope_id"])
        eligible = self._parse_eligible(scope.get("eligible"))
        scope_cap = self._parse_optional_decimal(scope.get("max_spend_usd"))
        relevant_limits = tuple(
            row
            for row in ad_limits
            if row["scope_id"] == scope_id and row["ad_id"] == ad_id
        )
        latest_limit = self._latest_limit(relevant_limits)

        ad_cap: Decimal | None = None
        remaining_capacity: int | None = None
        effective_on: date | None = None
        source_limit_ids: tuple[str, ...] = ()
        reason: str | None = None
        if latest_limit is not None:
            ad_cap = self._parse_optional_decimal(latest_limit.get("max_spend_usd"))
            remaining_capacity = self._parse_optional_int(
                latest_limit.get("remaining_capacity")
            )
            effective_on = date.fromisoformat(latest_limit["effective_on"])
            source_limit_ids = (str(latest_limit["limit_id"]),)
            reason = latest_limit.get("reason")

        hard_block = (
            eligible is not True
            or request.budget_usd <= 0
            or (scope_cap is not None and scope_cap <= 0)
            or (ad_cap is not None and ad_cap <= 0)
            or remaining_capacity == 0
        )
        max_allocatable = self._max_allocatable(
            request=request,
            eligible=eligible,
            scope_cap=scope_cap,
            ad_cap=ad_cap,
            remaining_capacity=remaining_capacity,
        )

        return CompiledConstraint(
            ad_variant_id=ad_id,
            scope_id=scope_id,
            eligible=eligible,
            scope_max_spend_usd=scope_cap,
            ad_max_spend_usd=ad_cap,
            remaining_capacity=remaining_capacity,
            effective_on=effective_on,
            hard_block=hard_block,
            max_allocatable_usd=max_allocatable,
            source_limit_ids=source_limit_ids,
            reason=reason,
        )

    @staticmethod
    def _index_by_id(
        rows: Sequence[Mapping[str, Any]], key: str, label: str
    ) -> dict[str, Mapping[str, Any]]:
        indexed: dict[str, Mapping[str, Any]] = {}
        for row in rows:
            value = str(row[key])
            if value in indexed:
                raise ConstraintCompilationError(
                    f"Duplicate {label} ID: {value}"
                )
            indexed[value] = row
        return indexed

    @staticmethod
    def _parse_eligible(value: Any) -> bool | None:
        if value is None:
            return None
        if value in {1, "1", True}:
            return True
        if value in {0, "0", False}:
            return False
        raise ConstraintCompilationError(f"Invalid eligibility value: {value!r}")

    @staticmethod
    def _parse_optional_decimal(value: Any) -> Decimal | None:
        if value is None:
            return None
        try:
            parsed = Decimal(str(value))
        except (InvalidOperation, ValueError) as error:
            raise ConstraintCompilationError(
                f"Invalid decimal constraint: {value!r}"
            ) from error
        if not parsed.is_finite() or parsed < 0:
            raise ConstraintCompilationError(
                f"Invalid decimal constraint: {value!r}"
            )
        return parsed

    @staticmethod
    def _parse_optional_int(value: Any) -> int | None:
        if value is None:
            return None
        try:
            parsed = int(value)
        except (TypeError, ValueError) as error:
            raise ConstraintCompilationError(
                f"Invalid integer constraint: {value!r}"
            ) from error
        if parsed < 0:
            raise ConstraintCompilationError(
                f"Invalid integer constraint: {value!r}"
            )
        return parsed

    @staticmethod
    def _latest_limit(
        limits: Sequence[Mapping[str, Any]],
    ) -> Mapping[str, Any] | None:
        if not limits:
            return None
        ordered = sorted(
            limits,
            key=lambda row: (
                date.fromisoformat(row["effective_on"]),
                date.fromisoformat(row["reported_on"]),
                str(row["limit_id"]),
            ),
        )
        latest = ordered[-1]
        latest_key = (
            date.fromisoformat(latest["effective_on"]),
            date.fromisoformat(latest["reported_on"]),
        )
        tied = tuple(
            row
            for row in ordered
            if (
                date.fromisoformat(row["effective_on"]),
                date.fromisoformat(row["reported_on"]),
            )
            == latest_key
        )
        values = {
            (
                row.get("max_spend_usd"),
                row.get("remaining_capacity"),
                row.get("reason"),
            )
            for row in tied
        }
        if len(values) > 1:
            raise ConstraintCompilationError(
                f"Conflicting latest ad limits: {tuple(row['limit_id'] for row in tied)}"
            )
        return latest

    @staticmethod
    def _max_allocatable(
        request: MarketingRequest,
        eligible: bool | None,
        scope_cap: Decimal | None,
        ad_cap: Decimal | None,
        remaining_capacity: int | None,
    ) -> Decimal:
        if eligible is not True or remaining_capacity == 0:
            return Decimal("0")
        caps = [request.budget_usd]
        if scope_cap is not None:
            caps.append(scope_cap)
        if ad_cap is not None:
            caps.append(ad_cap)
        return max(Decimal("0"), min(caps))
