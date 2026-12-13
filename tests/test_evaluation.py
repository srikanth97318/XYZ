from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from code.evaluation.main import evaluate, read_csv


ROOT = Path(__file__).resolve().parents[1]


class PrimaryMetricEvaluatorTests(unittest.TestCase):
    def test_valid_output_covers_each_objective_and_projection_modes(self) -> None:
        verdicts, counts = evaluate(ROOT / "dataset", ROOT / "output.csv")
        self.assertEqual(counts.get("REVIEW", 0), 0)
        self.assertEqual(counts.get("PASS"), 500)
        requests = {row["case_id"]: row for row in read_csv(ROOT / "dataset/marketing_requests.csv")}
        output = {row["case_id"]: row for row in read_csv(ROOT / "output.csv")}
        objectives = {row["objective"] for row in requests.values()}
        self.assertEqual(objectives, {"cost_per_outcome", "max_confirmed_outcomes", "net_value"})
        projected_full_block = projected_full_budget = False
        for case_id, request in requests.items():
            metrics = json.loads(output[case_id]["decision_metrics_json"])
            for metric in metrics:
                if metric["primary"]["status"] != "projected":
                    continue
                question = request["question"].lower()
                projected_full_budget |= "full-budget alternatives" in question
                projected_full_block |= "no partial blocks" in question or "signed indivisible booking" in question
        self.assertTrue(projected_full_block)
        self.assertTrue(projected_full_budget)
        self.assertEqual(len(verdicts), 500)

    def test_incorrect_primary_value_is_rejected(self) -> None:
        rows = read_csv(ROOT / "output.csv")
        target = next(row for row in rows if row["case_id"] == "case_36")
        metrics = json.loads(target["decision_metrics_json"])
        allocation = next(item for item in json.loads(target["allocations_json"])
                          if item["ad_variant_id"] == "ad_09")
        scope_id = allocation["scope"]["scope_id"]
        primary = next(metric["primary"] for metric in metrics
                       if metric["ad_variant_id"] == "ad_09"
                       and metric["scope"]["scope_id"] == scope_id)
        primary["value"] = 987654321
        target["decision_metrics_json"] = json.dumps(metrics, separators=(",", ":"))
        with tempfile.TemporaryDirectory() as temp_dir:
            mutated = Path(temp_dir) / "mutated.csv"
            with mutated.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
            verdicts, counts = evaluate(ROOT / "dataset", mutated)
        case_verdict = next(item for item in verdicts if item[0] == "case_36")
        self.assertEqual(case_verdict[1], "REVIEW")
        self.assertTrue(any(f"primary ad_09/{scope_id}" in issue and "does not match independently recomputed" in issue
                            for issue in case_verdict[2]))
        self.assertEqual(counts.get("REVIEW"), 1)


if __name__ == "__main__":
    unittest.main()
