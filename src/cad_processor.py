
from pathlib import Path

import ezdxf

from src.pseudonymizer import Pseudonymizer


class CADProcessor:
    """Prototype DXF text de-identification processor."""

    def __init__(self, secret_key: str):
        self.anonymizer = Pseudonymizer(secret_key)

    def _anonymize_value(self, value: str):
        detections = self.anonymizer.detector.detect(value)

        if not detections:
            return value, 0

        cleaned = self.anonymizer.anonymize_text(value)
        return cleaned, len(detections)

    def process(self, input_path, output_path):
        input_path = Path(input_path)
        output_path = Path(output_path)

        if not input_path.is_file():
            raise FileNotFoundError(input_path)

        if input_path.suffix.lower() != ".dxf":
            raise ValueError("Only DXF files are supported.")

        if input_path.resolve() == output_path.resolve():
            raise ValueError("Output must differ from input.")

        output_path.parent.mkdir(
            parents=True, exist_ok=True
        )

        doc = ezdxf.readfile(input_path)

        replacements = 0

        for layout in doc.layouts:
            for entity in layout:
                entity_type = entity.dxftype()

                if entity_type == "TEXT":
                    original = entity.dxf.text
                    cleaned, count = self._anonymize_value(
                        original
                    )

                    if count:
                        entity.dxf.text = cleaned
                        replacements += count

                elif entity_type == "MTEXT":
                    original = entity.text

                    # Formatted MTEXT needs a separate parser.
                    # Skip it rather than destroy CAD formatting.
                    if "\\" in original or "{" in original:
                        continue

                    cleaned, count = self._anonymize_value(
                        original
                    )

                    if count:
                        entity.text = cleaned
                        replacements += count

                elif entity_type == "INSERT":
                    for attrib in entity.attribs:
                        original = attrib.dxf.text

                        cleaned, count = self._anonymize_value(
                            original
                        )

                        if count:
                            attrib.dxf.text = cleaned
                            replacements += count

        # No manual changes to geometry or dimensions.
        doc.saveas(output_path)
        # Reopen the saved DXF and validate it.
        cleaned_doc = ezdxf.readfile(output_path)
        auditor = cleaned_doc.audit()

        if auditor.has_errors:
         raise RuntimeError(
        "DXF validation reported errors."
               )
       

        return replacements


def main():
    root = Path(__file__).resolve().parent.parent

    source = root / "data/input/sample.dxf"
    destination = root / "data/output/sample_clean.dxf"
    key_path = root / "data/private/key.txt"

    if not source.is_file():
        raise SystemExit(
            "Missing sample DXF: data/input/sample.dxf"
        )

    secret_key = key_path.read_text(
        encoding="utf-8"
    ).strip()

    processor = CADProcessor(secret_key)

    count = processor.process(
        source,
        destination,
    )

    print("CAD processing completed.")
    print(f"Replacements: {count}")
    print(f"Output: {destination}")


if __name__ == "__main__":
    main()
