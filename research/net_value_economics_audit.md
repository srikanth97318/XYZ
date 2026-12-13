# Net-Value Economics Audit

## Scope

This document audits all 52 `net_value` cases in
`dataset/marketing_requests.csv`.

The 52 cases classify as:

- 36 explicit `outcome_value_usd`
- 6 per-ad values embedded in the question
- 10 full-budget alternatives with signed contribution terms

## Verified facts

### Category 1: explicit `outcome_value_usd`

Count: 36.

Source:

- `dataset/marketing_requests.csv`, column `outcome_value_usd`

The values are 26 or 42 USD per qualifying outcome:

- 26 USD: 18 cases
- 42 USD: 18 cases

Examples:

- `case_150`, `outcome_value_usd=26`
- `case_67`, `outcome_value_usd=42`
- `dataset/sample_marketing_requests.csv`, `case_12`,
  `outcome_value_usd=26`
- `dataset/sample_marketing_requests.csv`, `case_27`,
  `outcome_value_usd=42`

The source is a single USD value for the whole request, not a per-ad value.

### Category 2: per-ad values embedded in the question

Count: 6.

Cases and exact values:

- `case_36`: `ad_09=$22`, `ad_11=$25`
- `case_44`: `ad_50=$22`, `ad_51=$25`
- `case_158`: `ad_123=$22`, `ad_124=$25`
- `case_296`: `ad_123=$18`, `ad_124=$25`
- `case_532`: `ad_09=$18`, `ad_11=$25`
- `case_569`: `ad_50=$18`, `ad_51=$25`

Source:

- `dataset/marketing_requests.csv`, column `question`

The questions say the signed contribution terms are published and effective,
and that the amounts already reflect returns and offer credits.

The `outcome_value_usd` column is blank for these cases.

### Category 3: full-budget alternatives with signed terms

Count: 10.

Cases:

- `case_59`
- `case_145`
- `case_245`
- `case_282`
- `case_291`
- `case_343`
- `case_346`
- `case_470`
- `case_518`
- `case_626`

Source:

- `dataset/marketing_requests.csv`, column `question`
- `dataset/ad_limits.sqlite`, table `ad_limits`, column `reason`
- `dataset/marketing_requests.csv`, column `incentive_cost_usd`

The ad-limit reasons contain the signed contribution and the full booking
quote. Example:

- `case_59`, `ad-limit_737`, `ad_101`
- `max_spend_usd=135`
- reason: contribution `$9.20` before the per-order incentive

The later revision `ad-limit_738`, effective `2026-07-25`, is after
`case_59.as_of=2026-07-24` and cannot be used.

## Incentive semantics

### Explicit and per-ad categories

The explicit and per-ad categories have no `incentive_cost_usd`.

The per-ad questions say the values already reflect returns and offer
credits. They do not say that an additional incentive is subtracted.

**Conclusion:** no incentive should be deducted in these categories.

### Full-budget category

The full-budget questions explicitly say:

- use the signed contribution per qualifying order before incentives
- subtract the per-order incentive in this request
- subtract the reservation price from total contribution

The `incentive_cost_usd` column contains the per-order incentive:

- `case_59`: `$0.55`
- `case_145`: `$2.00`
- `case_245`: `$0.75`
- `case_282`: `$0.65`
- `case_291`: `$0.65`
- `case_343`: `$0.80`
- `case_346`: `$3.00`
- `case_470`: `$0.60`
- `case_518`: `$0.70`
- `case_626`: `$1.25`

The signed ad-limit reason says contribution is “before the per-order
incentive.” It therefore must be deducted once.

## Units

The economic values are USD per qualifying outcome:

- explicit `outcome_value_usd`: USD per outcome
- per-ad question: USD per qualifying unit
- full-budget reason: USD per qualifying order

The historical outcome count is a count.

The request budget and ad-limit quote are USD.

## Formula audit

### Explicit outcome value

For observed historical evidence:

\[
N = v q - h
\]

where:

- \(v\) is `outcome_value_usd`
- \(q\) is confirmed qualifying outcome count
- \(h\) is historical delivery spend

Worked sample verification:

- `dataset/sample_output.csv`, `case_12`
- `ad_53`, `scope_101`
- `spend_usd=61`
- `qualifying_outcomes=15`
- `outcome_value_usd=26`
- reported `net_value=329`

Calculation:

\[
26 \times 15 - 61 = 329
\]

The same formula applies to `case_27`, `outcome_value_usd=42`.

### Per-ad value

For a per-ad value \(v_a\):

\[
N_a=v_a q_a-h_a
\]

The source is the question text. The formula is the same observed net-value
formula as the explicit category.

### Full-budget alternative

The question explicitly specifies:

\[
p=\left\lfloor B\frac{q}{h}\right\rfloor
\]

\[
N=(v-k)p-B
\]

where:

- \(B\) is the reservation price
- \(q/h\) is historical outcomes per historical ad dollar
- \(v\) is signed contribution per qualifying order
- \(k\) is the per-order incentive
- \(p\) is whole projected outcomes

The campaign spend is deducted once as \(B\). It must not also be deducted
as historical spend.

## Real full-budget calculations

### `case_59`

- `B=135`
- `ad_101`: historical spend `1024.2`, confirmed count `160`
- projected count:

\[
\left\lfloor 135\frac{160}{1024.2}\right\rfloor=21
\]

- contribution `9.20`, incentive `0.55`

\[
(9.20-0.55)\times21-135=46.65
\]

`ad_102` yields a positive net value of `26.00`. The higher candidate is
`ad_101`.

### `case_470`

- `B=135`
- `ad_101`: projected count `19`, contribution `5.85`, incentive `0.60`

\[
(5.85-0.60)\times19-135=-35.25
\]

- `ad_102`: projected count `14`, contribution `7.10`, incentive `0.60`

\[
(7.10-0.60)\times14-135=-44.00
\]

No candidate has positive net value. The correct fallback is unallocated
budget.

## Rounding

The full-budget question says to round projected whole outcomes down.

The worked sample net-value outputs use integer USD values. The current
metric validator uses Decimal half-even to two decimal places. This is
supported by the worked sample tie behavior but is not explicitly stated
in the challenge contract.

## Eligibility and capacity

Full-budget alternatives require:

- eligible scope
- confirmed secondary metric that meets its limit
- ad quote at or below the request budget
- at most one candidate

The signed quote is the full budget. A partial allocation is not permitted.

## Mathematical deductions

1. A full-budget candidate is feasible only if its signed quote is at or
   below the request budget.
2. If both candidates are positive, choose the highest positive net value.
3. If neither candidate is positive, leave the budget unallocated.
4. The incentive is subtracted once, not twice.
5. The reservation price is deducted once, not also as historical spend.

## Assumptions

- The per-ad values embedded in questions are approved signed terms.
- The full-budget contribution reason is active at `as_of`.
- Historical outcome count and spend are from the same delivery.
- The secondary metric is confirmed and meets the limit.

## Unresolved questions

- The challenge does not explicitly define net-value rounding to two
  decimal places.
- The per-ad question values do not have a separate machine-readable source.
- The current data does not provide a future uncertainty interval for the
  projection.
- No causal uplift can be inferred from the historical rate.
