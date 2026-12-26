
import argparse
import hashlib
import hmac
import json
import os
from collections import Counter
import shutil
import tempfile
import uuid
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
from src.pseudonymizer import provenance_scope
from src.filename_anonymizer import FilenameAnonymizer
from src.freecad_validation_runner import validate_with_freecad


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


def private_file_id(relative, secret_key):
    """
    Produce a deterministic pseudonymous identifier
    without revealing the original path.
    """
    relative = Path(relative)

    digest = hmac.new(
        secret_key.encode("utf-8"),
        relative.as_posix().encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    return "FILE_" + digest[:24]


def anonymized_output_name(relative, secret_key):
    """Preserve the file extension, not its original name."""
    relative = Path(relative)

    return (
        private_file_id(relative, secret_key)
        + relative.suffix.lower()
    )


def anonymized_step_name(relative, secret_key):
    """
    Preserve the existing STEP filename format.
    """
    relative = Path(relative)

    anonymizer = FilenameAnonymizer(secret_key)

    base_name = anonymizer.anonymize_name(
        relative.name
    )

    digest = hmac.new(
        secret_key.encode("utf-8"),
        relative.as_posix().encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:16]

    path = Path(base_name)

    return f"{path.stem}_{digest}{path.suffix}"


def summarize_privacy(audit):
    """Summarize audit findings without exposing identifiers."""

    if audit["status"] not in {
        "NO_PATTERN_MATCHES",
        "REVIEW_REQUIRED",
    }:
        raise ValueError("Unexpected privacy audit status.")

    classifications = Counter(
        item.get("classification", "UNVERIFIED")
        for item in audit["findings"]
    )

    categories = Counter(
        item["category"]
        for item in audit["findings"]
    )

    return {
        "privacy_status": audit["status"],
        "privacy_findings": audit["finding_count"],
        "registered_pseudonyms": classifications.get(
            "REGISTERED_PSEUDONYM", 0
        ),
        "unverified_findings": sum(
            count
            for name, count in classifications.items()
            if name != "REGISTERED_PSEUDONYM"
        ),
        "privacy_categories": dict(categories),
        "release_status": "REVIEW_REQUIRED",
    }


def process_step(
    source,
    relative,
    output_dir,
    secret_key,
    freecad_cmd=None,
):
    review_dir = output_dir / "review_required"

    review_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    destination = review_dir / anonymized_step_name(
        relative,
        secret_key,
    )

    if destination.exists():
        raise FileExistsError(
            "Output identifier already exists."
        )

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

        with provenance_scope() as provenance:
            replacements = STEPProductAnonymizer(
                secret_key
            ).process(
                header_file,
                cleaned_file,
            )

            STEPProcessor().inspect(cleaned_file)

            audit = PrivacyAuditor(
                provenance=provenance
            ).audit_file(cleaned_file)

        if audit["status"] not in {
            "NO_PATTERN_MATCHES",
            "REVIEW_REQUIRED",
        }:
            raise ValueError(
                "Unexpected privacy audit status."
            )

        geometry = validate_with_freecad(
            source,
            cleaned_file,
            freecad_cmd=freecad_cmd,
        )

        # Geometry validation cannot automatically
        # authorize a STEP file for release.
        shutil.copyfile(
            cleaned_file,
            destination,
        )

    return {
        "type": "step",
        "output": str(
            destination.relative_to(output_dir)
        ),
        "replacements": replacements,
        **summarize_privacy(audit),
        "geometry_validation": geometry["status"],
        "status": "REVIEW_REQUIRED",
    }


def process_folder(
    input_dir,
    output_dir,
    secret_key,
    freecad_cmd=None,
):
    input_dir = Path(input_dir).resolve()
    output_dir = Path(output_dir).resolve()

    if not input_dir.is_dir():
        raise ValueError(
            "Input directory not found."
        )

    if (
        input_dir == output_dir
        or input_dir in output_dir.parents
    ):
        raise ValueError(
            "Output cannot be inside input directory."
        )

    if not secret_key:
        raise ValueError(
            "A secret key is required."
        )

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

    if (output_dir / "processing_report.json").exists():
        raise FileExistsError(
            "Processing report already exists."
        )

    for source in sorted(input_dir.rglob("*")):
        if not source.is_file() or source.is_symlink():
            continue

        relative = source.relative_to(input_dir)

        extension = source.suffix.lower()
        kind = PROCESSORS.get(extension)

        if kind is None:
            report["unsupported"].append({
                "type": "unsupported",
                "extension": extension,
            })

            print(
                f"UNSUPPORTED: {extension or 'unknown'}"
            )
            continue

        if kind == "step":
            try:
                step_result = process_step(
                    source,
                    relative,
                    output_dir,
                    secret_key,
                    freecad_cmd=freecad_cmd,
                )

                report["review_required"].append(
                    step_result
                )

                print(
                    "STEP REVIEW REQUIRED: "
                    f"{step_result['output']} "
                    f"({step_result['geometry_validation']})"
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

        destination = (
            output_dir
            / anonymized_output_name(
                relative,
                secret_key,
            )
        )

        try:
            if destination.exists():
                raise FileExistsError(
                    "Output identifier already exists."
                )

            destination.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            with tempfile.TemporaryDirectory(
                prefix=".machina_pending_",
                dir=output_dir,
            ) as temporary:

                staged = Path(temporary) / destination.name

                with provenance_scope() as provenance:
                    count = processors[kind].process(
                        source,
                        staged,
                    )

                    audit = PrivacyAuditor(
                        provenance=provenance
                    ).audit_file(staged)

                    privacy = summarize_privacy(audit)

                # Publish only after the audit completes.
                # Hard-link creation refuses existing destinations.
                os.link(staged, destination)

            safe_name = str(
                destination.relative_to(output_dir)
            )

            report["processed"].append({
                "file": safe_name,
                "type": kind,
                "replacements": count,
                **privacy,
            })

            print(
                f"PROCESSED: {safe_name} "
                f"({count} replacements, "
                f"{privacy['privacy_status']})"
            )

        except Exception as error:
            report["failed"].append({
                "type": kind,
                "error": type(error).__name__,
            })

            print(
                f"FAILED: {kind} "
                f"({type(error).__name__})"
            )

    report_path = (
        output_dir / "processing_report.json"
    )

    if report_path.exists():
        raise FileExistsError(
            "Processing report already exists."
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


def choose_run_directory(output_dir):
    """
    Preserve existing results.

    If the requested output directory already
    contains files, create a new sibling folder.
    """
    output_dir = Path(output_dir).resolve()

    if (
        not output_dir.exists()
        or not any(output_dir.iterdir())
    ):
        return output_dir

    while True:
        suffix = uuid.uuid4().hex[:10]

        candidate = output_dir.with_name(
            f"{output_dir.name}_{suffix}"
        )

        if not candidate.exists():
            return candidate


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

    parser.add_argument(
        "--freecad-cmd",
        default=None,
        help="Path to FreeCAD command-line executable",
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

    if not secret_key:
        raise SystemExit(
            "Private key file is empty."
        )

    output_dir = choose_run_directory(
        args.output
    )

    print("Output directory:", output_dir)

    process_folder(
        args.input,
        output_dir,
        secret_key,
        freecad_cmd=args.freecad_cmd,
    )


if __name__ == "__main__":
    main()
