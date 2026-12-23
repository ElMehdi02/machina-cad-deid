
from pathlib import Path
import fitz

from src.pseudonymizer import Pseudonymizer


class PDFProcessor:
    def __init__(self, secret_key: str):
        self.anonymizer = Pseudonymizer(secret_key)

    def process(self, input_path, output_path):
        input_path = Path(input_path)
        output_path = Path(output_path)

        if not input_path.is_file():
            raise FileNotFoundError(input_path)

        if input_path.resolve() == output_path.resolve():
            raise ValueError("Output must differ from input.")

        output_path.parent.mkdir(
            parents=True, exist_ok=True
        )

        total_replacements = 0

        with fitz.open(input_path) as doc:
            if doc.needs_pass:
                raise ValueError("Encrypted PDF is unsupported.")

            # Embedded files need separate processing.
            if doc.embfile_count() > 0:
                raise ValueError(
                    "PDF contains embedded files. "
                    "Additional processing is required."
                )

            for page in doc:
                text = page.get_text("text")
                detections = self.anonymizer.detector.detect(
                    text
                )

                replacements = []
                seen_rects = set()

                for detection in detections:
                    rectangles = page.search_for(
                        detection.value
                    )

                    for rect in rectangles:
                        key = tuple(round(x, 2) for x in rect)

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
                            rect, fill=(1, 1, 1)
                        )

                        replacements.append(
                            (rect, replacement)
                        )

                if replacements:
                    # Remove the underlying PDF content.
                    page.apply_redactions()

                    for rect, replacement in replacements:
                        # Prototype: insert replacement nearby.
                        # Long identifiers may need a larger area.
                        page.insert_text(
                            rect.bl,
                            replacement,
                            fontsize=6,
                            color=(0, 0, 0),
                        )

                    total_replacements += len(
                        replacements
                    )

            # Clear common document metadata.
            doc.set_metadata({})

            # Remove document-level XML metadata.
            doc.del_xml_metadata()

            doc.save(
                output_path,
                garbage=4,
                deflate=True,
                clean=True,
            )

        # Verify that detected original values are gone
        # from ordinary extractable page text.
        with fitz.open(output_path) as cleaned:
            cleaned_text = "\n".join(
                page.get_text("text")
                for page in cleaned
            )

        for detection in self.anonymizer.detector.detect(
            self._extract_text(input_path)
        ):
            if detection.value in cleaned_text:
                raise RuntimeError(
                    "Detected original identifier remains "
                    "in output: "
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

    input_path = root / "data/input/sample.pdf"
    output_path = root / "data/output/sample_clean.pdf"
    key_path = root / "data/private/key.txt"

    if not input_path.exists():
        raise SystemExit(
            "Missing sample PDF: data/input/sample.pdf"
        )

    secret_key = key_path.read_text(
        encoding="utf-8"
    ).strip()

    processor = PDFProcessor(secret_key)
    count = processor.process(
        input_path, output_path
    )

    print("PDF processing completed.")
    print(f"Replacements: {count}")
    print(f"Output: {output_path}")


if __name__ == "__main__":
    main()
