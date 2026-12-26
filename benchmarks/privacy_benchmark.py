
import hashlib
import json
import platform
import re
import sys
import time

from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

import ezdxf
import fitz
import pytesseract

from PIL import Image, ImageDraw, ImageFont
from PIL.PngImagePlugin import PngInfo

from src.main import process_folder
from src.pseudonymizer import Pseudonymizer


BENCHMARK_VERSION = "1.0"

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "benchmarks" / "results"

TEST_KEY = "machina-synthetic-benchmark-key-v1"

IDENTIFIERS = {
    "EMAIL": "engineer@example.org",
    "PHONE": "412-555-0186",
    "PROJECT_ID": "PROJ-ORION-2028",
    "ACCOUNT": "ACCT-987654321",
    "WEBSITE": "https://example.org/private",
}

ENGINEERING_TEXT = [
    "Material: Aluminum 6061",
    "Thickness: 15 mm",
    "Dimension: 120 mm",
    "Tolerance: 0.05 mm",
    "Mass: 25 kg",
]

METADATA_MARKER = "CONFIDENTIAL_METADATA_TEST_2028"

LABELS = {
    "EMAIL": "Email",
    "PHONE": "Phone",
    "PROJECT_ID": "Project",
    "ACCOUNT": "Account",
    "WEBSITE": "Website",
}


def sha256_file(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def normalize(text):
    return " ".join(
        str(text).casefold().split()
    )


def contains(text, value):
    return normalize(value) in normalize(text)


def percentage(numerator, denominator):
    if denominator == 0:
        return None

    return round(
        100 * numerator / denominator,
        4,
    )


def document_lines():
    sensitive = [
        f"{LABELS[category]}: {value}"
        for category, value in IDENTIFIERS.items()
    ]

    return (
        ["ENGINEERING SPECIFICATION"]
        + sensitive
        + ENGINEERING_TEXT
    )


def create_pdf(path):
    with fitz.open() as doc:
        page = doc.new_page(
            width=1000,
            height=800,
        )

        for index, line in enumerate(
            document_lines()
        ):
            page.insert_text(
                (60, 60 + index * 45),
                line,
                fontsize=18,
            )

        doc.set_metadata({
            "title": METADATA_MARKER,
            "author": METADATA_MARKER,
            "subject": METADATA_MARKER,
            "keywords": METADATA_MARKER,
        })

        doc.save(path)


def create_dxf(path):
    doc = ezdxf.new("R2010")
    model = doc.modelspace()

    for index, line in enumerate(
        document_lines()
    ):
        model.add_text(
            line,
            dxfattribs={
                "height": 2.5,
                "insert": (0, index * -8),
            },
        )

    model.add_line(
        (0, 0),
        (120, 0),
    )

    model.add_circle(
        (60, 40),
        radius=15,
    )

    doc.header["$LASTSAVEDBY"] = (
        METADATA_MARKER
    )

    doc.header["$PROJECTNAME"] = (
        METADATA_MARKER
    )

    doc.saveas(path)


def load_font(size):
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "DejaVuSans.ttf",
        "Arial.ttf",
    ]

    for candidate in candidates:
        try:
            return ImageFont.truetype(
                candidate,
                size,
            )
        except OSError:
            continue

    raise RuntimeError(
        "No suitable benchmark font found."
    )


def create_png(path):
    image = Image.new(
        "RGB",
        (1800, 1300),
        "white",
    )

    draw = ImageDraw.Draw(image)
    font = load_font(36)

    for index, line in enumerate(
        document_lines()
    ):
        draw.text(
            (80, 70 + index * 100),
            line,
            fill="black",
            font=font,
        )

    metadata = PngInfo()

    metadata.add_text(
        "Author",
        METADATA_MARKER,
    )

    metadata.add_text(
        "Description",
        METADATA_MARKER,
    )

    image.save(
        path,
        pnginfo=metadata,
    )


def create_zip(path, members):
    with ZipFile(path, "w") as archive:
        archive.comment = (
            METADATA_MARKER.encode()
        )

        for source in members:
            info = ZipInfo(
                f"{METADATA_MARKER}_{source.name}"
            )

            info.comment = (
                METADATA_MARKER.encode()
            )

            archive.writestr(
                info,
                source.read_bytes(),
            )


def build_dataset(input_dir):
    input_dir.mkdir(
        parents=True,
        exist_ok=False,
    )

    pdf = input_dir / "engineering.pdf"
    dxf = input_dir / "engineering.dxf"
    png = input_dir / "engineering.png"
    archive = input_dir / "engineering.zip"

    create_pdf(pdf)
    create_dxf(dxf)
    create_png(png)

    create_zip(
        archive,
        [pdf, dxf, png],
    )

    return {
        ".pdf": pdf,
        ".dxf": dxf,
        ".png": png,
        ".zip": archive,
    }


def inspect_pdf(path):
    with fitz.open(path) as doc:
        text = "\n".join(
            page.get_text()
            for page in doc
        )

        metadata = json.dumps(
            doc.metadata or {}
        )

    return {
        "text": text,
        "metadata": metadata,
    }


def inspect_dxf(path):
    doc = ezdxf.readfile(path)

    values = []

    for entity in doc.modelspace():
        if entity.dxftype() in {
            "TEXT",
            "ATTRIB",
            "ATTDEF",
        }:
            values.append(
                entity.dxf.text
            )

        elif entity.dxftype() == "MTEXT":
            values.append(
                entity.plain_text()
            )

    metadata = "\n".join(
        str(doc.header.get(field, ""))
        for field in [
            "$LASTSAVEDBY",
            "$PROJECTNAME",
        ]
    )

    return {
        "text": "\n".join(values),
        "metadata": metadata,
    }


def inspect_png(path):
    with Image.open(path) as image:
        text = pytesseract.image_to_string(
            image,
            config="--psm 6",
        )

        metadata = repr(image.info)

        metadata += repr(
            dict(image.getexif())
        )

    return {
        "text": text,
        "metadata": metadata,
    }


INSPECTORS = {
    ".pdf": inspect_pdf,
    ".dxf": inspect_dxf,
    ".png": inspect_png,
}


def inspect_zip(path):
    documents = []

    with ZipFile(path, "r") as archive:
        metadata = [
            archive.comment.decode(
                errors="replace"
            )
        ]

        with TemporaryDirectory() as temporary:
            for index, member in enumerate(
                archive.infolist()
            ):
                if member.is_dir():
                    continue

                extension = Path(
                    member.filename
                ).suffix.lower()

                if extension not in INSPECTORS:
                    raise ValueError(
                        "Unexpected benchmark ZIP member."
                    )

                metadata.append(
                    member.filename
                )

                metadata.append(
                    member.comment.decode(
                        errors="replace"
                    )
                )

                destination = (
                    Path(temporary)
                    / f"member_{index}{extension}"
                )

                destination.write_bytes(
                    archive.read(member)
                )

                content = INSPECTORS[
                    extension
                ](destination)

                documents.append({
                    "format": extension,
                    **content,
                })

    return {
        "documents": documents,
        "metadata": "\n".join(metadata),
    }


def inspect_file(path):
    extension = path.suffix.lower()

    if extension == ".zip":
        return inspect_zip(path)

    return {
        "documents": [{
            "format": extension,
            **INSPECTORS[extension](path),
        }],
        "metadata": "",
    }


def expected_pseudonyms():
    anonymizer = Pseudonymizer(TEST_KEY)

    return {
        category: anonymizer.replace_identifier(
            category,
            original,
        )
        for category, original
        in IDENTIFIERS.items()
    }


def evaluate_document(before, after):
    original_text = before["text"]
    cleaned_text = after["text"]

    original_metadata = before["metadata"]
    cleaned_metadata = after["metadata"]

    expected = expected_pseudonyms()

    identifier_results = []

    for category, original in IDENTIFIERS.items():
        observed_before = contains(
            original_text,
            original,
        )

        observed_after = contains(
            cleaned_text,
            original,
        )

        pseudonym_found = contains(
            cleaned_text,
            expected[category],
        )

        identifier_results.append({
            "category": category,
            "observable_before": observed_before,
            "observable_after": observed_after,
            "removal_verified": (
                observed_before
                and not observed_after
            ),
            "expected_pseudonym_found": (
                pseudonym_found
            ),
        })

    engineering_results = []

    for index, value in enumerate(
        ENGINEERING_TEXT
    ):
        engineering_results.append({
            "item_id": index + 1,
            "observable_before": contains(
                original_text,
                value,
            ),
            "preserved": contains(
                cleaned_text,
                value,
            ),
        })

    return {
        "format": before["format"],
        "identifiers": identifier_results,
        "engineering": engineering_results,
        "metadata_marker_before": contains(
            original_metadata,
            METADATA_MARKER,
        ),
        "metadata_marker_after": contains(
            cleaned_metadata,
            METADATA_MARKER,
        ),
    }


def evaluate_file(source, destination):
    before = inspect_file(source)
    after = inspect_file(destination)

    before_documents = sorted(
        before["documents"],
        key=lambda item: item["format"],
    )

    after_documents = sorted(
        after["documents"],
        key=lambda item: item["format"],
    )

    if [
        item["format"]
        for item in before_documents
    ] != [
        item["format"]
        for item in after_documents
    ]:
        raise RuntimeError(
            "Output document structure differs."
        )

    documents = [
        evaluate_document(original, cleaned)
        for original, cleaned in zip(
            before_documents,
            after_documents,
        )
    ]

    return {
        "format": source.suffix.lower(),
        "documents": documents,
        "container_metadata_before": contains(
            before["metadata"],
            METADATA_MARKER,
        ),
        "container_metadata_after": contains(
            after["metadata"],
            METADATA_MARKER,
        ),
    }


def summarize(results):
    documents = [
        document
        for result in results
        for document in result["documents"]
    ]

    identifiers = [
        item
        for document in documents
        for item in document["identifiers"]
    ]

    engineering = [
        item
        for document in documents
        for item in document["engineering"]
    ]

    observed = [
        item
        for item in identifiers
        if item["observable_before"]
    ]

    removed = sum(
        item["removal_verified"]
        for item in observed
    )

    residual = sum(
        item["observable_after"]
        for item in identifiers
    )

    engineering_observed = [
        item
        for item in engineering
        if item["observable_before"]
    ]

    preserved = sum(
        item["preserved"]
        for item in engineering_observed
    )

    metadata_checks = [
        (
            document["metadata_marker_before"],
            document["metadata_marker_after"],
        )
        for document in documents
    ]

    metadata_checks += [
        (
            result["container_metadata_before"],
            result["container_metadata_after"],
        )
        for result in results
        if result["format"] == ".zip"
    ]

    observable_metadata = [
        (before, after)
        for before, after in metadata_checks
        if before
    ]

    metadata_removed = sum(
        not after
        for before, after in observable_metadata
    )

    text_identifiers = [
        item
        for document in documents
        if document["format"] != ".png"
        for item in document["identifiers"]
        if item["observable_before"]
    ]

    pseudonyms_found = sum(
        item["expected_pseudonym_found"]
        for item in text_identifiers
    )

    return {
        "evaluated_documents": len(documents),

        "identifier_removal": {
            "planted": len(identifiers),
            "observable_before": len(observed),
            "not_observable_before": (
                len(identifiers) - len(observed)
            ),
            "verified_removed": removed,
            "residual_observed": residual,
            "removal_rate_percent": percentage(
                removed,
                len(observed),
            ),
        },

        "engineering_preservation": {
            "planted": len(engineering),
            "observable_before": len(
                engineering_observed
            ),
            "preserved": preserved,
            "preservation_rate_percent": percentage(
                preserved,
                len(engineering_observed),
            ),
        },

        "metadata_removal": {
            "observable_checks": len(
                observable_metadata
            ),
            "successful_checks": metadata_removed,
            "removal_rate_percent": percentage(
                metadata_removed,
                len(observable_metadata),
            ),
        },

        "text_pseudonym_consistency": {
            "eligible_identifiers": len(
                text_identifiers
            ),
            "expected_pseudonyms_found": (
                pseudonyms_found
            ),
            "consistency_rate_percent": percentage(
                pseudonyms_found,
                len(text_identifiers),
            ),
        },
    }


def run_benchmark():
    start = time.perf_counter()

    with TemporaryDirectory(
        prefix="machina_privacy_benchmark_"
    ) as temporary:
        workspace = Path(temporary)

        input_dir = workspace / "input"
        output_dir = workspace / "output"

        sources = build_dataset(input_dir)

        original_hashes = {
            extension: sha256_file(path)
            for extension, path
            in sources.items()
        }

        processing_start = time.perf_counter()

        process_folder(
            input_dir,
            output_dir,
            TEST_KEY,
        )

        processing_seconds = (
            time.perf_counter()
            - processing_start
        )

        results = []
        failures = []

        for extension, source in sources.items():
            candidates = list(
                output_dir.rglob(
                    f"*{extension}"
                )
            )

            if len(candidates) != 1:
                failures.append({
                    "format": extension,
                    "reason": (
                        "Missing or ambiguous output."
                    ),
                })

                continue

            try:
                result = evaluate_file(
                    source,
                    candidates[0],
                )

                results.append(result)

            except Exception as error:
                failures.append({
                    "format": extension,
                    "error_type": type(error).__name__,
                })

        integrity = {
            extension: (
                sha256_file(path)
                == original_hashes[extension]
            )
            for extension, path
            in sources.items()
        }

        summary = summarize(results)

        report = {
            "benchmark": (
                "File-Level Privacy Effectiveness"
            ),

            "benchmark_version": BENCHMARK_VERSION,

            "timestamp_utc": datetime.now(
                timezone.utc
            ).isoformat(),

            "environment": {
                "python": sys.version.split()[0],
                "platform": platform.platform(),
                "machine": platform.machine(),
            },

            "dataset": {
                "type": "synthetic",
                "input_files": len(sources),
                "expected_documents": 6,
                "expected_identifier_occurrences": 30,
                "expected_engineering_occurrences": 30,
            },

            "processing": {
                "successful_evaluations": len(
                    results
                ),
                "failed_evaluations": len(
                    failures
                ),
                "processing_seconds": round(
                    processing_seconds,
                    6,
                ),
                "failures": failures,
            },

            "summary": summary,

            "source_integrity": {
                "files_checked": len(integrity),
                "unchanged_files": sum(
                    integrity.values()
                ),
                "integrity_rate_percent": percentage(
                    sum(integrity.values()),
                    len(integrity),
                ),
                "per_format": integrity,
            },

            "per_file": results,

            "limitations": [
                "Synthetic controlled dataset.",
                "ZIP members repeat standalone documents.",
                "OCR may miss or misread identifiers.",
                "Only observable source identifiers "
                "are included in removal rates.",
                "Missing outputs are reported separately.",
                "Exact text checks do not establish "
                "complete de-identification.",
                "Metadata checks cover planted markers.",
                "Image masking is not pseudonymization.",
                "CAD geometry is evaluated separately.",
                "Manual privacy review remains required.",
            ],
        }

        report["total_benchmark_seconds"] = round(
            time.perf_counter() - start,
            6,
        )

    RESULTS_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    timestamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%dT%H%M%S%fZ")

    destination = (
        RESULTS_DIR
        / f"privacy_results_{timestamp}.json"
    )

    with destination.open(
        "x",
        encoding="utf-8",
    ) as file:
        json.dump(
            report,
            file,
            indent=2,
        )

    return report, destination


def print_report(report, destination):
    summary = report["summary"]
    processing = report["processing"]

    print("\nMACHINA CAD DE-ID")
    print("PRIVACY EFFECTIVENESS BENCHMARK")
    print("=" * 65)

    print(
        "Benchmark version:",
        report["benchmark_version"],
    )

    print(
        "Input files:",
        report["dataset"]["input_files"],
    )

    print(
        "Successful evaluations:",
        processing["successful_evaluations"],
    )

    print(
        "Failed evaluations:",
        processing["failed_evaluations"],
    )

    print("\nIDENTIFIER REMOVAL")
    print("-" * 65)

    for key, value in summary[
        "identifier_removal"
    ].items():
        print(f"{key}: {value}")

    print("\nENGINEERING TEXT PRESERVATION")
    print("-" * 65)

    for key, value in summary[
        "engineering_preservation"
    ].items():
        print(f"{key}: {value}")

    print("\nMETADATA REMOVAL")
    print("-" * 65)

    for key, value in summary[
        "metadata_removal"
    ].items():
        print(f"{key}: {value}")

    print("\nPSEUDONYM CONSISTENCY")
    print("-" * 65)

    for key, value in summary[
        "text_pseudonym_consistency"
    ].items():
        print(f"{key}: {value}")

    print("\nORIGINAL FILE INTEGRITY")
    print("-" * 65)

    print(
        "Integrity rate:",
        report["source_integrity"][
            "integrity_rate_percent"
        ],
        "%",
    )

    print("\nPERFORMANCE")
    print("-" * 65)

    print(
        "Processing time:",
        processing["processing_seconds"],
        "seconds",
    )

    print(
        "Total benchmark time:",
        report["total_benchmark_seconds"],
        "seconds",
    )

    if processing["failures"]:
        print("\nFAILURES")

        for failure in processing["failures"]:
            print(failure)

    print("\nResults saved to:")
    print(destination)


if __name__ == "__main__":
    report, destination = run_benchmark()

    print_report(
        report,
        destination,
    )
