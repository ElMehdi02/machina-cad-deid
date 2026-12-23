import re
from dataclasses import dataclass, asdict


@dataclass
class Detection:
    type: str
    value: str
    start: int
    end: int

    def to_dict(self):
        return asdict(self)


class SensitiveInfoDetector:
    def __init__(self):
        self.patterns = {
            "EMAIL": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
            "PHONE": re.compile(
                r"(?<!\w)(?:\+1[\s.-]?)?" r"\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\w)"
            ),
            "WEBSITE": re.compile(r"\b(?:https?://|www\.)[^\s,;<>]+", re.IGNORECASE),
            "PROJECT_ID": re.compile(
                r"\b(?:PROJECT|PROJ|PRJ)[-_ ]+"
                r"(?=[A-Z0-9_-]*\d)[A-Z0-9]+(?:[-_][A-Z0-9]+)*\b",
                re.IGNORECASE,
            ),
            "ACCOUNT": re.compile(
                r"\b(?:ACCOUNT|ACCT)[\s:#-]*\d{5,16}\b", re.IGNORECASE
            ),
        }

    def detect(self, text):
        results = []

        for category, pattern in self.patterns.items():
            for match in pattern.finditer(text):
                results.append(
                    Detection(
                        type=category,
                        value=match.group(),
                        start=match.start(),
                        end=match.end(),
                    )
                )

        # Avoid overlapping detections.
        priority = {
            "EMAIL": 0,
            "WEBSITE": 1,
            "ACCOUNT": 2,
            "PROJECT_ID": 3,
            "PHONE": 4,
        }

        results.sort(
            key=lambda item: (
                item.start,
                priority.get(item.type, 99),
                -(item.end - item.start),
            )
        )

        filtered = []
        last_end = -1

        for item in results:
            if item.start >= last_end:
                filtered.append(item)
                last_end = item.end

        return filtered


if __name__ == "__main__":
    detector = SensitiveInfoDetector()

    sample = """
    Engineer: John Smith
    Company: ABC Manufacturing
    Email: john.smith@example.com
    Phone: 412-555-0198
    Website: https://www.example.com
    Project: PROJ-FALCON-2026
    Account: ACCT-12345678
    Material: Aluminum 6061
    Dimension: 120 mm
    """

    detections = detector.detect(sample)

    print("\nMACHINA CAD DE-ID — SENSITIVE INFORMATION DETECTOR")
    print("-" * 55)

    for detection in detections:
        print(f"{detection.type}: {detection.value}")

    print(f"\nTotal detections: {len(detections)}")
