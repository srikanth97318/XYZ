from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from code.data_loader import DatasetLoader
from code.evidence_retriever import EvidenceError, EvidenceRetriever


TABLE_COLUMNS = {
    "ads.sqlite": {
        "ads": (
            "ad_id", "campaign_id", "ad_copy", "cta", "media_path",
            "ad_source", "brand",
        )
    },
    "case_scopes.sqlite": {
        "case_scopes": (
            "scope_id", "case_id", "country", "region", "audience", "platform",
            "channel", "device", "os", "language", "age_band", "eligible",
            "max_spend_usd",
        )
    },
    "delivery_report.sqlite": {
        "delivery_report": (
            "delivery_id", "scope_id", "delivery_date", "impressions", "clicks",
            "interactions", "video_starts", "spend_usd", "ad_id",
        )
    },
    "outcome_reports.sqlite": {
        "outcome_reports": (
            "report_id", "delivery_id", "event", "stage", "count",
            "reported_on", "settles_on", "measurement_definition",
        )
    },
    "secondary_reports.sqlite": {
        "secondary_reports": (
            "report_id", "delivery_id", "metric", "numerator", "denominator",
            "window_days", "reported_on", "settles_on",
        )
    },
    "ad_limits.sqlite": {
        "ad_limits": (
            "limit_id", "scope_id", "ad_id", "max_spend_usd",
            "remaining_capacity", "effective_on", "reported_on", "reason",
        )
    },
    "ab_tests.sqlite": {
        "ab_tests": (
            "comparison_id", "arm_id", "delivery_id", "assignment_method",
            "changed_element", "held_fixed", "reported_on",
        )
    },
    "video_segment_metrics.sqlite": {
        "video_segment_metrics": (
            "segment_report_id", "delivery_id", "segment_start_ms",
            "segment_end_ms", "playbacks_at_start", "playbacks_at_end",
            "cta_clicks", "reported_on",
        )
    },
}


class EvidenceRetrieverTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dataset_dir = Path(self.temp_dir.name)
        self._create_databases()
        brief_dir = self.dataset_dir / "campaign_briefs"
        brief_dir.mkdir()
        (brief_dir / "example.md").write_text(
            "# Example\n\n- **Campaign ID** `campaign_01`\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_retrieve_exact_case_and_campaign_evidence(self) -> None:
        self._insert(
            "case_scopes.sqlite",
            "case_scopes",
            (
                "scope_01", "case_01", "US", None, "audience", "Facebook",
                "facebook_feed", None, None, "en-US", None, 1, 100,
            ),
        )
        self._insert(
            "ads.sqlite",
            "ads",
            ("ad_01", "campaign_01", "copy", "CTA", "media/x.jpg", "campaign", "Brand"),
        )
        self._insert(
            "delivery_report.sqlite",
            "delivery_report",
            ("delivery_01", "scope_01", "2026-01-01", 10, 2, None, None, 5, "ad_01"),
        )
        self._insert(
            "outcome_reports.sqlite",
            "outcome_reports",
            ("outcome_01", "delivery_01", "event", "outcome", 1, "2026-01-02", None, None),
        )
        self._insert(
            "secondary_reports.sqlite",
            "secondary_reports",
            ("secondary_01", "delivery_01", "metric", 1, 10, 3, "2026-01-02", None),
        )
        self._insert(
            "ad_limits.sqlite",
            "ad_limits",
            ("limit_01", "scope_01", "ad_01", 50, None, "2026-01-01", "2026-01-01", "reason"),
        )

        retriever = EvidenceRetriever(DatasetLoader(self.dataset_dir))
        first = retriever.retrieve("case_01", "campaign_01")
        second = retriever.retrieve("case_01", "campaign_01")

        self.assertIs(first, second)
        self.assertEqual([row["scope_id"] for row in first.scopes], ["scope_01"])
        self.assertEqual([row["ad_id"] for row in first.ads], ["ad_01"])
        self.assertEqual([row["delivery_id"] for row in first.deliveries], ["delivery_01"])
        self.assertEqual([row["report_id"] for row in first.outcomes], ["outcome_01"])
        self.assertEqual([row["report_id"] for row in first.secondary], ["secondary_01"])
        self.assertEqual([row["limit_id"] for row in first.ad_limits], ["limit_01"])

    def test_retrieve_excludes_out_of_scope_and_other_campaign_records(self) -> None:
        self._insert(
            "case_scopes.sqlite",
            "case_scopes",
            ("scope_01", "case_01", "US", None, "audience", "Facebook",
             "facebook_feed", None, None, "en-US", None, 1, 100),
        )
        self._insert(
            "ads.sqlite",
            "ads",
            ("ad_01", "campaign_01", "copy", "CTA", "media/x.jpg", "campaign", "Brand"),
        )
        self._insert(
            "ads.sqlite",
            "ads",
            ("ad_02", "campaign_02", "copy", "CTA", "media/y.jpg", "campaign", "Other"),
        )
        self._insert(
            "delivery_report.sqlite",
            "delivery_report",
            ("delivery_01", "scope_01", "2026-01-01", 10, 2, None, None, 5, "ad_01"),
        )
        self._insert(
            "delivery_report.sqlite",
            "delivery_report",
            ("delivery_02", "scope_02", "2026-01-01", 10, 2, None, None, 5, "ad_02"),
        )
        self._insert(
            "delivery_report.sqlite",
            "delivery_report",
            ("delivery_03", "scope_01", "2026-01-01", 10, 2, None, None, 5, "ad_02"),
        )

        bundle = EvidenceRetriever(DatasetLoader(self.dataset_dir)).retrieve(
            "case_01", "campaign_01"
        )

        self.assertEqual([row["delivery_id"] for row in bundle.deliveries], ["delivery_01"])
        self.assertEqual([row["ad_id"] for row in bundle.ads], ["ad_01"])

    def test_retrieve_rejects_missing_case_scope(self) -> None:
        with self.assertRaises(EvidenceError):
            EvidenceRetriever(DatasetLoader(self.dataset_dir)).retrieve(
                "case_missing", "campaign_01"
            )

    def test_retrieve_rejects_duplicate_outcome_report_id(self) -> None:
        self._insert(
            "case_scopes.sqlite",
            "case_scopes",
            ("scope_01", "case_01", "US", None, "audience", "Facebook",
             "facebook_feed", None, None, "en-US", None, 1, 100),
        )
        self._insert(
            "ads.sqlite",
            "ads",
            ("ad_01", "campaign_01", "copy", "CTA", "media/x.jpg", "campaign", "Brand"),
        )
        self._insert(
            "delivery_report.sqlite",
            "delivery_report",
            ("delivery_01", "scope_01", "2026-01-01", 10, 2, None, None, 5, "ad_01"),
        )
        for count in (10, 20):
            self._insert(
                "outcome_reports.sqlite",
                "outcome_reports",
                (
                    "outcome_01",
                    "delivery_01",
                    "event",
                    "outcome",
                    count,
                    "2026-01-02",
                    None,
                    None,
                ),
            )

        with self.assertRaises(EvidenceError):
            EvidenceRetriever(DatasetLoader(self.dataset_dir)).retrieve(
                "case_01", "campaign_01"
            )

    def _create_databases(self) -> None:
        for database_name, tables in TABLE_COLUMNS.items():
            database_path = self.dataset_dir / database_name
            with sqlite3.connect(database_path) as connection:
                for table_name, columns in tables.items():
                    definitions = ", ".join(f"{column} TEXT" for column in columns)
                    connection.execute(f"CREATE TABLE {table_name} ({definitions})")

    def _insert(self, database_name: str, table_name: str, values: tuple[object, ...]) -> None:
        database_path = self.dataset_dir / database_name
        placeholders = ", ".join("?" for _ in values)
        with sqlite3.connect(database_path) as connection:
            connection.execute(
                f"INSERT INTO {table_name} VALUES ({placeholders})", values
            )


if __name__ == "__main__":
    unittest.main()
