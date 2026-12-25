
import hashlib
import json
import sys
from pathlib import Path

# Allow imports from the project root.
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.step_geometry_validator import compare_geometry


def sha256_file(path):
    digest = hashlib.sha256()

    with Path(path).open("rb") as source:
        for chunk in iter(
            lambda: source.read(1024 * 1024),
            b"",
        ):
            digest.update(chunk)

    return digest.hexdigest()


def run_worker(original, cleaned, report_path):
    original = Path(original).resolve()
    cleaned = Path(cleaned).resolve()
    report_path = Path(report_path).resolve()

    # These hashes bind the report to the exact
    # files used in the geometry comparison.
    original_hash = sha256_file(original)
    cleaned_hash = sha256_file(cleaned)

    try:
        result = compare_geometry(original, cleaned)

        if result.get("geometry_preserved") is not True:
            raise ValueError("Geometry comparison failed.")

        report = {
            "status": "MATCHED_METRICS",
            "original_sha256": original_hash,
            "cleaned_sha256": cleaned_hash,
            "metrics": result,
        }

    except Exception as error:
        report = {
            "status": "FAILED",
            "error": type(error).__name__,
            "original_sha256": original_hash,
            "cleaned_sha256": cleaned_hash,
        }

    report_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    report_path.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    return report["status"] == "MATCHED_METRICS"


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(
            "Usage: worker.py original.step "
            "cleaned.step report.json"
        )

    success = run_worker(
        sys.argv[1],
        sys.argv[2],
        sys.argv[3],
    )

    raise SystemExit(0 if success else 1)
