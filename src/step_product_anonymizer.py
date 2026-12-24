
import re
from pathlib import Path

from src.step_data_processor import STEPDataProcessor
from src.step_processor import _step_identifier


class STEPProductAnonymizer:
    """Conservative anonymization of STEP PRODUCT entities."""

    STRING = r"'(?:''|[^'])*'"

    PRODUCT_PATTERN = re.compile(
        rf"(?P<prefix>\s*#\d+\s*=\s*PRODUCT\s*\(\s*)"
        rf"(?P<id>{STRING})\s*,\s*"
        rf"(?P<name>{STRING})\s*,\s*"
        rf"(?P<description>{STRING})\s*,\s*"
        rf"(?P<references>\(\s*(?:#\d+(?:\s*,\s*#\d+)*)?\s*\))"
        rf"\s*\)\s*;\s*",
        re.IGNORECASE | re.DOTALL,
    )

    DATA_PATTERN = re.compile(
        r"\bDATA\s*;(.*?)\bENDSEC\s*;",
        re.IGNORECASE | re.DOTALL,
    )

    def __init__(self, secret_key):
        if not secret_key:
            raise ValueError("Secret key cannot be empty.")

        self.secret_key = secret_key
        self.parser = STEPDataProcessor()

    def _anonymize_string(self, token, category):
        value = token[1:-1].replace("''", "'")

        if not value.strip():
            return token

        pseudonym = _step_identifier(
            self.secret_key,
            category,
            value,
        )

        return f"'{pseudonym}'"

    def _process_product(self, statement):
        match = self.PRODUCT_PATTERN.fullmatch(statement)

        if match is None:
            raise ValueError(
                "Unsupported PRODUCT entity structure."
            )

        replacements = []

        for field, category in (
            ("id", "PRODUCT_ID"),
            ("name", "PRODUCT_NAME"),
            ("description", "PRODUCT_DESC"),
        ):
            original = match.group(field)
            cleaned = self._anonymize_string(
                original, category
            )

            if cleaned != original:
                replacements.append(
                    (
                        match.start(field),
                        match.end(field),
                        cleaned,
                    )
                )

        result = statement

        for start, end, value in reversed(replacements):
            result = result[:start] + value + result[end:]

        return result, len(replacements)

    def process(self, input_path, output_path):
        source = Path(input_path)
        destination = Path(output_path)

        if source.resolve() == destination.resolve():
            raise ValueError(
                "Input and output must differ."
            )

        if not source.is_file():
            raise FileNotFoundError(source)

        # Parse the original file before editing.
        parsed = self.parser.parse(source)

        content = source.read_text(
            encoding="latin-1"
        )

        data_match = self.DATA_PATTERN.search(content)

        if data_match is None:
            raise ValueError("Missing DATA section.")

        original_data = data_match.group(1)
        statements = parsed["entities"]

        position = 0
        output_parts = []
        replacement_count = 0

        for entity in statements:
            statement = entity["statement"]

            if not original_data.startswith(
                statement, position
            ):
                raise ValueError(
                    "Unexpected STEP statement boundaries."
                )

            if entity["type"] == "PRODUCT":
                cleaned, count = self._process_product(
                    statement
                )
                replacement_count += count
            else:
                cleaned = statement

            output_parts.append(cleaned)
            position += len(statement)
        
        if position != len(original_data):
            remaining = original_data[position:]

    # Allow trailing whitespace, but not unparsed entities.
        if remaining.strip():
            raise ValueError(
            "Unparsed STEP DATA content."
            )

            output_parts.append(remaining)
        


        cleaned_data = "".join(output_parts)

        cleaned_content = (
            content[:data_match.start(1)]
            + cleaned_data
            + content[data_match.end(1):]
        )

        destination.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        destination.write_text(
            cleaned_content,
            encoding="latin-1",
        )

        # Reparse and ensure entity IDs and types
        # have not changed.
        try:
            verified = self.parser.parse(destination)

            original_structure = [
                (entity["id"], entity["type"])
                for entity in parsed["entities"]
            ]

            cleaned_structure = [
                (entity["id"], entity["type"])
                for entity in verified["entities"]
            ]

            if original_structure != cleaned_structure:
                raise RuntimeError(
                    "STEP entity structure changed."
                )

            for before, after in zip(
                parsed["entities"],
                verified["entities"],
            ):
                if before["type"] != "PRODUCT":
                    if before["statement"] != after["statement"]:
                        raise RuntimeError(
                            "Non-PRODUCT entity changed."
                        )

        except Exception:
            destination.unlink(missing_ok=True)
            raise

        return replacement_count
