"""Classify each request and extract deterministic economic terms."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Any, Mapping

from code.data_loader import MarketingRequest


class AllocationMode(str, Enum):
    STANDARD = "standard"
    FULL_BLOCK = "full_block"
    FULL_BUDGET = "full_budget"
    FIXED_OPTIONS = "fixed_options"


@dataclass(frozen=True)
class FixedBookingPlacement:
    market: str
    ad_variant_id: str
    spend_usd: Decimal
    projected_outcomes: int
    secondary_numerator: int
    secondary_denominator: int


@dataclass(frozen=True)
class FixedBookingOption:
    option_id: str
    placements: tuple[FixedBookingPlacement, ...]


@dataclass(frozen=True)
class CaseInterpretation:
    mode: AllocationMode
    outcome_value_by_ad: Mapping[str, Decimal]
    test_requested: bool
    creative_requested: bool
    peer_requested: bool
    fixed_booking_options: tuple[FixedBookingOption, ...] = ()
    scope_by_market: Mapping[str, str] = field(default_factory=dict)
    market_secondary_limit_pct: Decimal | None = None


class CaseInterpreter:
    """Parse only explicitly stated case intent and economics."""

    def interpret(
        self,
        request: MarketingRequest,
        evidence: Mapping[str, Any],
    ) -> CaseInterpretation:
        question = request.question.lower()
        full_block = (
            "no partial blocks" in question
            or "signed indivisible booking" in question
        )
        full_budget = "full-budget alternatives" in question
        fixed_options = (
            "fixed booking options" in question
            and "cannot be prorated" in question
        )

        if sum((full_block, full_budget, fixed_options)) > 1:
            raise ValueError(
                f"Case {request.case_id} has conflicting allocation modes"
            )
        if full_block:
            mode = AllocationMode.FULL_BLOCK
        elif full_budget:
            mode = AllocationMode.FULL_BUDGET
        elif fixed_options:
            mode = AllocationMode.FIXED_OPTIONS
        else:
            mode = AllocationMode.STANDARD

        scopes = evidence.get("scopes", ()) if isinstance(evidence, Mapping) else getattr(evidence, "scopes", ())
        scope_by_market: dict[str, str] = {}
        duplicate_markets: set[str] = set()
        for scope in scopes:
            market = str(scope.get("region") or "").strip().casefold()
            if not market:
                continue
            if market in scope_by_market:
                duplicate_markets.add(market)
            scope_by_market[market] = str(scope["scope_id"])
        for market in duplicate_markets:
            scope_by_market.pop(market, None)

        return CaseInterpretation(
            mode=mode,
            outcome_value_by_ad=self._parse_per_ad_values(request.question),
            test_requested=(
                "test" in question
                or "experiment" in question
                or "a/b" in question
            ),
            creative_requested=(
                "creative" in question
                or "opening" in question
                or "copy" in question
                or "message" in question
                or "scene" in question
            ),
            peer_requested="peer" in question,
            fixed_booking_options=(
                self._parse_fixed_options(request.question)
                if fixed_options else ()
            ),
            scope_by_market=scope_by_market,
            market_secondary_limit_pct=self._parse_market_secondary_limit(request.question),
        )

    @staticmethod
    def _parse_fixed_options(question: str) -> tuple[FixedBookingOption, ...]:
        """Parse only explicitly itemized fixed booking terms from the prompt."""
        option_pattern = re.compile(r"(?P<label>[^.:]+):\s*(?P<body>[^.]+\.)", re.IGNORECASE)
        single_pattern = re.compile(
            r"spend\s+\$([0-9]+(?:\.[0-9]+)?)\s+on\s+(ad_[0-9]+)\s+in\s+([A-Za-z][A-Za-z '\u2019-]*?)\s+for\s+(\d+)\s+qualifying orders?\s+from\s+(\d+)\s+installs?\s+with\s+(\d+)\s+expected uninstalls?",
            re.IGNORECASE,
        )
        bundle_pattern = re.compile(
            r"(?:spend|and)\s+\$([0-9]+(?:\.[0-9]+)?)\s+on\s+([A-Za-z][A-Za-z '\u2019-]*?)\s+(ad_[0-9]+)\s+for\s+(\d+)(?:\s+qualifying orders?)?",
            re.IGNORECASE,
        )
        bundle_rates: dict[str, tuple[int, int]] = {}
        for count, denominator, market in re.findall(
            r"(\d+)\s+(?:expected\s+)?uninstalls?\s+from\s+(\d+)\s+([A-Za-z][A-Za-z '\u2019-]*?)\s+installs?",
            question,
            re.IGNORECASE,
        ):
            bundle_rates[market.strip().casefold()] = (int(count), int(denominator))
        for count, denominator, market in re.findall(
            r"and\s+(\d+)\s+from\s+(\d+)\s+([A-Za-z][A-Za-z '\u2019-]*?)\s+installs?",
            question,
            re.IGNORECASE,
        ):
            bundle_rates[market.strip().casefold()] = (int(count), int(denominator))

        options: list[FixedBookingOption] = []
        for match in option_pattern.finditer(question):
            label = match.group("label").strip()
            body = match.group("body")
            placements: list[FixedBookingPlacement] = []
            singles = list(single_pattern.finditer(body))
            if singles:
                for item in singles:
                    spend, ad_id, market, outcomes, denominator, numerator = item.groups()
                    placements.append(FixedBookingPlacement(
                        market=market.strip(), ad_variant_id=ad_id,
                        spend_usd=Decimal(spend), projected_outcomes=int(outcomes),
                        secondary_numerator=int(numerator), secondary_denominator=int(denominator),
                    ))
            else:
                for item in bundle_pattern.finditer(body):
                    spend, market, ad_id, outcomes = item.groups()
                    rate = bundle_rates.get(market.strip().casefold())
                    if rate is None:
                        placements = []
                        break
                    numerator, denominator = rate
                    placements.append(FixedBookingPlacement(
                        market=market.strip(), ad_variant_id=ad_id,
                        spend_usd=Decimal(spend), projected_outcomes=int(outcomes),
                        secondary_numerator=numerator, secondary_denominator=denominator,
                    ))
            if placements:
                options.append(FixedBookingOption(label, tuple(placements)))
        return tuple(options)

    @staticmethod
    def _parse_market_secondary_limit(question: str) -> Decimal | None:
        match = re.search(
            r"(?:there is also )?([0-9]+(?:\.[0-9]+)?)%\s+(?:[A-Za-z][A-Za-z '\u2019-]*?\s+)?cap in every funded market",
            question,
            re.IGNORECASE,
        )
        return Decimal(match.group(1)) if match else None

    @staticmethod
    def _parse_per_ad_values(question: str) -> dict[str, Decimal]:
        pattern = re.compile(
            r"\$([0-9]+(?:\.[0-9]+)?)"
            r"\s*(?:per qualifying unit\s*)?"
            r"(?:for\s*)?(ad_[0-9]+)",
            re.IGNORECASE,
        )
        values: dict[str, Decimal] = {}
        for match in pattern.finditer(question):
            ad_id = match.group(2)
            value = Decimal(match.group(1))
            if ad_id in values and values[ad_id] != value:
                raise ValueError(
                    f"Conflicting economic values for {ad_id}: "
                    f"{values[ad_id]} and {value}"
                )
            values[ad_id] = value
        return values
