# Targeted adversarial review — December 2026 Orchestrate

Review date: 2026-12-13. This review did not edit production code, tests, evaluator code, output, or archives. It inspected the current implementation/output, ran read-only dataset checks, and used temporary mutated CSVs under `/tmp` to probe evaluator coverage.

## Summary

- **High priority:** `case_293` and `case_442` ask the agent to choose among fixed, overlapping booking options with supplied outcome projections. The interpreter classifies both as standard divisible allocation. Output instead prorates the budget into `$62` and `$58` placements, which are not the stated options.
- **High priority:** `case_570` asks for a wording edit under a caption-only placement, but the creative analyzer recommends opening a video. The active cutoff-valid note explicitly says to attach no image or video.
- **High priority:** six completed comparisons emit a generic varied label and no held-fixed elements, even though their assignment records state held conditions and their catalogued creative assets identify what differed.
- **High priority:** the evaluator can return 500 PASS after a supported primary metric is replaced with an impossible value. Its PASS result does not establish metric correctness or request-specific plan compliance.
- **Medium priority:** `case_237` asks which exact on-screen wording must be retained. The recommendation omits the required wording and targets a different variant ID from the funded ad.

No separate counterexample to the standard greedy allocator’s economics was found under its constant-utility-per-dollar model. Its greedy ordering is exact under that model. That model assumes historical response rates remain linear as spend increases; no response curve or saturation evidence is provided.

## Findings

### 1. Fixed, overlapping booking menu treated as divisible spend

**Severity: High (P1).**

**Cases:** `case_293`, `case_442`.

**Affected code:** [`code/case_interpreter.py`](/workspaces/XYZ/code/case_interpreter.py:37), `CaseInterpreter.interpret`; [`code/allocation_optimizer.py`](/workspaces/XYZ/code/allocation_optimizer.py:50), `AllocationOptimizer._optimize_standard`.

**Expected:** respect the explicitly fixed menu, its overlap rules, supplied qualifying counts, and the request’s account or market secondary constraints. The two requests say the bookings “cannot be prorated.”

**Actual:** `CaseInterpreter` recognizes only “no partial blocks” / “signed indivisible booking” and “full-budget alternatives.” These prompts match none, so the optimizer uses historical rates and per-pair constraints. Both outputs allocate `$62` to Seattle `ad_13` and `$58` to Boston `ad_12`.

**Reproducible evidence:**

- `case_293` supplies Seattle `$60` / 12 orders / 3 uninstalls from 20 installs; Boston `$60` / 8 orders / 1 uninstall from 20; bundle `$42 + $58` / 17 orders / 2 uninstalls from 30. Its combined account-wide limit is 10%. Output allocates `$62 + $58`, neither the `$60 + $60` standalone pair nor the `$42 + $58` bundle. The signed `ad_13` cap is `$62` (`ad-limit_16`), which explains the optimizer’s `$62` amount but does not make it a permitted booking option.
- `case_442` has the same menu plus a 12% limit in every funded market. The Seattle standalone’s stated uninstall rate is `3/20 = 15%`, so it fails that market limit. The bundle costs `$100`, yields 17 orders, has Seattle `1/12 = 8.33%`, Boston `1/18 = 5.56%`, and combined `2/30 = 6.67%`; it fits the `$120` budget and scope caps. Output still gives `$62` to Seattle and `$58` to Boston, neither a menu choice nor backed by the supplied projections.
- The current output rows and requests can be read directly from `output.csv` and `dataset/marketing_requests.csv`; `python code/evaluation/main.py --dataset dataset --output output.csv` nevertheless reports both cases PASS.

**Minimal fix:** parse this request’s menu as discrete candidate options, represent overlap explicitly, and choose feasible option combinations using the supplied projected counts and pooled/market secondary calculations. Do not pass this prompt family through standard divisible allocation.

### 2. Creative recommendation conflicts with the active placement format

**Severity: High (P1).**

**Case:** `case_570`.

**Affected code:** [`code/creative_analyzer.py`](/workspaces/XYZ/code/creative_analyzer.py:14), `CreativeAnalyzer.analyze`; integration in `DecisionEngine.evaluate` does not pass the request, allocation, or active creative limits to this analyzer.

**Expected:** follow the request’s wording-change ask and the placement clearance available by `as_of=2026-06-04`. `ad-limit_635`, reported/effective June 3 for `ad_13`, says the placement is caption-only and to send no attached image or video. The June 5 motion resumption (`ad-limit_636`) is after the cutoff.

**Actual:** output recommends a “video opening” for `ad_13`, citing `video-segment_462` at `00:04–00:07.8` (149 CTA clicks / 7,231 playbacks). It does not cite `ad-limit_635`; the evidence references instead include the selected text ad’s `ad-limit_632`. The suggestion is incompatible with the active no-video placement and does not answer the requested wording edit. The evaluator returns PASS.

**Reproduction:** inspect the `case_570` request and output row; query `ad_limits.sqlite` for `ad-limit_635` and `ad-limit_636`. Their dates establish the cutoff conflict.

**Minimal fix:** give creative analysis the request, rollout target, and active cutoff-filtered placement/ad restrictions. Emit a wording-only idea within the caption-only requirement, or emit no recommendation if the permitted copy change cannot be supported. Cite the applicable limit record.

### 3. Creative test target can drift from the rollout-ready asset

**Severity: Medium (P2); High when the target conflicts with a signed restriction, as in finding 2.**

**Cases:** recommendation ad ID differs from every allocated ad in `case_71`, `case_86`, `case_126`, `case_192`, `case_228`, `case_236`, `case_237`, `case_376`, `case_397`, `case_536`, and `case_570`. Seven have different media paths (`case_86`, `case_236`, `case_237`, `case_376`, `case_397`, `case_536`, `case_570`); four have the same copy, CTA, and media path under another ad ID (`case_71`, `case_126`, `case_192`, `case_228`).

**Affected code:** `CreativeAnalyzer.analyze`, [`code/creative_analyzer.py`](/workspaces/XYZ/code/creative_analyzer.py:18). It ranks every available video segment by CTA-click/playback ratio without checking that the recommendation is for the funded/approved creative or what the question asks to change.

**Concrete evidence:** `case_237` funds `ad_21` (the 6-second Jeff asset) but recommends an opening edit on `ad_23` (a separate 10-second Santa asset). Its request asks which version is bookable and which on-screen wording must be retained. Active `ad-limit_677` (for `ad_21`) and `ad-limit_674` (for `ad_23`) both require the silent graphic cut, with the gift promise and “Cadbury Secret Santa” search line in the first second, and exclude a live-performer opening. The recommendation only says to use the scene from `00:04–00:10.0`; it does not state the required first-second wording. The reference list includes the funded ad and its limit but not the recommended ad/its limit.

**Full creative inventory check:** all 26 recommendations’ segment IDs, timestamp bounds, and stated click/playback counts resolve to the cited video-segment records. Eleven recommendations point to a different ad ID than the funded placement; four of those IDs have identical copy, CTA, and media path, while seven point to different media paths (`case_86`, `case_236`, `case_237`, `case_376`, `case_397`, `case_536`, `case_570`). In addition to `case_570`, the unselected creative notes contain explicit scene requirements in `case_86` (`ad-limit_868`, rider visibly holding the bar), `case_397` (`ad-limit_874`, Salted Caramel wrapper legible in the opening second), and `case_536` (`ad-limit_850`, purple Payment Links title card readable). The recommendation output only gives an engagement timestamp for those assets, so it does not establish that moving that segment to the opening satisfies the approved context. These three are unverified requirement matches, not asserted visual failures; no local video decoder was available in this review.

**Minimal fix:** anchor follow-up recommendations to the selected/approved variant when the request says “rollout-ready” or “approved version”; otherwise label a different variant as a separate test candidate and prove its eligibility. Include any mandatory on-screen line from the active clearance or decline to recommend an edit.

### 4. Six comparison summaries omit the actual variation and held conditions

**Severity: High (P1).**

**Cases / comparison IDs:** `case_78` / `ab-test_78`; `case_93` / `ab-test_93`; `case_305` / `ab-test_305`; `case_409` / `ab-test_409`; `case_454` / `ab-test_454`; `case_588` / `ab-test_588`.

**Affected code:** [`code/comparison_analyzer.py`](/workspaces/XYZ/code/comparison_analyzer.py:80), `ComparisonAnalyzer.analyze` and `_fixed_description`.

**Expected:** a useful `varied` description and the held-fixed audience/placement/offer/etc. The JSON guide requires both. The assignments say, for example, “Same eligible randomized audience, placement, delivery dates and qualifying cohort. Offer and destination held fixed.”

**Actual:** each output repeats the generic text “The planned comparison changed the presentation. Use the served ad catalog and export to verify the treatment.” as `varied` and writes `held_fixed: []`. The parser only extracts “changed from/to …” and “shared …”; these supplied descriptions match neither. The empty tuple is retained in the `fixed` set, so the analyzer’s truthiness check lets the comparison through.

**The catalog contains discriminating creative evidence:** Nike image pairs in `case_78`/`case_588` show white versus black Air Monarch IV shoes; Apple pairs in `case_93`/`case_454` show black versus white iPhone renders; IKEA pairs in `case_305`/`case_409` show different safety scenes (family/drill context versus a tipping dresser). Copy and CTA match within each pair. The output does not describe these changes or held conditions. Its reported arm metric values were independently recomputed in this review, and all 22 “limit met/missed” labels matched the request’s thresholds.

**Evaluator gap:** `code/evaluation/main.py` uses the same narrow “changed from/to” and “shared” extraction and accepts the generic input string as a varied element; it derives an expected empty held-fixed list and therefore validates the empty output.

**Minimal fix:** parse the dataset’s actual “Same …; … held fixed” form. For generic change text, join the assigned arm ads and inspect their catalogued creatives. Report “image/asset” as the varied dimension when details cannot be established; never invent a finer element.

### 5. Evaluator PASS does not establish primary metric correctness

**Severity: High (P1).**

**Case:** `case_36`.

**Affected code:** [`code/evaluation/main.py`](/workspaces/XYZ/code/evaluation/main.py:105), `evaluate`, especially the allocation check around lines 139–145. It checks that an allocation has a matching metric record and a passing confirmed secondary metric, but does not independently recompute `decision_metrics_json.primary` from the outcome/spend records.

**Reproducible adversarial probe:** copied `output.csv` to a temporary CSV, changed the allocated `ad_09` primary value for `case_36` from `$4,819.36` to `987654321`, and changed nothing else. Running the evaluator on that temporary CSV returned exit code 0 and `{"PASS": 500, "cases": 500, "extra_rows": 0}`. Root `output.csv` remained byte-identical. The same evaluator also passes the known fixed-option and placement/creative conflicts above.

**What PASS establishes today:** some contract shape, budget, scope/ad eligibility/caps, citations, creative segment IDs/counts/times, and completed-comparison arm/report/numeric-summary checks. It does not establish all output metric values, option semantics, creative-policy compliance, or decision correctness. Its report’s scope disclaimer is appropriate, but its PASS label is broader than the implemented checks.

**Minimal fix:** recompute every primary and secondary `decision_metrics_json` entry independently from cutoff-valid delivery/report rows, including status and denominator rules. Add rule checks for fixed-option menus, active creative restrictions, and approved creative target alignment. Keep PASS explicitly scoped to those checks.

## Edge-case review results

- 500 scored rows; budget arithmetic and allocation eligibility/cap checks reconciled.
- 587 allocation records; none had a non-confirmed/non-projected primary or a secondary metric that was not confirmed and passing.
- 31 pending primary metric records and 12 pending secondary metric records were present in decision metrics; none were allocated.
- All 10 full-block requests selected at most one current signed quote; all 10 full-budget cases selected at most one positive projected option or left budget unallocated. No quote mismatch found.
- There are no zero-budget scored requests, so that specific path is unit-tested only indirectly and has no full-dataset example.
- Cutoff handling correctly excludes future `ad-limit_633`/`ad-limit_636` for `case_570`; however, creative advice still contradicts the current cutoff-valid no-video restriction (`ad-limit_635`).
- Standard greedy allocation is optimal for the optimizer’s assumed constant utility-per-dollar model with shared scope and pair caps. That does not validate the assumption that future marginal performance remains linear or unsaturated.

## Contract comparison

The official [December challenge repository](https://github.com/interviewstreet/hackerrank-orchestrate-december26) requires the evaluator to review evidence, reasoning, and final decisions. The local contract in `problem_statement.md` further requires exact creative details when they affect a recommendation, comparison arms/varied/held-fixed fields, and applying `as_of`. The findings above are gaps in those requirements, despite structural/archive checks passing. No submission packaging or production code was changed during this review.
