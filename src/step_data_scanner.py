
import json
import re
from pathlib import Path

from src.detector import SensitiveInfoDetector


class STEPDataScanner:
    """Read-only inspection of simple STEP DATA entities."""

    ENTITY_PATTERN = re.compile(
        r"(?m)^\s*#(?P<id>\d+)\s*=\s*"
        r"(?P<type>[A-Za-z_][A-Za-z_0-9]*)\s*\(",
    )

    STRING_PATTERN = re.compile(
        r"'(?:''|[^'])*'"
    )

    INTERESTING_TYPES = {
        "PRODUCT",
        "PRODUCT_DEFINITION",
        "PRODUCT_DEFINITION_FORMATION",
        "DOCUMENT",
        "DOCUMENT_FILE",
        "PERSON",
        "ORGANIZATION",
        "PERSON_AND_ORGANIZATION",
        "APPROVAL_PERSON_ORGANIZATION",
    }

    def __init__(self):
        self.detector = SensitiveInfoDetector()

    def scan(self, input_path):
        source = Path(input_path)

        if not source.is_file():
            raise FileNotFoundError(source)

        content = source.read_text(encoding="latin-1")

        match = re.search(
            r"\bDATA\s*;(.*?)\bENDSEC\s*;",
            content,
            re.IGNORECASE | re.DOTALL,
        )

        if not match:
            raise ValueError("No STEP DATA section found.")

        data = match.group(1)
        entities = list(self.ENTITY_PATTERN.finditer(data))

        findings = []

        for index, entity in enumerate(entities):
            start = entity.start()
            end = (
                entities[index + 1].start()
                if index + 1 < len(entities)
                else len(data)
            )

            statement = data[start:end]
            entity_type = entity.group("type").upper()

            # Limit initial inspection to relevant entities.
            if entity_type not in self.INTERESTING_TYPES:
                continue

            strings = [
                item.group()[1:-1].replace("''", "'")
                for item in self.STRING_PATTERN.finditer(statement)
            ]

            if not strings:
                continue

            detection_types = set()

            for value in strings:
                for detection in self.detector.detect(value):
                    detection_types.add(detection.type)

            findings.append({
                "entity_id": entity.group("id"),
                "entity_type": entity_type,
                "string_count": len(strings),
                "detected_categories": sorted(detection_types),
                "requires_review": True,
            })

        return {
            "file_type": "STEP",
            "inspection_only": True,
            "candidate_entities": len(findings),
            "findings": findings,
            "limitations": (
                "Prototype scanner. Not a complete STEP parser; "
                "may miss nested, multiline, or escaped values."
            ),
        }


def main():
    root = Path(__file__).resolve().parent.parent
    source = root / "data/input/sample.step"
    output = root / "data/output/step_data_report.json"

    report = STEPDataScanner().scan(source)

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
