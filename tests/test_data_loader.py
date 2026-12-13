from __future__ import annotations

import sqlite3
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from code.data_loader import (
    DatasetError,
    DatasetLoader,
    MARKETING_REQUEST_COLUMNS,
)


class DatasetLoaderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dataset_dir = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_load_marketing_requests_parses_typed_values(self) -> None:
        header = ",".join(MARKETING_REQUEST_COLUMNS)
        row = (
            "case_01,campaign_01,question,2026-01-02,2026-01-03,"
            "180.50,cost_per_outcome,event,,25.00,metric,<=,10"
        )
        (self.dataset_dir / "marketing_requests.csv").write_text(
            header + "\n" + row + "\n", encoding="utf-8"
        )

        request = DatasetLoader(self.dataset_dir).load_marketing_requests()[0]

        self.assertEqual(request.case_id, "case_01")
        self.assertEqual(request.as_of, date(2026, 1, 2))
        self.assertEqual(request.budget_usd, Decimal("180.50"))
        self.assertIsNone(request.outcome_value_usd)
        self.assertEqual(request.incentive_cost_usd, Decimal("25.00"))

    def test_load_marketing_requests_rejects_wrong_header(self) -> None:
        (self.dataset_dir / "marketing_requests.csv").write_text(
            "case_id,campaign_id\ncase_01,campaign_01\n", encoding="utf-8"
        )

        with self.assertRaises(DatasetError):
            DatasetLoader(self.dataset_dir).load_marketing_requests()

    def test_load_marketing_requests_rejects_duplicate_case_ids(self) -> None:
        header = ",".join(MARKETING_REQUEST_COLUMNS)
        row = (
            "case_01,campaign_01,question,2026-01-02,2026-01-03,"
            "180.50,cost_per_outcome,event,,25.00,metric,<=,10"
        )
        (self.dataset_dir / "marketing_requests.csv").write_text(
            header + "\n" + row + "\n" + row + "\n", encoding="utf-8"
        )

        with self.assertRaises(DatasetError):
            DatasetLoader(self.dataset_dir).load_marketing_requests()

    def test_load_marketing_requests_rejects_non_finite_decimal(self) -> None:
        header = ",".join(MARKETING_REQUEST_COLUMNS)
        row = (
            "case_01,campaign_01,question,2026-01-02,2026-01-03,"
            "NaN,cost_per_outcome,event,,25.00,metric,<=,10"
        )
        (self.dataset_dir / "marketing_requests.csv").write_text(
            header + "\n" + row + "\n", encoding="utf-8"
        )

        with self.assertRaises(DatasetError):
            DatasetLoader(self.dataset_dir).load_marketing_requests()

    def test_load_marketing_requests_rejects_negative_budget(self) -> None:
        header = ",".join(MARKETING_REQUEST_COLUMNS)
        row = (
            "case_01,campaign_01,question,2026-01-02,2026-01-03,"
            "-1,cost_per_outcome,event,,25.00,metric,<=,10"
        )
        (self.dataset_dir / "marketing_requests.csv").write_text(
            header + "\n" + row + "\n", encoding="utf-8"
        )

        with self.assertRaises(DatasetError):
            DatasetLoader(self.dataset_dir).load_marketing_requests()

    def test_load_table_validates_schema_and_is_cached(self) -> None:
        database_path = self.dataset_dir / "ads.sqlite"
        with sqlite3.connect(database_path) as connection:
            connection.execute(
                "CREATE TABLE ads("
                "ad_id TEXT, campaign_id TEXT, ad_copy TEXT, cta TEXT, "
                "media_path TEXT, ad_source TEXT, brand TEXT)"
            )
            connection.execute(
                "INSERT INTO ads VALUES ('ad_01','campaign_01',NULL,'CTA','media/x.jpg','campaign','Brand')"
            )

        loader = DatasetLoader(self.dataset_dir)
        first = loader.load_table("ads.sqlite", "ads")
        second = loader.load_table("ads.sqlite", "ads")

        self.assertEqual(first, second)
        self.assertIs(first, second)
        self.assertEqual(first[0]["ad_id"], "ad_01")

    def test_load_table_rejects_schema_mismatch(self) -> None:
        database_path = self.dataset_dir / "ads.sqlite"
        with sqlite3.connect(database_path) as connection:
            connection.execute("CREATE TABLE ads(ad_id TEXT)")

        with self.assertRaises(DatasetError):
            DatasetLoader(self.dataset_dir).load_table("ads.sqlite", "ads")

    def test_load_table_rejects_unsupported_pair(self) -> None:
        with self.assertRaises(DatasetError):
            DatasetLoader(self.dataset_dir).load_table("ads.sqlite", "unknown")

    def test_load_campaign_brief_uses_campaign_id(self) -> None:
        brief_dir = self.dataset_dir / "campaign_briefs"
        brief_dir.mkdir()
        (brief_dir / "example.md").write_text(
            "# Example\n\n- **Campaign ID** `campaign_01`\n",
            encoding="utf-8",
        )

        brief = DatasetLoader(self.dataset_dir).load_campaign_brief("campaign_01")

        self.assertIn("Campaign ID", brief)


if __name__ == "__main__":
    unittest.main()
