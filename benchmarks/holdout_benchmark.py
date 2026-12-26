
"""Evaluate the frozen Machina detector on new synthetic cases."""

import hashlib
import json
import platform
import sys
import time

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from src.detector import SensitiveInfoDetector

from benchmarks.holdout_dataset import (
    build_dataset,
    CATEGORIES,
    DATASET_VERSION,
    SEED,
)


BENCHMARK_VERSION = "1.0"

ROOT = Path(__file__).resolve().parents[1]

RESULTS_DIR = ROOT / "benchmarks" / "results"

DETECTOR_PATH = ROOT / "src" / "detector.py"

FROZEN_VERSION = "3.1"

FROZEN_SHA256 = (
    "7468cfd0364db8a17934a05b22766a622"
    "57e39b8ae944af55f93fba24b7c4376"
)


def sha256_file(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def dataset_hash(dataset):
    serialized = json.dumps(
        dataset,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    return hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()


def calculate_metrics(tp, fp, fn):
    precision = (
        tp / (tp + fp)
        if tp + fp
        else 0.0
    )

    recall = (
        tp / (tp + fn)
        if tp + fn
        else 0.0
    )

    f1 = (
        2 * precision * recall
        / (precision + recall)
        if precision + recall
        else 0.0
    )

    return {
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": round(precision, 8),
        "recall": round(recall, 8),
        "f1_score": round(f1, 8),
    }


def serialize_counter(counter):
    return [
        {
            "category": category,
            "start": start,
            "end": end,
            "count": count,
        }
        for (
            category,
            start,
            end,
        ), count in sorted(counter.items())
    ]


def run_benchmark():
    detector_hash = sha256_file(
        DETECTOR_PATH
    )

    if detector_hash != FROZEN_SHA256:
        raise RuntimeError(
            "Detector source differs from the "
            "frozen evaluation version."
        )

    if SensitiveInfoDetector.VERSION != FROZEN_VERSION:
        raise RuntimeError(
            "Unexpected detector version."
        )

    detector = SensitiveInfoDetector()

    dataset = build_dataset()

    fingerprint = dataset_hash(dataset)

    category_counts = {
        category: {
            "tp": 0,
            "fp": 0,
            "fn": 0,
        }
        for category in CATEGORIES
    }

    group_counts = {}

    total_tp = 0
    total_fp = 0
    total_fn = 0

    exact_cases = 0

    negative_cases = 0
    preserved_negative_cases = 0

    detection_seconds = 0.0

    errors = []

    start = time.perf_counter()

    for case in dataset:
        expected = Counter(
            (
                item["category"],
                item["start"],
                item["end"],
            )
            for item in case["expected"]
        )

        detection_start = time.perf_counter()

        detections = detector.detect(
            case["text"]
        )

        detection_seconds += (
            time.perf_counter()
            - detection_start
        )

        predicted = Counter(
            (
                detection.type,
                detection.start,
                detection.end,
            )
            for detection in detections
        )

        true_positives = expected & predicted

        false_positives = predicted - expected

        false_negatives = expected - predicted

        tp = sum(
            true_positives.values()
        )

        fp = sum(
            false_positives.values()
        )

        fn = sum(
            false_negatives.values()
        )

        total_tp += tp
        total_fp += fp
        total_fn += fn

        exact = expected == predicted

        if exact:
            exact_cases += 1

        group = group_counts.setdefault(
            case["group"],
            {
                "cases": 0,
                "exact_cases": 0,
                "tp": 0,
                "fp": 0,
                "fn": 0,
            },
        )

        group["cases"] += 1
        group["exact_cases"] += int(exact)

        group["tp"] += tp
        group["fp"] += fp
        group["fn"] += fn

        if case["group"] == "ENGINEERING_NEGATIVE":
            negative_cases += 1

            if not predicted:
                preserved_negative_cases += 1

        for counter, metric in [
            (true_positives, "tp"),
            (false_positives, "fp"),
            (false_negatives, "fn"),
        ]:
            for key, count in counter.items():
                category = key[0]

                category_counts.setdefault(
                    category,
                    {
                        "tp": 0,
                        "fp": 0,
                        "fn": 0,
                    },
                )

                category_counts[
                    category
                ][metric] += count

        if not exact:
            errors.append({
                "case_id": case["id"],
                "group": case["group"],

                "false_positives": (
                    serialize_counter(
                        false_positives
                    )
                ),

                "false_negatives": (
                    serialize_counter(
                        false_negatives
                    )
                ),
            })

    overall = calculate_metrics(
        total_tp,
        total_fp,
        total_fn,
    )

    per_category = {
        category: calculate_metrics(
            counts["tp"],
            counts["fp"],
            counts["fn"],
        )
        for category, counts
        in category_counts.items()
    }

    per_group = {}

    for name, counts in group_counts.items():
        per_group[name] = {
            "cases": counts["cases"],

            "exact_cases": counts[
                "exact_cases"
            ],

            "exact_case_accuracy_percent": round(
                100 * counts["exact_cases"]
                / counts["cases"],
                6,
            ),

            **calculate_metrics(
                counts["tp"],
                counts["fp"],
                counts["fn"],
            ),
        }

    final_hash = sha256_file(
        DETECTOR_PATH
    )

    if final_hash != detector_hash:
        raise RuntimeError(
            "Detector changed during evaluation."
        )

    report = {
        "benchmark": "Frozen Synthetic Holdout Evaluation",

        "benchmark_version": BENCHMARK_VERSION,

        "timestamp_utc": datetime.now(
            timezone.utc
        ).isoformat(),

        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "machine": platform.machine(),
        },

        "detector": {
            "version": FROZEN_VERSION,
            "sha256": detector_hash,
            "unchanged_during_evaluation": True,
        },

        "dataset": {
            "version": DATASET_VERSION,
            "sha256": fingerprint,
            "seed": SEED,
            "type": "synthetic",
            "total_cases": len(dataset),

            "expected_identifiers": sum(
                len(case["expected"])
                for case in dataset
            ),

            "group_distribution": dict(
                Counter(
                    case["group"]
                    for case in dataset
                )
            ),
        },

        "overall_metrics": overall,

        "case_accuracy": {
            "exact_cases": exact_cases,
            "incorrect_cases": (
                len(dataset) - exact_cases
            ),

            "accuracy_percent": round(
                100 * exact_cases
                / len(dataset),
                6,
            ),
        },

        "engineering_preservation": {
            "negative_cases": negative_cases,

            "preserved_cases": (
                preserved_negative_cases
            ),

            "false_alarm_cases": (
                negative_cases
                - preserved_negative_cases
            ),

            "preservation_rate_percent": round(
                100 * preserved_negative_cases
                / negative_cases,
                6,
            ),
        },

        "performance": {
            "total_detection_seconds": round(
                detection_seconds,
                8,
            ),

            "mean_detection_microseconds": round(
                detection_seconds
                / len(dataset)
                * 1000000,
                6,
            ),

            "total_benchmark_seconds": round(
                time.perf_counter() - start,
                8,
            ),
        },

        "per_category": per_category,

        "per_group": per_group,

        "errors": errors,

        "limitations": [
            "Synthetic template-generated dataset.",
            "Cases are not statistically independent.",
            "Dataset author knows the detector's "
            "supported categories and development history.",
            "Exact category and span matching is used.",
            "This evaluates detection, not complete "
            "file-level de-identification.",
            "Engineering preservation measures "
            "negative-case detection behavior only.",
            "No external real-world validation.",
            "Any subsequent tuning on these cases "
            "invalidates their holdout status.",
        ],
    }

    RESULTS_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Preserve the first frozen evaluation.
    destination = (
        RESULTS_DIR
        / "holdout_results_v31_original.json"
    )

    with destination.open(
        "x",
        encoding="utf-8",
    ) as file:
        json.dump(
            report,
            file,
            indent=2,
            allow_nan=False,
        )

    return report, destination


def print_report(report, destination):
    print("\nMACHINA CAD DE-ID")
    print("FROZEN SYNTHETIC HOLDOUT EVALUATION")
    print("=" * 72)

    print(
        "Detector version:",
        report["detector"]["version"],
    )

    print(
        "Detector SHA256:",
        report["detector"]["sha256"],
    )

    print(
        "Dataset SHA256:",
        report["dataset"]["sha256"],
    )

    print(
        "Evaluation cases:",
        report["dataset"]["total_cases"],
    )

    print(
        "Expected identifiers:",
        report["dataset"][
            "expected_identifiers"
        ],
    )

    print("\nOVERALL DETECTION METRICS")
    print("-" * 72)

    for key, value in report[
        "overall_metrics"
    ].items():
        if key in (
            "precision",
            "recall",
            "f1_score",
        ):
            print(
                f"{key}: {value * 100:.4f}%"
            )

        else:
            print(f"{key}: {value}")

    print("\nPER-CATEGORY RESULTS")
    print("-" * 72)

    print(
        f"{'Category':<15}"
        f"{'TP':>6}"
        f"{'FP':>6}"
        f"{'FN':>6}"
        f"{'Precision':>12}"
        f"{'Recall':>12}"
        f"{'F1':>12}"
    )

    for category, metrics in report[
        "per_category"
    ].items():
        print(
            f"{category:<15}"
            f"{metrics['true_positives']:>6}"
            f"{metrics['false_positives']:>6}"
            f"{metrics['false_negatives']:>6}"
            f"{metrics['precision'] * 100:>11.2f}%"
            f"{metrics['recall'] * 100:>11.2f}%"
            f"{metrics['f1_score'] * 100:>11.2f}%"
        )

    print("\nCASE ACCURACY")
    print("-" * 72)

    for key, value in report[
        "case_accuracy"
    ].items():
        print(f"{key}: {value}")

    print("\nENGINEERING NEGATIVE CASES")
    print("-" * 72)

    for key, value in report[
        "engineering_preservation"
    ].items():
        print(f"{key}: {value}")

    print("\nPERFORMANCE")
    print("-" * 72)

    for key, value in report[
        "performance"
    ].items():
        print(f"{key}: {value}")

    print(
        "\nCases with errors:",
        len(report["errors"]),
    )

    print("\nResults saved to:")
    print(destination)


if __name__ == "__main__":
    report, destination = run_benchmark()

    print_report(
        report,
        destination,
    )
