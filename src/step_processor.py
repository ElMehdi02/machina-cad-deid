
import hashlib
import hmac
import json
import re
from pathlib import Path


class STEPProcessor:
    """Inspect STEP engineering files without modifying geometry."""

    def inspect(self, input_path):
        input_path = Path(input_path)

        if not input_path.is_file():
            raise FileNotFoundError(input_path)

        if input_path.suffix.lower() not in {".step", ".stp"}:
            raise ValueError("Expected a STEP or STP file.")

        content = input_path.read_text(encoding="latin-1")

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


def _step_identifier(secret_key, category, value):
    """Create a deterministic pseudonym using HMAC-SHA256."""

    digest = hmac.new(
        secret_key.encode("utf-8"),
        f"{category}:{value.casefold()}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:16]

    return f"{category}_{digest}"


def _replace_step_strings(value, category, secret_key):
    """Replace STEP quoted strings while respecting escaped quotes."""

    pattern = re.compile(r"'(?:''|[^'])*'")

    def replace(match):
        original = match.group()[1:-1].replace("''", "'")

        if not original.strip():
            return match.group()

        replacement = _step_identifier(
            secret_key,
            category,
            original,
        )

        return f"'{replacement}'"

    return pattern.sub(replace, value)


def anonymize_step_header(source, destination, secret_key):
    """Anonymize selected FILE_NAME header fields only."""

    source = Path(source)
    destination = Path(destination)

    if source.resolve() == destination.resolve():
        raise ValueError("Input and output must differ.")

    if not secret_key:
        raise ValueError("Secret key cannot be empty.")

    # Verify the source has the expected basic structure.
    STEPProcessor().inspect(source)

    content = source.read_text(encoding="latin-1")

    string = r"'(?:''|[^'])*'"
    values = rf"\(\s*{string}(?:\s*,\s*{string})*\s*\)"

    pattern = re.compile(
        rf"FILE_NAME\s*\(\s*"
        rf"(?P<name>{string})\s*,\s*"
        rf"(?P<timestamp>{string})\s*,\s*"
        rf"(?P<authors>{values})\s*,\s*"
        rf"(?P<organizations>{values})\s*,\s*"
        rf"(?P<preprocessor>{string})\s*,\s*"
        rf"(?P<system>{string})\s*,\s*"
        rf"(?P<authorization>{string})\s*"
        rf"\)\s*;",
        re.IGNORECASE,
    )

    header = re.search(
        r"\bHEADER\s*;(.*?)\bENDSEC\s*;",
        content,
        re.IGNORECASE | re.DOTALL,
    )

    if not header:
        raise ValueError("Missing STEP header.")

    matches = list(pattern.finditer(header.group()))

    if len(matches) != 1:
        raise ValueError(
            "Unsupported or missing FILE_NAME structure."
        )

    match = matches[0]
    original_header = header.group()
    replacement_header = original_header

    fields = {
        "name": "FILE",
        "authors": "AUTHOR",
        "organizations": "ORGANIZATION",
        "preprocessor": "SOFTWARE",
        "system": "SYSTEM",
        "authorization": "AUTHORIZATION",
    }

    edits = []

    for field, category in fields.items():
        original = match.group(field)

        replacement = _replace_step_strings(
            original,
            category,
            secret_key,
        )

        edits.append(
            (
                match.start(field),
                match.end(field),
                replacement,
            )
        )

    # Apply edits backwards to keep string offsets valid.
    for start, end, replacement in sorted(
        edits,
        reverse=True,
    ):
        replacement_header = (
            replacement_header[:start]
            + replacement
            + replacement_header[end:]
        )

    cleaned = (
        content[:header.start()]
        + replacement_header
        + content[header.end():]
    )

    # Verify the entire DATA section and everything
    # following it remain unchanged.
    original_data = re.search(
        r"\bDATA\s*;.*",
        content,
        re.IGNORECASE | re.DOTALL,
    )

    cleaned_data = re.search(
        r"\bDATA\s*;.*",
        cleaned,
        re.IGNORECASE | re.DOTALL,
    )

    if not original_data or not cleaned_data:
        raise ValueError("Missing STEP DATA section.")

    if original_data.group() != cleaned_data.group():
        raise RuntimeError("STEP DATA section changed.")

    destination.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    destination.write_text(
        cleaned,
        encoding="latin-1",
    )

    # Verify output can pass the structural inspector.
    try:
        STEPProcessor().inspect(destination)
    except Exception:
        destination.unlink(missing_ok=True)
        raise

    return destination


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
