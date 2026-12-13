"""Typed, read-only loading for challenge inputs."""

from __future__ import annotations

import csv
import sqlite3
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Mapping, Sequence


MARKETING_REQUEST_COLUMNS = (
    "case_id",
    "campaign_id",
    "question",
    "as_of",
    "decision_deadline",
    "budget_usd",
    "objective",
    "success_event",
    "outcome_value_usd",
    "incentive_cost_usd",
    "secondary_metric",
    "secondary_operator",
    "secondary_limit_pct",
)

TABLE_SCHEMAS: Mapping[str, Mapping[str, tuple[str, ...]]] = {
    "ads.sqlite": {
        "ads": (
            "ad_id",
            "campaign_id",
            "ad_copy",
            "cta",
            "media_path",
            "ad_source",
            "brand",
        )
    },
    "case_scopes.sqlite": {
        "case_scopes": (
            "scope_id",
            "case_id",
            "country",
            "region",
            "audience",
            "platform",
            "channel",
            "device",
            "os",
            "language",
            "age_band",
            "eligible",
            "max_spend_usd",
        )
    },
    "delivery_report.sqlite": {
        "delivery_report": (
            "delivery_id",
            "scope_id",
            "delivery_date",
            "impressions",
            "clicks",
            "interactions",
            "video_starts",
            "spend_usd",
            "ad_id",
        )
    },
    "outcome_reports.sqlite": {
        "outcome_reports": (
            "report_id",
            "delivery_id",
            "event",
            "stage",
            "count",
            "reported_on",
            "settles_on",
            "measurement_definition",
        )
    },
    "secondary_reports.sqlite": {
        "secondary_reports": (
            "report_id",
            "delivery_id",
            "metric",
            "numerator",
            "denominator",
            "window_days",
            "reported_on",
            "settles_on",
        )
    },
    "ad_limits.sqlite": {
        "ad_limits": (
            "limit_id",
            "scope_id",
            "ad_id",
            "max_spend_usd",
            "remaining_capacity",
            "effective_on",
            "reported_on",
            "reason",
        )
    },
    "ab_tests.sqlite": {
        "ab_tests": (
            "comparison_id",
            "arm_id",
            "delivery_id",
            "assignment_method",
            "changed_element",
            "held_fixed",
            "reported_on",
        )
    },
    "video_segment_metrics.sqlite": {
        "video_segment_metrics": (
            "segment_report_id",
            "delivery_id",
            "segment_start_ms",
            "segment_end_ms",
            "playbacks_at_start",
            "playbacks_at_end",
            "cta_clicks",
            "reported_on",
        )
    },
}


class DatasetError(ValueError):
    """Raised when challenge input files violate their expected contract."""


@dataclass(frozen=True)
class MarketingRequest:
    case_id: str
    campaign_id: str
    question: str
    as_of: date
    decision_deadline: date
    budget_usd: Decimal
    objective: str
    success_event: str
    outcome_value_usd: Decimal | None
    incentive_cost_usd: Decimal | None
    secondary_metric: str
    secondary_operator: str
    secondary_limit_pct: Decimal


class DatasetLoader:
    """Load and cache challenge inputs without writing to the dataset."""

    def __init__(self, dataset_dir: str | Path) -> None:
        self.dataset_dir = Path(dataset_dir)
        if not self.dataset_dir.is_dir():
            raise DatasetError(f"Dataset directory does not exist: {self.dataset_dir}")
        self._table_cache: dict[tuple[str, str], tuple[dict[str, Any], ...]] = {}

    def load_marketing_requests(
        self,
        filename: str = "marketing_requests.csv",
    ) -> tuple[MarketingRequest, ...]:
        path = self.dataset_dir / filename
        if not path.is_file():
            raise DatasetError(f"Marketing request file does not exist: {path}")

        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            actual_columns = tuple(reader.fieldnames or ())
            if actual_columns != MARKETING_REQUEST_COLUMNS:
                raise DatasetError(
                    "Marketing request columns do not match contract: "
                    f"expected {MARKETING_REQUEST_COLUMNS}, got {actual_columns}"
                )
            rows = tuple(reader)

        requests = tuple(
            self._parse_request(row, line_number=index + 2)
            for index, row in enumerate(rows)
        )
        case_ids = [request.case_id for request in requests]
        duplicates = sorted(
            case_id for case_id in set(case_ids) if case_ids.count(case_id) > 1
        )
        if duplicates:
            raise DatasetError(f"Duplicate case IDs: {duplicates}")
        for request in requests:
            if request.budget_usd < 0:
                raise DatasetError(
                    f"Negative budget for case {request.case_id}: "
                    f"{request.budget_usd}"
                )
            if request.as_of > request.decision_deadline:
                raise DatasetError(
                    f"Decision deadline precedes evidence cutoff for case "
                    f"{request.case_id}"
                )
        return requests

    def load_table(self, database_name: str, table_name: str) -> tuple[dict[str, Any], ...]:
        cache_key = (database_name, table_name)
        if cache_key in self._table_cache:
            return self._table_cache[cache_key]

        expected = TABLE_SCHEMAS.get(database_name, {}).get(table_name)
        if expected is None:
            raise DatasetError(
                f"Unsupported database/table pair: {database_name}/{table_name}"
            )

        database_path = self.dataset_dir / database_name
        if not database_path.is_file():
            raise DatasetError(f"SQLite database does not exist: {database_path}")

        uri = f"file:{database_path.resolve()}?mode=ro"
        try:
            with sqlite3.connect(uri, uri=True) as connection:
                connection.row_factory = sqlite3.Row
                actual_columns = tuple(
                    row["name"]
                    for row in connection.execute(f"PRAGMA table_info('{table_name}')")
                )
                if actual_columns != expected:
                    raise DatasetError(
                        f"Schema mismatch for {database_name}/{table_name}: "
                        f"expected {expected}, got {actual_columns}"
                    )
                rows = tuple(dict(row) for row in connection.execute(f"SELECT * FROM '{table_name}'"))
        except sqlite3.Error as error:
            raise DatasetError(
                f"Could not read {database_name}/{table_name}: {error}"
            ) from error

        self._table_cache[cache_key] = rows
        return rows

    def load_campaign_brief(self, campaign_id: str) -> str:
        campaign_brief_dir = self.dataset_dir / "campaign_briefs"
        if not campaign_brief_dir.is_dir():
            raise DatasetError(f"Campaign brief directory does not exist: {campaign_brief_dir}")

        candidates = tuple(
            path
            for path in campaign_brief_dir.glob("*.md")
            if f"`{campaign_id}`" in path.read_text(encoding="utf-8")
        )
        if len(candidates) != 1:
            raise DatasetError(
                f"Expected one campaign brief for {campaign_id}, found {len(candidates)}"
            )
        return candidates[0].read_text(encoding="utf-8")

    def _parse_request(self, row: Mapping[str, str], line_number: int) -> MarketingRequest:
        try:
            return MarketingRequest(
                case_id=_required_text(row, "case_id"),
                campaign_id=_required_text(row, "campaign_id"),
                question=_required_text(row, "question"),
                as_of=_parse_date(row["as_of"], "as_of", line_number),
                decision_deadline=_parse_date(
                    row["decision_deadline"], "decision_deadline", line_number
                ),
                budget_usd=_parse_decimal(row["budget_usd"], "budget_usd", line_number),
                objective=_required_text(row, "objective"),
                success_event=_required_text(row, "success_event"),
                outcome_value_usd=_parse_optional_decimal(
                    row["outcome_value_usd"], "outcome_value_usd", line_number
                ),
                incentive_cost_usd=_parse_optional_decimal(
                    row["incentive_cost_usd"], "incentive_cost_usd", line_number
                ),
                secondary_metric=_required_text(row, "secondary_metric"),
                secondary_operator=_required_text(row, "secondary_operator"),
                secondary_limit_pct=_parse_decimal(
                    row["secondary_limit_pct"], "secondary_limit_pct", line_number
                ),
            )
        except (KeyError, ValueError) as error:
            raise DatasetError(f"Invalid marketing request at line {line_number}: {error}") from error


def _required_text(row: Mapping[str, str], key: str) -> str:
    value = row[key]
    if value is None or value == "":
        raise DatasetError(f"Required field {key} is empty")
    return value


def _parse_date(value: str, field: str, line_number: int) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise DatasetError(
            f"Invalid {field} at line {line_number}: {value!r}"
        ) from error


def _parse_decimal(value: str, field: str, line_number: int) -> Decimal:
    try:
        parsed = Decimal(value)
    except (InvalidOperation, ValueError) as error:
        raise DatasetError(
            f"Invalid {field} at line {line_number}: {value!r}"
        ) from error
    if not parsed.is_finite():
        raise DatasetError(
            f"Non-finite {field} at line {line_number}: {value!r}"
        )
    return parsed


def _parse_optional_decimal(
    value: str, field: str, line_number: int
) -> Decimal | None:
    if value == "":
        return None
    return _parse_decimal(value, field, line_number)
