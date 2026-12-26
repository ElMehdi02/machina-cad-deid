
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

WORKER = (
    PROJECT_ROOT / "src" / "freecad_geometry_worker.py"
)

DEFAULT_FREECAD_CMD = (
    "/Applications/FreeCAD.app/Contents/"
    "Resources/bin/freecadcmd"
)


def sha256_file(path):
    """Return the SHA256 hash of a file."""
    digest = hashlib.sha256()

    with Path(path).open("rb") as source:
        for chunk in iter(
            lambda: source.read(1024 * 1024),
            b"",
        ):
            digest.update(chunk)

    return digest.hexdigest()


def find_freecad_command():
    """Locate FreeCAD's command-line executable."""

    for name in ("FreeCADCmd", "freecadcmd"):
        found = shutil.which(name)

        if found:
            return found

    candidates = [
        DEFAULT_FREECAD_CMD,
        "/Applications/FreeCAD.app/Contents/MacOS/FreeCADCmd",
    ]

    for candidate in candidates:
        path = Path(candidate)

        if path.is_file() and os.access(path, os.X_OK):
            return str(path)

    return None


def create_launcher(
    launcher_path,
    original,
    cleaned,
    report_path,
):
    """
    Create a temporary Python launcher for FreeCAD.

    Explicitly run the worker and exit FreeCAD,
    avoiding the interactive Python console.
    """

    launcher_code = f"""
import sys

sys.path.insert(0, {str(PROJECT_ROOT)!r})

from src.freecad_geometry_worker import run_worker

try:
    success = run_worker(
        {str(original)!r},
        {str(cleaned)!r},
        {str(report_path)!r},
    )
except Exception:
    success = False

raise SystemExit(0 if success else 1)
"""

    Path(launcher_path).write_text(
        launcher_code,
        encoding="utf-8",
    )


def validate_with_freecad(
    original,
    cleaned,
    freecad_cmd=None,
    timeout=120,
):
    """
    Compare original and cleaned STEP geometry.

    Possible statuses:
        MATCHED_METRICS
        NO_GEOMETRY
        FAILED
        ERROR
        PENDING_FREECAD

    Geometry validation never provides automatic
    approval to release a STEP file.
    """

    original = Path(original).resolve()
    cleaned = Path(cleaned).resolve()

    if not original.is_file() or not cleaned.is_file():
        raise FileNotFoundError(
            "Original or cleaned STEP file is missing."
        )

    command = (
        str(freecad_cmd)
        if freecad_cmd
        else find_freecad_command()
    )

    if not command:
        return {
            "status": "PENDING_FREECAD",
            "reason": "FreeCAD executable not found",
        }

    if not WORKER.is_file():
        return {
            "status": "ERROR",
            "reason": "FreeCAD geometry worker missing",
        }

    original_hash = sha256_file(original)
    cleaned_hash = sha256_file(cleaned)

    with tempfile.TemporaryDirectory(
        prefix="machina_validation_"
    ) as temporary:

        temporary = Path(temporary)

        report_path = temporary / "result.json"
        launcher_path = temporary / "launch_validation.py"

        create_launcher(
            launcher_path,
            original,
            cleaned,
            report_path,
        )

        try:
            completed = subprocess.run(
                [
                    command,
                    "-c",
                    str(launcher_path),
                ],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                cwd=str(PROJECT_ROOT),
                stdin=subprocess.DEVNULL,
            )

        except subprocess.TimeoutExpired:
            return {
                "status": "ERROR",
                "reason": "FreeCAD validation timed out",
            }

        except OSError:
            return {
                "status": "ERROR",
                "reason": "Could not start FreeCAD",
            }

        if not report_path.is_file():
            return {
                "status": "ERROR",
                "reason": "FreeCAD produced no validation report",
            }

        try:
            report = json.loads(
                report_path.read_text(encoding="utf-8")
            )

            if not isinstance(report, dict):
                raise ValueError("Invalid report structure")

            if (
                report.get("original_sha256") != original_hash
                or report.get("cleaned_sha256") != cleaned_hash
            ):
                raise ValueError(
                    "Validation report hash mismatch"
                )

            # Verify that inputs were not modified
            # while FreeCAD was validating them.
            if (
                sha256_file(original) != original_hash
                or sha256_file(cleaned) != cleaned_hash
            ):
                raise ValueError(
                    "STEP files changed during validation"
                )

            status = report.get("status")

            if status == "MATCHED_METRICS":
                metrics = report.get("metrics")

                if completed.returncode != 0:
                    raise ValueError(
                        "FreeCAD returned a nonzero exit code"
                    )

                if not isinstance(metrics, dict):
                    raise ValueError(
                        "Missing geometry metrics"
                    )

                if (
                    metrics.get("geometry_preserved")
                    is not True
                ):
                    raise ValueError(
                        "Geometry preservation not confirmed"
                    )

                return {
                    "status": "MATCHED_METRICS",
                    "metrics": metrics,
                }

            if status == "NO_GEOMETRY":
                return {
                    "status": "NO_GEOMETRY",
                    "reason": (
                        "No importable geometry was found "
                        "during STEP validation"
                    ),
                }

            if status == "FAILED":
                result = {
                    "status": "FAILED",
                    "reason": "Geometry comparison failed",
                }

                metrics = report.get("metrics")

                if isinstance(metrics, dict):
                    result["metrics"] = metrics

                return result

            if status == "ERROR":
                return {
                    "status": "ERROR",
                    "reason": "FreeCAD worker encountered an error",
                    "error": report.get(
                        "error",
                        "UnknownError",
                    ),
                }

            raise ValueError(
                "Unknown geometry validation status"
            )

        except (
            ValueError,
            KeyError,
            TypeError,
            OSError,
        ):
            return {
                "status": "ERROR",
                "reason": "Invalid FreeCAD validation report",
            }


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Machina CAD De-ID FreeCAD geometry validator"
        )
    )

    parser.add_argument("original")
    parser.add_argument("cleaned")

    parser.add_argument(
        "--freecad-cmd",
        default=None,
        help="Path to FreeCAD command-line executable",
    )

    parser.add_argument(
        "--timeout",
        type=int,
        default=120,
    )

    args = parser.parse_args()

    result = validate_with_freecad(
        args.original,
        args.cleaned,
        freecad_cmd=args.freecad_cmd,
        timeout=args.timeout,
    )

    print(json.dumps(result, indent=2))

    if result["status"] != "MATCHED_METRICS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
