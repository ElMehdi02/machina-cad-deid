
import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path


WORKER = (
    Path(__file__).resolve().parent
    / "freecad_geometry_worker.py"
)


def sha256_file(path):
    digest = hashlib.sha256()

    with Path(path).open("rb") as source:
        for chunk in iter(
            lambda: source.read(1024 * 1024),
            b"",
        ):
            digest.update(chunk)

    return digest.hexdigest()


def find_freecad_command():
    # Command-line installations.
    for name in ("FreeCADCmd", "freecadcmd"):
        found = shutil.which(name)
        if found:
            return found

    # Common macOS app-bundle locations.
    candidates = (
        "/Applications/FreeCAD.app/Contents/"
        "Resources/bin/freecadcmd",

        "/Applications/FreeCAD.app/Contents/"
        "MacOS/FreeCADCmd",
    )

    for candidate in candidates:
        path = Path(candidate)

        if path.is_file():
            return str(path)

    return None


def validate_with_freecad(
    original,
    cleaned,
    freecad_cmd=None,
    timeout=120,
):
    import json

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
            "reason": "FreeCAD command not configured",
        }

    if not WORKER.is_file():
        return {
            "status": "ERROR",
            "reason": "Validation worker missing",
        }

    original_hash = sha256_file(original)
    cleaned_hash = sha256_file(cleaned)

    with tempfile.TemporaryDirectory(
        prefix="machina_validation_"
    ) as temporary:
        report_path = Path(temporary) / "result.json"

        try:
            completed = subprocess.run(
                [
                    command,
                    str(WORKER),
                    str(original),
                    str(cleaned),
                    str(report_path),
                ],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )

        except (OSError, subprocess.TimeoutExpired):
            return {
                "status": "ERROR",
                "reason": "FreeCAD process unavailable or timed out",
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

            # Refuse reports for different file contents.
            if (
                report["original_sha256"] != original_hash
                or report["cleaned_sha256"] != cleaned_hash
            ):
                raise ValueError("File hashes did not match.")

            if report["status"] == "MATCHED_METRICS":
                if completed.returncode != 0:
                    raise ValueError(
                        "FreeCAD returned an error."
                    )

                metrics = report["metrics"]

                if metrics["geometry_preserved"] is not True:
                    raise ValueError(
                        "Geometry comparison not confirmed."
                    )

                # Ensure files were not changed during validation.
                if (
                    sha256_file(original) != original_hash
                    or sha256_file(cleaned) != cleaned_hash
                ):
                    raise ValueError(
                        "File contents changed during validation."
                    )

                return {
                    "status": "MATCHED_METRICS",
                    "metrics": metrics,
                }

            return {
                "status": "FAILED",
                "reason": "Geometry validation failed",
            }

        except (ValueError, KeyError, TypeError, OSError):
            return {
                "status": "ERROR",
                "reason": "Invalid FreeCAD validation report",
            }


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser()

    parser.add_argument("original")
    parser.add_argument("cleaned")
    parser.add_argument("--freecad-cmd")

    args = parser.parse_args()

    result = validate_with_freecad(
        args.original,
        args.cleaned,
        freecad_cmd=args.freecad_cmd,
    )

    print(json.dumps(result, indent=2))
