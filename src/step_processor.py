
from pathlib import Path
import re
import json


class STEPProcessor:
    """Read and inspect STEP engineering files safely."""

    def inspect(self, input_path):
        input_path = Path(input_path)

        if not input_path.is_file():
            raise FileNotFoundError(input_path)

        if input_path.suffix.lower() not in {".step", ".stp"}:
            raise ValueError("Expected a STEP or STP file.")

        content = input_path.read_text(
            encoding="latin-1"
        )

        if not content.lstrip().upper().startswith(
            "ISO-10303-21;"
        ):
            raise ValueError("Invalid STEP file header.")

        header_match = re.search(
            r"\bHEADER\s*;(.*?)\bENDSEC\s*;",
            content,
            re.IGNORECASE | re.DOTALL,
        )

        if header_match is None:
            raise ValueError("Missing STEP HEADER section.")

        header = header_match.group(1)

        data_match = re.search(
            r"\bDATA\s*;(.*?)\bENDSEC\s*;",
            content,
            re.IGNORECASE | re.DOTALL,
        )

        if data_match is None:
            raise ValueError("Missing STEP DATA section.")

        data = data_match.group(1)

        required = (
            "FILE_DESCRIPTION",
            "FILE_NAME",
            "FILE_SCHEMA",
        )

        for field in required:
            if not re.search(
                rf"\b{field}\s*\(",
                header,
                re.IGNORECASE,
            ):
                raise ValueError(
                    f"Missing required field: {field}"
                )

        if not re.search(
            r"\bEND-ISO-10303-21\s*;",
            content,
            re.IGNORECASE,
        ):
            raise ValueError("Missing STEP end marker.")

        entity_ids = re.findall(
            r"(?m)^\s*#(\d+)\s*=",
            data,
        )

        report = {
            "filename": input_path.name,
            "file_size_bytes": input_path.stat().st_size,
            "header_present": True,
            "data_present": True,
            "entity_count": len(entity_ids),
            "unique_entity_ids": len(set(entity_ids)),
            "duplicate_entity_ids": (
                len(entity_ids) != len(set(entity_ids))
            ),
            "header_fields": list(required),
            "inspection_only": True,
        }

        return report


def main():
    root = Path(__file__).resolve().parent.parent
    source = root / "data/input/sample.step"
    report_path = root / "data/output/step_report.json"

    processor = STEPProcessor()
    report = processor.inspect(source)

    report_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    report_path.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print("STEP inspection completed.")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
