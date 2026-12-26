
"""Consolidated benchmark runner for Machina CAD De-ID."""

import argparse
import hashlib
import json
import platform
import subprocess
import sys
import time

from datetime import datetime, timezone
from pathlib import Path


VERSION = "1.0"

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "benchmarks" / "results"

FROZEN_DETECTOR_HASH = (
    "7468cfd0364db8a17934a05b22766a622"
    "57e39b8ae944af55f93fba24b7c4376"
)

# Explicitly select the original completed experiments.
REFERENCE_REPORTS = {
    "detection_baseline":
        "detection_baseline_v1.json",

    "detection_v2":
        "detection_optimized_v2.json",

    "detection_v3":
        "detection_optimized_v3.json",

    "detection_v31":
        "detection_optimized_v31.json",

    "independent_v2":
        "independent_evaluation_v2_original.json",

    "independent_v3":
        "independent_evaluation_v3_original.json",

    "independent_v31":
        "independent_detector_v31.json",

    "holdout":
        "holdout_results_v31_original.json",

    "privacy":
        "privacy_results_20261226T153714735762Z.json",

    "geometry":
        "geometry_results_20261226T154154396363Z.json",

    "performance":
        "performance_results_20261226T160053698713Z.json",

    "step_scalability":
        "step_scalability_results_20261226T161255669577Z.json",
}


def utc_timestamp():
    return datetime.now(timezone.utc).isoformat()


def filename_timestamp():
    return datetime.now(timezone.utc).strftime(
        "%Y%m%dT%H%M%S%fZ"
    )


def sha256_file(path):
    digest = hashlib.sha256()

    with Path(path).open("rb") as file:
        for chunk in iter(
            lambda: file.read(1024 * 1024),
            b"",
        ):
            digest.update(chunk)

    return digest.hexdigest()


def read_json(path):
    with Path(path).open(
        "r",
        encoding="utf-8",
    ) as file:
        return json.load(file)


def write_json(path, data):
    with Path(path).open(
        "x",
        encoding="utf-8",
    ) as file:
        json.dump(
            data,
            file,
            indent=2,
            allow_nan=False,
        )


def get_git_information():
    information = {}

    commands = {
        "commit": ["git", "rev-parse", "HEAD"],
        "branch": [
            "git",
            "rev-parse",
            "--abbrev-ref",
            "HEAD",
        ],
        "status": [
            "git",
            "status",
            "--porcelain",
        ],
    }

    for name, command in commands.items():
        try:
            result = subprocess.run(
                command,
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=True,
            )

            information[name] = (
                result.stdout.strip()
            )

        except (
            OSError,
            subprocess.CalledProcessError,
        ):
            information[name] = None

    information["working_tree_clean"] = (
        information["status"] == ""
    )

    return information


def snapshot_reports():
    return {
        path.name: sha256_file(path)
        for path in sorted(
            RESULTS_DIR.glob("*.json")
        )
        if path.is_file()
    }


def verify_snapshot(snapshot):
    changed = []
    missing = []

    for name, original_hash in snapshot.items():
        path = RESULTS_DIR / name

        if not path.is_file():
            missing.append(name)

        elif sha256_file(path) != original_hash:
            changed.append(name)

    return {
        "checked_reports": len(snapshot),
        "changed_reports": changed,
        "missing_reports": missing,
        "preserved": not changed and not missing,
    }


def collect_reference_reports():
    collected = {}
    missing = []
    invalid = []

    for name, filename in REFERENCE_REPORTS.items():
        path = RESULTS_DIR / filename

        if not path.is_file():
            missing.append(filename)
            continue

        try:
            data = read_json(path)

            if not isinstance(data, dict):
                raise ValueError(
                    "Expected a JSON object."
                )

            collected[name] = {
                "filename": filename,
                "sha256": sha256_file(path),
                "size_bytes": path.stat().st_size,
                "data": data,
            }

        except (
            OSError,
            ValueError,
            TypeError,
        ):
            invalid.append(filename)

    return collected, missing, invalid


def build_execution_plan(mode):
    if mode == "existing":
        return []

    plan = [
        {
            "name": "privacy",
            "module": "benchmarks.privacy_benchmark",
            "arguments": [],
            "pattern": "privacy_results_*.json",
        },
        {
            "name": "geometry",
            "module": "benchmarks.geometry_benchmark",
            "arguments": [],
            "pattern": "geometry_results_*.json",
        },
    ]

    if mode == "quick":
        performance_arguments = [
            "--sizes", "1", "10",
            "--repetitions", "1",
            "--per-format-count", "2",
        ]

        step_arguments = [
            "--sizes", "1", "6",
            "--repetitions", "1",
        ]

    else:
        performance_arguments = [
            "--sizes",
            "1", "10", "50",
            "100", "250", "500",
            "--repetitions", "3",
            "--per-format-count", "10",
        ]

        step_arguments = [
            "--sizes",
            "1", "6", "12", "30", "60",
            "--repetitions", "3",
        ]

    plan.extend([
        {
            "name": "performance",
            "module":
                "benchmarks.performance_benchmark",
            "arguments": performance_arguments,
            "pattern": "performance_results_*.json",
        },
        {
            "name": "step_scalability",
            "module":
                "benchmarks.step_scalability_benchmark",
            "arguments": step_arguments,
            "pattern":
                "step_scalability_results_*.json",
        },
    ])

    return plan


def run_experiment(specification, run_directory):
    name = specification["name"]

    command = [
        sys.executable,
        "-m",
        specification["module"],
        *specification["arguments"],
    ]

    pattern = specification["pattern"]

    before = {
        path.name
        for path in RESULTS_DIR.glob(pattern)
    }

    log_path = run_directory / f"{name}.log"

    print("\n" + "=" * 72)
    print("Running:", name)
    print("=" * 72, flush=True)

    start = time.perf_counter()

    result = {
        "name": name,
        "module": specification["module"],
        "arguments": specification["arguments"],
        "started_utc": utc_timestamp(),
        "status": "ERROR",
        "return_code": None,
        "reports": [],
        "log_file": log_path.name,
    }

    try:
        with log_path.open(
            "x",
            encoding="utf-8",
        ) as log_file:

            with subprocess.Popen(
                command,
                cwd=ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                errors="replace",
            ) as process:

                try:
                    for line in process.stdout:
                        print(
                            line,
                            end="",
                            flush=True,
                        )

                        log_file.write(line)
                        log_file.flush()

                    return_code = process.wait()

                except KeyboardInterrupt:
                    process.terminate()

                    try:
                        process.wait(timeout=10)

                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()

                    raise

        result["return_code"] = return_code

        new_reports = sorted(
            path
            for path in RESULTS_DIR.glob(pattern)
            if path.name not in before
        )

        valid_reports = True

        for path in new_reports:
            try:
                data = read_json(path)

                if not isinstance(data, dict):
                    raise ValueError(
                        "Expected a JSON object."
                    )

                result["reports"].append({
                    "filename": path.name,
                    "sha256": sha256_file(path),
                    "data": data,
                })

            except (OSError, ValueError):
                valid_reports = False

        if (
            return_code == 0
            and len(new_reports) == 1
            and valid_reports
        ):
            result["status"] = "COMPLETED"

        else:
            result["status"] = "FAILED"

    except Exception as error:
        result["error_type"] = (
            type(error).__name__
        )

    finally:
        result["finished_utc"] = utc_timestamp()

        result["elapsed_seconds"] = round(
            time.perf_counter() - start,
            6,
        )

    return result


def run_benchmarks(mode="existing"):
    start = time.perf_counter()

    RESULTS_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    run_id = filename_timestamp()

    run_directory = (
        RESULTS_DIR
        / "consolidated_runs"
        / run_id
    )

    run_directory.mkdir(
        parents=True,
        exist_ok=False,
    )

    git_information = get_git_information()

    detector_path = ROOT / "src" / "detector.py"

    detector_hash = sha256_file(detector_path)

    detector_frozen = (
        detector_hash == FROZEN_DETECTOR_HASH
    )

    original_snapshot = snapshot_reports()

    references, missing, invalid = (
        collect_reference_reports()
    )

    plan = build_execution_plan(mode)

    executions = []

    print("\nMACHINA CAD DE-ID")
    print("CONSOLIDATED BENCHMARK RUNNER")
    print("=" * 72)

    print("Mode:", mode)
    print("Run ID:", run_id)
    print("Reference reports:", len(references))
    print("Detector unchanged:", detector_frozen)

    for specification in plan:
        executions.append(
            run_experiment(
                specification,
                run_directory,
            )
        )

    integrity = verify_snapshot(
        original_snapshot
    )

    detector_unchanged_during_run = (
        sha256_file(detector_path)
        == detector_hash
    )

    completed = sum(
        result["status"] == "COMPLETED"
        for result in executions
    )

    failed = len(executions) - completed

    overall_success = (
        not missing
        and not invalid
        and integrity["preserved"]
        and detector_frozen
        and detector_unchanged_during_run
        and failed == 0
    )

    report = {
        "project": "Machina CAD De-ID",
        "runner_version": VERSION,
        "run_id": run_id,
        "timestamp_utc": utc_timestamp(),
        "mode": mode,

        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "machine": platform.machine(),
        },

        "repository": git_information,

        "detector": {
            "sha256": detector_hash,
            "expected_sha256": FROZEN_DETECTOR_HASH,
            "matches_frozen_version": detector_frozen,
            "unchanged_during_run":
                detector_unchanged_during_run,
        },

        "summary": {
            "status": (
                "COMPLETED"
                if overall_success
                else "REVIEW_REQUIRED"
            ),

            "reference_reports_expected":
                len(REFERENCE_REPORTS),

            "reference_reports_collected":
                len(references),

            "missing_reference_reports": missing,

            "invalid_reference_reports": invalid,

            "experiments_requested": len(plan),

            "experiments_completed": completed,

            "experiments_failed": failed,

            "historical_reports_preserved":
                integrity["preserved"],
        },

        "reference_reports": references,

        "new_experiments": executions,

        "historical_report_integrity": integrity,

        "limitations": [
            "Reference results are historical measurements.",
            "Historical results are not newly executed tests.",
            "Development datasets were used for detector tuning.",
            "The frozen holdout is synthetic and author-aware.",
            "Quick runs are not substitutes for full experiments.",
            "A completed subprocess does not independently "
            "certify scientific benchmark success.",
            "Geometry metric matching does not prove "
            "exact geometric identity.",
            "STEP outputs require manual release review.",
            "Repeated processing operations are not unique files.",
            "Raw consolidated reports remain local.",
        ],
    }

    report["total_elapsed_seconds"] = round(
        time.perf_counter() - start,
        6,
    )

    destination = (
        run_directory / "consolidated_results.json"
    )

    write_json(destination, report)

    return report, destination


def print_report(report, destination):
    summary = report["summary"]

    print("\n" + "=" * 72)
    print("CONSOLIDATED RESULTS")
    print("=" * 72)

    for key, value in summary.items():
        print(f"{key}: {value}")

    print("\nREFERENCE REPORTS")
    print("-" * 72)

    for name, entry in report[
        "reference_reports"
    ].items():
        print(
            f"{name:<24} "
            f"{entry['size_bytes']:>8} bytes"
        )

    if report["new_experiments"]:
        print("\nNEW EXPERIMENTS")
        print("-" * 72)

        for result in report["new_experiments"]:
            print(
                f"{result['name']:<24} "
                f"{result['status']:<12} "
                f"{result['elapsed_seconds']:.3f}s"
            )

    print(
        "\nTotal elapsed time:",
        report["total_elapsed_seconds"],
        "seconds",
    )

    print("\nConsolidated report:")
    print(destination)


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Collect and execute Machina CAD De-ID "
            "benchmark experiments."
        )
    )

    parser.add_argument(
        "--mode",
        choices=["existing", "quick", "full"],
        default="existing",
        help=(
            "Collect existing results or execute "
            "quick/full experiments."
        ),
    )

    args = parser.parse_args()

    report, destination = run_benchmarks(
        mode=args.mode
    )

    print_report(report, destination)

    return (
        0
        if report["summary"]["status"] == "COMPLETED"
        else 1
    )


if __name__ == "__main__":
    sys.exit(main())
