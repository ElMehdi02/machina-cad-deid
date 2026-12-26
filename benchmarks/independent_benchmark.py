
import json
import time
import hashlib
from pathlib import Path
from collections import Counter

from src.detector import SensitiveInfoDetector

from benchmarks.independent_dataset import (
    build_dataset,
    DATASET_VERSION,
)

from benchmarks.detection_benchmark import (
    CATEGORIES,
    calculate_metrics,
)


RESULTS_DIR = Path(__file__).resolve().parent / "results"


def run_benchmark():
    dataset = build_dataset()
    detector = SensitiveInfoDetector()

    counts = {
        category: {
            "tp": 0,
            "fp": 0,
            "fn": 0,
        }
        for category in CATEGORIES
    }

    errors = []
    exact_cases = 0
    total_expected = 0
    total_detected = 0
    negative_cases = 0
    preserved_negative_cases = 0
    elapsed = 0.0

    for case_id, sample in enumerate(dataset, start=1):
        text = sample["text"]

        expected = Counter(
            (
                item["category"],
                item["start"],
                item["end"],
            )
            for item in sample["expected"]
        )

        start_time = time.perf_counter()

        detections = detector.detect(text)

        elapsed += time.perf_counter() - start_time

        predicted = Counter(
            (item.type, item.start, item.end)
            for item in detections
        )

        total_expected += sum(expected.values())
        total_detected += sum(predicted.values())

        tp = expected & predicted
        fp = predicted - expected
        fn = expected - predicted

        for (category, _, _), count in tp.items():
            counts[category]["tp"] += count

        for (category, _, _), count in fp.items():
            counts[category]["fp"] += count

        for (category, _, _), count in fn.items():
            counts[category]["fn"] += count

        if not expected:
            negative_cases += 1

            if not predicted:
                preserved_negative_cases += 1

        if expected == predicted:
            exact_cases += 1

        else:
            errors.append({
                "case_id": case_id,
                "false_positives": [
                    {
                        "category": category,
                        "start": start,
                        "end": end,
                    }
                    for category, start, end
                    in sorted(fp.elements())
                ],
                "false_negatives": [
                    {
                        "category": category,
                        "start": start,
                        "end": end,
                    }
                    for category, start, end
                    in sorted(fn.elements())
                ],
            })

    total_tp = sum(
        item["tp"] for item in counts.values()
    )

    total_fp = sum(
        item["fp"] for item in counts.values()
    )

    total_fn = sum(
        item["fn"] for item in counts.values()
    )

    detector_path = (
        Path(__file__).resolve().parent.parent
        / "src"
        / "detector.py"
    )

    report = {
        "benchmark": "Independent Synthetic Detection",
        "dataset_version": DATASET_VERSION,
        "detector_version": getattr(
            detector, "VERSION", "unknown"
        ),
        "detector_sha256": hashlib.sha256(
            detector_path.read_bytes()
        ).hexdigest(),
        "dataset_sha256": hashlib.sha256(
            json.dumps(
                dataset,
                sort_keys=True,
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest(),
        "total_cases": len(dataset),
        "expected_identifiers": total_expected,
        "detected_identifiers": total_detected,
        "exact_match_cases": exact_cases,
        "exact_case_accuracy": round(
            exact_cases / len(dataset), 6
        ),
        "overall": calculate_metrics(
            total_tp,
            total_fp,
            total_fn,
        ),
        "per_category": {
            category: calculate_metrics(
                values["tp"],
                values["fp"],
                values["fn"],
            )
            for category, values in counts.items()
        },
        "engineering_preservation": {
            "negative_cases": negative_cases,
            "cases_without_false_detections":
                preserved_negative_cases,
            "rate": round(
                preserved_negative_cases / negative_cases,
                6,
            ) if negative_cases else None,
        },
        "performance": {
            "detection_seconds": round(elapsed, 6),
            "average_ms_per_case": round(
                elapsed * 1000 / len(dataset),
                6,
            ),
        },
        "errors": errors,
        "limitations": [
            "Synthetic evaluation dataset.",
            "Not externally validated or blinded.",
            "Exact category and span matching.",
            "Engineering preservation measures detection "
            "false positives on negative text cases only.",
            "Does not establish complete file privacy.",
        ],
    }

    RESULTS_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    destination = (
        RESULTS_DIR / "independent_detection_results.json"
    )

    if destination.exists():
        raise FileExistsError(
            "Evaluation results already exist. "
            "Preserve them before running again."
        )

    with destination.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)

    return report


def print_report(report):
    print("\nMACHINA CAD DE-ID")
    print("INDEPENDENT DETECTION EVALUATION")
    print("=" * 65)

    print("Dataset:", report["dataset_version"])
    print("Detector:", report["detector_version"])
    print("Total cases:", report["total_cases"])
    print("Expected identifiers:", report["expected_identifiers"])
    print("Detected identifiers:", report["detected_identifiers"])

    overall = report["overall"]

    print("\nOVERALL RESULTS")
    print("-" * 65)

    print("True positives:", overall["true_positives"])
    print("False positives:", overall["false_positives"])
    print("False negatives:", overall["false_negatives"])
    print(f"Precision: {overall['precision']:.2%}")
    print(f"Recall: {overall['recall']:.2%}")
    print(f"F1 score: {overall['f1_score']:.2%}")
    print(f"Exact case accuracy: {report['exact_case_accuracy']:.2%}")

    print("\nPER-CATEGORY RESULTS")
    print("-" * 65)

    print(
        f"{'Category':<15}"
        f"{'Precision':>12}"
        f"{'Recall':>12}"
        f"{'F1':>12}"
    )

    for category, metrics in report["per_category"].items():
        print(
            f"{category:<15}"
            f"{metrics['precision']:>12.2%}"
            f"{metrics['recall']:>12.2%}"
            f"{metrics['f1_score']:>12.2%}"
        )

    preservation = report["engineering_preservation"]

    print("\nENGINEERING TEXT PRESERVATION")
    print("-" * 65)

    print("Negative cases:", preservation["negative_cases"])

    print(
        "Cases without false detections:",
        preservation["cases_without_false_detections"],
    )

    print(
        f"Preservation rate: "
        f"{preservation['rate']:.2%}"
    )

    print("\nPERFORMANCE")
    print("-" * 65)

    print(
        "Average detection time:",
        report["performance"]["average_ms_per_case"],
        "ms",
    )

    print("\nERROR ANALYSIS")
    print("-" * 65)

    print("Incorrect cases:", len(report["errors"]))

    print("\nResults saved to:")
    print(
        RESULTS_DIR / "independent_detection_results.json"
    )


if __name__ == "__main__":
    print_report(run_benchmark())
