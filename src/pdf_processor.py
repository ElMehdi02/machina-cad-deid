
from pathlib import Path

import fitz

from src.pseudonymizer import Pseudonymizer


class PDFProcessor:
    """
    PDF text de-identification processor.

    Redacts detected text identifiers, removes
    annotations and common metadata, and rejects
    unsupported embedded files and form fields.
    """

    def __init__(self, secret_key: str):
        self.anonymizer = Pseudonymizer(secret_key)

    def process(self, input_path, output_path):
        input_path = Path(input_path)
        output_path = Path(output_path)

        if not input_path.is_file():
            raise FileNotFoundError(input_path)

        if input_path.resolve() == output_path.resolve():
            raise ValueError(
                "Output must differ from input."
            )

        total_replacements = 0

        with fitz.open(input_path) as doc:
            if doc.needs_pass:
                raise ValueError(
                    "Encrypted PDF is unsupported."
                )

            if doc.embfile_count() > 0:
                raise ValueError(
                    "PDF contains embedded files. "
                    "Additional processing is required."
                )

            # Reject interactive forms rather than
            # publishing unexamined field values.
            for page in doc:
                if page.first_widget is not None:
                    raise ValueError(
                        "PDF form fields require "
                        "additional processing."
                    )

            for page in doc:
                # Remove existing annotations.
                # Annotation content may contain
                # names, emails, comments, and dates.
                annotations = list(
                    page.annots() or []
                )

                for annotation in annotations:
                    page.delete_annot(annotation)

                # Process ordinary page text.
                text = page.get_text("text")

                detections = (
                    self.anonymizer.detector.detect(
                        text
                    )
                )

                replacements = []
                seen_rects = set()

                for detection in detections:
                    rectangles = page.search_for(
                        detection.value
                    )

                    for rect in rectangles:
                        key = tuple(
                            round(value, 2)
                            for value in rect
                        )

                        if key in seen_rects:
                            continue

                        seen_rects.add(key)

                        replacement = (
                            self.anonymizer.replace_identifier(
                                detection.type,
                                detection.value,
                            )
                        )

                        page.add_redact_annot(
                            rect,
                            fill=(1, 1, 1),
                        )

                        replacements.append(
                            (rect, replacement)
                        )

                if replacements:
                    # Apply redactions to remove
                    # underlying matching content.
                    page.apply_redactions()

                    # Insert pseudonymous labels.
                    for rect, replacement in replacements:
                        page.insert_text(
                            rect.bl,
                            replacement,
                            fontsize=6,
                            color=(0, 0, 0),
                        )

                    total_replacements += len(
                        replacements
                    )

            # Clear common PDF metadata.
            doc.set_metadata({})

            # Remove document-level XML metadata.
            doc.del_xml_metadata()

            output_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            doc.save(
                output_path,
                garbage=4,
                deflate=True,
                clean=True,
            )

        # Verify the saved PDF.
        with fitz.open(output_path) as cleaned:
            cleaned_text = "\n".join(
                page.get_text("text")
                for page in cleaned
            )

            if cleaned.embfile_count() > 0:
                raise RuntimeError(
                    "Embedded files remain in output."
                )

            if cleaned.get_xml_metadata():
                raise RuntimeError(
                    "XML metadata remains in output."
                )

            for page in cleaned:
                if page.first_widget is not None:
                    raise RuntimeError(
                        "Form fields remain in output."
                    )

                if page.first_annot is not None:
                    raise RuntimeError(
                        "Annotations remain in output."
                    )

        original_text = self._extract_text(
            input_path
        )

        detections = (
            self.anonymizer.detector.detect(
                original_text
            )
        )

        for detection in detections:
            if detection.value in cleaned_text:
                raise RuntimeError(
                    "Detected original identifier "
                    "remains in PDF output: "
                    + detection.type
                )

        return total_replacements

    @staticmethod
    def _extract_text(path):
        with fitz.open(path) as doc:
            return "\n".join(
                page.get_text("text")
                for page in doc
            )


def main():
    root = Path(__file__).resolve().parent.parent

    input_path = (
        root / "data/input/sample.pdf"
    )

    output_path = (
        root / "data/output/sample_clean.pdf"
    )

    key_path = (
        root / "data/private/key.txt"
    )

    if not input_path.is_file():
        raise SystemExit(
            "Missing sample PDF."
        )

    secret_key = key_path.read_text(
        encoding="utf-8"
    ).strip()

    processor = PDFProcessor(secret_key)

    count = processor.process(
        input_path,
        output_path,
    )

    print("PDF processing completed.")
    print("Replacements:", count)
    print("Output:", output_path)


if __name__ == "__main__":
    main()
