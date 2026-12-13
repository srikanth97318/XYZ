# Research Gap

## Repository-grounded gap

The repository currently contains only `README.md` with `# XYZ`. It has no
challenge dataset, source code, problem statement, submission contract,
campaign briefs, media assets, SQLite databases, CSV files, or examples.
Therefore the most important research gap is not a missing model; it is the
absence of the evidence needed to verify any model or policy.

## What cannot be inferred

The following are not known from repository evidence:

- The primary KPI and its unit.
- Secondary KPI thresholds.
- Case, campaign, scope, ad-variant, and evidence relationships.
- Evidence cutoff semantics and temporal validity.
- Eligibility and scope rules.
- Budget, allocation, deadline, and hard-cap rules.
- Output schema and JSON semantics.
- Evaluation metric and baseline behavior.
- Whether media inspection is required.

## Candidate improvements

### 1. Exact constraint compilation plus linear allocation

Potential benefit: deterministic, auditable, and exact handling of budgets,
eligibility, caps, and allocation restrictions.

Feasibility against current repository: **not verifiable**. The constraints
and input types are absent.

Required evidence: actual contract, schemas, 500-case data, and a reference
validator.

### 2. Robust interval-aware allocation

Potential benefit: avoid over-allocation when metric estimates are uncertain.

Feasibility against current repository: **not verifiable**. No metric
uncertainty representation, confidence interval, or sampling model exists.

Required evidence: metric status, confidence interval semantics, and a
calibrated uncertainty rule.

### 3. Offline logged-policy evaluation

Potential benefit: evaluate a policy from historical decisions without
online experimentation.

Feasibility against current repository: **not verifiable**. No logged
decisions, propensities, overlaps, or random traffic are present.

Required evidence: decision logs, propensity behavior, outcome records, and
a valid offline evaluator.

### 4. Causal incremental-effect estimation

Potential benefit: distinguish incremental impact from correlation.

Feasibility against current repository: **not verifiable**. No treatment,
control, assignment, or identification strategy exists.

Required evidence: experiment assignments or credible observational
identification assumptions.

## Selected innovations

No innovation can be honestly selected as implemented or experimentally
validated. For future implementation, the only provisional selection is:

- A deterministic constraint compiler and exact feasible-allocation
  optimizer, with a conservative fallback.
- An independent validator that checks every output field and constraint.

This selection is provisional because the actual constraint grammar,
numeric precision, objective, and output contract remain unavailable.

## Research gap conclusion

The repository cannot support a claim of feasibility, novelty, or measured
improvement. The Phase 2 research gap is therefore a data-and-contract gap,
not an algorithm gap.
