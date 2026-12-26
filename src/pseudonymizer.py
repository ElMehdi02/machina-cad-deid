import hashlib
import hmac
from pathlib import Path
from contextvars import ContextVar
from contextlib import contextmanager

from src.detector import SensitiveInfoDetector


_active_provenance = ContextVar(
    "active_provenance",
    default=None,
)


class PseudonymProvenance:
    """Track generated identifiers without storing original values."""

    def __init__(self):
        self._records = set()

    def register(self, category, replacement):
        self._records.add((category, replacement))

    def contains(self, category, replacement):
        return (category, replacement) in self._records

    def count(self):
        return len(self._records)

    def snapshot(self):
        return frozenset(self._records)

    def clear(self):
        self._records.clear()


@contextmanager
def provenance_scope():
    """Isolate provenance records for one processing operation."""

    provenance = PseudonymProvenance()
    token = _active_provenance.set(provenance)

    try:
        yield provenance
    finally:
        _active_provenance.reset(token)


@contextmanager
def ensure_provenance_scope():
    """Reuse an active registry or create an isolated one."""

    existing = _active_provenance.get()

    if existing is not None:
        yield existing
    else:
        with provenance_scope() as provenance:
            yield provenance


class Pseudonymizer:
    """Replace detected identifiers consistently using a private key."""

    def __init__(self, secret_key: str):
        if not secret_key:
            raise ValueError("A secret key is required.")

        self.key = secret_key.encode("utf-8")
        self.detector = SensitiveInfoDetector()

    def generate_id(self, category: str, value: str) -> str:
        message = f"{category}:{value.strip().casefold()}"

        digest = hmac.new(
            self.key,
            message.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

        return digest[:16]

    def replace_identifier(
        self,
        category: str,
        value: str,
    ) -> str:

        identifier = self.generate_id(category, value)

        if category == "EMAIL":
            replacement = (
                f"email_{identifier}@redacted.invalid"
            )

        elif category == "PHONE":
            replacement = f"PHONE_{identifier}"

        elif category == "WEBSITE":
            replacement = (
                f"https://site-{identifier}.invalid"
            )

        elif category == "PROJECT_ID":
            replacement = f"PROJECT_{identifier}"

        elif category == "ACCOUNT":
            replacement = f"ACCOUNT_{identifier}"

        else:
            replacement = f"REDACTED_{identifier}"

        provenance = _active_provenance.get()

        if provenance is not None:
            provenance.register(
                category,
                replacement,
            )

        return replacement

    def anonymize_text(self, text: str) -> str:
        detections = self.detector.detect(text)

        for item in reversed(detections):
            replacement = self.replace_identifier(
                item.type,
                item.value,
            )

            text = (
                text[:item.start]
                + replacement
                + text[item.end:]
            )

        return text


def main():
    project_root = Path(__file__).resolve().parent.parent

    key_path = (
        project_root / "data" / "private" / "key.txt"
    )

    if not key_path.is_file():
        raise SystemExit(
            "Missing private key."
        )

    secret_key = key_path.read_text(
        encoding="utf-8"
    ).strip()

    anonymizer = Pseudonymizer(secret_key)

    sample = """
    Engineer email: john.smith@example.com
    Project: PROJ-FALCON-2026
    Phone: 412-555-0198
    Material: Aluminum 6061
    Dimension: 120 mm
    """

    with provenance_scope() as provenance:
        result = anonymizer.anonymize_text(sample)

        print("DE-IDENTIFIED:")
        print(result)

        print(
            "Unique generated pseudonyms:",
            provenance.count(),
        )


if __name__ == "__main__":
    main()