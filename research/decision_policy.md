# Decision Policy

## Policy principles

1. Evaluate the exact case and scope.
2. Verify eligibility before allocation.
3. Apply the primary KPI exactly as specified.
4. Evaluate secondary constraints independently.
5. Preserve pending, unavailable, partial-window, and projected states.
6. Never convert missing evidence to zero.
7. Never represent projected evidence as confirmed.
8. Keep unallocated budget explicit.
9. Never exceed available budget.
10. Never allocate to an ineligible ad.
11. Never claim causal uplift from correlation.
12. Preserve traceability to underlying evidence.

## Decision precedence

1. Reject malformed or ambiguous case identity.
2. Retrieve exact-scope evidence.
3. Apply evidence cutoff and temporal validity.
4. Validate metric status and units.
5. Compile eligibility and hard constraints.
6. Evaluate primary and secondary KPIs.
7. Optimize only within the feasible set.
8. Serialize and independently validate.

## Conservative behavior

When required evidence is missing or contradictory:

- Use an explicit unknown or unavailable state if the contract supports it.
- Do not substitute a zero.
- Do not infer a success from a pending metric.
- Do not allocate based on unsupported evidence.
- Preserve the budget as unallocated when the contract requires it.

## Creative policy

Creative recommendations must:

- Cite or reference actual assets or evidence.
- Avoid unsupported performance claims.
- Distinguish completed evidence from proposed experiments.
- Use `[]` when no valid recommendation exists.

## Experiment policy

An experiment is proposed only if:

- The evidence gap is explicit.
- Units and assignment can be defined.
- Measurement windows fit deadlines.
- Randomization or another valid identification design is feasible.
- The experiment does not violate campaign restrictions.

## Contract gap

The repository does not specify the allowed decision statuses or output
semantics. The policy above is therefore a design policy, not a verified
challenge policy.
