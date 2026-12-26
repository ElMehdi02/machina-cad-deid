
"""Benchmark STEP processing performance and scalability."""

import argparse
import hashlib
import json
import platform
import shutil
import statistics
import sys
import time

from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import psutil

from src.main import process_folder

from src.freecad_validation_runner import (
    find_freecad_command,
)

from benchmarks.geometry_benchmark import (
    generate_dataset,
    MODEL_NAMES,
)

from benchmarks.performance_benchmark import (
    ResourceMonitor,
)


BENCHMARK_VERSION = "1.0"

ROOT = Path(__file__).resolve().parents[1]

RESULTS_DIR = ROOT / "benchmarks" / "results"

TEST_KEY = "machina-step-scalability-synthetic-v1"

DEFAULT_SIZES = [1, 6, 12, 30, 60]

DEFAULT_REPETITIONS = 3


def sha256_file(path):
    """Calculate SHA-256 without loading the entire file."""

    digest = hashlib.sha256()

    with Path(path).open("rb") as file:
        for chunk in iter(
            lambda: file.read(1024 * 1024),
            b"",
        ):
            digest.update(chunk)

    return digest.hexdigest()


def percentage(numerator, denominator):
    if denominator == 0:
        return None

    return round(
        100 * numerator / denominator,
        6,
    )


def directory_size(path):
    return sum(
        file.stat().st_size
        for file in Path(path).rglob("*")
        if file.is_file()
    )


def create_workload(
    dataset,
    input_dir,
    count,
):
    """Create a deterministic workload from six CAD models."""

    input_dir.mkdir(
        parents=True,
        exist_ok=False,
    )

    sources = []

    distribution = {
        name: 0
        for name in MODEL_NAMES
    }

    for index in range(count):
        model = MODEL_NAMES[
            index % len(MODEL_NAMES)
        ]

        original = dataset / f"{model}.step"

        if not original.is_file():
            raise FileNotFoundError(
                f"Missing synthetic model: {model}"
            )

        destination = (
            input_dir
            / f"model_{index:05d}_{model}.step"
        )

        shutil.copyfile(
            original,
            destination,
        )

        sources.append(destination)

        distribution[model] += 1

    return sources, distribution


def count_validation_statuses(report):
    """Read geometry statuses from the processing report."""

    statuses = {}

    def visit(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if (
                    isinstance(item, str)
                    and item in {
                        "MATCHED_METRICS",
                        "NO_GEOMETRY",
                        "GEOMETRY_MISMATCH",
                    }
                ):
                    statuses[item] = (
                        statuses.get(item, 0) + 1
                    )
                elif isinstance(
                    item,
                    (dict, list),
                ):
                    visit(item)

        elif isinstance(value, list):
            for item in value:
                visit(item)

    # Count each report entry once.
    for entry in report.get(
        "review_required",
        [],
    ):
        statuses_before = dict(statuses)

        visit(entry)

        for status in list(statuses):
            previous = statuses_before.get(
                status,
                0,
            )

            if statuses[status] > previous:
                statuses[status] = previous + 1

    return statuses


def run_experiment(
    command,
    dataset,
    workspace,
    count,
    repetition,
):
    """Run one batch through the production pipeline."""

    experiment_dir = (
        workspace
        / f"batch_{count}_run_{repetition}"
    )

    input_dir = experiment_dir / "input"
    output_dir = experiment_dir / "output"

    sources, distribution = create_workload(
        dataset,
        input_dir,
        count,
    )

    original_hashes = {
        source.name: sha256_file(source)
        for source in sources
    }

    input_bytes = directory_size(input_dir)

    result = {
        "batch_size": count,
        "repetition": repetition,
        "model_distribution": distribution,
        "input_bytes": input_bytes,
        "status": "ERROR",
        "successful_files": 0,
        "matched_geometry_files": 0,
        "unchanged_source_files": 0,
        "output_files": 0,
    }

    monitor = ResourceMonitor(
        interval=0.05
    )

    start = time.perf_counter()

    try:
        with monitor:
            process_folder(
                input_dir,
                output_dir,
                TEST_KEY,
                freecad_cmd=command,
            )

        elapsed = time.perf_counter() - start

        result["processing_seconds"] = round(
            elapsed,
            6,
        )

        report_path = (
            output_dir
            / "processing_report.json"
        )

        if not report_path.is_file():
            raise RuntimeError(
                "Processing report was not created."
            )

        report = json.loads(
            report_path.read_text(
                encoding="utf-8"
            )
        )

        required_sections = (
            "processed",
            "review_required",
            "failed",
            "unsupported",
        )

        for section in required_sections:
            if not isinstance(
                report.get(section),
                list,
            ):
                raise RuntimeError(
                    f"Invalid report section: {section}"
                )

        processed = len(
            report["processed"]
        )

        review_required = len(
            report["review_required"]
        )

        failed = len(
            report["failed"]
        )

        unsupported = len(
            report["unsupported"]
        )

        statuses = count_validation_statuses(
            report
        )

        matched = statuses.get(
            "MATCHED_METRICS",
            0,
        )

        outputs = sorted(
            file
            for file in output_dir.rglob("*")
            if (
                file.is_file()
                and file.suffix.lower()
                in {".step", ".stp"}
            )
        )

        unchanged = sum(
            source.is_file()
            and sha256_file(source)
            == original_hashes[source.name]
            for source in sources
        )

        output_count = len(outputs)

        result.update({
            "processed": processed,
            "review_required": review_required,
            "failed": failed,
            "unsupported": unsupported,

            "successful_files": matched,

            "matched_geometry_files": matched,

            "validation_statuses": statuses,

            "output_files": output_count,

            "unchanged_source_files": unchanged,

            "output_bytes": directory_size(
                output_dir
            ),

            "attempted_files_per_second": round(
                count / elapsed,
                6,
            ) if elapsed > 0 else None,

            "successful_files_per_second": round(
                matched / elapsed,
                6,
            ) if elapsed > 0 else None,

            "seconds_per_file": round(
                elapsed / count,
                6,
            ),

            "success_rate_percent": percentage(
                matched,
                count,
            ),

            "source_integrity_percent": percentage(
                unchanged,
                count,
            ),

            "output_completeness_percent": percentage(
                output_count,
                count,
            ),

            "memory": monitor.summarize(),
        })

        passed = (
            processed == 0
            and review_required == count
            and failed == 0
            and unsupported == 0
            and matched == count
            and output_count == count
            and unchanged == count
        )

        result["status"] = (
            "PASS" if passed else "FAIL"
        )

    except Exception as error:
        result["status"] = "ERROR"

        result["error_type"] = (
            type(error).__name__
        )

        result["processing_seconds"] = round(
            time.perf_counter() - start,
            6,
        )

    finally:
        unchanged = sum(
            source.is_file()
            and sha256_file(source)
            == original_hashes[source.name]
            for source in sources
        )

        result["unchanged_source_files"] = (
            unchanged
        )

        result["source_integrity_percent"] = (
            percentage(unchanged, count)
        )

        if unchanged != count:
            result["status"] = "FAIL"

        if monitor.samples:
            result["memory"] = (
                monitor.summarize()
            )

    return result


def summarize_group(results):
    """Aggregate repetitions for one batch size."""

    count = results[0]["batch_size"]

    durations = [
        result["processing_seconds"]
        for result in results
    ]

    successful = sum(
        result["successful_files"]
        for result in results
    )

    unchanged = sum(
        result["unchanged_source_files"]
        for result in results
    )

    matched = sum(
        result["matched_geometry_files"]
        for result in results
    )

    total = count * len(results)

    peaks = [
        result["memory"]["peak_sampled_rss_mb"]
        for result in results
        if "memory" in result
    ]

    throughput = [
        result.get(
            "successful_files_per_second",
            0,
        ) or 0
        for result in results
    ]

    passed = sum(
        result["status"] == "PASS"
        for result in results
    )

    return {
        "batch_size": count,

        "repetitions": len(results),

        "total_input_files": total,

        "passed_experiments": passed,

        "failed_experiments": (
            len(results) - passed
        ),

        "successful_files": successful,

        "matched_geometry_files": matched,

        "unchanged_source_files": unchanged,

        "success_rate_percent": percentage(
            successful,
            total,
        ),

        "geometry_match_percent": percentage(
            matched,
            total,
        ),

        "source_integrity_percent": percentage(
            unchanged,
            total,
        ),

        "median_processing_seconds": round(
            statistics.median(durations),
            6,
        ),

        "mean_processing_seconds": round(
            statistics.mean(durations),
            6,
        ),

        "minimum_processing_seconds": round(
            min(durations),
            6,
        ),

        "maximum_processing_seconds": round(
            max(durations),
            6,
        ),

        "processing_time_stddev_seconds": round(
            statistics.stdev(durations),
            6,
        ) if len(durations) > 1 else None,

        "median_successful_files_per_second": round(
            statistics.median(throughput),
            6,
        ),

        "median_peak_sampled_rss_mb": round(
            statistics.median(peaks),
            6,
        ) if peaks else None,

        "maximum_peak_sampled_rss_mb": round(
            max(peaks),
            6,
        ) if peaks else None,
    }


def summarize_all(results):
    """Aggregate every measured experiment."""

    total = sum(
        result["batch_size"]
        for result in results
    )

    successful = sum(
        result["successful_files"]
        for result in results
    )

    matched = sum(
        result["matched_geometry_files"]
        for result in results
    )

    unchanged = sum(
        result["unchanged_source_files"]
        for result in results
    )

    passed = sum(
        result["status"] == "PASS"
        for result in results
    )

    return {
        "total_experiments": len(results),

        "passed_experiments": passed,

        "failed_experiments": (
            len(results) - passed
        ),

        "total_input_files": total,

        "successful_files": successful,

        "matched_geometry_files": matched,

        "unchanged_source_files": unchanged,

        "success_rate_percent": percentage(
            successful,
            total,
        ),

        "geometry_match_percent": percentage(
            matched,
            total,
        ),

        "source_integrity_percent": percentage(
            unchanged,
            total,
        ),

        "total_processing_seconds": round(
            sum(
                result["processing_seconds"]
                for result in results
            ),
            6,
        ),
    }


def run_benchmark(
    sizes,
    repetitions,
):
    start = time.perf_counter()

    command = find_freecad_command()

    if not command:
        raise RuntimeError(
            "FreeCAD executable not found."
        )

    results = []
    groups = []

    with TemporaryDirectory(
        prefix="machina_step_scalability_"
    ) as temporary:

        workspace = Path(temporary)

        dataset, manifest = generate_dataset(
            command,
            workspace,
        )

        dataset_hashes = {
            name: sha256_file(
                dataset / f"{name}.step"
            )
            for name in MODEL_NAMES
        }

        print(
            "\nRunning warm-up experiment...",
            flush=True,
        )

        warmup = run_experiment(
            command,
            dataset,
            workspace,
            1,
            0,
        )

        if warmup["status"] != "PASS":
            print(
                json.dumps(
                    warmup,
                    indent=2,
                )
            )

            raise RuntimeError(
                "Warm-up failed. Inspect the "
                "validation report before continuing."
            )

        print(
            "Warm-up completed.",
            flush=True,
        )

        for count in sizes:

            group_results = []

            print(
                f"\nSTEP workload: {count} files",
                flush=True,
            )

            print("-" * 65)

            for repetition in range(
                1,
                repetitions + 1,
            ):
                result = run_experiment(
                    command,
                    dataset,
                    workspace,
                    count,
                    repetition,
                )

                results.append(result)
                group_results.append(result)

                print(
                    f"Run {repetition}: "
                    f"{result['processing_seconds']:.3f}s | "
                    f"{result['matched_geometry_files']}/{count} "
                    f"geometry matches | "
                    f"{result['status']}",
                    flush=True,
                )

            groups.append(
                summarize_group(
                    group_results
                )
            )

        dataset_integrity = all(
            sha256_file(
                dataset / f"{name}.step"
            ) == digest
            for name, digest
            in dataset_hashes.items()
        )

        report = {
            "benchmark": "STEP Scalability",

            "benchmark_version": BENCHMARK_VERSION,

            "timestamp_utc": datetime.now(
                timezone.utc
            ).isoformat(),

            "environment": {
                "python": sys.version.split()[0],
                "platform": platform.platform(),
                "machine": platform.machine(),

                "processor": platform.processor(),

                "logical_cpu_count": (
                    psutil.cpu_count()
                ),

                "physical_cpu_count": (
                    psutil.cpu_count(logical=False)
                ),

                "system_memory_bytes": (
                    psutil.virtual_memory().total
                ),

                "freecad_version": manifest.get(
                    "freecad_version"
                ),
            },

            "configuration": {
                "batch_sizes": sizes,

                "repetitions": repetitions,

                "warmup_files": 1,

                "warmup_excluded": True,

                "memory_sampling_interval_seconds": (
                    0.05
                ),

                "execution_mode": (
                    "sequential production pipeline"
                ),
            },

            "dataset": {
                "model_types": MODEL_NAMES,

                "unique_model_count": len(
                    MODEL_NAMES
                ),

                "source_sha256": dataset_hashes,

                "source_integrity": dataset_integrity,
            },

            "summary": summarize_all(results),

            "per_batch_size": groups,

            "experiments": results,

            "limitations": [
                "Synthetic CAD models only.",

                "Repeated files are processing operations, "
                "not unique CAD designs.",

                "Geometry validation uses the production "
                "FreeCAD metric comparison.",

                "Matching geometry metrics do not prove "
                "exact geometric equivalence.",

                "Topology is evaluated separately in the "
                "geometry preservation benchmark.",

                "STEP outputs require manual release review.",

                "RSS is sampled and may miss short-lived peaks.",

                "Summed process RSS can include shared memory "
                "more than once.",

                "Results depend on hardware, operating system "
                "and FreeCAD version.",

                "Dataset generation and workload preparation "
                "are excluded from processing time.",
            ],
        }

    report["total_benchmark_seconds"] = round(
        time.perf_counter() - start,
        6,
    )

    RESULTS_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    timestamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%dT%H%M%S%fZ")

    destination = (
        RESULTS_DIR
        / f"step_scalability_results_{timestamp}.json"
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
    print("STEP SCALABILITY BENCHMARK")
    print("=" * 78)

    print(
        f"{'Files':<8}"
        f"{'Runs':<8}"
        f"{'Time(s)':<14}"
        f"{'Files/s':<14}"
        f"{'RSS(MB)':<14}"
        f"{'Success':<12}"
    )

    print("-" * 78)

    for group in report["per_batch_size"]:

        memory = group[
            "median_peak_sampled_rss_mb"
        ]

        memory_text = (
            f"{memory:.2f}"
            if memory is not None
            else "N/A"
        )

        print(
            f"{group['batch_size']:<8}"
            f"{group['repetitions']:<8}"
            f"{group['median_processing_seconds']:<14.3f}"
            f"{group['median_successful_files_per_second']:<14.3f}"
            f"{memory_text:<14}"
            f"{group['success_rate_percent']:.2f}%"
        )

    print("\nOVERALL SUMMARY")
    print("-" * 78)

    for key, value in report["summary"].items():
        print(f"{key}: {value}")

    print(
        "\nDataset integrity:",
        report["dataset"]["source_integrity"],
    )

    print(
        "\nTotal benchmark time:",
        report["total_benchmark_seconds"],
        "seconds",
    )

    print("\nResults saved to:")
    print(destination)


def main():

    parser = argparse.ArgumentParser(
        description=(
            "Evaluate STEP processing scalability."
        )
    )

    parser.add_argument(
        "--sizes",
        nargs="+",
        type=int,
        default=DEFAULT_SIZES,
    )

    parser.add_argument(
        "--repetitions",
        type=int,
        default=DEFAULT_REPETITIONS,
    )

    args = parser.parse_args()

    if any(size <= 0 for size in args.sizes):
        parser.error(
            "Batch sizes must be positive."
        )

    if len(set(args.sizes)) != len(args.sizes):
        parser.error(
            "Batch sizes must be unique."
        )

    if args.repetitions <= 0:
        parser.error(
            "Repetitions must be positive."
        )

    report, destination = run_benchmark(
        sizes=args.sizes,
        repetitions=args.repetitions,
    )

    print_report(
        report,
        destination,
    )

    if (
        report["summary"]["failed_experiments"] > 0
        or not report["dataset"]["source_integrity"]
    ):
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
