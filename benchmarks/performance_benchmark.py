
"""Performance and scalability evaluation for Machina."""

import argparse
import contextlib
import hashlib
import json
import os
import platform
import shutil
import statistics
import sys
import threading
import time

from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import psutil

from src.main import process_folder

from benchmarks.privacy_benchmark import (
    build_dataset,
)


BENCHMARK_VERSION = "1.0"

ROOT = Path(__file__).resolve().parents[1]

RESULTS_DIR = ROOT / "benchmarks" / "results"

TEST_KEY = "machina-performance-benchmark-v1"

DEFAULT_SIZES = [1, 10, 50, 100, 250, 500]

FORMATS = [
    ".pdf",
    ".dxf",
    ".png",
    ".zip",
]


def sha256_file(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def percentage(numerator, denominator):
    if denominator == 0:
        return None

    return round(
        100 * numerator / denominator,
        6,
    )


def bytes_to_mb(value):
    return round(
        value / (1024 ** 2),
        6,
    )


def directory_size(path):
    return sum(
        item.stat().st_size
        for item in path.rglob("*")
        if item.is_file()
    )


class ResourceMonitor:
    """Sample the current process and its children."""

    def __init__(self, interval=0.05):
        self.interval = interval
        self.process = psutil.Process()
        self.samples = []
        self.stop_event = threading.Event()
        self.thread = None

    def sample(self):
        processes = [
            self.process
        ] + self.process.children(
            recursive=True
        )

        total_rss = 0

        for process in processes:
            try:
                total_rss += (
                    process.memory_info().rss
                )

            except (
                psutil.NoSuchProcess,
                psutil.AccessDenied,
            ):
                continue

        self.samples.append({
            "time": time.perf_counter(),
            "rss_bytes": total_rss,
        })

    def monitor(self):
        while not self.stop_event.wait(
            self.interval
        ):
            self.sample()

    def __enter__(self):
        self.sample()

        self.thread = threading.Thread(
            target=self.monitor,
            daemon=True,
        )

        self.thread.start()

        return self

    def __exit__(
        self,
        exc_type,
        exc_value,
        traceback,
    ):
        self.stop_event.set()
        self.thread.join()
        self.sample()

    def summarize(self):
        values = [
            sample["rss_bytes"]
            for sample in self.samples
        ]

        baseline = values[0]
        peak = max(values)

        return {
            "sample_count": len(values),

            "sampling_interval_seconds": (
                self.interval
            ),

            "baseline_rss_mb": bytes_to_mb(
                baseline
            ),

            "peak_sampled_rss_mb": bytes_to_mb(
                peak
            ),

            "mean_sampled_rss_mb": bytes_to_mb(
                statistics.mean(values)
            ),

            "peak_increase_mb": bytes_to_mb(
                max(0, peak - baseline)
            ),
        }


def create_workload(
    templates,
    input_dir,
    file_count,
    selected_format=None,
):
    input_dir.mkdir(
        parents=True,
        exist_ok=False,
    )

    distribution = {
        extension: 0
        for extension in FORMATS
    }

    for index in range(file_count):
        extension = (
            selected_format
            if selected_format
            else FORMATS[index % len(FORMATS)]
        )

        source = templates[extension]

        destination = (
            input_dir
            / f"engineering_{index:06d}{extension}"
        )

        shutil.copyfile(
            source,
            destination,
        )

        distribution[extension] += 1

    return distribution


def cpu_seconds():
    times = psutil.Process().cpu_times()

    return (
        times.user
        + times.system
    )


def run_experiment(
    templates,
    workspace,
    file_count,
    repetition,
    selected_format=None,
):
    label = (
        selected_format.lstrip(".")
        if selected_format
        else "mixed"
    )

    experiment_dir = (
        workspace
        / f"{label}_{file_count}_{repetition}"
    )

    input_dir = experiment_dir / "input"
    output_dir = experiment_dir / "output"

    distribution = create_workload(
        templates,
        input_dir,
        file_count,
        selected_format,
    )

    source_files = sorted(
        input_dir.iterdir()
    )

    original_hashes = {
        path.name: sha256_file(path)
        for path in source_files
    }

    input_bytes = directory_size(
        input_dir
    )

    error_type = None

    monitor = ResourceMonitor()

    with open(os.devnull, "w") as silent:
        with contextlib.redirect_stdout(silent):
            with monitor:
                cpu_start = cpu_seconds()
                start = time.perf_counter()

                try:
                    process_folder(
                        input_dir,
                        output_dir,
                        TEST_KEY,
                    )

                except Exception as error:
                    error_type = (
                        type(error).__name__
                    )

                finally:
                    elapsed = (
                        time.perf_counter()
                        - start
                    )

                    cpu_used = (
                        cpu_seconds()
                        - cpu_start
                    )

    report_path = (
        output_dir
        / "processing_report.json"
    )

    report = {}

    if report_path.is_file():
        report = json.loads(
            report_path.read_text()
        )

    processed = len(
        report.get("processed", [])
    )

    review_required = len(
        report.get("review_required", [])
    )

    failed = len(
        report.get("failed", [])
    )

    unsupported = len(
        report.get("unsupported", [])
    )

    unaccounted = max(
        0,
        file_count
        - processed
        - review_required
        - failed
        - unsupported,
    )

    successful = (
        processed + review_required
    )

    output_files = [
        path
        for path in output_dir.rglob("*")
        if path.is_file()
        and path.suffix.lower() in FORMATS
    ]

    output_bytes = sum(
        path.stat().st_size
        for path in output_files
    )

    unchanged = sum(
        path.is_file()
        and sha256_file(path)
        == original_hashes[path.name]
        for path in source_files
    )

    result = {
        "workload": label,
        "file_count": file_count,
        "repetition": repetition,

        "format_distribution": distribution,

        "processing": {
            "processed": processed,
            "review_required": review_required,
            "failed": failed,
            "unsupported": unsupported,
            "unaccounted": unaccounted,
            "successful": successful,
            "output_files": len(output_files),
            "error_type": error_type,

            "success_rate_percent": percentage(
                successful,
                file_count,
            ),
        },

        "performance": {
            "elapsed_seconds": round(
                elapsed, 6
            ),

            "files_per_second": round(
                successful / elapsed,
                6,
            ),

            "seconds_per_input_file": round(
                elapsed / file_count,
                6,
            ),

            "input_mb_per_second": round(
                input_bytes
                / (1024 ** 2)
                / elapsed,
                6,
            ),

            "parent_cpu_seconds": round(
                cpu_used,
                6,
            ),

            "parent_cpu_percent_one_core": (
                percentage(
                    cpu_used,
                    elapsed,
                )
            ),
        },

        "memory": monitor.summarize(),

        "storage": {
            "input_bytes": input_bytes,
            "output_bytes": output_bytes,

            "input_mb": bytes_to_mb(
                input_bytes
            ),

            "output_mb": bytes_to_mb(
                output_bytes
            ),

            "output_to_input_ratio": (
                round(
                    output_bytes / input_bytes,
                    6,
                )
                if input_bytes
                else None
            ),
        },

        "source_integrity": {
            "checked_files": file_count,
            "unchanged_files": unchanged,

            "integrity_rate_percent": percentage(
                unchanged,
                file_count,
            ),
        },

        "status": (
            "PASS"
            if (
                error_type is None
                and successful == file_count
                and len(output_files) == file_count
                and unchanged == file_count
                and failed == 0
                and unsupported == 0
                and unaccounted == 0
            )
            else "FAIL"
        ),
    }

    shutil.rmtree(experiment_dir)

    return result


def summarize_group(results):
    times = [
        result["performance"][
            "elapsed_seconds"
        ]
        for result in results
    ]

    throughput = [
        result["performance"][
            "files_per_second"
        ]
        for result in results
    ]

    memory = [
        result["memory"][
            "peak_sampled_rss_mb"
        ]
        for result in results
    ]

    total_inputs = sum(
        result["file_count"]
        for result in results
    )

    total_successful = sum(
        result["processing"]["successful"]
        for result in results
    )

    return {
        "workload": results[0]["workload"],
        "file_count": results[0]["file_count"],
        "repetitions": len(results),

        "median_seconds": round(
            statistics.median(times),
            6,
        ),

        "minimum_seconds": min(times),

        "maximum_seconds": max(times),

        "standard_deviation_seconds": round(
            statistics.stdev(times)
            if len(times) > 1
            else 0,
            6,
        ),

        "median_files_per_second": round(
            statistics.median(throughput),
            6,
        ),

        "maximum_sampled_rss_mb": max(
            memory
        ),

        "success_rate_percent": percentage(
            total_successful,
            total_inputs,
        ),

        "passed_repetitions": sum(
            result["status"] == "PASS"
            for result in results
        ),
    }


def run_benchmark(
    sizes,
    repetitions=3,
    per_format_count=10,
):
    start = time.perf_counter()

    results = []
    groups = []

    with TemporaryDirectory(
        prefix="machina_performance_"
    ) as temporary:
        workspace = Path(temporary)

        templates = build_dataset(
            workspace / "templates"
        )

        # Warm-up run excluded from results.
        print("Running warm-up experiment...")

        warmup = run_experiment(
            templates,
            workspace,
            4,
            0,
        )

        if warmup["status"] != "PASS":
            raise RuntimeError(
                "Warm-up experiment failed."
            )

        print("Warm-up completed.")

        experiments = [
            (size, None)
            for size in sizes
        ]

        if per_format_count > 0:
            experiments += [
                (per_format_count, extension)
                for extension in FORMATS
            ]

        for file_count, extension in experiments:
            group = []

            label = (
                extension
                if extension
                else "mixed"
            )

            print(
                f"\nWorkload: {label} | "
                f"Files: {file_count}"
            )

            print("-" * 65)

            for repetition in range(
                1,
                repetitions + 1,
            ):
                result = run_experiment(
                    templates,
                    workspace,
                    file_count,
                    repetition,
                    extension,
                )

                results.append(result)
                group.append(result)

                performance = result[
                    "performance"
                ]

                print(
                    f"Run {repetition}: "
                    f"{performance['elapsed_seconds']:.3f}s | "
                    f"{performance['files_per_second']:.2f} files/s | "
                    f"{result['status']}",
                    flush=True,
                )

            groups.append(
                summarize_group(group)
            )

    total_files = sum(
        result["file_count"]
        for result in results
    )

    successful_files = sum(
        result["processing"]["successful"]
        for result in results
    )

    unchanged_files = sum(
        result["source_integrity"][
            "unchanged_files"
        ]
        for result in results
    )

    report = {
        "benchmark": (
            "Performance and Scalability"
        ),

        "benchmark_version": BENCHMARK_VERSION,

        "timestamp_utc": datetime.now(
            timezone.utc
        ).isoformat(),

        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "machine": platform.machine(),

            "logical_cpu_count": (
                psutil.cpu_count()
            ),

            "physical_cpu_count": (
                psutil.cpu_count(logical=False)
            ),

            "memory_gb": round(
                psutil.virtual_memory().total
                / (1024 ** 3),
                2,
            ),

            "psutil_version": (
                psutil.__version__
            ),
        },

        "configuration": {
            "sizes": sizes,
            "repetitions": repetitions,

            "per_format_count": (
                per_format_count
            ),

            "formats": FORMATS,

            "warmup_files": 4,
        },

        "summary": {
            "total_experiments": len(results),

            "passed_experiments": sum(
                result["status"] == "PASS"
                for result in results
            ),

            "failed_experiments": sum(
                result["status"] != "PASS"
                for result in results
            ),

            "total_input_files": total_files,

            "successful_files": (
                successful_files
            ),

            "success_rate_percent": percentage(
                successful_files,
                total_files,
            ),

            "unchanged_source_files": (
                unchanged_files
            ),

            "source_integrity_percent": percentage(
                unchanged_files,
                total_files,
            ),

            "total_processing_seconds": round(
                sum(
                    result["performance"][
                        "elapsed_seconds"
                    ]
                    for result in results
                ),
                6,
            ),
        },

        "grouped_results": groups,
        "individual_results": results,

        "limitations": [
            "Controlled repeated synthetic documents.",
            "STEP workloads are not included.",
            "ZIP archives contain multiple documents.",
            "File throughput counts top-level files.",
            "CPU time covers the parent process only.",
            "Memory is sampled rather than continuously measured.",
            "Short-lived child processes may be missed.",
            "Summed RSS can count shared memory more than once.",
            "Experiments share one Python process.",
            "Operating system caching may affect results.",
            "Processing success does not establish privacy.",
            "Results are hardware dependent.",
        ],

        "total_benchmark_seconds": round(
            time.perf_counter() - start,
            6,
        ),
    }

    RESULTS_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    timestamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%dT%H%M%S%fZ")

    destination = (
        RESULTS_DIR
        / f"performance_results_{timestamp}.json"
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
    print("PERFORMANCE AND SCALABILITY BENCHMARK")
    print("=" * 78)

    print(
        f"{'Workload':<12}"
        f"{'Files':>8}"
        f"{'Time(s)':>12}"
        f"{'Files/s':>12}"
        f"{'RSS(MB)':>12}"
        f"{'Success':>12}"
    )

    print("-" * 78)

    for result in report["grouped_results"]:
        print(
            f"{result['workload']:<12}"
            f"{result['file_count']:>8}"
            f"{result['median_seconds']:>12.3f}"
            f"{result['median_files_per_second']:>12.2f}"
            f"{result['maximum_sampled_rss_mb']:>12.2f}"
            f"{result['success_rate_percent']:>11.2f}%"
        )

    print("\nOVERALL SUMMARY")
    print("-" * 78)

    for key, value in report["summary"].items():
        print(f"{key}: {value}")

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
            "Machina performance benchmark"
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
        default=3,
    )

    parser.add_argument(
        "--per-format-count",
        type=int,
        default=10,
    )

    args = parser.parse_args()

    if (
        any(size <= 0 for size in args.sizes)
        or args.repetitions <= 0
        or args.per_format_count < 0
    ):
        parser.error(
            "Invalid benchmark configuration."
        )

    if len(set(args.sizes)) != len(args.sizes):
        parser.error(
            "Workload sizes must be unique."
        )

    report, destination = run_benchmark(
        sizes=args.sizes,
        repetitions=args.repetitions,
        per_format_count=args.per_format_count,
    )

    print_report(
        report,
        destination,
    )


if __name__ == "__main__":
    main()
