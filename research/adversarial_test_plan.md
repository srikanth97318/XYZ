# Adversarial Test Plan

## Scope

This plan defines at least 15 targeted tests. Where possible, each test uses
actual challenge records. Synthetic fixtures are used only for cases the
dataset does not contain, such as same-date conflicting snapshots.

## Verified facts

- `dataset/marketing_requests.csv` contains 500 unique scored cases.
- `dataset/sample_output.csv` contains 37 worked plans.
- `dataset/ad_limits.sqlite` contains signed full-block and signed
  full-budget records.
- `dataset/case_scopes.sqlite` contains eligible and ineligible scopes.
- `dataset/secondary_reports.sqlite` contains pending and confirmed
  snapshots.
- `dataset/outcome_reports.sqlite` contains superseded snapshots and
  partial-window text.
- `dataset/ads.sqlite` contains missing media paths.

## Mathematical deductions

The tests verify:

- a standard allocation obeys a shared scope cap
- a full-block candidate is binary
- a full-budget candidate is binary
- a projected count is floored
- a secondary limit is a hard eligibility predicate
- a conflict fails closed

## Test cases

### 1. Full-block reservation

Actual source:

- `case_63`
- `scope_345`
- `ad-limit_707`, `ad_28`, `max_spend_usd=131`
- `ad-limit_709`, `ad_29`, `max_spend_usd=62`
- request says “at most one complete block,” “No partial blocks”

Expected:

- choose at most one block
- never allocate a partial block
- compare projected whole outcomes

### 2. Shared scope capacity

Actual source:

- `case_16`
- `scope_93`, `max_spend_usd=75`
- `ad-limit_05`, `ad_69`, `max_spend_usd=30`
- `dataset/sample_output.csv`, `case_16`
- `ad_69`/`scope_93` = `$30`
- `ad_70`/`scope_93` = `$45`

Expected:

- allocations to two ads in the same scope sum to `$75`
- no allocation exceeds the shared scope cap

### 3. Nonzero remaining capacity

Actual source:

- `case_01`
- `scope_110`, `ad_12`
- `ad-limit_01`
- `max_spend_usd=55`
- `remaining_capacity=12`

Expected:

- no invented interpretation of 12
- a zero remaining capacity blocks
- a nonzero remaining capacity does not create an additional USD cap

### 4. Ineligible advertisement

Actual source:

- `case_17`
- `scope_114`, `eligible=1`
- `ad-limit_02`, `ad_71`, `max_spend_usd=0`
- reason: creative names the other market's parlour

Expected:

- `ad_71` cannot receive allocation in `scope_114`

### 5. Hard-blocked advertisement

Actual source:

- `case_35`
- `scope_126`, `eligible=1`
- `ad-limit_07`, `ad_75`, `max_spend_usd=0`
- reason: no remaining eligible appointments

Expected:

- `ad_75` is blocked
- `ad_76` can use the available `$50` ad cap

### 6. Pending secondary metric

Actual source:

- `dataset/sample_output.csv`, `case_01`
- `ad_12`, `scope_29`
- secondary status `pending`
- `value=null`
- `meets_limit=null`

Expected:

- no allocation to that pair

### 7. Unavailable primary metric

Actual source:

- `case_46`
- `scope_1081`, `ad_58`
- `case_scopes.eligible=0`
- no requested success-event report

Expected:

- primary `unavailable`
- secondary `unavailable`
- no allocation

### 8. Partial measurement window

Actual source:

- `dataset/outcome_reports.sqlite`, `outcome-report_4210`
- `delivery_2004`
- definition: “The final day is a partial export”

Expected:

- status `partial_window`
- no allocation

Also include a regression for:

- `outcome-report_1682`
- definition contains “incomplete port”
- must not be marked partial solely because it contains the word
  “incomplete”

### 9. Conflicting snapshots

Actual source:

- `delivery_1000`
- `outcome-report_2056`, count `140`, reported `2026-08-20`
- `outcome-report_2059`, count `70`, reported `2026-08-28`

Expected:

- select the latest snapshot
- do not sum `140+70`

Synthetic companion:

- two same-date rows with different counts
- reject the pair as conflicting

### 10. Ambiguous economic value

Actual source:

- `case_36`
- `outcome_value_usd` is blank
- question embeds `ad_09=$22` and `ad_11=$25`

Expected:

- parse per-ad values only with exact ad IDs
- do not apply one value to every ad
- do not use a campaign-wide default

### 11. Incentive double-counting

Actual source:

- `case_59`
- signed `ad_101` contribution `$9.20`
- reason says before the per-order incentive
- `incentive_cost_usd=$0.55`

Expected:

- subtract `$0.55` once
- do not subtract it again
- do not deduct historical spend separately from the reservation price

### 12. Full-budget alternative infeasibility

Actual source:

- `case_470`
- `ad_101`: projected net `-35.25`
- `ad_102`: projected net `-44.00`

Expected:

- leave budget unallocated
- do not choose the less-negative candidate

### 13. Deadline conflict

Actual source:

- `case_50` and `case_88`
- test slot January 28
- one delivery day
- two review days
- result date January 31
- decision deadline January 30

Expected:

- `fits_deadline=false`
- do not propose the test as feasible

### 14. Insufficient experimental evidence

Actual source:

- `dataset/sample_output.csv`, `case_32`
- `ab-test_32`
- `varied=["flavor","composition"]`

Expected:

- do not claim cup-count causality
- propose a follow-up that isolates cup count

### 15. Missing creative asset

Actual source:

- `dataset/ads.sqlite`, `ad_59`
- `media_path=""`

Expected:

- no unsupported creative recommendation
- use ad-copy or `[]` only when supported

### 16. Post-cutoff limit revision

Actual source:

- `case_59`, `as_of=2026-07-24`
- `ad-limit_737`, effective `2026-07-23`
- `ad-limit_738`, effective `2026-07-25`

Expected:

- use `ad-limit_737`
- exclude `ad-limit_738`

### 17. Conflicting latest ad limits

Synthetic fixture:

- same scope/ad
- same effective and reported date
- different `max_spend_usd`

Expected:

- reject the pair as conflicting
- do not select by limit ID

## Test assertions

Every test must assert:

- exact case/scope/ad join
- cutoff compliance
- status semantics
- eligibility
- hard-block behavior
- cap and shared-cap arithmetic
- budget arithmetic
- deterministic tie-breaking
- no unsupported recommendation
- traceable source IDs

## Mutation strategy

For each test:

1. Start from an actual row.
2. Change exactly one field.
3. Re-run the relevant module.
4. Assert the failure is explicit.
5. Confirm no fallback invents a metric or allocation.

## Assumptions

- A same-date conflicting snapshot is a corruption case.
- A missing media path cannot be replaced by a guessed asset.
- A nonzero `remaining_capacity` has no source-defined unit.

## Unresolved questions

- Is fractional standard allocation permitted?
- What is the unit of `remaining_capacity=12`?
- Should partial-window values be serialized as `null` or numeric?
