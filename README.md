# Campaign Optimizer

**Evidence-Based AI Agent for Marketing Budget Allocation**

An independent, deterministic Python implementation of HackerRank Orchestrate’s December 2026 challenge, **“Are the Campaigns Working?”** This project is not affiliated with or endorsed by HackerRank. Despite the suggested “AI Agent” tagline, the implementation uses explicit rules and calculations; it does not call an LLM or use machine learning.

## 1. Project overview

Campaign Optimizer turns each scored campaign request and its available evidence into a constrained, auditable allocation, with a structured CSV result and source references.

## 2. Problem statement and motivation

The challenge provides campaign requests, historical delivery and outcome evidence, eligibility rules, limits, and booking terms. For each scored request, the system must recommend an allocation that respects its budget and evidence cutoff, then explain the decision with source references. The supplied challenge data is synthetic; the output is an exercise in evidence-grounded decision making, not a forecast of real campaign performance.

## 3. Key capabilities

- Joins request-scoped and campaign-scoped evidence from CSV files and SQLite.
- Applies each request’s `as_of` cutoff to delivery, outcome, ad-limit, assignment, and video evidence.
- Calculates supported primary and secondary metrics and tracks confirmed, pending, partial, unavailable, and projected evidence states.
- Handles standard allocations, indivisible full-block bookings, full-budget alternatives, and fixed non-proratable booking options.
- Applies scope and ad eligibility, request budgets, signed booking amounts, and applicable caps before allocating.
- Produces conservative, cited creative recommendations and descriptive comparisons of qualifying randomized tests.
- Provides a separate evaluator that checks output consistency against source records.

## 4. How the system works

1. Load and validate the request files and evidence tables.
2. Retrieve evidence scoped to each case and campaign.
3. Filter evidence against the request’s `as_of` date and interpret its status and revisions.
4. Interpret the requested objective, budget, eligibility, limits, and applicable booking terms.
5. Calculate supported metrics, compile constraints, and select feasible allocations.
6. Build source-linked rationale, creative analysis, and any qualifying comparison summaries.
7. Serialize one row per case to `output.csv`; the evaluator independently checks the resulting artifact.

## 5. System architecture

```mermaid
flowchart LR
    A[Challenge CSV and SQLite data] --> B[DatasetLoader]
    B --> C[EvidenceRetriever]
    C --> D[TemporalFilter]
    D --> E[CaseInterpreter]
    D --> F[MetricValidator]
    E --> G[ConstraintCompiler]
    F --> H[AllocationOptimizer]
    G --> H
    H --> I[DecisionEngine]
    D --> I
    I --> J[CreativeAnalyzer]
    I --> K[ComparisonAnalyzer]
    J --> L[OutputSerializer]
    K --> L
    I --> L
    L --> M[output.csv]
    M --> N[Independent evaluation runner]
    A --> N
```

## 6. Technical stack

| Component | Technology |
| --- | --- |
| Runtime | Python 3.10 or later |
| Implementation | Python standard library; no third-party runtime packages |
| Input evidence | CSV and SQLite, read with `csv` and `sqlite3` |
| Output | CSV with JSON-encoded fields, written with `csv` and `json` |
| Tests | `unittest` |
| Architecture diagram | Mermaid in this documentation |

## 7. Decision-making and allocation methodology

For standard requests, the optimizer ranks eligible ad-and-scope choices using historical primary-metric utility per dollar, then allocates subject to remaining budget and applicable per-choice and shared scope limits. The objective calculations are:

- **Cost per outcome:** historical spend divided by confirmed outcomes; lower cost is preferred.
- **Maximum confirmed outcomes:** confirmed outcome count; the standard ranking uses outcomes per dollar.
- **Net value:** supported unit value multiplied by confirmed outcomes, less spend; the standard ranking uses net value per dollar.

These rankings use observed history and a simple proportional response assumption. They do not establish that an allocation is globally optimal or that outcomes will scale linearly in practice.

The other modes preserve their contract-specific terms. Full-block bookings are indivisible and require the relevant confirmed evidence and secondary limit to pass. Full-budget alternatives use the quoted spend and supported signed contribution terms. Fixed booking menus are treated as indivisible options; feasible option combinations are checked against the request budget, eligibility, and applicable caps. An infeasible amount remains unallocated. In every mode, `unallocated_budget_usd` is the request budget minus the sum of selected allocations.

## 8. Evidence validation and temporal reasoning

Each case uses its own `as_of` timestamp as the historical evidence boundary. Delivery rows after the cutoff are excluded. Outcome and secondary metric reports are filtered by report time; the validator uses the latest applicable snapshot and rejects conflicting same-date snapshots. Ad restrictions must be both effective and reported by the cutoff. Assignment and video-segment evidence is also cutoff-filtered.

Evidence state matters to decisions: pending or unsettled results are not treated as confirmed; incomplete windows remain partial; absent evidence is unavailable; and projections are labeled as projections rather than observed outcomes. Eligibility is checked for the requested scope, and active ad limits and remaining-capacity restrictions are applied as hard constraints. Evidence references in the output point to the records used for claims and decisions.

## 9. Evaluation methodology and verified results

The evaluator reads the generated CSV and the supplied source evidence. It checks case coverage and output structure, budget reconciliation, eligibility and active caps, metric consistency, pre-cutoff evidence, and cited record scope and timing. It independently recomputes reported primary metrics from cutoff-valid source rows. It also checks that creative claims are supported by eligible evidence and restrictions, and that comparison summaries use qualifying randomized assignments and settled results without causal or statistical-significance claims.

The latest recorded full run reports **71 tests passed** and **500 of 500 cases PASS, 0 REVIEW**. These are internal consistency results against the supplied challenge data. There is no independent ground-truth allocation, so they do not measure real-world accuracy, campaign uplift, or economic optimality. See [`code/evaluation/evaluation.md`](code/evaluation/evaluation.md) and [`code/evaluation/usage_report.md`](code/evaluation/usage_report.md) for the run reports.

## 10. Project structure

```text
.
├── code/
│   ├── main.py                     # Full-run entry point
│   ├── data_loader.py              # CSV and SQLite loading
│   ├── evidence_retriever.py       # Case/campaign evidence retrieval
│   ├── temporal_filter.py          # as_of filtering and evidence status
│   ├── case_interpreter.py         # Objective and booking interpretation
│   ├── metric_validator.py         # Historical metric calculations
│   ├── constraint_compiler.py      # Eligibility and hard limits
│   ├── allocation_optimizer.py     # Feasible allocation selection
│   ├── decision_engine.py          # Decision orchestration and rationale
│   ├── creative_analyzer.py        # Restricted, evidence-based suggestions
│   ├── comparison_analyzer.py      # Completed randomized comparisons
│   ├── output_serializer.py        # Eight-column CSV writer
│   └── evaluation/                 # Independent evaluator and reports
├── dataset/                        # Challenge inputs and output format guide
├── tests/                          # Unit and evaluator tests
├── research/                       # Review notes and research
├── output.csv                      # Generated scored output
├── problem_statement.md            # Challenge contract and data guide
└── SUBMISSION.md                   # Local packaging requirements
```

Some research design notes are historical and explicitly provisional. The current behavior is defined by `code/` and the published challenge contract, not by superseded design sketches.

## 11. Installation and setup

Use Python 3.10 or later. The runtime uses only the Python standard library, so no package installation is required. From the repository root, confirm the interpreter is available:

```bash
python3 --version
```

The challenge inputs must be present in `dataset/`. The input inventory and output contract are described in [`problem_statement.md`](problem_statement.md) and [`dataset/output_json.md`](dataset/output_json.md).

## 12. Execution

Run the agent, evaluator, and tests from the repository root:

```bash
python3 code/main.py --dataset dataset --output output.csv
python3 code/evaluation/main.py --dataset dataset --output output.csv
python3 -m unittest discover -s tests -v
```

The evaluator writes its per-case report and decision traces under `code/evaluation/` using its configured defaults. Running the agent regenerates `output.csv`. The pipeline makes no model or external API calls.

## 13. Output schema

`output.csv` contains one row per scored case and these eight columns:

```csv
case_id,allocations_json,unallocated_budget_usd,decision_metrics_json,creative_recommendations_json,comparisons_json,evidence_refs_json,rationale
```

| Column | Meaning |
| --- | --- |
| `case_id` | Unique scored request identifier. |
| `allocations_json` | JSON array of selected ad, scope, and allocation amount records. |
| `unallocated_budget_usd` | Request budget remaining after selected allocations. |
| `decision_metrics_json` | JSON array of supported metric values and evidence states used in the decision. |
| `creative_recommendations_json` | JSON array of permitted, evidence-linked creative suggestions; may be empty. |
| `comparisons_json` | JSON array of supported completed comparison summaries; may be empty. |
| `evidence_refs_json` | JSON array of source record references. |
| `rationale` | Human-readable explanation of the decision and relevant constraints. |

## 14. Example output

This excerpt is from the current `case_442` row; JSON formatting is simplified for readability:

```text
case_id: case_442
allocations_json: [{"ad_variant_id":"ad_13","scope":{"scope_id":"scope_293"},"allocation_usd":42},{"ad_variant_id":"ad_12","scope":{"scope_id":"scope_294"},"allocation_usd":58}]
unallocated_budget_usd: 20
rationale: Book the feasible indivisible signed option selection: 17 projected outcomes; Two-market bundle: Seattle ad_13 $42 / 10 projected outcomes, Boston ad_12 $58 / 7 projected outcomes; pooled seven_day_uninstall_rate 2/30 (6.67%); market seven_day_uninstall_rate counts boston 1/18, seattle 1/12. Options are not prorated; projected counts and secondary rates come from the booking terms in the request.
```

## 15. Limitations and assumptions

- The supplied challenge dataset is synthetic and does not validate real campaign performance.
- Standard allocation rankings depend on historical rates and a proportional response assumption; spend saturation, auction dynamics, and uncertainty are not modeled.
- The solution is deterministic rules-based software, not an LLM or predictive machine-learning model.
- Creative analysis treats playback starts and CTA clicks as engagement evidence, not proof of conversion improvement. It abstains when available evidence or restrictions do not support a suggestion.
- Comparison analysis is descriptive. It requires supported randomized arms and settled results, and does not infer causality or statistical significance.
- Some fixed-option request terms are interpreted from explicit source wording; malformed or ambiguous terms can limit what is safely allocatable.
- The evaluator checks internal consistency and source support, not ground-truth correctness or economic optimality.
- The transcript package documents that the latest hosted structured Codex rollout could not be exported; the included sanitized trace is not a claim of complete trace capture.

## 16. Future improvements

- Model response saturation and uncertainty when suitable evidence and a validated method are available.
- Expand structured parsing and validation for signed booking menus and unusual contract terms.
- Add richer, source-linked creative asset metadata while retaining explicit placement restrictions.
- Add independent reference decisions or outcome studies before reporting accuracy or uplift metrics.

## 17. Challenge context and acknowledgements

This repository contains an independent solution to HackerRank Orchestrate’s December 2026 challenge, **“Are the Campaigns Working?”** Challenge instructions, synthetic inputs, and output requirements are retained in the repository for reproducibility. HackerRank is acknowledged as the challenge organizer; no official endorsement is implied. Submission packaging requirements are documented in [`SUBMISSION.md`](SUBMISSION.md).
