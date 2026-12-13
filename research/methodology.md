# Methodology

## Phase 2 methodology

The literature survey prioritized peer-reviewed work and official records.
The synthesis separated:

- Optimization under uncertainty.
- Constrained bandit learning.
- Contextual and logged-feedback learning.
- Causal measurement and policy learning.
- Experiment design.

No paper was used to claim challenge performance.

## Phase 3 verification methodology

Each candidate method was evaluated against a fixed checklist:

1. Is the required input present in the repository?
2. Is the output contract known?
3. Is the metric status and uncertainty known?
4. Is a valid identification or logged-data assumption available?
5. Can the method be tested independently?
6. Can it preserve hard constraints?
7. Can it fail closed without fabricating evidence?

## Repository evidence

The repository contains only `README.md`. No actual dataset or evaluation
contract exists. The verification result for every data-dependent method is
therefore `blocked`, not `rejected`.

## Candidate evaluation

| Candidate | Required evidence | Repository result | Decision |
|---|---|---|---|
| Exact LP/MIP allocation | Constraint grammar, objective, numeric precision | Missing | Provisional only |
| Robust interval allocation | Metric uncertainty and calibration | Missing | Blocked |
| Logged policy evaluation | Logged decisions, propensities, overlap | Missing | Blocked |
| Causal effect estimation | Assignment or identification assumptions | Missing | Blocked |
| Contextual bandit | Repeated comparable actions and feedback | Missing | Blocked |
| Deterministic rule engine | Eligibility, scope, and status rules | Missing | Provisional only |

## Baseline strategy

Two baselines are required by the challenge protocol:

1. Rule-based baseline: apply the known eligibility and threshold rules in a
   deterministic order.
2. Straightforward feasible-allocation baseline: allocate the available
   budget to eligible actions using a simple deterministic objective.

Neither baseline can be instantiated without the actual contract.

## Validation strategy

The future implementation must be tested at three levels:

- Unit tests for parsing, temporal filtering, metric status, and constraints.
- Adversarial tests for missing/conflicting evidence and invalid units.
- Independent full-run validation over all 500 cases.

The repository currently lacks the data needed to execute any of these
tests.
