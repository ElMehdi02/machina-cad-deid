
import json
import time
from pathlib import Path

from src.detector import SensitiveInfoDetector


ROOT = Path(__file__).resolve().parent
RESULTS_DIR = ROOT / "results"

CATEGORIES = [
    "EMAIL",
    "PHONE",
    "WEBSITE",
    "PROJECT_ID",
    "ACCOUNT",
]


def build_dataset():
    dataset = []

    def add(text, labels):
        expected = []

        for category, value in labels:
            start = text.index(value)

            expected.append({
                "category": category,
                "start": start,
                "end": start + len(value),
            })

        dataset.append({
            "text": text,
            "expected": expected,
        })

    # Synthetic, manually labeled positive examples.
    positive_examples = {
        "EMAIL": [
            "engineer@example.com",
            "john.smith@example.org",
            "design+team@example.net",
            "QA_TEAM@example.com",
            "contact@engineering.example.com",
            "support-01@example.org",
            "a@example.com",
            "project.manager@example.net",
            "user123@example.com",
            "design_team@example.org",
        ],

        "PHONE": [
            "412-555-0101",
            "(412) 555-0102",
            "+1 412 555 0103",
            "412.555.0104",
            "4125550105",
            "212-555-0106",
            "(617) 555-0107",
            "+1-415-555-0108",
            "305 555 0109",
            "+44 20 7946 0958",
        ],

        "WEBSITE": [
            "https://example.com",
            "http://example.org",
            "www.example.net",
            "https://example.com/design",
            "https://example.org/project/2026",
            "http://example.net/docs",
            "www.example.com/contact",
            "https://example.com?id=123",
            "https://design.example.org",
            "https://example.net:8080",
        ],

        "PROJECT_ID": [
            "PROJ-FALCON-2026",
            "PROJECT-12345",
            "PRJ_2026",
            "PROJECT_ALPHA_01",
            "PROJ-BETA-99",
            "PROJECT 2026",
            "PRJ-X100",
            "PROJ-AB12-CD34",
            "PROJECT_9876",
            "PROJECT-FALCON",
        ],

        "ACCOUNT": [
            "ACCT-12345678",
            "ACCOUNT: 987654321",
            "Account 12345",
            "ACCT#456789",
            "ACCOUNT-1234567890",
            "acct: 87654321",
            "ACCOUNT 1234567890123456",
            "ACCT 555555",
            "Account: 11223344",
            "ACCOUNT-AB123456",
        ],
    }

    for category, values in positive_examples.items():
        for value in values:
            add(
                f"Confidential reference: {value}",
                [(category, value)],
            )

    # Engineering information that must be preserved.
    negative_examples = [
        "Material: Aluminum 6061",
        "Material: Stainless Steel 304",
        "Material: Titanium Grade 5",
        "Dimension: 120 mm",
        "Tolerance: +/- 0.05 mm",
        "Diameter: 25.4 mm",
        "Length: 1000 mm",
        "Width: 250 mm",
        "Height: 500 mm",
        "Pressure: 250 PSI",
        "Temperature: 120 C",
        "Density: 2700 kg/m3",
        "Mass: 12.5 kg",
        "Volume: 100000 mm3",
        "Surface area: 16000 mm2",
        "Angle: 45 degrees",
        "Torque: 350 Nm",
        "Voltage: 24 V",
        "Current: 12 A",
        "Frequency: 60 Hz",
        "Thread: M10 x 1.5",
        "Bearing: 6205-2RS",
        "Standard: ISO 9001",
        "Standard: ASTM A36",
        "Coordinate: X=125.500",
        "Coordinate: Y=-250.125",
        "Coordinate: Z=0.000",
        "Part number: 1234567890",
        "Numeric property: -1234567890",
        "Engineering serial: 9876543210",
        "Project description: Cooling system",
        "Account balance: 125.50",
        "Drawing revision: REV-2026",
        "Fastener: M12-1.75",
        "Mesh elements: 1000000",
        "Young modulus: 69000 MPa",
        "Poisson ratio: 0.33",
        "Surface finish: Ra 1.6",
        "Scale: 1:100",
        "Drawing sheet: A3",
    ]

    for text in negative_examples:
        add(text, [])

    # Multiple identifiers in engineering documents.
    add(
        "Contact engineer@example.com for PROJ-2026.",
        [
            ("EMAIL", "engineer@example.com"),
            ("PROJECT_ID", "PROJ-2026"),
        ],
    )

    add(
        "Phone: 412-555-0110; Material: Aluminum 6061",
        [
            ("PHONE", "412-555-0110"),
        ],
    )

    add(
        "Website: https://example.org, Account: ACCT-12345",
        [
            ("WEBSITE", "https://example.org"),
            ("ACCOUNT", "ACCT-12345"),
        ],
    )

    add(
        "PROJECT-2027 uses Stainless Steel 304.",
        [
            ("PROJECT_ID", "PROJECT-2027"),
        ],
    )

    add(
        "Email: qa@example.net; Diameter: 25 mm",
        [
            ("EMAIL", "qa@example.net"),
        ],
    )

    # Boundary and punctuation cases.
    add(
        "Visit https://example.com.",
        [
            ("WEBSITE", "https://example.com"),
        ],
    )

    add(
        "Documentation (https://example.org/manual).",
        [
            ("WEBSITE", "https://example.org/manual"),
        ],
    )

    add(
        "International phone: +33 1 99 00 12 34",
        [
            ("PHONE", "+33 1 99 00 12 34"),
        ],
    )

    return dataset


def calculate_metrics(tp, fp, fn):
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0

    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall
        else 0.0
    )

    return {
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "f1_score": round(f1, 6),
    }


def run_benchmark():
    detector = SensitiveInfoDetector()
    dataset = build_dataset()

    counts = {
        category: {"tp": 0, "fp": 0, "fn": 0}
        for category in CATEGORIES
    }

    errors = []
    exact_cases = 0
    detection_seconds = 0.0
    expected_count = 0
    detected_count = 0

    for index, sample in enumerate(dataset, start=1):
        text = sample["text"]

        expected = {
            (
                item["category"],
                item["start"],
                item["end"],
            )
            for item in sample["expected"]
        }

        start_time = time.perf_counter()
        detections = detector.detect(text)
        detection_seconds += time.perf_counter() - start_time

        predicted = {
            (item.type, item.start, item.end)
            for item in detections
        }

        expected_count += len(expected)
        detected_count += len(predicted)

        true_positives = expected & predicted
        false_positives = predicted - expected
        false_negatives = expected - predicted

        for category, _, _ in true_positives:
            counts[category]["tp"] += 1

        for category, _, _ in false_positives:
            counts[category]["fp"] += 1

        for category, _, _ in false_negatives:
            counts[category]["fn"] += 1

        if predicted == expected:
            exact_cases += 1
        else:
            errors.append({
                "case_id": index,
                "false_positives": [
                    {
                        "category": category,
                        "start": start,
                        "end": end,
                    }
                    for category, start, end
                    in sorted(false_positives)
                ],
                "false_negatives": [
                    {
                        "category": category,
                        "start": start,
                        "end": end,
                    }
                    for category, start, end
                    in sorted(false_negatives)
                ],
            })

    tp = sum(item["tp"] for item in counts.values())
    fp = sum(item["fp"] for item in counts.values())
    fn = sum(item["fn"] for item in counts.values())

    report = {
        "benchmark": "Sensitive Identifier Detection",
        "dataset_version": "synthetic-v1",
        "dataset_type": "Manually labeled synthetic examples",
        "matching_method": "Exact category and character span",
        "total_cases": len(dataset),
        "expected_identifiers": expected_count,
        "detected_identifiers": detected_count,
        "exact_match_cases": exact_cases,
        "exact_case_accuracy": round(
            exact_cases / len(dataset), 6
        ),
        "overall": calculate_metrics(tp, fp, fn),
        "per_category": {
            category: calculate_metrics(
                values["tp"],
                values["fp"],
                values["fn"],
            )
            for category, values in counts.items()
        },
        "performance": {
            "detection_seconds": round(
                detection_seconds, 6
            ),
            "average_ms_per_case": round(
                detection_seconds * 1000 / len(dataset),
                6,
            ),
        },
        "errors": errors,
        "limitations": [
            "Synthetic dataset, not real-world validation.",
            "Only five identifier categories evaluated.",
            "Exact-span matching penalizes boundary errors.",
            "Timing measures detection only, not file processing.",
            "Results do not establish complete de-identification.",
        ],
    }

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    destination = RESULTS_DIR / "detection_results.json"

    destination.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    return report


def print_report(report):
    print("\nMACHINA CAD DE-ID")
    print("DETECTION ACCURACY BENCHMARK")
    print("=" * 65)

    print("Dataset:", report["dataset_version"])
    print("Total cases:", report["total_cases"])
    print("Expected identifiers:", report["expected_identifiers"])
    print("Detected identifiers:", report["detected_identifiers"])

    print("\nOVERALL RESULTS")
    print("-" * 65)

    overall = report["overall"]

    print(f"True positives:  {overall['true_positives']}")
    print(f"False positives: {overall['false_positives']}")
    print(f"False negatives: {overall['false_negatives']}")
    print(f"Precision:       {overall['precision']:.2%}")
    print(f"Recall:          {overall['recall']:.2%}")
    print(f"F1 score:        {overall['f1_score']:.2%}")

    print(
        f"Exact case accuracy: "
        f"{report['exact_case_accuracy']:.2%}"
    )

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

    print("\nPERFORMANCE")
    print("-" * 65)

    print(
        "Average detection time:",
        report["performance"]["average_ms_per_case"],
        "ms",
    )

    print("\nERROR ANALYSIS")
    print("-" * 65)

    print("Cases requiring investigation:", len(report["errors"]))

    print("\nResults saved to:")
    print(RESULTS_DIR / "detection_results.json")


if __name__ == "__main__":
    print_report(run_benchmark())
