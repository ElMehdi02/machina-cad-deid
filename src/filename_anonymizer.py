
import hashlib
import hmac
from pathlib import Path


class FilenameAnonymizer:
    SUPPORTED_EXTENSIONS = {
        ".step", ".stp", ".dxf", ".pdf",
        ".png", ".jpg", ".jpeg", ".zip",
        ".txt",
    }

    def __init__(self, secret_key):
        if not secret_key:
            raise ValueError("A secret key is required.")

        self.secret_key = secret_key.encode("utf-8")

    def anonymize_name(self, filename):
        filename = Path(filename).name
        path = Path(filename)

        extension = path.suffix.lower()

        if extension not in self.SUPPORTED_EXTENSIONS:
            raise ValueError("Unsupported file extension.")

        identifier = hmac.new(
            self.secret_key,
            filename.casefold().encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()[:24]

        return f"FILE_{identifier}{extension}"

    def output_path(self, source, output_dir):
        source = Path(source)
        output_dir = Path(output_dir)

        return output_dir / self.anonymize_name(source.name)


if __name__ == "__main__":
    anonymizer = FilenameAnonymizer(
        "fictional-test-secret"
    )

    print(
        anonymizer.anonymize_name(
            "confidential_bracket.step"
        )
    )
