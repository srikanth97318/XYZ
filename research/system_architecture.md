# System Architecture

## Status

This is a conditional architecture. It is designed from the Phase 1
instructions, but it cannot be verified against the repository because the
actual challenge data and evaluation contract are absent.

## Architecture overview

The system should be a deterministic pipeline with explicit failure states:

1. Evidence retrieval and temporal filtering
2. Structured case interpretation
3. Evidence and metric validation
4. Constraint extraction and compilation
5. Budget allocation optimization
6. Creative recommendation generation
7. Experiment planning
8. Output serialization
9. Independent validation and evaluation

## Component contracts

### A. Evidence retrieval and temporal filtering

- Why: Retrieve only evidence that belongs to the exact case and scope and
  is valid at the evidence cutoff.
- Inputs: case identifiers, scope identifiers, evidence index, cutoff.
- Outputs: traceable evidence records with validity status.
- Algorithm: exact key lookup, then cutoff and time-window filtering.
- Failure modes: missing key, duplicate key, out-of-scope record, post-cutoff
  record, partial window.
- Cost: index lookup plus bounded SQL queries.
- Tests: out-of-scope, duplicate, cutoff, partial-window, and missing cases.

### B. Structured case interpretation

- Why: Convert the case request into typed objective, scope, and status
  fields.
- Inputs: case row, campaign brief, evidence records.
- Outputs: typed `CaseRequest`.
- Algorithm: schema-driven parsing with explicit unknown states.
- Failure modes: ambiguous objective, missing required field, conflicting
  units.
- Cost: linear in case size.
- Tests: malformed request, null, conflicting units, and unknown objective.

### C. Evidence and metric validation

- Why: Separate confirmed, pending, unavailable, partial-window, and
  projected evidence.
- Inputs: evidence records and metric definitions.
- Outputs: validated metric values and status.
- Algorithm: type/unit checks, status precedence, and validity checks.
- Failure modes: missing value, zero/null ambiguity, invalid unit,
  contradictory records.
- Cost: linear in evidence count.
- Tests: zero vs null, pending, partial window, conflicting evidence.

### D. Constraint extraction and compilation

- Why: Enforce eligibility, scope, deadlines, caps, and allocation rules
  before optimization.
- Inputs: typed case request and validated evidence.
- Outputs: compiled constraint model.
- Algorithm: deterministic rule compilation; reject unsupported constructs.
- Failure modes: unknown rule, contradictory rules, impossible feasibility.
- Cost: linear in rule count.
- Tests: ineligible ad, full-block restriction, hard cap, deadline conflict.

### E. Budget allocation optimization

- Why: Produce a feasible allocation that maximizes the specified objective.
- Inputs: compiled constraints, metric estimates, available budget.
- Outputs: allocations and explicit unallocated budget.
- Algorithm: exact LP/MIP only after the objective and numeric domain are
  known; otherwise conservative fallback.
- Failure modes: infeasible model, numerical tolerance, unsupported
  fractional allocation, objective mismatch.
- Cost: polynomial for LP; potentially exponential for MIP.
- Tests: hard budget, ineligible ad, zero budget, fractional and integer
  requirements.

### F. Creative recommendation generation

- Why: Produce specific recommendations only when supported by assets or
  evidence.
- Inputs: media assets, validated evidence, case request.
- Outputs: traceable creative recommendations.
- Algorithm: asset-aware matching and evidence-backed template generation.
- Failure modes: missing asset, invalid media, unsupported claim.
- Cost: bounded by asset count.
- Tests: missing asset, invalid creative, unsupported recommendation.

### G. Experiment planning

- Why: Separate proposed experiments from completed evidence.
- Inputs: unresolved evidence, available units, deadline.
- Outputs: proposed experiment plan or explicit not-recommended.
- Algorithm: check randomization, unit availability, power, and deadline.
- Failure modes: insufficient units, invalid assignment, deadline conflict.
- Cost: low for deterministic feasibility; higher for power simulation.
- Tests: insufficient units, deadline conflict, invalid assignment.

### H. Output serialization

- Why: Preserve exact field order and JSON semantics.
- Inputs: typed decision objects.
- Outputs: one valid CSV row per case.
- Algorithm: schema-driven serialization with JSON encoding.
- Failure modes: Python object leakage, invalid JSON, wrong field order,
  duplicate case.
- Cost: linear in output size.
- Tests: null/zero semantics, empty arrays, exact header, 500 rows.

### I. Independent validation and evaluation

- Why: Do not trust the decision engine's own conclusions.
- Inputs: raw data, output, contract, reference evaluator.
- Outputs: pass/fail metrics and diagnostics.
- Algorithm: independent recomputation and invariant checks.
- Failure modes: evaluator shares engine assumptions or ignores contract.
- Cost: one full pass over 500 cases.
- Tests: mutation tests and adversarial cases.

## Repository verification

The repository does not contain the data or contract required to verify any
component. The architecture is therefore a design template, not a validated
implementation design.
