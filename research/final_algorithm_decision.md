# Final Algorithm Decision

## Decision

The final algorithm is a deterministic, evidence-gated decision pipeline
with three exact allocation modes:

1. Standard allocation
2. Full-block reservation
3. Full-budget alternative

No learned policy, reinforcement learning, deep learning, robust
optimization, LP, ILP, MIP, or dynamic programming is justified by the
actual dataset.

## Verified facts

- `dataset/marketing_requests.csv` contains 500 unique scored requests.
- `dataset/sample_output.csv` contains 37 worked plans.
- `dataset/ad_limits.sqlite` contains:
  - signed indivisible full blocks
  - signed full-budget alternatives
  - zero-cap hard blocks
- `dataset/case_scopes.sqlite` contains shared scope caps.
- `dataset/outcome_reports.sqlite` contains superseded snapshots.
- `dataset/ab_tests.sqlite` contains 98 comparisons and 210 rows.
- `dataset/ads.sqlite` contains 221 ad rows and some missing media paths.
- `problem_statement.md` requires exactly 500 output rows and the exact
  eight-column contract.

## Mathematical deductions

- Standard allocation is a separable linear objective; greedy is exact.
- Full-block and full-budget modes are tiny binary problems; enumeration
  is exact.
- Secondary limit confirmation is a hard predicate.
- A shared scope cap requires a per-scope remaining-capacity state.
- Latest snapshot selection prevents superseded-value double-counting.

## Module sequence

1. `DataLoader`
2. `EvidenceRetriever`
3. `TemporalFilter`
4. `CaseInterpreter`
5. `MetricValidator`
6. `ConstraintCompiler`
7. `AllocationOptimizer`
8. `ComparisonAnalyzer`
9. `CreativeAnalyzer`
10. `ExperimentPlanner`
11. `DecisionEngine`
12. `OutputSerializer`
13. `IndependentEvaluator`

The existing tested modules should not be rewritten without a
demonstrable defect.

One demonstrated defect is the temporal filter's broad `"incomplete"`
substring heuristic. It incorrectly marks a signed review containing
“incomplete port” as `partial_window`.

## Case interpretation

The `CaseInterpreter` must classify each request:

- standard allocation
- full-block reservation
- full-budget alternative
- test/creative-only

It must extract:

- primary objective
- success event
- secondary metric/operator/limit
- `as_of`
- decision deadline
- budget
- outcome value source
- incentive cost
- test prices and timing
- proposed comparison details

No free-text economic value may be guessed.

## Standard allocation algorithm

For each eligible pair `(a,s)`:

1. Require confirmed primary evidence.
2. Require confirmed secondary evidence.
3. Require `meets_limit=true`.
4. Compute observed utility per dollar.
5. Exclude hard blocks.
6. Sort by descending utility.
7. Break ties by `scope_id`, then `ad_variant_id`.
8. Allocate to the minimum of:
   - remaining budget
   - pair cap
   - remaining shared scope cap
9. Continue until budget or candidates are exhausted.

For `cost_per_outcome`, utility is the inverse of cost per outcome.

For `max_confirmed_outcomes`, utility is confirmed outcomes per historical
dollar.

For observed `net_value`, utility is historical net value per historical
dollar.

This greedy method is exact because the objective is separable and every
USD unit from a pair has the same utility.

## Full-block algorithm

For each full-block candidate:

1. Verify the quote is available by `as_of`.
2. Verify eligibility and secondary limit.
3. Project whole outcomes using the request formula.
4. Round down.
5. Check the quote against the request budget.
6. Enumerate all candidate subsets.
7. Select the highest-value feasible subset.

Because the request requires at most one block, exact enumeration is
trivial.

## Full-budget alternative algorithm

For each candidate:

1. Parse the signed contribution term from the active ad-limit reason.
2. Parse the per-order incentive from the request.
3. Calculate projected whole outcomes:

\[
p=\left\lfloor B\frac{q}{h}\right\rfloor
\]

4. Calculate:

\[
N=(v-k)p-B
\]

5. Select the highest positive \(N\).
6. If no candidate has positive \(N\), leave the budget unallocated.

## Fallback

The decision engine must fail closed:

- missing metric: unallocated
- pending metric: unallocated
- unavailable metric: unallocated
- partial-window metric: unallocated
- secondary limit unknown: unallocated
- ambiguous economic term: unallocated
- conflicting snapshot: pair diagnostic and no allocation
- unsupported creative claim: `[]`
- unsupported experiment: no proposed test

## Deterministic tie-breaking

Use this order:

1. Higher primary utility
2. Lower `scope_id` lexical value
3. Lower `ad_variant_id` lexical value
4. Lower source limit ID lexical value

For a full-block or full-budget choice:

1. Higher projected value
2. Lower `scope_id`
3. Lower `ad_variant_id`

## Comparison and creative policy

Completed comparison:

- use only exact case/campaign/delivery joins
- report observed arm differences
- do not claim significance or causal uplift
- credit a specific element only when it was isolated

Creative recommendation:

- require an existing media path or exact ad-copy source
- cite exact timestamp/image/copy
- never make a recommendation from a missing asset

Proposed experiment:

- state varied and held-fixed elements
- include cost and remaining budget
- include result date and deadline when specified
- mark `fits_budget` and `fits_deadline`

## Independent evaluator

The evaluator must:

- use raw CSV/SQLite data
- not call the decision engine
- recompute each invariant
- verify exact output schema
- parse every JSON field
- verify 500 unique case IDs
- verify evidence cutoff
- verify eligibility and caps
- verify budget and unallocated arithmetic
- verify secondary limit semantics
- verify evidence references
- verify creative asset existence
- verify comparison and test feasibility
- run mutation tests

## Why this is correct

The actual challenge contains:

- a separable standard allocation problem
- tiny binary full-block problems
- tiny binary full-budget problems

Greedy allocation is exact for the standard problem.

Exact enumeration is exact for the binary problems.

LP, ILP, MIP, dynamic programming, bandits, and causal ML add complexity
without improving correctness for these data structures.

## Assumptions

- Standard allocation is divisible USD unless the contract later states
  integer-only behavior.
- The scope cap is shared across ads in that scope.
- `remaining_capacity=0` is a hard block.
- A nonzero `remaining_capacity` is not an additional USD cap.
- Historical performance is observed evidence, not a guaranteed future
  result.

## Unresolved assumptions

- Fractional standard allocations are not explicitly forbidden or required.
- `remaining_capacity` unit is not defined.
- Net-value rounding is not fully specified.
- Missing media paths may have ad-copy-only alternatives.
- Statistical significance is not required by the contract.

## Implementation gate

Do not implement the optimizer or decision engine until:

1. The case interpreter is tested.
2. The standard allocation mode is tested with shared scope capacity.
3. Full-block and full-budget enumeration are tested.
4. The temporal partial-window defect is corrected.
5. The independent evaluator is defined.
