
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
    """Context-aware sensitive information detector."""

    VERSION = "2.0"

    ENGINEERING_CONTEXT = re.compile(
        r"\b(?:"
        r"part\s*(?:number|no\.?|id)|"
        r"engineering\s+serial|"
        r"serial\s*(?:number|no\.?|id)?|"
        r"numeric\s+property|"
        r"material\s+code|"
        r"component\s*(?:number|id)|"
        r"drawing\s*(?:number|id)|"
        r"dimension|"
        r"coordinate|"
        r"measurement|"
        r"revision"
        r")\s*[:=#]?\s*[+-]?\s*$",
        re.IGNORECASE,
    )

    PHONE_CONTEXT = re.compile(
        r"\b(?:phone|telephone|mobile|fax|tel|cell)"
        r"\s*(?:number|no\.?)?\s*[:=#]?\s*$",
        re.IGNORECASE,
    )

    INTERNATIONAL_PHONE = re.compile(
        r"(?<![\w+])"
        r"\+[1-9][0-9]{0,2}"
        r"(?:[ .-]?[0-9]){7,14}"
        r"(?!\w)"
    )

    def __init__(self):
        self.patterns = {
            "EMAIL": re.compile(
                r"\b[A-Za-z0-9._%+-]+@"
                r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
            ),

            "PHONE": re.compile(
                r"(?<!\w)"
                r"(?:\+?1[ .-]?)?"
                r"\(?[0-9]{3}\)?[ .-]?"
                r"[0-9]{3}[ .-]?"
                r"[0-9]{4}(?!\w)"
            ),

            "WEBSITE": re.compile(
                r"\b(?:https?://|www\.)"
                r"""[^\s,;<>"']+""",
                re.IGNORECASE,
            ),

            "PROJECT_ID": re.compile(
                r"\b(?:PROJECT|PROJ|PRJ)"
                r"(?:[-_]+[A-Z0-9]+"
                r"(?:[-_][A-Z0-9]+)*"
                r"|[ ]+(?=[A-Z0-9_-]*\d)"
                r"[A-Z0-9]+"
                r"(?:[-_][A-Z0-9]+)*)\b",
                re.IGNORECASE,
            ),

            "ACCOUNT": re.compile(
                r"\b(?:ACCOUNT|ACCT)"
                r"[\s:#-]*"
                r"(?=[A-Z0-9]{0,19}[0-9])"
                r"[A-Z0-9]{5,20}\b",
                re.IGNORECASE,
            ),
        }

    @staticmethod
    def _trim_website(value):
        value = value.rstrip(".,;:!?")

        pairs = {
            ")": "(",
            "]": "[",
            "}": "{",
        }

        while value:
            last = value[-1]

            if last not in pairs:
                break

            opening = pairs[last]

            if value.count(last) > value.count(opening):
                value = value[:-1]
                value = value.rstrip(".,;:!?")
            else:
                break

        return value

    def _is_engineering_number(self, text, start):
        prefix = text[max(0, start - 100):start]

        # Explicit phone labels take priority.
        if self.PHONE_CONTEXT.search(prefix):
            return False

        return bool(
            self.ENGINEERING_CONTEXT.search(prefix)
        )

    @staticmethod
    def _valid_international_phone(value):
        digits = re.sub(r"\D", "", value)

        return 8 <= len(digits) <= 15

    def detect(self, text):
        results = []

        # International phone candidates.
        for match in self.INTERNATIONAL_PHONE.finditer(text):
            value = match.group()

            if not self._valid_international_phone(value):
                continue

            if self._is_engineering_number(
                text,
                match.start(),
            ):
                continue

            results.append(
                Detection(
                    type="PHONE",
                    value=value,
                    start=match.start(),
                    end=match.end(),
                )
            )

        # Standard identifier patterns.
        for category, pattern in self.patterns.items():
            for match in pattern.finditer(text):
                value = match.group()
                start = match.start()
                end = match.end()

                if category == "PHONE":
                    if self._is_engineering_number(
                        text,
                        start,
                    ):
                        continue

                elif category == "WEBSITE":
                    value = self._trim_website(value)

                    if not value:
                        continue

                    end = start + len(value)

                results.append(
                    Detection(
                        type=category,
                        value=value,
                        start=start,
                        end=end,
                    )
                )

        # Resolve overlapping detections.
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
    Email: john.smith@example.com
    Phone: 412-555-0198
    International phone: +44 20 7946 0958
    International phone: +33 1 99 00 12 34
    Website: https://example.com.
    Documentation (https://example.org/manual).
    Project: PROJECT-FALCON
    Account: ACCOUNT-AB123456
    Part number: 1234567890
    Numeric property: -1234567890
    Engineering serial: 9876543210
    Material: Aluminum 6061
    Dimension: 120 mm
    """

    detections = detector.detect(sample)

    print("\nMACHINA CAD DE-ID")
    print("SENSITIVE INFORMATION DETECTOR V2")
    print("-" * 55)

    for detection in detections:
        print(
            f"{detection.type}: "
            f"{detection.value}"
        )

    print(f"\nTotal detections: {len(detections)}")
