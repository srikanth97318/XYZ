from __future__ import annotations

import unittest
from datetime import date
from decimal import Decimal

from code.case_interpreter import AllocationMode, CaseInterpreter
from code.data_loader import MarketingRequest


def _request(question: str) -> MarketingRequest:
    return MarketingRequest(
        case_id="case_01",
        campaign_id="campaign_01",
        question=question,
        as_of=date(2026, 1, 2),
        decision_deadline=date(2026, 1, 3),
        budget_usd=Decimal("100"),
        objective="net_value",
        success_event="success",
        outcome_value_usd=None,
        incentive_cost_usd=None,
        secondary_metric="secondary",
        secondary_operator="<=",
        secondary_limit_pct=Decimal("10"),
    )


class CaseInterpreterTests(unittest.TestCase):
    def test_parses_per_ad_economic_values(self) -> None:
        request = _request(
            "Signed values are $22 per qualifying unit for ad_09 "
            "and $25 for ad_11."
        )

        interpretation = CaseInterpreter().interpret(request, {})

        self.assertEqual(
            interpretation.outcome_value_by_ad,
            {"ad_09": Decimal("22"), "ad_11": Decimal("25")},
        )
        self.assertEqual(interpretation.mode, AllocationMode.STANDARD)

    def test_classifies_full_block_mode(self) -> None:
        request = _request(
            "Book at most one complete block. No partial blocks."
        )

        interpretation = CaseInterpreter().interpret(request, {})

        self.assertEqual(interpretation.mode, AllocationMode.FULL_BLOCK)

    def test_classifies_full_budget_alternative_mode(self) -> None:
        request = _request(
            "The reservations are full-budget alternatives. "
            "Use at most one."
        )

        interpretation = CaseInterpreter().interpret(request, {})

        self.assertEqual(interpretation.mode, AllocationMode.FULL_BUDGET)

    def test_rejects_conflicting_mode_phrases(self) -> None:
        request = _request(
            "No partial blocks. The reservations are full-budget alternatives."
        )

        with self.assertRaises(ValueError):
            CaseInterpreter().interpret(request, {})


if __name__ == "__main__":
    unittest.main()
