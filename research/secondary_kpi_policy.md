# Secondary KPI Policy

## Scope

This document determines whether secondary KPI status is mandatory for
allocation and how missing, pending, unavailable, and partial-window values
must be handled.

Sources:

- `dataset/marketing_requests.csv`
- `dataset/secondary_reports.sqlite`
- `dataset/sample_output.csv`
- `dataset/output_json.md`
- `problem_statement.md`

## Verified facts

### 1. Every scored request defines a secondary threshold

For all 500 rows in `dataset/marketing_requests.csv`:

- `secondary_metric` is nonblank
- `secondary_operator` is nonblank
- `secondary_limit_pct` is nonblank

Operator counts:

- `<=`: 490 cases
- `>=`: 10 cases

The 10 `>=` cases are the secondary share/floor cases. The challenge
requires the secondary limit to be checked.

**Conclusion:** secondary KPI protection is mandatory for every scored
request.

### 2. Worked plans block pending secondary evidence

The worked sample output shows pending secondary metrics with:

- `value=null`
- `status="pending"`
- `meets_limit=null`

Examples:

- `dataset/sample_output.csv`, `case_01`
- `ad_12`, `scope_29`
- `secondary status=pending`
- no allocation to that pair

The same pattern appears in:

- `case_02`, `ad_02`/`scope_40`
- `case_02`, `ad_04`/`scope_54`
- `case_12`, pending `ad_52` pairs

**Conclusion:** pending secondary evidence cannot support allocation.

### 3. The 500-case module audit found status distributions

The existing metric validator processed all 500 requests:

- 1,510 confirmed secondary records
- 52 unavailable secondary records
- 12 pending secondary records
- 0 partial-window secondary records

The current module correctly returns `unavailable` when no usable
secondary report exists.

### 4. Missing secondary evidence is unavailable

`case_46`, `scope_1081`, `ad_58`:

- `case_scopes.sqlite`, `eligible=0`
- `delivery_report.sqlite`, `delivery_1963`
- `outcome_reports.sqlite` has no requested success event
- `secondary_reports.sqlite` has no report for the requested metric

The metric validator returns:

- primary `unavailable`
- secondary `unavailable`

This is a real missing-evidence example.

### 5. Partial-window evidence is not confirmed

The output contract defines:

- `confirmed`: settled by cutoff
- `pending`: expected later
- `unavailable`: no usable value
- `partial_window`: covers part of the measurement window

The current temporal filter marks a report as partial if its
`measurement_definition` contains `"partial"` or `"incomplete"`.

This heuristic is too broad.

Real false-positive example:

- `dataset/outcome_reports.sqlite`, `outcome-report_1682`
- `delivery_837`, `case_63`
- definition:
  “Signed review replacing the cumulative snapshot. Exclusions include
  duplicate line event, incomplete port, or fewer than four distinct active
  lines.”

The row is a signed replacement review, but the current filter marks it
`partial_window` because it contains “incomplete port.”

This is a demonstrable defect in status classification.

## Policy decision

For every scored request:

1. A secondary metric is mandatory.
2. The secondary operator and limit are mandatory.
3. Only `confirmed` secondary evidence can establish `meets_limit=true`
   or `false`.
4. `pending`, `unavailable`, `partial_window`, and missing evidence must
   block allocation.
5. `meets_limit` must be `null` for nonconfirmed evidence.

The policy is conservative because the challenge requires protecting a
secondary limit. A pending or partial metric cannot establish that the
limit is met.

## Status examples

### Pending

- `dataset/sample_output.csv`, `case_01`
- `ad_12`, `scope_29`
- secondary `seven_day_uninstall_rate`, status `pending`
- no allocation

### Unavailable

- `case_46`, `scope_1081`, `ad_58`
- requested secondary metric has no usable report
- status `unavailable`
- no allocation

### Partial window

Actual partial-export record:

- `dataset/outcome_reports.sqlite`, `outcome-report_4210`
- `delivery_2004`
- definition: “Engaged sessions. The final day is a partial export.”

This record is outside an eligible scored allocation scope, but it is a real
partial-window source. The future evaluator must recognize it as
`partial_window`, not confirmed.

### Confirmed

- `dataset/sample_output.csv`, `case_01`
- `ad_12`, `scope_110`
- secondary `seven_day_uninstall_rate=4`
- status `confirmed`
- `meets_limit=true`

## Mathematical deductions

Let \(r_i\) be the secondary metric value and \(L\) the limit.

The allocation eligibility predicate is:

\[
\text{eligible}_i =
\left(
S_i=\text{confirmed}
\right)
\land
\left(
\text{meets limit}(r_i,L)
\right)
\]

No allocation can use:

\[
S_i\in\{\text{pending},\text{unavailable},\text{partial_window}\}
\]

## Assumptions

- The secondary metric is always required because all 500 rows define it.
- A partial-window result is not confirmed even if it has a numeric value.
- A report that says “incomplete port” is not automatically a partial
  measurement window.

## Unresolved questions

- The contract does not define a separate “missing” status; the module
  maps missing evidence to `unavailable`.
- The current temporal heuristic needs a narrower explicit partial-window
  parser.
- The output contract does not define whether a partial-window value should
  be serialized as `null` or a numeric partial value.
