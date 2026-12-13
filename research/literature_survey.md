# Literature Survey

## Scope and evidence standard

This survey contains 11 relevant publications. It is a research synthesis,
not a claim about the challenge's measured performance. Publication details
were checked against official publisher, PMLR, Google Research, arXiv, or
OpenAlex records. The repository itself contains no challenge dataset or
evaluation contract, so no paper's result is treated as evidence that a
method will work for this challenge.

## 1. The Price of Robustness

- Authors: Dimitris Bertsimas and Melvyn Sim
- Year: 2004
- Venue: Operations Research, 52(1), 35-53
- DOI: https://doi.org/10.1287/opre.1030.0065
- Research problem: Solve linear optimization problems whose data are
  uncertain while controlling the trade-off between nominal performance and
  feasibility.
- Methodology: Adjustable robustness with probabilistic constraint-violation
  bounds; the resulting formulation remains linear.
- Main findings: Robustness can be tuned rather than applied as an all-or-
  nothing rule, and the price of robustness can be controlled.
- Limitations: Requires a usable uncertainty set or distributional
  assumption; uncertainty bounds may be poorly calibrated.
- Applicable ideas: Use explicit uncertainty budgets for allocation
  constraints, while keeping the formulation tractable.

## 2. A Contextual-Bandit Approach to Personalized News Article Recommendation

- Authors: Lihong Li, Wei Chu, John Langford, and Robert E. Schapire
- Year: 2010
- Venue: Proceedings of WWW 2010
- DOI: https://doi.org/10.1145/1772690.1772758
- Official paper: https://arxiv.org/abs/1003.0146
- Research problem: Personalize recommendations under changing content pools
  and limited feedback.
- Methodology: Contextual bandit learning with offline evaluation on
  previously recorded random traffic.
- Main findings: Contextual information improved click lift in their large
  logged dataset, and random traffic enables offline comparison.
- Limitations: Requires valid logged propensities and sufficiently
  representative random traffic; the study is not a general causal proof.
- Applicable ideas: Offline policy evaluation is relevant only if the
  challenge data contains logged decisions and known propensity behavior.

## 3. Further Optimal Regret Bounds for Thompson Sampling

- Authors: Shipra Agrawal and Navin Goyal
- Year: 2013
- Venue: AISTATS, PMLR 31, 99-107
- Official paper: https://proceedings.mlr.press/v31/agrawal13a.html
- Research problem: Establish near-optimal regret bounds for Thompson
  Sampling in multi-armed bandits.
- Methodology: Martingale-based analysis for Beta and Gaussian posterior
  sampling.
- Main findings: The paper proves near-optimal problem-independent and
  problem-dependent regret bounds.
- Limitations: The setting assumes a bandit feedback model and ignores
  constrained, nonstationary, or multi-objective campaign decisions.
- Applicable ideas: Use posterior uncertainty only if the challenge has
  repeated, comparable actions and a valid bandit feedback model.

## 4. Measuring Ad Effectiveness Using Geo Experiments

- Authors: Jon Vaver and Jim Koehler
- Year: 2011
- Venue: Google Research
- Official paper:
  https://research.google/pubs/measuring-ad-effectiveness-using-geo-experiments/
- Research problem: Measure search advertising effectiveness with a
  randomized geographic design.
- Methodology: Randomly assign non-overlapping geographic regions to control
  or treatment and measure the resulting outcomes.
- Main findings: Geo experiments provide a conceptually simple and
  interpretable causal measurement design.
- Limitations: Requires randomization, sufficient geographic units,
  interference control, and adequate sample size.
- Applicable ideas: Recommend a geo experiment only when the actual dataset
  supports units, assignment, and a valid measurement window.

## 5. A Comparison of Approaches to Advertising Measurement

- Authors: Brett R. Gordon, Florian Zettelmeyer, Neha Bhargava, and
  Dan Chapsky
- Year: 2019
- Venue: Marketing Science
- DOI: https://doi.org/10.1287/mksc.2018.1135
- Research problem: Compare advertising measurement approaches using large
  field experiments.
- Methodology: Compare observational and experimental approaches against
  field-experiment benchmarks.
- Main findings: Measurement methods differ materially; experimental
  benchmarks are important for judging observational claims.
- Limitations: Findings depend on the studied platform and experiment setting.
- Applicable ideas: Do not infer causal uplift from observational
  correlations; require a valid identification design.

## 6. Bandits with Knapsacks

- Authors: Ashwinkumar Badanidiyuru, Robert Kleinberg, and Aleksandrs Slivkins
- Year: 2013
- Venue: IEEE FOCS 2013
- DOI: https://doi.org/10.1109/focs.2013.30
- Official paper: https://arxiv.org/abs/1305.2545
- Research problem: Learn an action policy while respecting resource
  capacities.
- Methodology: Bandit algorithms with knapsack constraints and regret
  guarantees.
- Main findings: Resource-constrained bandit learning can achieve theoretical
  regret guarantees under stated assumptions.
- Limitations: Assumes repeated decisions, known resource consumption, and
  a stochastic environment; it does not directly handle arbitrary campaign
  eligibility rules.
- Applicable ideas: The conceptual framing is useful, but a static challenge
  should use exact feasibility checks rather than online learning unless the
  contract explicitly requires sequential adaptation.

## 7. Doubly Robust Policy Evaluation and Optimization

- Authors: Miroslav Dudik, Dumitru Erhan, John Langford, and Lihong Li
- Year: 2014
- Venue: Statistical Science, 29(4), 485-511
- DOI: https://doi.org/10.1214/14-STS500
- Research problem: Evaluate and optimize policies from partially observed
  contextual-bandit feedback.
- Methodology: Combine direct reward modeling with inverse-propensity
  weighting for doubly robust estimates.
- Main findings: Doubly robust estimation improves robustness and variance
  compared with either component alone.
- Limitations: Requires an adequate propensity model and overlap; it is not
  robust to arbitrary unobserved confounding.
- Applicable ideas: Use only if logged action propensities and valid overlap
  are available.

## 8. Counterfactual Risk Minimization

- Authors: Adith Swaminathan and Thorsten Joachims
- Year: 2015
- Venue: ICML, PMLR 37, 814-823
- Official paper:
  https://proceedings.mlr.press/v37/swaminathan15.html
- Research problem: Learn policies from logged bandit feedback without
  overfitting to propensity-weighted empirical risk.
- Methodology: Counterfactual risk minimization and variance-aware
  generalization bounds.
- Main findings: The policy optimizer improved robustness and generalization
  in the evaluated tasks.
- Limitations: Requires logged propensities and assumptions about the
  logging policy; it is unsuitable for static evidence-only decisions.
- Applicable ideas: An offline policy-learning candidate only when the
  challenge contains logged decisions and propensities.

## 9. Policy Learning with Observational Data

- Authors: Susan Athey and Stefan Wager
- Year: 2021
- Venue: Econometrica, 89(1), 133-161
- DOI: https://doi.org/10.3982/ECTA15732
- Research problem: Learn treatment policies from observational data under
  application-specific constraints.
- Methodology: Semiparametrically efficient estimation with doubly robust
  effect estimates and policy optimization.
- Main findings: The method provides asymptotic utilitarian regret guarantees
  under the stated identification assumptions.
- Limitations: Causal identification, overlap, and constraint representation
  are essential; no guarantee applies under unobserved confounding.
- Applicable ideas: A useful framework for policy learning, but not a
  substitute for the challenge's evidence-cutoff and eligibility checks.

## 10. Robust Stochastic Optimization Made Easy with RSOME

- Authors: Zhi Chen, Melvyn Sim, and Peng Xiong
- Year: 2020
- Venue: Management Science
- DOI: https://doi.org/10.1287/mnsc.2020.3603
- Research problem: Make robust stochastic optimization easier to formulate
  and solve.
- Methodology: A modeling framework for robust stochastic optimization.
- Main findings: The framework supports tractable formulations across
  uncertainty representations.
- Limitations: Formulation quality depends on uncertainty sets and
  calibrated distributions; model complexity can obscure errors.
- Applicable ideas: Useful for a future robust allocation solver if metric
  uncertainty can be represented with defensible intervals.

## 11. Robust Optimization

- Authors: Aharon Ben-Tal, Laurent El Ghaoui, and Arkadi Nemirovski
- Year: 2009
- Venue: Princeton University Press
- Official publisher:
  https://press.princeton.edu/books/hardcover/9780691143682/robust-optimization
- Research problem: Build optimization models that remain feasible and
  near-optimal under uncertainty.
- Methodology: Robust counterpart construction for uncertain linear,
  conic, and integer optimization.
- Main findings: Robust formulations provide a principled framework for
  uncertainty-aware decisions.
- Limitations: Conservative uncertainty sets may reduce nominal
  performance; the model needs a valid description of uncertainty.
- Applicable ideas: A robust counterpart can be used for budget allocation
  after the challenge's metric uncertainty and constraints are known.

## Cross-paper synthesis

The publications converge on three principles:

1. Exact feasibility and explicit constraints must precede optimization.
2. Causal claims require identification, randomization, or credible
   observational assumptions.
3. Offline or logged-data methods require propensities, overlap, and
   representative behavior.

No surveyed paper justifies learning a campaign decision from a static
evidence table without verifying the actual schema and contract.
