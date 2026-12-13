# Testable Implementation Plan

## Phase boundary

This plan is for the next implementation phase only. No code is implemented
by this Phase 2/3 work.

## Preconditions

Implementation must wait until the following artifacts are supplied:

- `problem_statement.md`
- `AGENTS.md`
- `SUBMISSION.md`
- `agent_trace_instructions.md`
- All `code/` files
- All `dataset/` files
- SQLite schemas and CSV schemas
- Campaign briefs and media assets
- Examples and evaluation contract

## Ordered implementation

1. Add typed schemas derived from actual files.
2. Implement exact evidence retrieval and temporal filtering.
3. Implement metric validation and status preservation.
4. Implement constraint compilation.
5. Implement rule-based and feasible-allocation baselines.
6. Implement exact allocation optimization.
7. Implement creative analysis and experiment planning.
8. Implement output serialization.
9. Implement independent validation and evaluation.
10. Run targeted tests, then the full 500-case pipeline.

## Testable acceptance criteria

### Data and schema

- Every input column is represented in a schema.
- Every relationship is validated against actual keys.
- Duplicate and missing keys are reported.

### Evidence

- Post-cutoff evidence is excluded.
- Out-of-scope evidence is excluded.
- Partial-window evidence is not represented as complete.
- Missing evidence is not converted to zero.

### Constraints

- Ineligible ads cannot receive allocation.
- Total allocation never exceeds budget.
- Hard caps and full-block restrictions are enforced.
- Deadline conflicts prevent invalid experiments.

### Output

- Exactly 500 rows are produced.
- Header order exactly matches the contract.
- JSON fields parse as valid JSON.
- Null and zero semantics match the contract.
- No Python object is serialized.

### Evaluation

- Independent recomputation matches all invariants.
- Baselines are run with the same data and contract.
- Runtime and resource usage are recorded.
- Actual model calls and costs are recorded if available.

## Adversarial tests

- Missing evidence
- Conflicting evidence
- Out-of-scope records
- Ineligible advertisements
- Pending secondary metrics
- Partial measurement windows
- Hard budget limits
- Full-block allocation restrictions
- Deadline conflicts
- Invalid or missing creative assets
- Incorrect units
- Zero and null values
- Evidence after the cutoff

## Risks and assumptions

- Risk: the repository may be intentionally incomplete.
- Risk: challenge artifacts may be supplied in a different branch or
  location.
- Assumption: the actual contract will define exact output semantics.
- Assumption: the actual dataset will contain enough evidence to validate
  temporal and scope rules.
- Assumption: an exact optimizer is feasible only if the objective and
  constraints are representable.

## Phase 2/3 exit condition

The current phase can only be exited with a documented blocker. A verified
implementation phase requires the missing repository artifacts.
