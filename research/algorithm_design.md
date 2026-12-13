# Algorithm Design

## Selection rationale

The current repository has no actual dataset or evaluation contract. A
verified algorithm cannot be selected. The design uses the following
principles:

- Prefer deterministic exact methods over learned methods.
- Make unknown evidence explicit.
- Enforce hard constraints before optimizing.
- Preserve evidence traceability.
- Fail closed when the contract or evidence is ambiguous.

## Provisional primary algorithm

The provisional primary algorithm is a deterministic constraint compiler
followed by a linear or mixed-integer allocation optimizer.

Why this is plausible:

- It directly represents budget, eligibility, cap, and allocation
  constraints.
- It produces auditable allocations and explicit unallocated budget.
- It can be validated independently.

Why it is not yet verified:

- The objective, constraint grammar, numeric precision, and output contract
  are unknown.
- The actual metrics and uncertainty are unknown.
- No data exists to test infeasibility and numerical behavior.

## Robustness extension

If metric intervals are present and calibrated, use a robust counterpart with
an explicit uncertainty budget. This is not selected because no uncertainty
representation exists in the repository.

## Offline policy-learning extension

Logged-policy methods are not selected. They require logged decisions,
propensities, overlap, and representative behavior. None is present.

## Causal extension

Causal incremental-effect estimation is not selected. The repository has no
assignment, control, treatment, or identification strategy.

## Baselines

### Rule-based baseline

1. Parse the exact case.
2. Apply eligibility and scope rules.
3. Apply primary and secondary thresholds.
4. Return a deterministic decision.

### Feasible-allocation baseline

1. Identify eligible actions.
2. Apply simple deterministic priority.
3. Allocate to hard caps without exceeding budget.
4. Preserve explicit unallocated budget.

The baselines cannot be instantiated until the contract is supplied.

## Conservative fallback

If evidence is missing or the compiled model is unsupported:

- Do not invent a metric.
- Do not treat missing evidence as zero.
- Do not allocate to an ineligible ad.
- Preserve unallocated budget.
- Emit an explicit conservative status if the output contract permits it.

## Numeric and determinism requirements

- Use exact decimal arithmetic for monetary values if the contract requires
  it.
- Set deterministic tie-breaking.
- Use stable, explicit tolerances.
- Never rely on nondeterministic solver ordering.
- Record solver status and any fallback.

## Algorithm selection conclusion

The exact allocation optimizer is the only provisional selection. No
innovative ML or causal method is selected as verified.
