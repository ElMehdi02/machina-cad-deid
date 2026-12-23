
import argparse
import json
from pathlib import Path

from src.pdf_processor import PDFProcessor
from src.image_processor import ImageProcessor
from src.cad_processor import CADProcessor
from src.archive_processor import ArchiveProcessor


PROCESSORS = {
    ".pdf": "pdf",
    ".dxf": "cad",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".zip": "archive",
}


def process_folder(input_dir, output_dir, secret_key):
    input_dir = Path(input_dir).resolve()
    output_dir = Path(output_dir).resolve()

    if not input_dir.is_dir():
        raise ValueError(f"Input directory not found: {input_dir}")

    if input_dir == output_dir or input_dir in output_dir.parents:
        raise ValueError("Output cannot be inside the input directory.")

    processors = {
        "pdf": PDFProcessor(secret_key),
        "cad": CADProcessor(secret_key),
        "image": ImageProcessor(secret_key),
        "archive": ArchiveProcessor(secret_key),
    }

    report = {
        "processed": [],
        "unsupported": [],
        "failed": [],
    }

    output_dir.mkdir(parents=True, exist_ok=True)

    for source in sorted(input_dir.rglob("*")):
        if not source.is_file() or source.is_symlink():
            continue

        relative = source.relative_to(input_dir)
        destination = output_dir / relative
        extension = source.suffix.lower()

        kind = PROCESSORS.get(extension)

        if kind is None:
            report["unsupported"].append(str(relative))
            print(f"UNSUPPORTED: {relative}")
            continue

        try:
            count = processors[kind].process(
                source, destination
            )

            report["processed"].append(
                {
                    "file": str(relative),
                    "type": kind,
                    "replacements": count,
                }
            )

            print(f"PROCESSED: {relative} ({count} replacements)")

        except Exception as error:
            report["failed"].append(
                {
                    "file": str(relative),
                    "error": type(error).__name__,
                }
            )
            print(f"FAILED: {relative} ({type(error).__name__})")

    report_path = output_dir / "processing_report.json"
    report_path.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print("\nPROCESSING SUMMARY")
    print(f"Processed: {len(report['processed'])}")
    print(f"Unsupported: {len(report['unsupported'])}")
    print(f"Failed: {len(report['failed'])}")
    print(f"Report: {report_path}")

    return report


def main():
    parser = argparse.ArgumentParser(
        description="Machina CAD De-ID processing pipeline"
    )
    parser.add_argument(
        "--input", default="data/input"
    )
    parser.add_argument(
        "--output", default="data/output/full_run"
    )
    parser.add_argument(
        "--key-file", default="data/private/key.txt"
    )

    args = parser.parse_args()

    key_file = Path(args.key_file)
    if not key_file.is_file():
        raise SystemExit("Missing private key file.")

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
