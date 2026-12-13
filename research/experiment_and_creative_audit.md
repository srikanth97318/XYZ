# Experiment and Creative Recommendation Audit

## Scope

This document audits completed A/B comparisons, proposed experiments,
creative claims, media assets, costs, and deadlines.

Sources:

- `dataset/ab_tests.sqlite`
- `dataset/delivery_report.sqlite`
- `dataset/ads.sqlite`
- `dataset/media/`
- `dataset/video_segment_metrics.sqlite`
- `dataset/sample_marketing_requests.csv`
- `dataset/sample_output.csv`
- `dataset/marketing_requests.csv`
- `problem_statement.md`
- `dataset/output_json.md`

## A/B assignment audit

### Verified facts

The A/B database contains:

- 98 comparisons
- 210 rows
- 98 comparisons with exactly two arms
- 84 comparisons with two delivery rows
- 14 comparisons with three delivery rows

Every comparison maps to exactly one case and one campaign:

- Delivery ID -> `delivery_report.scope_id/ad_id`
- Scope ID -> `case_scopes.case_id`
- Ad ID -> `ads.campaign_id`

All 98 comparisons had exactly one case and one campaign.

### Randomization

The `assignment_method` text contains “random” in 174 of 210 rows.

The remaining 36 rows describe non-random or compromised assignment:

- audience expansion
- preassignment without a random mechanism
- refill delivery
- legacy CRM household mapping
- repeat shoppers
- unlinked returning practice workspaces
- unresolved publisher check

Examples:

- `ab-test_219`: automatic audience expansion and late delivery
- `ab-test_596`: legacy CRM household mapping and possible overlap
- `ab-test_52`: open countertop QR list and repeat shoppers
- `ab-test_541`: unlinked retry roster

**Conclusion:** not every comparison is randomized. Randomized assignment
cannot be assumed from the existence of an A/B table.

### Measurement-window comparability

For all 98 comparisons:

- both arms have the same delivery date
- both arms have the same `reported_on` date
- the two arms share the same scope and campaign

The 14 three-row comparisons have a second delivery under one arm, but the
delivery dates are the same within the comparison.

**Conclusion:** the basic delivery-date and report-date structure is
comparable, but this does not prove valid subject assignment or sufficient
sample size.

### Statistical significance

The dataset does not contain:

- p-values
- standard errors
- confidence intervals
- a declared significance threshold
- a power calculation

The output contract asks for findings and pending results, not statistical
significance.

**Conclusion:** the agent must not claim statistical significance or causal
uplift. It may report observed arm differences and describe uncertainty.

### Element credit

Real example:

- `dataset/sample_output.csv`, `case_32`
- `ab-test_32`
- `varied=["flavor","composition"]`
- both flavor and cup count changed

The worked plan correctly states that the 50% lift applies to the still as
tested and that both flavor and cup count changed.

The proposed follow-up changes only cup count while holding flavor fixed.

**Conclusion:** a specific element can receive credit only when the
comparison isolates that element.

## Creative asset audit

### Verified facts

The ads table contains 221 ads.

Media path checks:

- 14 ads have no usable single media path
- 7 ads have an empty `media_path`
- several ads have newline-separated multiple media paths

Examples:

- `ad_59`, `media_path=""`
- `ad_12`, `media_path=""`
- `ad_36`, newline-separated multi-image path list
- `ad_102`, usable single path
- `ad_13`, usable single path
- `ad_139`, usable single path

An empty path or a newline-separated list cannot be treated as a single
asset reference without parsing.

### Real creative examples

The worked sample uses real media:

- `case_34`, `ad_13`
- `ads.sqlite`, `media_path=media/starbucks/scheduled-pickup-1094349916323568.mp4`
- `video_segment_metrics.sqlite`, `segment_report_id=video-segment_473`
- timestamp `00:04–00:07.8`
- 29 CTA clicks from 549 playbacks at segment start

The recommendation is traceable to an actual video and segment.

The worked sample `case_32` uses:

- `ad_102`
- `media/chagee/tiramisu-teas-1-1714832280077078-01.jpg`
- a real single-cup still

The proposed two-cup follow-up is an explicit proposed edit, not a claim
that the current media proves it.

## Proposed experiment cost and deadline

### `case_636`

- request budget: `$150`
- rollout cap: `$90`
- test: `$25` per arm
- setup: none in the request
- available after rollout: `$60`
- test cost: `$50`
- `fits_budget=true`

This is supported by:

- `dataset/sample_marketing_requests.csv`, `case_636`
- `dataset/sample_output.csv`, `case_636`
- `dataset/ad_limits.sqlite`, `ad-limit_69`

### `case_637`

- request budget: `$150`
- rollout cap: `$120`
- test cost: `$50`
- available after rollout: `$30`
- `fits_budget=false`

This is supported by:

- `dataset/sample_marketing_requests.csv`, `case_637`
- `dataset/sample_output.csv`, `case_637`
- `dataset/ad_limits.sqlite`, `ad-limit_70`

### Deadline conflict

`case_50` and `case_88` have:

- `as_of=2026-01-27`
- `decision_deadline=2026-01-30`
- test slot: January 28
- `$22` per arm
- setup `$6`
- 15 recipients per arm
- 18 recipients per arm per day
- two days after delivery for reports

The test result date is:

1. January 28 start
2. one full delivery day
3. two full review days
4. result date January 31

The result deadline is January 31, but the decision deadline is January 30.

The test cannot report by the decision deadline.

## Mathematical deductions

1. A completed comparison can support an observed arm difference only
   when the case/campaign/delivery join is exact.
2. A specific element claim requires an isolated change.
3. A proposed test requires:
   - a defined varied element
   - held-fixed elements
   - valid units
   - test cost
   - remaining budget
   - result date
4. A proposed test cannot be represented as completed evidence.

## Assumptions

- Randomized assignment is valid only if the assignment text says random.
- Comparable delivery/report dates are necessary but not sufficient.
- A creative recommendation is supported only when the asset exists and the
   source is traceable.

## Unresolved questions

- Which non-random comparisons are usable for descriptive comparison but
  not causal claims?
- Does the challenge require a significance test? The contract does not.
- Can the 36 non-random rows ever support an arm comparison?
- How should a newline-separated multi-image `media_path` be parsed?
- Can missing media paths be replaced by ad-copy-only recommendations?
