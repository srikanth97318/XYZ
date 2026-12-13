# Campaign allocation agent

This is a deterministic Python implementation for the December Orchestrate campaign task. It uses only the Python standard library; no API credentials, external services, or third-party packages are needed.

## Reproduce the scored output

Place the supplied `dataset/` folder beside this directory, then run from the repository root:

```bash
python code/main.py --dataset dataset --output output.csv
```

From an extracted `code.zip` package root, provide absolute paths to the supplied inputs and generated output:

```bash
python main.py --dataset /path/to/dataset --output /path/to/output.csv
```

## Run the evaluator

```bash
python code/evaluation/main.py --dataset dataset --output output.csv
```

From an extracted package root, run `python evaluation/main.py --dataset /path/to/dataset --output /path/to/output.csv`.

The evaluator checks contract shape, case coverage, budget reconciliation, eligibility, active allocation caps, independently recomputed primary values from cutoff-valid source rows, evidence citation resolution and `as_of` availability, creative segment traceability, and completed comparison assignment/report lineage. It writes per-case verdicts to `evaluation/evaluation.md` and an evidence-linked record to `evaluation/decision_traces.jsonl`. Its per-case PASS means only that these deterministic consistency checks found no issue. The dataset has no independent case-level ground truth, so this evaluator does not report accuracy, campaign effectiveness, or recommendation quality. The JSONL records are evaluator-generated decision/evidence traces, not hidden tool-call logs.

Completed comparisons are summarized from their assigned delivery records only when there are two explicitly randomized arms, the same scope and delivery date, comparable measurement stages and windows, and settled primary and secondary reports by the request cutoff. Findings are descriptive; the agent does not claim significance or causal uplift. Creative suggestions use timestamped CTA engagement only to propose a test and do not treat engagement as qualifying campaign performance.

For completed comparisons whose assignment notes use a generic treatment label, the agent identifies changed catalog fields from the ads actually assigned to each arm. It reports the served asset filenames when the asset differs, carries forward only the controls stated in the assignment notes, adds catalog fields such as copy and CTA only when their values match, and labels unrecorded spend-control intent as unspecified. The evaluator independently checks those descriptions against the assignment rows and ad catalog and checks their evidence citations.

## Reproducibility and usage

The submitted plan generation is deterministic and uses zero model/API calls. The usage report therefore records zero model tokens and zero model cost; the coding assistant used to develop this package is not part of the runtime agent.
