"""Prepare the local GitHub Pages assets from Machina's visualization exports.

Run from the project root after generating the figures:
    python -m benchmarks.publish_dashboard

This command does not publish to the internet or modify historical reports.
It copies only aggregate CSV/JSON data and generated figures into docs/.
The bundled local Plotly runtime is retained. Review assets before committing.
"""
import argparse
import json
import math
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PLOTS = ROOT / "benchmarks" / "plots"
DEFAULT_DOCS = ROOT / "docs"
FIGURES = (
    "01_detector_improvement", "02_holdout_overall",
    "03_holdout_by_category", "04_detection_errors",
    "05_privacy_effectiveness", "06_geometry_preservation",
    "07_processing_scalability", "08_throughput_by_format",
    "09_general_memory", "10_step_scalability",
    "11_step_throughput", "12_step_memory",
)
TOP_KEYS = {
    "schema_version", "provenance", "holdout_detector",
    "limitations", "summary_metrics", "figure_tables",
}


def _check_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


def load_aggregate(path):
    # Never accept the raw consolidated_results.json or historical reports.
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or set(raw) != TOP_KEYS:
        raise ValueError("Expected the aggregate benchmark_summary.json export.")
    if raw["schema_version"] != "1.0":
        raise ValueError("Unsupported aggregate schema version.")
    tables = raw["figure_tables"]
    if not isinstance(tables, dict) or set(tables) != set(FIGURES):
        raise ValueError("Expected all twelve figure tables.")
    for name, rows in tables.items():
        if not isinstance(rows, list) or not rows:
            raise ValueError("Empty or invalid figure table: " + name)
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Expected a row object: " + name)
            for value in row.values():
                if not (_check_number(value) or isinstance(value, str)):
                    raise ValueError("Non-scalar figure cell: " + name)
    for row in raw["summary_metrics"]:
        if set(row) != {"scope", "metric", "value", "unit"}:
            raise ValueError("Unexpected summary metric schema.")
        if not _check_number(row["value"]):
            raise ValueError("Non-numeric summary metric.")
    return raw


def prepare_dashboard(plots, docs):
    plots = Path(plots).resolve()
    docs = Path(docs).resolve()
    exports = plots / "exports"
    for template in ("index.html", "assets/styles.css", "assets/dashboard.js", "assets/plotly.min.js", "assets/plotly-LICENSE.txt"):
        if not (docs / template).is_file():
            raise FileNotFoundError("Missing dashboard template: " + template)
    summary = exports / "benchmark_summary.json"
    data = load_aggregate(summary)
    # Validate every input before writing generated site assets.
    required = [summary, exports / "summary_metrics.csv"]
    required += [exports / "csv" / (f + ".csv") for f in FIGURES]
    required += [plots / ext / (f + "." + ext) for ext in ("png", "svg") for f in FIGURES]
    for path in required:
        if not path.is_file() or path.stat().st_size == 0:
            raise FileNotFoundError("Required visualization export missing: " + path.name)

    assets = docs / "assets"
    public_data = docs / "benchmark-data"
    csv_dir = public_data / "csv"
    assets.mkdir(parents=True, exist_ok=True)
    csv_dir.mkdir(parents=True, exist_ok=True)
    # Escape HTML-significant characters in the generated JavaScript payload.
    payload = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    (assets / "benchmark-data.js").write_text(
        "/* Generated from the aggregate benchmark export. */\n"
        "window.MACHINA_BENCHMARKS = " + payload + ";\n", encoding="utf-8"
    )
    shutil.copyfile(summary, public_data / summary.name)
    shutil.copyfile(exports / "summary_metrics.csv", public_data / "summary_metrics.csv")
    for name in FIGURES:
        filename = name + ".csv"
        shutil.copyfile(exports / "csv" / filename, csv_dir / filename)
    with ZipFile(public_data / "figures.zip", "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for ext in ("png", "svg"):
            for name in FIGURES:
                path = plots / ext / (name + "." + ext)
                archive.write(path, arcname=ext + "/" + path.name)
    (docs / ".nojekyll").touch()
    print("MACHINA CAD DE-ID — DASHBOARD READY")
    print("Figure tables:", len(FIGURES))
    print("Publication-ready figures:", 2 * len(FIGURES))
    print("Preview:", docs / "index.html")
    print("Raw reports and source data were not copied.")
    print("No Git commit, push or website publication was performed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plots-dir", type=Path, default=DEFAULT_PLOTS)
    parser.add_argument("--docs-dir", type=Path, default=DEFAULT_DOCS)
    args = parser.parse_args()
    prepare_dashboard(args.plots_dir, args.docs_dir)


if __name__ == "__main__":
    main()
