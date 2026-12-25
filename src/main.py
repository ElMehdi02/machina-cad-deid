
import argparse
import hashlib
import hmac
import json
import shutil
import tempfile
from pathlib import Path

from src.pdf_processor import PDFProcessor
from src.image_processor import ImageProcessor
from src.cad_processor import CADProcessor
from src.archive_processor import ArchiveProcessor

from src.step_processor import (
    STEPProcessor,
    anonymize_step_header,
)
from src.step_product_anonymizer import STEPProductAnonymizer
from src.privacy_auditor import PrivacyAuditor
from src.filename_anonymizer import FilenameAnonymizer


PROCESSORS = {
    ".pdf": "pdf",
    ".dxf": "cad",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".zip": "archive",
    ".step": "step",
    ".stp": "step",
}


def anonymized_step_name(relative, secret_key):
    anonymizer = FilenameAnonymizer(secret_key)
    base_name = anonymizer.anonymize_name(relative.name)

    # Include the relative path in a private HMAC so
    # files with the same basename in different folders
    # do not overwrite each other.
    digest = hmac.new(
        secret_key.encode("utf-8"),
        relative.as_posix().encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:16]

    path = Path(base_name)

    return f"{path.stem}_{digest}{path.suffix}"


def process_step(source, relative, output_dir, secret_key):
    review_dir = output_dir / "review_required"
    review_dir.mkdir(parents=True, exist_ok=True)

    destination = review_dir / anonymized_step_name(
        relative, secret_key
    )

    if destination.exists():
        raise FileExistsError(
            "An output with this identifier already exists."
        )

    # TemporaryDirectory removes intermediate files
    # on normal completion or handled exceptions.
    with tempfile.TemporaryDirectory(
        prefix="machina_step_"
    ) as temporary:
        temp = Path(temporary)

        header_file = temp / "header.step"
        cleaned_file = temp / "clean.step"

        STEPProcessor().inspect(source)

        anonymize_step_header(
            source,
            header_file,
            secret_key,
        )

        replacements = STEPProductAnonymizer(
            secret_key
        ).process(
            header_file,
            cleaned_file,
        )

        # Check that the processed file is structurally
        # recognizable before moving it to review.
        STEPProcessor().inspect(cleaned_file)

        audit = PrivacyAuditor().audit_file(
            cleaned_file
        )

        if audit["status"] not in {
            "NO_PATTERN_MATCHES",
            "REVIEW_REQUIRED",
        }:
            raise ValueError(
                "Unexpected privacy audit status."
            )

        # This file is intentionally NOT placed in a
        # directory for approved or released outputs.
        shutil.copyfile(cleaned_file, destination)

    return {
        "type": "step",
        "output": str(destination.relative_to(output_dir)),
        "replacements": replacements,
        "privacy_status": audit["status"],
        "privacy_findings": audit["finding_count"],
        "geometry_validation": "PENDING_FREECAD",
        "status": "REVIEW_REQUIRED",
    }


def process_folder(input_dir, output_dir, secret_key):
    input_dir = Path(input_dir).resolve()
    output_dir = Path(output_dir).resolve()

    if not input_dir.is_dir():
        raise ValueError("Input directory not found.")

    if (
        input_dir == output_dir
        or input_dir in output_dir.parents
    ):
        raise ValueError(
            "Output cannot be inside the input directory."
        )

    if not secret_key:
        raise ValueError("A secret key is required.")

    processors = {
        "pdf": PDFProcessor(secret_key),
        "cad": CADProcessor(secret_key),
        "image": ImageProcessor(secret_key),
        "archive": ArchiveProcessor(secret_key),
    }

    report = {
        "processed": [],
        "review_required": [],
        "unsupported": [],
        "failed": [],
    }

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    for source in sorted(input_dir.rglob("*")):
        if not source.is_file() or source.is_symlink():
            continue

        relative = source.relative_to(input_dir)
        extension = source.suffix.lower()
        kind = PROCESSORS.get(extension)

        if kind is None:
            report["unsupported"].append(str(relative))
            print(f"UNSUPPORTED: {relative}")
            continue

        # STEP files use a separate fail-closed workflow.
        if kind == "step":
            try:
                step_result = process_step(
                    source,
                    relative,
                    output_dir,
                    secret_key,
                )

                report["review_required"].append(
                    step_result
                )

                print(
                    "STEP REVIEW REQUIRED: "
                    f"{step_result['output']}"
                )

            except Exception as error:
                report["failed"].append({
                    "type": "step",
                    "error": type(error).__name__,
                })

                print(
                    "STEP FAILED: "
                    f"{type(error).__name__}"
                )

            continue

        # Preserve the behavior of existing processors.
        destination = output_dir / relative

        try:
            destination.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            count = processors[kind].process(
                source,
                destination,
            )

            report["processed"].append({
                "file": str(relative),
                "type": kind,
                "replacements": count,
            })

            print(
                f"PROCESSED: {relative} "
                f"({count} replacements)"
            )

        except Exception as error:
            report["failed"].append({
                "file": str(relative),
                "error": type(error).__name__,
            })

            print(
                f"FAILED: {relative} "
                f"({type(error).__name__})"
            )

    report_path = (
        output_dir / "processing_report.json"
    )

    report_path.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print("\nPROCESSING SUMMARY")
    print("Processed:", len(report["processed"]))
    print(
        "Review required:",
        len(report["review_required"]),
    )
    print(
        "Unsupported:",
        len(report["unsupported"]),
    )
    print("Failed:", len(report["failed"]))
    print("Report:", report_path)

    return report


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Machina CAD De-ID processing pipeline"
        )
    )

    parser.add_argument(
        "--input",
        default="data/input",
    )

    parser.add_argument(
        "--output",
        default="data/output/full_run",
    )

    parser.add_argument(
        "--key-file",
        default="data/private/key.txt",
    )

    args = parser.parse_args()

    key_file = Path(args.key_file)

    if not key_file.is_file():
        raise SystemExit(
            "Missing private key file."
        )

    secret_key = key_file.read_text(
        encoding="utf-8"
    ).strip()

    process_folder(
        args.input,
        args.output,
        secret_key,
    )


if __name__ == "__main__":
    main()
