"""Export publication-safe aggregate data from Machina's historical benchmarks.

Run from the project root:
    python -m benchmarks.export_results
    python -m benchmarks.export_results --input machina_benchmark_data.json

No benchmark is rerun. No original report is modified.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "benchmarks/results/consolidated_runs/20261226T161713709665Z/consolidated_results.json"
DEFAULT_OUTPUT = ROOT / "benchmarks/plots/exports"

DEVELOPMENT = (
    ("detection_baseline", "1.0", "Development A"),
    ("detection_v2", "2.0", "Development A"),
    ("detection_v3", "3.0", "Development A"),
    ("detection_v31", "3.1", "Development A"),
    ("independent_v2", "2.0", "Development B"),
    ("independent_v3", "3.0", "Development B"),
    ("independent_v31", "3.1", "Development B"),
)
REQUIRED = tuple(x[0] for x in DEVELOPMENT) + (
    "holdout", "privacy", "geometry", "performance", "step_scalability",
)
CATEGORIES = ("EMAIL", "PHONE", "WEBSITE", "PROJECT_ID", "ACCOUNT")
CATEGORY_LABELS = {
    "EMAIL": "Email", "PHONE": "Phone", "WEBSITE": "Website",
    "PROJECT_ID": "Project ID", "ACCOUNT": "Account",
}

NOTES = {
    "development": "Both development datasets informed detector tuning; neither is a final independent test.",
    "holdout": "Frozen synthetic holdout, not an external industrial dataset; exact-span matching.",
    "privacy": "Controlled synthetic file occurrences and observable planted checks only; ZIP repeats standalone documents. OCR and hidden content can escape detection.",
    "geometry": "Synthetic models; matching metrics and topology counts do not prove geometric identity or identical connectivity.",
    "performance": "Repeated top-level file operations, not unique files. Mixed and per-format batches exclude STEP. ZIP can contain multiple documents.",
    "memory": "Sampled RSS, expressed in MiB; summed RSS can double-count shared memory and miss short-lived peaks.",
    "step": "Repeated synthetic STEP operations; production FreeCAD metric comparison, not exact geometric equivalence. Every STEP output requires manual review.",
    "release": "Neither successful processing nor no pattern matches establishes complete de-identification or approves release.",
}


def load_reference_reports(input_path):
    """Accept the consolidated runner's report or its extracted reference_reports."""
    input_path = Path(input_path)
    with input_path.open(encoding="utf-8") as stream:
        content = json.load(stream)
    if not isinstance(content, dict):
        raise ValueError("Expected a JSON object.")
    entries = content.get("reference_reports", content)
    if not isinstance(entries, dict):
        raise ValueError("Expected a reference_reports object.")
    missing = sorted(set(REQUIRED) - set(entries))
    if missing:
        raise ValueError("Missing reference reports: " + ", ".join(missing))
    reports = {}
    for name in REQUIRED:
        entry = entries[name]
        if not isinstance(entry, dict) or not isinstance(entry.get("data"), dict):
            raise ValueError("Invalid reference report: " + name)
        reports[name] = entry["data"]
    # Source hashes from the historical manifest are informational; hashes of
    # original report bytes cannot be recomputed from parsed embedded JSON.
    provenance = {
        "input_sha256": hashlib.sha256(input_path.read_bytes()).hexdigest(),
        "reference_report_sha256": {
            name: entries[name]["sha256"] for name in REQUIRED
        },
        "reference_report_count": len(REQUIRED),
    }
    return reports, provenance


def detection_metrics(metrics):
    return {
        "true_positives": metrics["true_positives"],
        "false_positives": metrics["false_positives"],
        "false_negatives": metrics["false_negatives"],
        "precision_percent": 100 * metrics["precision"],
        "recall_percent": 100 * metrics["recall"],
        "f1_percent": 100 * metrics["f1_score"],
    }


def proportion_row(label, numerator, denominator, rate):
    return {"metric": label, "successful_checks": numerator,
            "total_checks": denominator, "rate_percent": rate}


def build_tables(reports):
    """Allowlist fields explicitly; never export raw errors, file paths or identifiers."""
    tables = {}
    development = []
    for name, version, dataset in DEVELOPMENT:
        r = reports[name]
        development.append({
            "dataset": dataset,
            "dataset_version": r["dataset_version"],
            "detector_version": version,
            "cases": r["total_cases"],
            "expected_identifiers": r["expected_identifiers"],
            "exact_cases": r["exact_match_cases"],
            "exact_case_accuracy_percent": 100 * r["exact_case_accuracy"],
            **detection_metrics(r["overall"]),
        })
    tables["01_detector_improvement"] = development

    h = reports["holdout"]
    hm = detection_metrics(h["overall_metrics"])
    tp, fp, fn = (hm[k] for k in ("true_positives", "false_positives", "false_negatives"))
    tables["02_holdout_overall"] = [
        {"metric": "Precision", "rate_percent": hm["precision_percent"],
         "numerator": tp, "denominator": tp + fp},
        {"metric": "Recall", "rate_percent": hm["recall_percent"],
         "numerator": tp, "denominator": tp + fn},
        {"metric": "F1 score", "rate_percent": hm["f1_percent"],
         "numerator": 2 * tp, "denominator": 2 * tp + fp + fn},
    ]
    tables["03_holdout_by_category"] = [
        {"category": CATEGORY_LABELS[category], "category_code": category,
         "expected_identifiers": h["per_category"][category]["true_positives"]
                                 + h["per_category"][category]["false_negatives"],
         **detection_metrics(h["per_category"][category])}
        for category in CATEGORIES
    ]
    tables["04_detection_errors"] = [
        {"evaluation": f'{r["dataset"]} / v{r["detector_version"]}',
         "dataset": r["dataset"], "detector_version": r["detector_version"],
         "cases": r["cases"], "expected_identifiers": r["expected_identifiers"],
         "false_positives": r["false_positives"], "false_negatives": r["false_negatives"]}
        for r in development
    ] + [{
        "evaluation": f'Holdout / v{h["detector"]["version"]}',
        "dataset": "Frozen holdout", "detector_version": h["detector"]["version"],
        "cases": h["dataset"]["total_cases"],
        "expected_identifiers": h["dataset"]["expected_identifiers"],
        "false_positives": fp, "false_negatives": fn,
    }]

    p = reports["privacy"]
    ps = p["summary"]
    ident = ps["identifier_removal"]
    eng = ps["engineering_preservation"]
    meta = ps["metadata_removal"]
    pseudo = ps["text_pseudonym_consistency"]
    integ = p["source_integrity"]
    tables["05_privacy_effectiveness"] = [
        proportion_row("Observed identifiers removed", ident["verified_removed"], ident["observable_before"], ident["removal_rate_percent"]),
        proportion_row("Engineering text preserved", eng["preserved"], eng["observable_before"], eng["preservation_rate_percent"]),
        proportion_row("Planted metadata checks passed", meta["successful_checks"], meta["observable_checks"], meta["removal_rate_percent"]),
        proportion_row("Text pseudonym consistency", pseudo["expected_pseudonyms_found"], pseudo["eligible_identifiers"], pseudo["consistency_rate_percent"]),
        proportion_row("Original files unchanged", integ["unchanged_files"], integ["files_checked"], integ["integrity_rate_percent"]),
    ]
    g = reports["geometry"]
    gs = g["summary"]
    n = gs["total_models"]
    tables["06_geometry_preservation"] = [
        proportion_row("Models passing benchmark", gs["passed_models"], n, gs["overall_pass_rate_percent"]),
        proportion_row("Geometry metric matches", gs["geometry_metric_matches"], n, gs["geometry_metric_preservation_percent"]),
        proportion_row("Topology count / validity checks", gs["topology_matches"], n, gs["topology_preservation_percent"]),
        proportion_row("Original models unchanged", sum(m["source_integrity"] for m in g["per_model"]), n, gs["source_integrity_percent"]),
        proportion_row("Negative controls rejected", gs["correctly_rejected_controls"], gs["negative_controls"], gs["negative_control_accuracy_percent"]),
    ]

    perf = reports["performance"]
    def general_row(r):
        return {
            "workload": r["workload"],
            "file_count": r["file_count"], "repetitions": r["repetitions"],
            "median_seconds": r["median_seconds"],
            "minimum_seconds": r["minimum_seconds"],
            "maximum_seconds": r["maximum_seconds"],
            "stddev_seconds": r["standard_deviation_seconds"],
            "median_files_per_second": r["median_files_per_second"],
            "maximum_sampled_rss_mib": r["maximum_sampled_rss_mb"],
            "success_rate_percent": r["success_rate_percent"],
            "passed_repetitions": r["passed_repetitions"],
        }
    mixed = sorted(
        (general_row(r) for r in perf["grouped_results"] if r["workload"] == "mixed"),
        key=lambda r: r["file_count"],
    )
    formats = sorted(
        (general_row(r) for r in perf["grouped_results"] if r["workload"] != "mixed"),
        key=lambda r: r["median_files_per_second"], reverse=True,
    )
    if not mixed or not formats:
        raise ValueError("General benchmark lacks mixed or per-format data.")
    tables["07_processing_scalability"] = mixed
    tables["08_throughput_by_format"] = formats
    tables["09_general_memory"] = mixed
    step = reports["step_scalability"]
    step_rows = sorted(({
        "batch_size": r["batch_size"], "repetitions": r["repetitions"],
        "median_seconds": r["median_processing_seconds"],
        "mean_seconds": r["mean_processing_seconds"],
        "minimum_seconds": r["minimum_processing_seconds"],
        "maximum_seconds": r["maximum_processing_seconds"],
        "stddev_seconds": r["processing_time_stddev_seconds"],
        "median_files_per_second": r["median_successful_files_per_second"],
        "median_peak_sampled_rss_mib": r["median_peak_sampled_rss_mb"],
        "maximum_peak_sampled_rss_mib": r["maximum_peak_sampled_rss_mb"],
        "total_input_files": r["total_input_files"],
        "successful_files": r["successful_files"],
        "matched_geometry_files": r["matched_geometry_files"],
        "unchanged_source_files": r["unchanged_source_files"],
        "success_rate_percent": r["success_rate_percent"],
        "geometry_match_percent": r["geometry_match_percent"],
    } for r in step["per_batch_size"]), key=lambda r: r["batch_size"])
    if not step_rows:
        raise ValueError("STEP benchmark lacks batch data.")
    tables["10_step_scalability"] = step_rows
    tables["11_step_throughput"] = step_rows
    tables["12_step_memory"] = step_rows
    return tables


def build_summary(reports):
    """Selected headline metrics with explicit units and scopes."""
    rows = []
    def add(scope, metric, value, unit):
        rows.append({"scope": scope, "metric": metric, "value": value, "unit": unit})
    h = reports["holdout"]
    for key, value in detection_metrics(h["overall_metrics"]).items():
        add("Frozen synthetic holdout", key, value, "%" if key.endswith("_percent") else "count")
    for key in ("total_cases", "expected_identifiers"):
        add("Frozen synthetic holdout", key, h["dataset"][key], "count")
    add("Frozen synthetic holdout", "exact_cases", h["case_accuracy"]["exact_cases"], "count")
    add("Frozen synthetic holdout", "exact_case_accuracy", h["case_accuracy"]["accuracy_percent"], "%")
    for key in ("negative_cases", "preserved_cases", "preservation_rate_percent"):
        add("Holdout engineering negatives", key, h["engineering_preservation"][key], "%" if key.endswith("_percent") else "count")
    p = reports["privacy"]
    add("Privacy", "top_level_input_files", p["dataset"]["input_files"], "count")
    add("Privacy", "evaluated_document_occurrences", p["summary"]["evaluated_documents"], "count")
    tables = build_tables(reports)
    for scope, table in (
        ("Privacy", "05_privacy_effectiveness"), ("Geometry", "06_geometry_preservation"),
    ):
        for r in tables[table]:
            add(scope, r["metric"], r["rate_percent"], "%")
            add(scope, r["metric"] + " - passed", r["successful_checks"], "count")
            add(scope, r["metric"] + " - evaluated", r["total_checks"], "count")
    g = reports["geometry"]["summary"]
    for key, unit in (("maximum_volume_error_mm3", "mm³"), ("maximum_surface_area_error_mm2", "mm²"), ("maximum_bounding_box_error_mm", "mm")):
        add("Geometry", key, g[key], unit)
    for name, scope in (("performance", "General scalability"), ("step_scalability", "STEP scalability")):
        r = reports[name]["summary"]
        for key in ("total_experiments", "passed_experiments", "failed_experiments", "total_input_files", "successful_files", "unchanged_source_files", "success_rate_percent", "source_integrity_percent", "total_processing_seconds"):
            unit = "%" if key.endswith("_percent") else "seconds" if key.endswith("_seconds") else "count"
            add(scope, key, r[key], unit)
        if name == "step_scalability":
            add(scope, "matched_geometry_files", r["matched_geometry_files"], "count")
            add(scope, "geometry_match_percent", r["geometry_match_percent"], "%")
    return rows


def write_csv(path, rows):
    if not rows:
        raise ValueError("No data for " + str(path))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def export_results(input_path, output_dir):
    reports, provenance = load_reference_reports(input_path)
    tables = build_tables(reports)
    summary = build_summary(reports)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        write_csv(output_dir / "csv" / (name + ".csv"), rows)
    write_csv(output_dir / "summary_metrics.csv", summary)
    safe_summary = {
        "schema_version": "1.0",
        "provenance": provenance,
        "holdout_detector": {
            "version": reports["holdout"]["detector"]["version"],
            "sha256": reports["holdout"]["detector"]["sha256"],
            "dataset_sha256": reports["holdout"]["dataset"]["sha256"],
        },
        "limitations": NOTES,
        "summary_metrics": summary,
        "figure_tables": tables,
    }
    target = output_dir / "benchmark_summary.json"
    target.write_text(json.dumps(safe_summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return target, tables


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    target, tables = export_results(args.input, args.output_dir)
    print("MACHINA CAD DE-ID — AGGREGATE EXPORT")
    print(f"Figure tables: {len(tables)}")
    print(f"Summary: {target}")
    print("Original benchmark reports left untouched.")


if __name__ == "__main__":
    main()
