"""Conservative summaries of completed, randomized comparisons."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
import re
from typing import Any, Mapping

from code.data_loader import MarketingRequest
from code.temporal_filter import TemporalEvidence


class ComparisonAnalyzer:
    """Report observed arm outcomes only for complete randomized comparisons."""

    def analyze(self, request: MarketingRequest, evidence: TemporalEvidence) -> tuple[dict[str, Any], ...]:
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        delivery_by_id = {row["delivery_id"]: row for row in evidence.deliveries}
        for row in getattr(evidence, "ab_tests", ()):
            if row["delivery_id"] in delivery_by_id:
                grouped[row["comparison_id"]].append(row)

        results = []
        for comparison_id, rows in sorted(grouped.items()):
            arms: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for row in rows:
                arms[row["arm_id"]].append(row)
            if len(arms) != 2 or not all(self._is_randomized(r["assignment_method"]) for r in rows):
                continue
            scopes = {delivery_by_id[r["delivery_id"]]["scope_id"] for r in rows}
            dates = {delivery_by_id[r["delivery_id"]]["delivery_date"] for r in rows}
            if len(scopes) != 1 or len(dates) != 1:
                continue
            arm_data = []
            valid = True
            for arm_id, assignments in sorted(arms.items()):
                delivery_ids = {r["delivery_id"] for r in assignments}
                delivery_rows = [delivery_by_id[d] for d in sorted(delivery_ids)]
                spends = [Decimal(str(d["spend_usd"])) for d in delivery_rows if d["spend_usd"] is not None]
                outcome_rows = [r for r in evidence.outcomes if r.row["delivery_id"] in delivery_ids and r.row["event"] == request.success_event]
                secondary_rows = [r for r in evidence.secondary if r.row["delivery_id"] in delivery_ids and r.row["metric"] == request.secondary_metric]
                if (len(spends) != len(delivery_rows) or not outcome_rows or not secondary_rows
                    or any(r.status.value != "confirmed" for r in outcome_rows + secondary_rows)):
                    valid = False
                    break
                # Use only settled outcome snapshots and the latest report per delivery.
                outcomes = self._latest_by_delivery(outcome_rows)
                secondary = self._latest_by_delivery(secondary_rows)
                if len(outcomes) != len(delivery_ids) or len(secondary) != len(delivery_ids):
                    valid = False
                    break
                spend = sum(spends, Decimal("0"))
                count = sum(int(r.row["count"]) for r in outcomes)
                if request.objective == "cost_per_outcome":
                    primary_value = (spend / count) if count else None
                    primary_unit = "USD"
                elif request.objective == "max_confirmed_outcomes":
                    primary_value, primary_unit = count, "count"
                else:
                    if request.outcome_value_usd is None:
                        valid = False
                        break
                    primary_value, primary_unit = request.outcome_value_usd * count - spend, "USD"
                numerator = sum(int(r.row["numerator"]) for r in secondary)
                denominator = sum(int(r.row["denominator"]) for r in secondary)
                if denominator <= 0 or primary_value is None:
                    valid = False
                    break
                rate = Decimal(numerator) * 100 / Decimal(denominator)
                meets = self._meets(rate, request.secondary_operator, request.secondary_limit_pct)
                stages = {r.row["stage"] for r in outcomes}
                windows = {r.row["window_days"] for r in secondary}
                arm_data.append((arm_id, delivery_ids, spend, count, primary_value, primary_unit, rate, numerator, denominator, meets, stages, windows))
            if not valid or len(arm_data) != 2:
                continue
            if (len(set().union(*(item[10] for item in arm_data))) != 1
                    or len(set().union(*(item[11] for item in arm_data))) != 1):
                continue
            changed = {self._changed_description(r["changed_element"]) for r in rows}
            changed.discard("")
            fixed = {self._fixed_description(r["held_fixed"]) for r in rows}
            fixed.discard("")
            generic_change = all(
                "changed the presentation" in str(r["changed_element"]).lower()
                for r in rows
            )
            catalog = {row["ad_id"]: row for row in getattr(evidence, "ads", ())}
            if generic_change:
                varied = self._catalog_varied(arm_data, delivery_by_id, catalog)
            else:
                if len(changed) != 1:
                    continue
                varied = [next(iter(changed))]
            if not varied:
                continue
            held_conditions = set.intersection(*(set(value) for value in fixed)) if fixed else set()
            if generic_change:
                arm_values: dict[str, list[dict[str, Any]]] = {}
                for arm_id, delivery_ids, *_ in arm_data:
                    arm_values[arm_id] = [catalog[delivery_by_id[did]["ad_id"]]
                                          for did in delivery_ids
                                          if delivery_by_id[did].get("ad_id") in catalog]
                if len(arm_values) == 2 and all(arm_values.values()):
                    for field, label in (("ad_copy", "ad copy"), ("cta", "cta")):
                        values = [{str(ad.get(field) or "") for ad in arm_ads}
                                  for arm_ads in arm_values.values()]
                        if len(set.union(*values)) == 1:
                            held_conditions.add(label)
                held_conditions.add("spend control unspecified")
            if not held_conditions:
                continue
            held = sorted(held_conditions)
            arm_findings = []
            for arm_id, deliveries, spend, count, pval, punit, rate, num, den, meets, _, _ in arm_data:
                ptext = f"{pval:.2f} {punit}" if isinstance(pval, Decimal) else f"{pval} {punit}"
                arm_findings.append(f"{arm_id}: {ptext} primary; {rate:.2f}% {request.secondary_metric} ({num}/{den}), limit {'met' if meets else 'missed'}; spend ${spend:.2f}, {count} qualifying outcomes, deliveries {', '.join(sorted(deliveries))}")
            results.append({"status": "analyzed", "comparison_id": comparison_id,
                "arms": [item[0] for item in arm_data], "varied": varied, "held_fixed": held,
                "finding": "Observed results (descriptive only; no significance or causal uplift inferred): " + "; ".join(arm_findings) + "."})
        return tuple(results)

    @staticmethod
    def _changed_description(text: str) -> str:
        match = re.search(r"(?:changed|change) (?:from|to) ([^.]+)", text, re.IGNORECASE)
        if match:
            return match.group(1).strip().rstrip(" .")
        # Exact matching is safe for concise, structured change labels.
        return text.strip() if len(text) < 120 else ""

    @staticmethod
    def _catalog_varied(arm_data, deliveries, ads) -> list[str]:
        arms: list[tuple[str, list[dict[str, Any]]]] = []
        for arm_id, delivery_ids, *_ in arm_data:
            arm_ads = [ads[deliveries[did]["ad_id"]] for did in sorted(delivery_ids)
                       if deliveries[did].get("ad_id") in ads]
            if not arm_ads:
                return ["presentation; specific changed element unspecified"]
            arms.append((arm_id, arm_ads))
        descriptions = []
        for field, label in (("ad_copy", "ad copy"), ("cta", "cta"), ("media_path", "served asset")):
            values = [{str(ad.get(field) or "") for ad in arm_ads} for _, arm_ads in arms]
            if len(set.union(*values)) <= 1:
                continue
            if field == "media_path":
                extensions = {value.rsplit(".", 1)[-1].lower() for value in set.union(*values) if "." in value}
                asset_label = "image asset" if extensions and extensions <= {"jpg", "jpeg", "png", "webp"} else "video asset" if extensions and extensions <= {"mp4", "mov", "m4v"} else label
                arm_details = []
                for arm_id, arm_ads in arms:
                    for ad in arm_ads:
                        path = str(ad.get("media_path") or "")
                        arm_details.append(f"{arm_id} {ad['ad_id']} ({path.rsplit('/', 1)[-1] or 'asset unspecified'})")
                descriptions.append(f"{asset_label}: " + " vs ".join(arm_details))
            else:
                descriptions.append(label)
        return descriptions or ["presentation; specific changed element unspecified"]

    @staticmethod
    def _is_randomized(method: str) -> bool:
        normalized = method.lower()
        return "random" in normalized and not any(
            marker in normalized for marker in ("non-random", "not random", "without random", "not randomized")
        )

    @staticmethod
    def _fixed_description(text: str) -> tuple[str, ...]:
        match = re.search(r"shared ([^.]+)", text, re.IGNORECASE)
        if match:
            return tuple(sorted(part.strip().lower() for part in match.group(1).split(",") if part.strip()))
        same = re.search(r"same ([^.]+)", text, re.IGNORECASE)
        fixed = re.search(r"([^.]+?)\s+held fixed", text, re.IGNORECASE)
        values = []
        if same:
            values.extend(same.group(1).lower().replace(" and ", ", ").split(","))
        if fixed:
            values.extend(fixed.group(1).lower().replace(" and ", ", ").split(","))
        return tuple(sorted(value.strip() for value in values if value.strip()))

    @staticmethod
    def _latest_by_delivery(records):
        latest = {}
        for record in records:
            key = record.row["delivery_id"]
            current = latest.get(key)
            if current is None or (record.row["reported_on"], record.row["report_id"]) > (current.row["reported_on"], current.row["report_id"]):
                latest[key] = record
        return tuple(latest.values())

    @staticmethod
    def _meets(value: Decimal, operator: str, limit: Decimal) -> bool:
        return {"<=": value <= limit, "<": value < limit, ">=": value >= limit,
                ">": value > limit, "==": value == limit, "=": value == limit}[operator]
