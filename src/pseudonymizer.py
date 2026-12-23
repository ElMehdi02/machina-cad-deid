
import hashlib
import hmac
from pathlib import Path

from src.detector import SensitiveInfoDetector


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

    def replace_identifier(self, category: str, value: str) -> str:
        identifier = self.generate_id(category, value)

        if category == "EMAIL":
            return f"email_{identifier}@redacted.invalid"

        if category == "PHONE":
            return f"PHONE_{identifier}"

        if category == "WEBSITE":
            return f"https://site-{identifier}.invalid"

        if category == "PROJECT_ID":
            return f"PROJECT_{identifier}"

        if category == "ACCOUNT":
            return f"ACCOUNT_{identifier}"

        return f"REDACTED_{identifier}"

    def anonymize_text(self, text: str) -> str:
        detections = self.detector.detect(text)

        # Process backwards so text positions stay valid.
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
    key_path = project_root / "data" / "private" / "key.txt"

    if not key_path.is_file():
        raise SystemExit(
            "Missing private key. Create data/private/key.txt first."
        )

    secret_key = key_path.read_text(encoding="utf-8").strip()
    anonymizer = Pseudonymizer(secret_key)

    sample = """
    Engineer email: john.smith@example.com
    Project: PROJ-FALCON-2026
    Phone: 412-555-0198
    Material: Aluminum 6061
    Dimension: 120 mm
    """

    print("ORIGINAL:")
    print(sample)

    print("\nDE-IDENTIFIED:")
    print(anonymizer.anonymize_text(sample))


if __name__ == "__main__":
    main()
