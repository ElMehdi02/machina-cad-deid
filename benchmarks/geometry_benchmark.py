
"""Evaluate STEP geometry preservation using FreeCAD."""

import hashlib
import json
import math
import platform
import subprocess
import sys
import time

from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from src.main import process_folder

from src.freecad_validation_runner import (
    find_freecad_command,
    validate_with_freecad,
)


BENCHMARK_VERSION = "1.0"

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "benchmarks" / "results"

TEST_KEY = "machina-geometry-benchmark-key-v1"

MODEL_NAMES = [
    "box",
    "cylinder",
    "sphere",
    "drilled_block",
    "bracket",
    "multiple_solids",
]


def sha256_file(path):
    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


def percentage(numerator, denominator):
    if denominator == 0:
        return None

    return round(
        100 * numerator / denominator,
        6,
    )


def run_freecad_script(
    command,
    launcher,
    timeout=180,
):
    completed = subprocess.run(
        [
            str(command),
            "-c",
            str(launcher),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=timeout,
        check=False,
    )

    if completed.returncode != 0:
        raise RuntimeError(
            "FreeCAD script failed:\n"
            + completed.stdout[-3000:]
            + completed.stderr[-3000:]
        )

    return completed


def generate_dataset(
    command,
    workspace,
):
    dataset = workspace / "dataset"
    launcher = workspace / "generate_models.py"

    launcher.write_text(
        f"""
import sys

sys.path.insert(0, {str(ROOT)!r})

from benchmarks.freecad_geometry_generator import (
    generate_models,
)

generate_models({str(dataset)!r})

raise SystemExit(0)
""",
        encoding="utf-8",
    )

    run_freecad_script(
        command,
        launcher,
    )

    manifest_path = dataset / "manifest.json"

    if not manifest_path.is_file():
        raise RuntimeError(
            "Geometry manifest was not generated."
        )

    manifest = json.loads(
        manifest_path.read_text(
            encoding="utf-8"
        )
    )

    return dataset, manifest


def inspect_topology(
    command,
    workspace,
    original,
    cleaned,
):
    launcher = workspace / "inspect_topology.py"
    report_path = workspace / "topology.json"

    if report_path.exists():
        report_path.unlink()

    launcher.write_text(
        f"""
import json
import FreeCAD
import Part

from pathlib import Path


def inspect(path):
    document = FreeCAD.newDocument(
        "TopologyBenchmark"
    )

    try:
        Part.insert(path, document.Name)
        document.recompute()

        shapes = [
            obj.Shape
            for obj in document.Objects
            if hasattr(obj, "Shape")
            and not obj.Shape.isNull()
        ]

        solids = [
            solid
            for shape in shapes
            for solid in shape.Solids
        ]

        if not solids:
            raise ValueError(
                "No importable solid geometry."
            )

        compound = Part.makeCompound(solids)
        bbox = compound.BoundBox

        return {{
            "solid_count": len(solids),
            "face_count": len(compound.Faces),
            "edge_count": len(compound.Edges),
            "vertex_count": len(compound.Vertexes),
            "valid": all(
                solid.isValid()
                for solid in solids
            ),
            "bounding_box_position": {{
                "xmin": bbox.XMin,
                "xmax": bbox.XMax,
                "ymin": bbox.YMin,
                "ymax": bbox.YMax,
                "zmin": bbox.ZMin,
                "zmax": bbox.ZMax,
            }},
        }}

    finally:
        FreeCAD.closeDocument(document.Name)


report = {{
    "original": inspect({str(original)!r}),
    "cleaned": inspect({str(cleaned)!r}),
}}

Path({str(report_path)!r}).write_text(
    json.dumps(report, indent=2),
    encoding="utf-8",
)

raise SystemExit(0)
""",
        encoding="utf-8",
    )

    run_freecad_script(
        command,
        launcher,
    )

    return json.loads(
        report_path.read_text(
            encoding="utf-8"
        )
    )


def compare_topology(report):
    before = report["original"]
    after = report["cleaned"]

    checks = {
        key: before[key] == after[key]
        for key in [
            "solid_count",
            "face_count",
            "edge_count",
            "vertex_count",
        ]
    }

    checks["valid_geometry"] = (
        before["valid"]
        and after["valid"]
    )

    checks["bounding_box_position"] = all(
        math.isclose(
            before["bounding_box_position"][key],
            after["bounding_box_position"][key],
            rel_tol=0,
            abs_tol=1e-6,
        )
        for key in before[
            "bounding_box_position"
        ]
    )

    return checks


def metric_error(original, cleaned):
    absolute = abs(
        cleaned - original
    )

    relative = (
        100 * absolute / abs(original)
        if original != 0
        else None
    )

    return {
        "original": original,
        "cleaned": cleaned,
        "absolute_error": absolute,
        "relative_error_percent": relative,
    }


def evaluate_model(
    command,
    workspace,
    source,
    name,
):
    start = time.perf_counter()

    original_hash = sha256_file(source)

    model_dir = workspace / name
    input_dir = model_dir / "input"
    output_dir = model_dir / "output"

    input_dir.mkdir(parents=True)

    input_file = input_dir / source.name

    input_file.write_bytes(
        source.read_bytes()
    )

    result = {
        "model": name,
        "status": "ERROR",
        "metrics_preserved": False,
        "topology_preserved": False,
    }

    try:
        process_folder(
            input_dir,
            output_dir,
            TEST_KEY,
            freecad_cmd=command,
        )

        outputs = list(
            output_dir.rglob("*.step")
        )

        if len(outputs) != 1:
            raise RuntimeError(
                "Missing or ambiguous STEP output."
            )

        cleaned = outputs[0]

        cleaned_hash = sha256_file(cleaned)

        validation = validate_with_freecad(
            input_file,
            cleaned,
            freecad_cmd=command,
        )

        result["validation_status"] = (
            validation["status"]
        )

        if validation["status"] != "MATCHED_METRICS":
            result["status"] = (
                validation["status"]
            )

            return result

        metrics = validation["metrics"]

        before = metrics["original"]
        after = metrics["cleaned"]

        result["metrics"] = {
            "volume": metric_error(
                before["volume"],
                after["volume"],
            ),

            "surface_area": metric_error(
                before["surface_area"],
                after["surface_area"],
            ),

            "bounding_box": {
                axis: metric_error(
                    before["bounding_box"][axis],
                    after["bounding_box"][axis],
                )
                for axis in ("x", "y", "z")
            },
        }

        result["metrics_preserved"] = True

        topology = inspect_topology(
            command,
            model_dir,
            input_file,
            cleaned,
        )

        checks = compare_topology(
            topology
        )

        result["topology"] = topology
        result["topology_checks"] = checks

        result["topology_preserved"] = all(
            checks.values()
        )

        result["output_hash_unchanged_during_validation"] = (
            sha256_file(cleaned)
            == cleaned_hash
        )

        result["output_differs_from_source"] = (
            cleaned_hash != original_hash
        )

        result["status"] = (
            "PASS"
            if (
                result["metrics_preserved"]
                and result["topology_preserved"]
                and result[
                    "output_hash_unchanged_during_validation"
                ]
                and result[
                    "output_differs_from_source"
                ]
            )
            else "FAIL"
        )

    except Exception as error:
        result["status"] = "ERROR"

        result["error_type"] = (
            type(error).__name__
        )

        result["error"] = str(error)

    finally:
        result["source_integrity"] = (
            sha256_file(source) == original_hash
            and sha256_file(input_file) == original_hash
        )

        if not result["source_integrity"]:
            result["status"] = "FAIL"

        result["elapsed_seconds"] = round(
            time.perf_counter() - start,
            6,
        )

    return result


def evaluate_negative_controls(
    command,
    dataset,
):
    pairs = [
        (
            "changed_dimensions",
            "box.step",
            "changed_box.step",
        ),
        (
            "removed_solid",
            "multiple_solids.step",
            "missing_solid.step",
        ),
    ]

    results = []

    for name, original, modified in pairs:
        validation = validate_with_freecad(
            dataset / original,
            dataset / modified,
            freecad_cmd=command,
        )

        results.append({
            "control": name,
            "expected_status": "FAILED",
            "actual_status": validation["status"],
            "correctly_rejected": (
                validation["status"] == "FAILED"
            ),
        })

    return results


def summarize(results, controls):
    total = len(results)

    passed = sum(
        result["status"] == "PASS"
        for result in results
    )

    metric_matches = sum(
        result["metrics_preserved"]
        for result in results
    )

    topology_matches = sum(
        result["topology_preserved"]
        for result in results
    )

    integrity_matches = sum(
        result["source_integrity"]
        for result in results
    )

    rejected_controls = sum(
        result["correctly_rejected"]
        for result in controls
    )

    volume_errors = [
        result["metrics"]["volume"][
            "absolute_error"
        ]
        for result in results
        if "metrics" in result
    ]

    area_errors = [
        result["metrics"]["surface_area"][
            "absolute_error"
        ]
        for result in results
        if "metrics" in result
    ]

    bbox_errors = [
        result["metrics"]["bounding_box"][
            axis
        ]["absolute_error"]
        for result in results
        if "metrics" in result
        for axis in ("x", "y", "z")
    ]

    return {
        "total_models": total,
        "passed_models": passed,
        "failed_models": total - passed,

        "overall_pass_rate_percent": percentage(
            passed, total
        ),

        "geometry_metric_matches": metric_matches,

        "geometry_metric_preservation_percent": percentage(
            metric_matches, total
        ),

        "topology_matches": topology_matches,

        "topology_preservation_percent": percentage(
            topology_matches, total
        ),

        "source_integrity_percent": percentage(
            integrity_matches, total
        ),

        "maximum_volume_error_mm3": max(
            volume_errors,
            default=None,
        ),

        "maximum_surface_area_error_mm2": max(
            area_errors,
            default=None,
        ),

        "maximum_bounding_box_error_mm": max(
            bbox_errors,
            default=None,
        ),

        "negative_controls": len(controls),

        "correctly_rejected_controls": (
            rejected_controls
        ),

        "negative_control_accuracy_percent": percentage(
            rejected_controls,
            len(controls),
        ),
    }


def run_benchmark():
    start = time.perf_counter()

    command = find_freecad_command()

    if not command:
        raise RuntimeError(
            "FreeCAD command-line executable not found."
        )

    with TemporaryDirectory(
        prefix="machina_geometry_benchmark_"
    ) as temporary:
        workspace = Path(temporary)

        dataset, manifest = generate_dataset(
            command,
            workspace,
        )

        print("\nGenerated CAD models:")

        for model in manifest["models"]:
            print(
                model["name"],
                "-",
                model["solid_count"],
                "solid(s)",
            )

        results = []

        for name in MODEL_NAMES:
            print("\nEvaluating:", name)
            print("-" * 65)

            result = evaluate_model(
                command,
                workspace,
                dataset / f"{name}.step",
                name,
            )

            results.append(result)

            print(
                "Benchmark status:",
                result["status"],
            )

        controls = evaluate_negative_controls(
            command,
            dataset,
        )

        summary = summarize(
            results,
            controls,
        )

        report = {
            "benchmark": "CAD Geometry Preservation",
            "benchmark_version": BENCHMARK_VERSION,

            "timestamp_utc": datetime.now(
                timezone.utc
            ).isoformat(),

            "environment": {
                "python": sys.version.split()[0],
                "platform": platform.platform(),
                "machine": platform.machine(),
                "freecad_version": manifest[
                    "freecad_version"
                ],
            },

            "dataset": manifest,

            "tolerances": {
                "volume_absolute_mm3": 1e-6,
                "surface_area_absolute_mm2": 1e-6,
                "volume_area_relative": 1e-9,
                "bounding_box_absolute_mm": 1e-6,
                "topology_counts": "exact",
            },

            "summary": summary,

            "per_model": results,

            "negative_controls": controls,

            "limitations": [
                "Controlled synthetic CAD models.",
                "Matching metrics and topology counts "
                "do not establish geometric identity.",
                "Topology counts do not prove identical "
                "topological connectivity.",
                "Complex assemblies and external CAD "
                "datasets are not covered.",
                "A changed file hash does not establish "
                "successful privacy removal.",
                "Manual privacy review remains required.",
                "Metric errors are reported only for "
                "successful metric comparisons.",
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
        / f"geometry_results_{timestamp}.json"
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
    print("CAD GEOMETRY PRESERVATION BENCHMARK")
    print("=" * 70)

    print("\nPER-MODEL RESULTS")
    print("-" * 70)

    print(
        f"{'Model':<22}"
        f"{'Metrics':<12}"
        f"{'Topology':<12}"
        f"{'Status':<12}"
    )

    for result in report["per_model"]:
        metrics = (
            "MATCH"
            if result["metrics_preserved"]
            else "UNVERIFIED"
        )

        topology = (
            "MATCH"
            if result["topology_preserved"]
            else "UNVERIFIED"
        )

        print(
            f"{result['model']:<22}"
            f"{metrics:<12}"
            f"{topology:<12}"
            f"{result['status']:<12}"
        )

        if "error" in result:
            print("Error:", result["error"])

    print("\nGEOMETRY SUMMARY")
    print("-" * 70)

    for key, value in report["summary"].items():
        print(f"{key}: {value}")

    print("\nNEGATIVE CONTROLS")
    print("-" * 70)

    for control in report["negative_controls"]:
        print(
            control["control"],
            ":",
            control["actual_status"],
            "| Correctly rejected:",
            control["correctly_rejected"],
        )

    print("\nPERFORMANCE")
    print("-" * 70)

    print(
        "Total benchmark time:",
        report["total_benchmark_seconds"],
        "seconds",
    )

    print("\nResults saved to:")
    print(destination)


if __name__ == "__main__":
    report, destination = run_benchmark()

    print_report(
        report,
        destination,
    )
