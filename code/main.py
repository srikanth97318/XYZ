"""Run the deterministic challenge agent."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPOSITORY_ROOT = Path.cwd()
if not (REPOSITORY_ROOT / "dataset").is_dir():
    REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
if not (REPOSITORY_ROOT / "dataset").is_dir():
    REPOSITORY_ROOT = Path(__file__).resolve().parent

# `code.zip` contains the contents of this directory at its archive root.
# In that flattened layout, provide the package name expected by existing
# module imports without changing the normal repository package behavior.
if not (Path(__file__).resolve().parent / "code").is_dir() and Path(__file__).resolve().parent.name != "code":
    import types

    package = types.ModuleType("code")
    package.__path__ = [str(Path(__file__).resolve().parent)]
    sys.modules["code"] = package
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from code.allocation_optimizer import AllocationOptimizer
from code.case_interpreter import CaseInterpreter
from code.constraint_compiler import ConstraintCompiler
from code.data_loader import DatasetLoader
from code.decision_engine import DecisionEngine
from code.evidence_retriever import EvidenceRetriever
from code.metric_validator import MetricValidator
from code.output_serializer import OutputSerializer
from code.temporal_filter import TemporalFilter


def run(dataset_dir: str | Path, output_path: str | Path) -> int:
    loader = DatasetLoader(dataset_dir)
    engine = DecisionEngine(
        loader=loader,
        retriever=EvidenceRetriever(loader),
        temporal_filter=TemporalFilter(),
        interpreter=CaseInterpreter(),
        metric_validator=MetricValidator(),
        constraint_compiler=ConstraintCompiler(),
        optimizer=AllocationOptimizer(),
    )
    decisions = engine.evaluate_all()
    case_ids = [decision.case_id for decision in decisions]
    if len(decisions) != 500 or len(set(case_ids)) != 500:
        raise ValueError(
            f"Expected 500 unique decisions, got {len(decisions)} "
            f"with {len(set(case_ids))} unique IDs"
        )
    OutputSerializer().write(decisions, output_path)
    print(
        f"Generated {len(decisions)} decisions at "
        f"{Path(output_path).resolve()}"
    )
    return len(decisions)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="dataset")
    parser.add_argument("--output", default="output.csv")
    args = parser.parse_args()
    run(args.dataset, args.output)


if __name__ == "__main__":
    main()
