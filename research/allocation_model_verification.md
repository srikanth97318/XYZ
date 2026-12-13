# Allocation Model Verification

## Scope

This document verifies the allocation model against the official challenge
repository, not against the earlier architecture proposal.

Sources:

- `dataset/marketing_requests.csv`
- `dataset/case_scopes.sqlite`
- `dataset/ad_limits.sqlite`
- `dataset/delivery_report.sqlite`
- `dataset/sample_marketing_requests.csv`
- `dataset/sample_output.csv`
- `problem_statement.md`
- `dataset/output_json.md`

## Verified facts

### 1. Standard allocations are not described as indivisible

The output contract says to give a USD amount for each funded placement but
does not state a minimum spend increment or integer-only allocation:

- `problem_statement.md`, Required Output, `allocations_json`
- `dataset/output_json.md`, `allocations_json`

The 37 worked sample plans contain only integer allocation amounts:

- `dataset/sample_output.csv`, `allocations_json`

This is evidence of current worked-plan convention, not an explicit contract
rule. No request says “round allocation to a whole dollar,” and no ad limit
defines a standard allocation increment.

**Conclusion:** standard allocation should be modeled as divisible USD
unless a later contract or source explicitly imposes an integer increment.

### 2. Full-block reservations are explicitly indivisible

The following ad-limit records say “Signed indivisible booking,” “full block
price,” and “No partial placement”:

- `dataset/ad_limits.sqlite`, table `ad_limits`
- `ad-limit_707`, `scope_345`, `ad_28`, `max_spend_usd=131`
- `ad-limit_709`, `scope_345`, `ad_29`, `max_spend_usd=62`
- `ad-limit_713`, `scope_336`, `ad_41`, `max_spend_usd=150`
- `ad-limit_715`, `scope_336`, `ad_42`, `max_spend_usd=71`
- `ad-limit_719`, `scope_568`, `ad_12`, `max_spend_usd=116`
- `ad-limit_721`, `scope_568`, `ad_13`, `max_spend_usd=57`
- `ad-limit_725`, `scope_417`, `ad_75`, `max_spend_usd=69`
- `ad-limit_727`, `scope_417`, `ad_76`, `max_spend_usd=142`
- `ad-limit_731`, `scope_451`, `ad_131`, `max_spend_usd=53`
- `ad-limit_733`, `scope_451`, `ad_132`, `max_spend_usd=107`

The corresponding requests explicitly require:

- `case_63`, `case_440`
- `case_54`, `case_307`
- `case_477`, `case_520`
- `case_197`, `case_586`
- `case_247`, `case_308`

They say “Book at most one complete block at its signed amount” and
“No partial blocks.”

**Conclusion:** full-block candidates are binary decisions.

### 3. Full-budget alternatives are also binary

Ten requests say “The reservations are full-budget alternatives,” “Use at
most one,” and “leave the budget unallocated if neither offers positive net
value”:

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

Their ad-limit records contain a signed full-budget quote and contribution
term. Example:

- `dataset/ad_limits.sqlite`, `ad-limit_737`
- `scope_340`, `ad_101`, `max_spend_usd=135`
- reason: signed full `$135` booking, contribution `$9.20` before
  per-order incentive

**Conclusion:** full-budget alternatives are binary decisions, not a
continuous allocation problem.

### 4. Scope capacity and ad capacity are different constraints

`case_scopes.sqlite`, table `case_scopes`, has:

- `scope_id`
- `eligible`
- `max_spend_usd`

`ad_limits.sqlite`, table `ad_limits`, has:

- `scope_id`
- `ad_id`
- `max_spend_usd`
- `remaining_capacity`
- `effective_on`
- `reported_on`

The scope cap is shared by all ads in that scope. The ad cap applies only to
the ad/scope pair.

Real example:

- `dataset/sample_marketing_requests.csv`, `case_16`
- `dataset/case_scopes.sqlite`, `scope_93`
- `eligible=1`, `max_spend_usd=75`
- `dataset/ad_limits.sqlite`, `ad-limit_05`
- `scope_93`, `ad_69`, `max_spend_usd=30`
- `dataset/sample_output.csv`, `case_16`
- allocations: `ad_69`/`scope_93` = `$30`
- allocations: `ad_70`/`scope_93` = `$45`

The two allocations sum to the shared `$75` scope cap. The ad-specific cap
limits `ad_69` to `$30`, while `ad_70` uses the remaining scope capacity.

### 5. Scope and ad limits interact by taking the minimum

For a pair `(a,s)`, the feasible amount is bounded by:

- request budget
- scope cap
- ad-specific cap

Real example:

- `case_35`, `scope_126`, `max_spend_usd=70`
- `ad-limit_07`, `ad_75`, `max_spend_usd=0`
- `ad-limit_08`, `ad_76`, `max_spend_usd=50`
- `dataset/sample_output.csv`, `case_35`
- allocation: `ad_76`/`scope_126` = `$50`
- unallocated: `$20`

The zero ad cap blocks `ad_75`; the `$50` ad cap is the binding cap for
`ad_76`.

### 6. `max_spend_usd` is an ad/scope spending cap or signed quote

The ad-limit reason text defines two meanings:

- A cap: `ad-limit_01` says “cleared up to $55 of additional spend.”
- A signed quote: `ad-limit_707` says “$131 total ... full block price.”
- A signed full-budget alternative: `ad-limit_737` says “full $135
  booking.”

The field `max_spend_usd` therefore cannot be interpreted as a universal
amount. It is the active ad/scope quote or cap, with the meaning determined
by the reason and request mode.

### 7. `remaining_capacity` is not fully defined

The official schema exposes `remaining_capacity`, but the challenge
contract does not define its unit.

Observed values:

- `remaining_capacity=NULL`: 774 rows
- `remaining_capacity=0`: 17 rows
- `remaining_capacity=12`: 1 row

The only nonzero example is:

- `dataset/ad_limits.sqlite`, `ad-limit_01`
- `scope_110`, `ad_12`
- `max_spend_usd=55`
- `remaining_capacity=12`
- reason: “cleared up to $55 of additional spend”

The reason does not say whether 12 means dollars, units, or another
capacity. Therefore, a nonzero `remaining_capacity` must not be treated as
an additional USD cap without a source-defined unit.

The current compiler correctly uses `remaining_capacity=0` as a hard block,
but it ignores the nonzero value. This is conservative and avoids inventing
semantics.

### 8. Limits are case/scope-specific, not cumulative across cases

`scope_id` is unique in `case_scopes.sqlite`:

- 1,239 rows
- 1,239 unique `scope_id` values

`ad_limits` keys use `scope_id` and `ad_id`, and the scope is tied to one
`case_id`. A limit therefore applies to that case/scope/ad pair.

The table may contain revisions for the same pair. The active revision is
the latest `effective_on` and `reported_on` available by `as_of`.

Real cutoff example:

- `case_59`, `as_of=2026-07-24`
- `ad-limit_737`, `ad_101`, effective `2026-07-23`
- `ad-limit_738`, `ad_101`, effective `2026-07-25`

The later revision is excluded by the cutoff.

## Mathematical deductions

### Standard allocation

Let \(i=(a,s)\) be an ad/scope pair, let \(x_i\) be allocation USD, and let
\(u_i\) be the observed historical utility per USD.

The standard objective is:

\[
\max \sum_i u_i x_i
\]

subject to:

\[
\sum_i x_i \le B
\]

\[
\sum_{i:s} x_i \le C_s,\quad \forall s
\]

\[
0 \le x_i \le \min(A_i,C_s,B)
\]

For a fixed pair, \(u_i\) is constant. An exchange argument shows that any
allocation not assigned to the highest available utility pair is dominated.

If standard allocation is divisible, greedy by descending \(u_i\) is
optimal.

If standard allocation is whole-dollar, use one-dollar units. The same
exchange argument applies to each unit because every unit from the same pair
has identical utility.

**Conclusion:** neither LP nor ILP is needed for standard allocation.

### Full-block allocation

For full-block candidate \(i\), let \(y_i\in\{0,1\}\). The request says
“at most one” and each block has fixed cost \(F_i\).

The exact problem is:

\[
\max \sum_i V_i y_i
\]

\[
\sum_i y_i \le 1
\]

\[
\sum_i F_i y_i \le B
\]

\[
y_i\in\{0,1\}
\]

The official cases have only two candidates per request. Enumerating all
subsets is simpler and exact.

**Conclusion:** deterministic exact search is preferable to ILP.

### Full-budget alternatives

This has the same binary structure as full-block allocation, with a
candidate-specific projected net value. Enumerate the candidates and select
the largest positive value.

## Assumptions

1. Standard allocation is divisible USD unless the contract later states an
   integer increment.
2. A nonzero `remaining_capacity` is not a USD cap unless its unit is
   explicitly defined.
3. Scope caps are shared across ads in the scope.
4. Ad limits are active only after their effective and reported dates.

## Unresolved questions

- Does the contract permit fractional USD allocations?
- What is the unit of `remaining_capacity=12`?
- Does `remaining_capacity` represent units, appointments, or dollars?
- Can an ad-specific cap be cumulative across multiple cases?
- Can two ads share an ad-specific capacity restriction outside a scope cap?

## Final algorithm decision

Use three different exact algorithms:

1. **Standard allocation:** deterministic greedy by descending observed
   utility per dollar, with shared scope capacity and pair caps.
2. **Full-block reservations:** deterministic exact enumeration of binary
   candidate subsets.
3. **Full-budget alternatives:** deterministic exact enumeration of binary
   candidates with positive projected net value.

Do not use LP, ILP, MIP, or dynamic programming for these cases. The problem
is either a separable greedy allocation or a tiny binary enumeration.
