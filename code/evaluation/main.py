"""Rule-based consistency evaluator; it does not measure campaign accuracy.

Run from the repository root with:
    python code/evaluation/main.py --dataset dataset --output output.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_EVEN
from pathlib import Path
from typing import Any

ROOT = Path.cwd()
if not (ROOT / "dataset").is_dir():
    ROOT = Path(__file__).resolve().parents[2]
HEADER = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json",
          "creative_recommendations_json", "comparisons_json", "evidence_refs_json", "rationale"]
JSON_FIELDS = HEADER[1:2] + HEADER[3:7]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def read_table(dataset: Path, db: str, table: str) -> list[dict[str, Any]]:
    conn = sqlite3.connect(f"file:{(dataset / db).resolve()}?mode=ro", uri=True)
    try:
        conn.row_factory = sqlite3.Row
        cursor = conn.execute(f'SELECT * FROM "{table}"')
        try:
            return [dict(row) for row in cursor.fetchall()]
        finally:
            cursor.close()
    finally:
        conn.close()


def cutoff_status(row: dict[str, Any], cutoff: date) -> str:
    definition = str(row.get("measurement_definition") or "").lower()
    if any(token in definition for token in ("partial export", "partial window", "partial measurement", "final day is incomplete", "incomplete export", "incomplete window")):
        return "partial_window"
    settles = row.get("settles_on")
    if settles and date.fromisoformat(settles) > cutoff:
        return "pending"
    return "confirmed"


def latest_by_delivery(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = row["delivery_id"]
        if key not in result or (row["reported_on"], row.get("report_id", "")) > (result[key]["reported_on"], result[key].get("report_id", "")):
            result[key] = row
    return result


def _assignment_conditions(text: str) -> set[str]:
    values: set[str] = set()
    same = re.search(r"same ([^.]+)", text, re.IGNORECASE)
    held = re.search(r"([^.]+?)\s+held fixed", text, re.IGNORECASE)
    for match in (same, held):
        if match:
            values.update(part.strip().lower() for part in
                          match.group(1).lower().replace(" and ", ", ").split(",")
                          if part.strip())
    return values


def _catalog_varied(group: list[dict[str, Any]], deliveries: dict[str, dict[str, Any]],
                    ads: dict[str, dict[str, Any]]) -> list[str]:
    arms: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for assignment in group:
        delivery = deliveries.get(assignment["delivery_id"])
        ad = ads.get(delivery.get("ad_id")) if delivery else None
        if ad:
            arms[assignment["arm_id"]].append(ad)
    if len(arms) != 2 or any(not values for values in arms.values()):
        return ["presentation; specific changed element unspecified"]
    descriptions = []
    for field, label in (("ad_copy", "ad copy"), ("cta", "cta"), ("media_path", "served asset")):
        values = [{str(ad.get(field) or "") for ad in arm_ads} for arm_ads in arms.values()]
        merged = set.union(*values)
        if len(merged) <= 1:
            continue
        if field == "media_path":
            extensions = {value.rsplit(".", 1)[-1].lower() for value in merged if "." in value}
            asset_label = "image asset" if extensions and extensions <= {"jpg", "jpeg", "png", "webp"} else "video asset" if extensions and extensions <= {"mp4", "mov", "m4v"} else label
            details = []
            for arm_id, arm_ads in sorted(arms.items()):
                for ad in arm_ads:
                    path = str(ad.get("media_path") or "")
                    details.append(f"{arm_id} {ad['ad_id']} ({path.rsplit('/', 1)[-1] or 'asset unspecified'})")
            descriptions.append(f"{asset_label}: " + " vs ".join(details))
        else:
            descriptions.append(label)
    return descriptions or ["presentation; specific changed element unspecified"]


def _report_status(row: dict[str, Any], cutoff: date) -> str:
    explicit = str(row.get("status") or "").lower()
    if explicit in {"confirmed", "pending", "unavailable", "partial_window", "projected"}:
        return explicit
    if cutoff_status(row, cutoff) == "partial_window":
        return "partial_window"
    if row.get("settles_on") and date.fromisoformat(row["settles_on"]) > cutoff:
        return "pending"
    return "confirmed"


def _latest_reports(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], bool]:
    """Keep latest per-delivery revisions; flag materially conflicting ties."""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["delivery_id"])].append(row)
    selected = []
    conflict = False
    for reports in grouped.values():
        latest_date = max(str(row["reported_on"]) for row in reports)
        tied = [row for row in reports if str(row["reported_on"]) == latest_date]
        signatures = {
            tuple(sorted((key, str(value)) for key, value in row.items()
                         if key not in {"report_id", "reported_on"}))
            for row in tied
        }
        if len(signatures) > 1:
            conflict = True
        selected.append(sorted(tied, key=lambda row: str(row.get("report_id", "")))[0])
    return selected, conflict


def _active_limit(limits: list[dict[str, Any]], scope_id: str, ad_id: str,
                  cutoff: date) -> dict[str, Any] | None:
    active = [row for row in limits if row["scope_id"] == scope_id and row["ad_id"] == ad_id
              and date.fromisoformat(row["effective_on"]) <= cutoff
              and date.fromisoformat(row["reported_on"]) <= cutoff]
    return max(active, key=lambda row: (row["effective_on"], row["reported_on"], row["limit_id"])) if active else None


def _expected_primary(request: dict[str, Any], scope_id: str, ad_id: str,
                      metric: dict[str, Any], deliveries: dict[str, dict[str, Any]],
                      outcomes: list[dict[str, Any]], limits: list[dict[str, Any]],
                      cutoff: date) -> tuple[Decimal | int | None, str, str | None]:
    """Independent raw-evidence calculation for one serialized primary metric."""
    delivery_rows = [row for row in deliveries.values()
                     if row["scope_id"] == scope_id and row["ad_id"] == ad_id
                     and date.fromisoformat(row["delivery_date"]) <= cutoff]
    if not delivery_rows:
        return None, "unavailable", "no cutoff-valid delivery evidence"
    delivery_ids = {row["delivery_id"] for row in delivery_rows}
    reports = [row for row in outcomes if row["delivery_id"] in delivery_ids
               and row["event"] == request["success_event"]
               and date.fromisoformat(row["reported_on"]) <= cutoff]
    latest, conflict = _latest_reports(reports)
    if conflict:
        return None, "unverifiable", "conflicting latest primary report revisions"
    if not latest:
        # The absence of a qualifying report at the cutoff supports only a
        # null/unavailable value; a non-null claim cannot be verified.
        return None, "unavailable", None
    statuses = {_report_status(row, cutoff) for row in latest}
    if "unavailable" in statuses:
        status = "unavailable"
    elif "projected" in statuses:
        status = "projected"
    elif "partial_window" in statuses:
        status = "partial_window"
    elif "pending" in statuses:
        status = "pending"
    else:
        status = "confirmed"
    if status in {"pending", "unavailable"}:
        value = None
        count = None
    elif any(row.get("count") is None for row in latest):
        value, status, count = None, "unavailable", None
    else:
        count = sum(int(row["count"]) for row in latest)
        spend = sum((Decimal(str(row["spend_usd"])) for row in delivery_rows), Decimal(0))
        objective = request["objective"]
        if objective == "max_confirmed_outcomes":
            value = count
        elif objective == "cost_per_outcome":
            value = (spend / Decimal(count)).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN) if count else None
            if not count:
                status = "unavailable"
        elif objective == "net_value":
            unit_value = request.get("outcome_value_usd")
            if unit_value not in (None, ""):
                value = (Decimal(str(unit_value)) * count - spend).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
            else:
                value = None
                status = "unavailable"
        else:
            return None, "unverifiable", f"unsupported objective {objective}"

        # A per-ad signed value in the request may resolve otherwise unavailable net value.
        if objective == "net_value" and value is None:
            matches = re.findall(r"\$([0-9]+(?:\.[0-9]+)?)\s*(?:per qualifying unit\s*)?(?:for\s*)?" + re.escape(ad_id) + r"\b",
                                 request.get("question", ""), flags=re.IGNORECASE)
            if matches and len(set(matches)) == 1:
                value = (Decimal(matches[0]) * count - spend).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
                status = "confirmed"

    # Signed reservation modes replace the historical value with a projection.
    question = request.get("question", "").lower()
    limit = _active_limit(limits, scope_id, ad_id, cutoff)
    quote = Decimal(str(limit["max_spend_usd"])) if limit and limit.get("max_spend_usd") is not None else None
    secondary_ok = metric.get("secondary", {}).get("status") == "confirmed" and metric.get("secondary", {}).get("meets_limit") is True
    if ("full-budget alternatives" in question and limit and quote is not None
            and quote <= Decimal(request["budget_usd"]) and secondary_ok
            and status in {"confirmed", "unavailable"} and count is not None
            and sum((Decimal(str(row["spend_usd"])) for row in delivery_rows), Decimal(0)) > 0):
        contribution = re.search(r"Contribution is \$([0-9]+(?:\.[0-9]+)?)", str(limit.get("reason") or ""), re.IGNORECASE)
        if contribution:
            historical_spend = sum((Decimal(str(row["spend_usd"])) for row in delivery_rows), Decimal(0))
            projected = int((quote * count / historical_spend).to_integral_value(rounding=ROUND_DOWN))
            incentive = Decimal(str(request.get("incentive_cost_usd") or "0"))
            value = ((Decimal(contribution.group(1)) - incentive) * projected - quote).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
            status = "projected"
    elif (("no partial blocks" in question or "signed indivisible booking" in question)
          and limit and quote is not None and quote <= Decimal(request["budget_usd"])
          and secondary_ok and status == "confirmed" and count is not None):
        historical_spend = sum((Decimal(str(row["spend_usd"])) for row in delivery_rows), Decimal(0))
        if historical_spend > 0:
            value = int((quote * count / historical_spend).to_integral_value(rounding=ROUND_DOWN))
            status = "projected"
    return value, status, None


def evaluate(dataset: Path, output: Path) -> tuple[list[tuple[str, str, list[str]]], dict[str, int]]:
    requests = {r["case_id"]: r for r in read_csv(dataset / "marketing_requests.csv")}
    rows = read_csv(output)
    scopes = {r["scope_id"]: r for r in read_table(dataset, "case_scopes.sqlite", "case_scopes")}
    ads = {r["ad_id"]: r for r in read_table(dataset, "ads.sqlite", "ads")}
    deliveries = {r["delivery_id"]: r for r in read_table(dataset, "delivery_report.sqlite", "delivery_report")}
    outcomes = read_table(dataset, "outcome_reports.sqlite", "outcome_reports")
    secondary = read_table(dataset, "secondary_reports.sqlite", "secondary_reports")
    limits = read_table(dataset, "ad_limits.sqlite", "ad_limits")
    tests = read_table(dataset, "ab_tests.sqlite", "ab_tests")
    segments = {r["segment_report_id"]: r for r in read_table(dataset, "video_segment_metrics.sqlite", "video_segment_metrics")}
    outcome_by_id = {r["report_id"]: r for r in outcomes}
    secondary_by_id = {r["report_id"]: r for r in secondary}
    test_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in tests:
        test_groups[row["comparison_id"]].append(row)
    delivery_reports: dict[str, list[dict[str, Any]]] = defaultdict(list)
    secondary_reports: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in outcomes: delivery_reports[row["delivery_id"]].append(row)
    for row in secondary: secondary_reports[row["delivery_id"]].append(row)

    verdicts = []
    counters = defaultdict(int)
    seen = set()
    for row in rows:
        case = row.get("case_id", "")
        issues: list[str] = []
        if case not in requests:
            issues.append("case_id is absent from scored requests")
            verdicts.append((case or "<blank>", "REVIEW", issues)); continue
        request = requests[case]
        cutoff = date.fromisoformat(request["as_of"])
        if case in seen: issues.append("duplicate case_id")
        seen.add(case)
        vals: dict[str, Any] = {}
        for field in JSON_FIELDS:
            try:
                value = json.loads(row[field])
                if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
                    raise ValueError("expected array of objects")
                vals[field] = value
            except Exception:
                issues.append(f"{field} is not a JSON array of objects")
                vals[field] = []

        ref_ids = {r.get("source_id") for r in vals["evidence_refs_json"]}
        if not row.get("rationale", "").strip(): issues.append("rationale is empty")
        try:
            allocated = sum((Decimal(str(a["allocation_usd"])) for a in vals["allocations_json"]), Decimal(0))
            unallocated = Decimal(row["unallocated_budget_usd"])
            if allocated < 0 or unallocated < 0 or allocated + unallocated != Decimal(request["budget_usd"]):
                issues.append("allocation and unallocated amounts do not reconcile to request budget")
        except (InvalidOperation, KeyError, TypeError):
            issues.append("allocation amounts are missing or invalid")

        metric_map = {(m.get("scope", {}).get("scope_id"), m.get("ad_variant_id")): m for m in vals["decision_metrics_json"]}
        # Recompute every serialized primary value from raw source rows. This path
        # intentionally does not import or call the production metric validator.
        for metric in vals["decision_metrics_json"]:
            scope_id = metric.get("scope", {}).get("scope_id")
            ad_id = metric.get("ad_variant_id")
            primary = metric.get("primary") or {}
            if not scope_id or not ad_id or not isinstance(primary, dict):
                issues.append("primary metric is missing its scope, ad, or object")
                continue
            expected, expected_status, reason = _expected_primary(
                request, scope_id, ad_id, metric, deliveries, outcomes, limits, cutoff
            )
            if reason:
                issues.append(f"primary {ad_id}/{scope_id} unverifiable: {reason}")
                continue
            try:
                actual = None if primary.get("value") is None else Decimal(str(primary["value"]))
                expected_decimal = None if expected is None else Decimal(str(expected))
                if expected_decimal is None and actual is not None:
                    issues.append(f"primary {ad_id}/{scope_id} claims a value without cutoff-valid supporting evidence")
                if actual != expected_decimal:
                    issues.append(f"primary {ad_id}/{scope_id} value {actual} does not match independently recomputed {expected_decimal}")
                if primary.get("status") != expected_status:
                    issues.append(f"primary {ad_id}/{scope_id} status {primary.get('status')} does not match evidence status {expected_status}")
                if primary.get("name") != request["objective"]:
                    issues.append(f"primary {ad_id}/{scope_id} objective name does not match request")
            except (InvalidOperation, TypeError, KeyError):
                issues.append(f"primary {ad_id}/{scope_id} value is invalid")
        allocation_by_scope: dict[str, Decimal] = defaultdict(Decimal)
        for allocation in vals["allocations_json"]:
            ad_id = allocation.get("ad_variant_id")
            scope_id = allocation.get("scope", {}).get("scope_id")
            scope = scopes.get(scope_id)
            ad = ads.get(ad_id)
            if not scope or scope.get("case_id") != case or scope.get("eligible") not in (1, "1", True):
                issues.append(f"allocation {ad_id}/{scope_id} uses a missing, ineligible, or other-case scope")
                continue
            if not ad or ad.get("campaign_id") != request["campaign_id"] or ad.get("ad_source") != "campaign":
                issues.append(f"allocation {ad_id}/{scope_id} is not a client campaign ad")
            try:
                amount = Decimal(str(allocation["allocation_usd"]))
                allocation_by_scope[scope_id] += amount
                if scope.get("max_spend_usd") is not None and amount > Decimal(str(scope["max_spend_usd"])):
                    issues.append(f"allocation {ad_id}/{scope_id} exceeds scope spend cap")
                active_limits = [x for x in limits if x["scope_id"] == scope_id and x["ad_id"] == ad_id and date.fromisoformat(x["effective_on"]) <= cutoff and date.fromisoformat(x["reported_on"]) <= cutoff]
                if active_limits:
                    latest = max(active_limits, key=lambda x: (x["effective_on"], x["reported_on"], x["limit_id"]))
                    if latest["max_spend_usd"] is not None and amount > Decimal(str(latest["max_spend_usd"])):
                        issues.append(f"allocation {ad_id}/{scope_id} exceeds active ad limit")
                    if latest["remaining_capacity"] == 0:
                        issues.append(f"allocation {ad_id}/{scope_id} has zero remaining capacity")
            except (InvalidOperation, KeyError, TypeError):
                issues.append(f"allocation {ad_id}/{scope_id} amount is invalid")
            metric = metric_map.get((scope_id, ad_id))
            if not metric:
                issues.append(f"allocation {ad_id}/{scope_id} has no corresponding decision metric")
            elif metric.get("secondary", {}).get("status") != "confirmed" or metric.get("secondary", {}).get("meets_limit") is not True:
                issues.append(f"allocation {ad_id}/{scope_id} lacks confirmed secondary-limit evidence")
            if not any(d["scope_id"] == scope_id and d["ad_id"] == ad_id and date.fromisoformat(d["delivery_date"]) <= cutoff for d in deliveries.values()):
                issues.append(f"allocation {ad_id}/{scope_id} has no eligible pre-cutoff delivery history")
        for scope_id, amount in allocation_by_scope.items():
            cap = scopes.get(scope_id, {}).get("max_spend_usd")
            if cap is not None and amount > Decimal(str(cap)):
                issues.append(f"combined allocations exceed shared scope cap for {scope_id}")

        # Every citation must resolve inside this request and be available by as_of.
        for source_id in ref_ids:
            if source_id == case: continue
            if source_id in scopes:
                if scopes[source_id]["case_id"] != case: issues.append(f"citation {source_id} belongs to another case")
            elif source_id in ads:
                if ads[source_id]["campaign_id"] != request["campaign_id"]: issues.append(f"citation {source_id} belongs to another campaign")
            elif source_id in deliveries:
                d = deliveries[source_id]
                if d["scope_id"] not in scopes or scopes[d["scope_id"]]["case_id"] != case or d["ad_id"] not in ads or ads[d["ad_id"]]["campaign_id"] != request["campaign_id"] or date.fromisoformat(d["delivery_date"]) > cutoff:
                    issues.append(f"citation {source_id} is out of case, campaign, or cutoff")
            elif source_id in outcome_by_id or source_id in secondary_by_id:
                report = outcome_by_id.get(source_id) or secondary_by_id[source_id]
                d = deliveries.get(report["delivery_id"])
                if (not d or d["scope_id"] not in scopes or scopes[d["scope_id"]]["case_id"] != case
                        or d["ad_id"] not in ads or ads[d["ad_id"]]["campaign_id"] != request["campaign_id"]
                        or date.fromisoformat(d["delivery_date"]) > cutoff or date.fromisoformat(report["reported_on"]) > cutoff):
                    issues.append(f"citation {source_id} is out of case or cutoff")
            elif source_id.startswith("ad-limit"):
                match = next((x for x in limits if x["limit_id"] == source_id), None)
                if not match or date.fromisoformat(match["effective_on"]) > cutoff or date.fromisoformat(match["reported_on"]) > cutoff:
                    issues.append(f"citation {source_id} is missing or post-cutoff")
            elif source_id in test_groups:
                assignments = test_groups[source_id]
                if (any(date.fromisoformat(t["reported_on"]) > cutoff for t in assignments)
                        or any(t["delivery_id"] not in deliveries
                               or deliveries[t["delivery_id"]]["scope_id"] not in scopes
                               or scopes[deliveries[t["delivery_id"]]["scope_id"]]["case_id"] != case
                               or ads.get(deliveries[t["delivery_id"]]["ad_id"], {}).get("campaign_id") != request["campaign_id"]
                               for t in assignments)):
                    issues.append(f"comparison citation {source_id} is invalid for this case, campaign, or cutoff")
            elif source_id in segments:
                seg = segments[source_id]
                d = deliveries.get(seg["delivery_id"])
                if (not d or d["scope_id"] not in scopes or scopes[d["scope_id"]]["case_id"] != case
                        or ads.get(d["ad_id"], {}).get("campaign_id") != request["campaign_id"]
                        or date.fromisoformat(d["delivery_date"]) > cutoff
                        or date.fromisoformat(seg["reported_on"]) > cutoff):
                    issues.append(f"creative citation {source_id} is out of case or cutoff")
            else:
                issues.append(f"citation {source_id} does not resolve to a supplied source")

        for creative in vals["creative_recommendations_json"]:
            sid = creative.get("source_id")
            seg = segments.get(sid)
            if not seg or sid not in ref_ids:
                issues.append("creative recommendation lacks a cited video segment record")
                continue
            delivery = deliveries[seg["delivery_id"]]
            ad = ads.get(delivery["ad_id"])
            if creative.get("ad_variant_id") != delivery["ad_id"] or not ad or not str(ad.get("media_path", "")).lower().endswith((".mp4", ".mov", ".m4v")):
                issues.append(f"creative recommendation {sid} does not match the catalogued video")
            if seg["playbacks_at_start"] <= 0 or seg["cta_clicks"] is None:
                issues.append(f"creative segment {sid} lacks a usable engagement denominator")
            expected_start = _timestamp(seg["segment_start_ms"]); expected_end = _timestamp(seg["segment_end_ms"])
            if creative.get("reference") != f"{expected_start}–{expected_end}":
                issues.append(f"creative recommendation {sid} timestamp does not match segment bounds")
            reason = creative.get("reason", "")
            if str(seg["cta_clicks"]) not in reason or str(seg["playbacks_at_start"]) not in reason or "engagement evidence only" not in reason:
                issues.append(f"creative recommendation {sid} overstates or omits its supporting engagement counts")

        for comparison in vals["comparisons_json"]:
            cid = comparison.get("comparison_id")
            group = test_groups.get(cid, [])
            if comparison.get("status") != "analyzed" or not group or cid not in ref_ids:
                issues.append(f"comparison {cid} lacks a completed cited assignment")
                continue
            arm_ids = sorted({x["arm_id"] for x in group})
            if sorted(comparison.get("arms", [])) != arm_ids or len(arm_ids) != 2:
                issues.append(f"comparison {cid} arm list does not match its assignments")
            if not all(_randomized(x["assignment_method"]) for x in group):
                issues.append(f"comparison {cid} uses an assignment not explicitly identified as randomized")
            comp_deliveries = [deliveries.get(x["delivery_id"]) for x in group]
            if any(not d for d in comp_deliveries) or len({d["scope_id"] for d in comp_deliveries if d}) != 1 or len({d["delivery_date"] for d in comp_deliveries if d}) != 1:
                issues.append(f"comparison {cid} does not hold scope and delivery date constant")
            changes = set()
            fixed_sets = []
            generic_change = all(
                "changed the presentation" in str(x["changed_element"]).lower()
                for x in group
            )
            for assignment in group:
                change_match = re.search(r"(?:changed|change) (?:from|to) ([^.]+)", assignment["changed_element"], re.IGNORECASE)
                change = change_match.group(1).strip().rstrip(" .") if change_match else assignment["changed_element"].strip()
                changes.add(change)
                fixed_match = re.search(r"shared ([^.]+)", assignment["held_fixed"], re.IGNORECASE)
                if fixed_match:
                    fixed_sets.append({part.strip().lower() for part in fixed_match.group(1).split(",") if part.strip()})
                else:
                    parsed_conditions = _assignment_conditions(assignment["held_fixed"])
                    if parsed_conditions:
                        fixed_sets.append(parsed_conditions)
            if generic_change:
                expected_varied = _catalog_varied(group, deliveries, ads)
                if comparison.get("varied") != expected_varied:
                    issues.append(f"comparison {cid} varied element does not match served ad catalog")
                catalog_by_arm: dict[str, list[dict[str, Any]]] = defaultdict(list)
                for assignment in group:
                    delivery = deliveries.get(assignment["delivery_id"])
                    ad = ads.get(delivery.get("ad_id")) if delivery else None
                    if ad:
                        catalog_by_arm[assignment["arm_id"]].append(ad)
                    if not delivery or not delivery.get("ad_id") or delivery["ad_id"] not in ref_ids:
                        issues.append(f"comparison {cid} omits catalog ad citation for {assignment['delivery_id']}")
                fixed = set.intersection(*fixed_sets) if fixed_sets else set()
                all_ads = [ad for arm_ads in catalog_by_arm.values() for ad in arm_ads]
                if len(catalog_by_arm) == 2 and all(catalog_by_arm.values()):
                    for field, label in (("ad_copy", "ad copy"), ("cta", "cta")):
                        if len({str(ad.get(field) or "") for ad in all_ads}) == 1:
                            fixed.add(label)
                fixed.add("spend control unspecified")
                expected_fixed = sorted(fixed)
            else:
                if len(changes) != 1 or comparison.get("varied") != [next(iter(changes))]:
                    issues.append(f"comparison {cid} varied element does not match its assignment records")
                expected_fixed = sorted(set.intersection(*fixed_sets)) if fixed_sets else []
            if comparison.get("held_fixed") != expected_fixed:
                issues.append(f"comparison {cid} held-fixed list is not supported by assignment records")
            finding = comparison.get("finding", "").lower()
            if ("descriptive only" not in finding or "no significance" not in finding
                    or "causal uplift inferred" not in finding
                    or "statistically significant" in finding):
                issues.append(f"comparison {cid} makes or fails to disclaim an unsupported inferential claim")
            for item in group:
                did = item["delivery_id"]
                if did not in ref_ids: issues.append(f"comparison {cid} omits delivery citation {did}")
                for report in delivery_reports[did]:
                    if report["event"] == request["success_event"] and date.fromisoformat(report["reported_on"]) <= cutoff and report["report_id"] not in ref_ids:
                        issues.append(f"comparison {cid} omits primary report citation {report['report_id']}")
                for report in secondary_reports[did]:
                    if report["metric"] == request["secondary_metric"] and date.fromisoformat(report["reported_on"]) <= cutoff and report["report_id"] not in ref_ids:
                        issues.append(f"comparison {cid} omits secondary report citation {report['report_id']}")
            # Recompute the exact arm figures in the finding from the cited raw rows.
            finding = comparison.get("finding", "")
            for arm_id in arm_ids:
                assignments = [x for x in group if x["arm_id"] == arm_id]
                ids = {x["delivery_id"] for x in assignments}
                arm_deliveries = [deliveries[x] for x in ids]
                spend = sum((Decimal(str(x["spend_usd"])) for x in arm_deliveries), Decimal(0))
                out_rows = [x for did in ids for x in delivery_reports[did]
                            if x["event"] == request["success_event"] and date.fromisoformat(x["reported_on"]) <= cutoff]
                sec_rows = [x for did in ids for x in secondary_reports[did]
                            if x["metric"] == request["secondary_metric"] and date.fromisoformat(x["reported_on"]) <= cutoff]
                out_latest = latest_by_delivery(out_rows)
                sec_latest = latest_by_delivery(sec_rows)
                count = sum(int(x["count"]) for x in out_latest.values())
                numerator = sum(int(x["numerator"]) for x in sec_latest.values())
                denominator = sum(int(x["denominator"]) for x in sec_latest.values())
                if not ids or len(out_latest) != len(ids) or len(sec_latest) != len(ids) or denominator <= 0:
                    issues.append(f"comparison {cid}/{arm_id} does not have complete raw KPI records")
                    continue
                if any(cutoff_status(x, cutoff) != "confirmed" for x in out_rows + sec_rows):
                    issues.append(f"comparison {cid}/{arm_id} includes unsettled or partial KPI evidence")
                if request["objective"] == "cost_per_outcome":
                    if count == 0:
                        issues.append(f"comparison {cid}/{arm_id} has zero outcomes for cost per outcome")
                        continue
                    primary = spend / count; unit = "USD"
                    primary_text = f"{arm_id}: {primary:.2f} {unit} primary"
                elif request["objective"] == "max_confirmed_outcomes":
                    primary = count; unit = "count"
                    primary_text = f"{arm_id}: {primary} {unit} primary"
                else:
                    if not request.get("outcome_value_usd"):
                        issues.append(f"comparison {cid}/{arm_id} lacks a primary outcome value")
                        continue
                    primary = Decimal(request["outcome_value_usd"]) * count - spend; unit = "USD"
                    primary_text = f"{arm_id}: {primary:.2f} {unit} primary"
                rate = Decimal(numerator) * 100 / Decimal(denominator)
                figures = [primary_text, f"{rate:.2f}% {request['secondary_metric']} ({numerator}/{denominator})",
                           f"spend ${spend:.2f}, {count} qualifying outcomes"]
                if any(figure not in finding for figure in figures):
                    issues.append(f"comparison {cid}/{arm_id} finding does not match recomputed spend, outcome, or secondary counts")
            outcome_stages = {x["stage"] for x in outcomes if x["delivery_id"] in {a["delivery_id"] for a in group} and x["event"] == request["success_event"] and date.fromisoformat(x["reported_on"]) <= cutoff}
            secondary_windows = {x["window_days"] for x in secondary if x["delivery_id"] in {a["delivery_id"] for a in group} and x["metric"] == request["secondary_metric"] and date.fromisoformat(x["reported_on"]) <= cutoff}
            if len(outcome_stages) != 1 or len(secondary_windows) != 1:
                issues.append(f"comparison {cid} does not use one consistent outcome stage and secondary window")

        verdict = "PASS" if not issues else "REVIEW"
        verdicts.append((case, verdict, sorted(set(issues))))
        counters[verdict] += 1
    if set(requests) - seen:
        counters["missing_cases"] = len(set(requests) - seen)
    counters["extra_rows"] = max(0, len(rows) - len(requests))
    return verdicts, dict(counters)


def _randomized(value: str) -> bool:
    text = value.lower()
    return "random" in text and not any(part in text for part in ("non-random", "not random", "without random", "not randomized"))


def _timestamp(ms: int) -> str:
    seconds, millis = divmod(ms, 1000); minutes, seconds = divmod(seconds, 60)
    return f"{minutes:02d}:{seconds:02d}" + (f".{millis // 100}" if millis else "")


def write_report(path: Path, verdicts, counts) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Full-run evaluation", "", "## Scope and method", "",
             "This deterministic evaluator checks output contract integrity, exact case coverage, budget reconciliation, eligible campaign scopes and ads, active caps, independently recomputed primary metrics from cutoff-valid source rows (including revision and projection rules), citation resolution and cutoffs, timestamped creative evidence, and comparison assignment/report lineage. It reports **internal consistency only**. The challenge pack provides no independent per-case ground truth, so PASS is not accuracy, effectiveness, or endorsement of the recommendation. It does not calculate accuracy or a quality score.", "",
             "Verdicts are `PASS` when these rule checks find no issue and `REVIEW` when at least one check fails. All issue reasons are shown. The evaluator also writes `evaluation/decision_traces.jsonl`, one evidence-linked decision record per case; it is not a hidden internal tool-call trace. Reproduce with `python code/evaluation/main.py --dataset dataset --output output.csv`.", "",
             "## Aggregate results", "", f"- Scored cases evaluated: {len(verdicts)}", f"- PASS: {counts.get('PASS', 0)}", f"- REVIEW: {counts.get('REVIEW', 0)}", f"- Missing cases: {counts.get('missing_cases', 0)}", f"- Extra rows: {counts.get('extra_rows', 0)}", "", "## Per-case verdicts", "", "| case_id | Verdict | Findings |", "|---|---|---|"]
    for case, verdict, issues in verdicts:
        reason = "; ".join(issues) if issues else "All implemented consistency checks passed; no ground-truth accuracy claim."
        escaped_reason = reason.replace("|", "\\|")
        lines.append(f"| {case} | {verdict} | {escaped_reason} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_case_traces(path: Path, dataset: Path, output: Path, verdicts) -> None:
    requests = {r["case_id"]: r for r in read_csv(dataset / "marketing_requests.csv")}
    plans = {r["case_id"]: r for r in read_csv(output)}
    verdict_map = {case: (verdict, issues) for case, verdict, issues in verdicts}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for case_id in sorted(verdict_map):
            request = requests[case_id]; plan = plans[case_id]
            record = {
                "case_id": case_id,
                "as_of": request["as_of"],
                "campaign_id": request["campaign_id"],
                "budget_usd": request["budget_usd"],
                "verdict": verdict_map[case_id][0],
                "findings": verdict_map[case_id][1],
                "evidence_refs": json.loads(plan["evidence_refs_json"]),
                "allocations": json.loads(plan["allocations_json"]),
                "decision_metrics": json.loads(plan["decision_metrics_json"]),
                "creative_recommendations": json.loads(plan["creative_recommendations_json"]),
                "comparisons": json.loads(plan["comparisons_json"]),
                "trace_type": "evaluator-generated decision/evidence record; not an internal tool-call trace",
            }
            handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="dataset")
    parser.add_argument("--output", default="output.csv")
    parser.add_argument("--report", default="code/evaluation/evaluation.md")
    parser.add_argument("--trace", default="code/evaluation/decision_traces.jsonl")
    args = parser.parse_args()
    dataset = (ROOT / args.dataset).resolve()
    output = (ROOT / args.output).resolve()
    verdicts, counts = evaluate(dataset, output)
    write_report((ROOT / args.report).resolve(), verdicts, counts)
    write_case_traces((ROOT / args.trace).resolve(), dataset, output, verdicts)
    print(json.dumps({"cases": len(verdicts), **counts}, sort_keys=True))
    if counts.get("REVIEW", 0) or counts.get("missing_cases", 0) or counts.get("extra_rows", 0):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
