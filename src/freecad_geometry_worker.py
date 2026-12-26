
import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.step_geometry_validator import (
    compare_geometry,
    NoGeometryError,
    GeometryMismatchError,
)


def sha256_file(path):
    """Calculate the SHA256 hash of a file."""
    digest = hashlib.sha256()

    with Path(path).open("rb") as source:
        for chunk in iter(
            lambda: source.read(1024 * 1024),
            b"",
        ):
            digest.update(chunk)

    return digest.hexdigest()


def run_worker(original, cleaned, report_path):
    """
    Validate STEP geometry and create a JSON report.

    MATCHED_METRICS: Measurements match.
    NO_GEOMETRY: Original has no importable solids.
    FAILED: Geometry mismatch or geometry lost.
    ERROR: Unexpected validation failure.
    """

    original = Path(original).resolve()
    cleaned = Path(cleaned).resolve()
    report_path = Path(report_path).resolve()

    original_hash = sha256_file(original)
    cleaned_hash = sha256_file(cleaned)

    report = {
        "original_sha256": original_hash,
        "cleaned_sha256": cleaned_hash,
    }

    try:
        metrics = compare_geometry(original, cleaned)

        if metrics.get("geometry_preserved") is True:
            report["status"] = "MATCHED_METRICS"
            report["metrics"] = metrics
        else:
            report["status"] = "FAILED"
            report["error"] = "GeometryMismatch"

    except NoGeometryError:
        report["status"] = "NO_GEOMETRY"
        report["error"] = "OriginalHasNoGeometry"

    except GeometryMismatchError:
        report["status"] = "FAILED"
        report["error"] = "GeometryMismatch"

    except Exception as error:
        report["status"] = "ERROR"
        report["error"] = type(error).__name__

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
