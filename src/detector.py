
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

    VERSION = "3.1"

    ENGINEERING_CONTEXT = re.compile(
        r"\b(?:"
        r"part\s*(?:number|no\.?|id)|"
        r"engineering\s+serial|"
        r"serial\s*(?:number|no\.?|id)?|"
        r"numeric\s+property|"
        r"material\s+code|"
        r"component\s*(?:number|id)|"
        r"drawing\s*(?:number|id)|"
        r"batch\s*(?:number|no\.?|id)|"
        r"order\s+quantity|"
        r"surface\s+area|"
        r"volume|area|"
        r"dimension|coordinate|measurement|"
        r"revision|diameter|radius|"
        r"length|width|height|thickness|"
        r"pressure|temperature|density|"
        r"mass|weight|torque|"
        r"voltage|current|frequency|"
        r"mesh\s+elements"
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
        r"(?:[ .-]?(?:\([0-9]{1,5}\)|[0-9])){5,14}"
        r"(?!\w)"
    )

    LOCAL_PHONE = re.compile(
        r"(?<!\w)"
        r"0[0-9]{1,4}"
        r"(?:[ .-]?[0-9]){7,10}"
        r"(?!\w)"
    )

    COMMON_PROJECT_WORDS = {
        "based",
        "related",
        "specific",
        "management",
        "planning",
        "level",
        "wide",
        "oriented",
        "driven",
        "focused",
    }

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
                r"""[^\s<>"']+""",
                re.IGNORECASE,
            ),

            "PROJECT_ID": re.compile(
                r"\b(?:PROJECT|PROJ|PRJ)"
                r"(?:"
                r"(?:[ ]+ID)?[ ]*:[ ]*"
                r"[A-Z0-9]+(?:[-_][A-Z0-9]+)*"
                r"|[-_]+[A-Z0-9]+"
                r"(?:[-_][A-Z0-9]+)*"
                r"|[ ]+(?=[A-Z0-9_-]*\d)"
                r"[A-Z0-9]+"
                r"(?:[-_][A-Z0-9]+)*"
                r")\b",
                re.IGNORECASE,
            ),

            "ACCOUNT": re.compile(
                r"\b(?:ACCOUNT|ACCT)"
                r"(?:[ _-]+ID)?"
                r"[\s:#_-]*"
                r"(?=[A-Z0-9_-]{0,24}[0-9])"
                r"[A-Z0-9]+"
                r"(?:[-_][A-Z0-9]+)*\b",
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

    def _has_phone_context(self, text, start):
        prefix = text[max(0, start - 100):start]
        return bool(self.PHONE_CONTEXT.search(prefix))

    def _is_engineering_number(self, text, start):
        if self._has_phone_context(text, start):
            return False

        prefix = text[max(0, start - 100):start]

        return bool(
            self.ENGINEERING_CONTEXT.search(prefix)
        )

    @staticmethod
    def _valid_international_phone(value):
        digits = re.sub(r"\D", "", value)
        return 8 <= len(digits) <= 15

    @staticmethod
    def _valid_account(value):
        body = re.sub(
            r"^(?:ACCOUNT|ACCT)"
            r"(?:[ _-]+ID)?"
            r"[\s:#_-]*",
            "",
            value,
            flags=re.IGNORECASE,
        )

        compact = re.sub(r"[-_]", "", body)

        return (
            5 <= len(compact) <= 20
            and any(char.isdigit() for char in compact)
        )

    def _valid_project(self, value):
        suffix = re.sub(
            r"^(?:PROJECT|PROJ|PRJ)[-_]+",
            "",
            value,
            flags=re.IGNORECASE,
        )

        if suffix.casefold() in self.COMMON_PROJECT_WORDS:
            return False

        return True

    def detect(self, text):
        results = []

        # International phone numbers.
        for match in self.INTERNATIONAL_PHONE.finditer(text):
            value = match.group()

            if not self._valid_international_phone(value):
                continue

            if self._is_engineering_number(
                text, match.start()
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

        # Additional local phone formats.
        # Require explicit telephone context.
        for match in self.LOCAL_PHONE.finditer(text):
            value = match.group()
            digits = re.sub(r"\D", "", value)

            if not 9 <= len(digits) <= 11:
                continue

            if not self._has_phone_context(
                text, match.start()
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
                        text, start
                    ):
                        continue

                elif category == "WEBSITE":
                    value = self._trim_website(value)

                    if not value:
                        continue

                    end = start + len(value)

                elif category == "ACCOUNT":
                    nested = re.match(
                        r"^(?:ACCOUNT|ACCT)"
                        r"(?:[ ]+ID)?[ ]*:[ ]*"
                        r"(?=(?:ACCOUNT|ACCT)[-_])",
                        value,
                        re.IGNORECASE,
                    )

                    if nested:
                        start += nested.end()
                        value = text[start:end]

                    if not self._valid_account(value):
                        continue

                elif category == "PROJECT_ID":
                    nested = re.match(
                        r"^(?:PROJECT|PROJ|PRJ)"
                        r"(?:[ ]+ID)?[ ]*:[ ]*"
                        r"(?=(?:PROJECT|PROJ|PRJ)[-_])",
                        value,
                        re.IGNORECASE,
                    )

                    if nested:
                        start += nested.end()
                        value = text[start:end]

                    if not self._valid_project(value):
                        continue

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
    Supplier telephone: +44 (20) 7946 0950
    Supplier telephone: 020 7946 0951
    Reference: (https://example.com/a,b).
    Reference: (https://example.org/path;version=2).
    Internal reference: PROJECT: NEPTUNE
    Internal reference: Project ID: AURORA-2028
    Billing reference: ACCOUNT-AB-123456
    Billing reference: ACCOUNT_ID_987654
    Volume: 9876543210 mm3
    Surface area: 1234567890 mm2
    Project-based manufacturing workflow
    Batch number: 1234567890
    Order quantity: 1234567890
    """

    detections = detector.detect(sample)

    print("\nMACHINA CAD DE-ID")
    print("SENSITIVE INFORMATION DETECTOR V3")
    print("-" * 60)

    for detection in detections:
        print(f"{detection.type}: {detection.value}")

    print(f"\nTotal detections: {len(detections)}")
