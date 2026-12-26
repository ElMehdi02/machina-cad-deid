
import os
import math
import tempfile
import uuid
from pathlib import Path

import ezdxf

from src.pseudonymizer import Pseudonymizer


FIXED_TIMESTAMP = 2440587.5

TIMESTAMP_FIELDS = (
    "$TDCREATE",
    "$TDUPDATE",
    "$TDUCREATE",
    "$TDUUPDATE",
)


def read_raw_dxf_timestamps(path):
    """
    Read timestamps directly from the serialized
    ASCII DXF header without loading the drawing.
    """

    timestamps = {}
    in_header = False
    pending_section = False
    current_field = None

    with Path(path).open("rb") as stream:
        while True:
            code_line = stream.readline()

            if not code_line:
                break

            value_line = stream.readline()

            if not value_line:
                raise ValueError("Incomplete DXF tag.")

            code = int(code_line.strip())
            value = value_line.strip()

            if code == 0 and value == b"SECTION":
                pending_section = True
                continue

            if pending_section:
                in_header = (
                    code == 2 and value == b"HEADER"
                )
                pending_section = False
                continue

            if not in_header:
                continue

            if code == 0 and value == b"ENDSEC":
                break

            if code == 9:
                current_field = value.decode("ascii")
                continue

            if current_field in TIMESTAMP_FIELDS:
                if code != 40:
                    raise ValueError(
                        "Unexpected DXF timestamp tag."
                    )

                if current_field in timestamps:
                    raise ValueError(
                        "Duplicate DXF timestamp."
                    )

                timestamps[current_field] = float(value)
                current_field = None

    return timestamps


class CADProcessor:
    """DXF text and metadata de-identification processor."""

    def __init__(self, secret_key: str):
        self.anonymizer = Pseudonymizer(secret_key)

    def _anonymize_value(self, value: str):
        detections = self.anonymizer.detector.detect(value)

        if not detections:
            return value, 0

        cleaned = self.anonymizer.anonymize_text(value)

        return cleaned, len(detections)

    @staticmethod
    def _new_guid():
        return "{" + str(uuid.uuid4()).upper() + "}"

    def _sanitize_metadata(self, doc):
        """Remove selected identifying DXF metadata."""

        fields = {
            "$LASTSAVEDBY": "Machina CAD De-ID",
            "$PROJECTNAME": "",
            "$FINGERPRINTGUID": self._new_guid(),
            "$VERSIONGUID": self._new_guid(),
            "$TDCREATE": FIXED_TIMESTAMP,
            "$TDUPDATE": FIXED_TIMESTAMP,
            "$TDUCREATE": FIXED_TIMESTAMP,
            "$TDUUPDATE": FIXED_TIMESTAMP,
            "$TDINDWG": 0.0,
            "$TDUSRTIMER": 0.0,
        }

        for name, value in fields.items():
            if name in doc.header:
                doc.header[name] = value

    def _save_sanitized_document(self, doc, destination):
        """
        Apply metadata protection after ezdxf performs
        its automatic metadata updates.
        """

        original_update = doc._update_metadata

        def secure_update():
            original_update()
            self._sanitize_metadata(doc)

        doc._update_metadata = secure_update

        try:
            doc.saveas(destination, fmt="asc")
        finally:
            doc._update_metadata = original_update

    def _validate_metadata(self, doc, path):
        """Validate metadata stored in the actual DXF."""

        if doc.header.get("$PROJECTNAME") not in ("", None):
            raise RuntimeError(
                "DXF project metadata remains."
            )

        timestamps = read_raw_dxf_timestamps(path)

        for field in TIMESTAMP_FIELDS:
            value = timestamps.get(field)

            if value is None:
                # Older DXF versions may omit some fields.
                if field in doc.header:
                    raise RuntimeError(
                        f"Missing DXF timestamp: {field}"
                    )
                continue

            if not math.isfinite(value):
                raise RuntimeError(
                    f"Invalid DXF timestamp: {field}"
                )

            if abs(value - FIXED_TIMESTAMP) > 1e-6:
                raise RuntimeError(
                    f"DXF timestamp sanitization failed: {field}"
                )

    def _process_entity(self, entity):
        """Anonymize supported text entities."""

        entity_type = entity.dxftype()
        replacements = 0

        if entity_type in ("TEXT", "ATTRIB", "ATTDEF"):
            original = entity.dxf.text

            cleaned, count = self._anonymize_value(
                original
            )

            if count:
                entity.dxf.text = cleaned
                replacements += count

        elif entity_type == "MTEXT":
            original = entity.text

            if any(
                character in original
                for character in ("\\", "{", "}")
            ):
                raise ValueError(
                    "Formatted MTEXT requires manual review."
                )

            cleaned, count = self._anonymize_value(
                original
            )

            if count:
                entity.text = cleaned
                replacements += count

        elif entity_type == "INSERT":
            for attrib in entity.attribs:
                replacements += self._process_entity(
                    attrib
                )

        return replacements

    def process(self, input_path, output_path):
        input_path = Path(input_path)
        output_path = Path(output_path)

        if not input_path.is_file():
            raise FileNotFoundError(input_path)

        if input_path.suffix.lower() != ".dxf":
            raise ValueError(
                "Only DXF files are supported."
            )

        if input_path.resolve() == output_path.resolve():
            raise ValueError(
                "Output must differ from input."
            )

        doc = ezdxf.readfile(input_path)

        replacements = 0
        processed_entities = set()

        # Process layouts and reusable block definitions.
        containers = list(doc.layouts) + list(doc.blocks)

        for container in containers:
            for entity in container:
                handle = entity.dxf.handle

                identifier = (
                    handle if handle is not None
                    else id(entity)
                )

                if identifier in processed_entities:
                    continue

                processed_entities.add(identifier)

                replacements += self._process_entity(
                    entity
                )

        self._sanitize_metadata(doc)

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        # Validate privately before publishing.
        with tempfile.TemporaryDirectory(
            prefix="machina_dxf_",
            dir=output_path.parent,
        ) as temporary:

            temporary_path = (
                Path(temporary) / "validated.dxf"
            )

            self._save_sanitized_document(
                doc,
                temporary_path,
            )

            cleaned_doc = ezdxf.readfile(
                temporary_path
            )

            # Validate actual serialized timestamps.
            self._validate_metadata(
                cleaned_doc,
                temporary_path,
            )

            # Validate DXF structural integrity.
            auditor = cleaned_doc.audit()

            if auditor.has_errors:
                raise RuntimeError(
                    "DXF validation reported errors."
                )

            # Publish only after validation succeeds.
            os.replace(
                temporary_path,
                output_path,
            )

        return replacements


def main():
    root = Path(__file__).resolve().parent.parent

    source = root / "data/input/sample.dxf"
    destination = root / "data/output/sample_clean.dxf"
    key_path = root / "data/private/key.txt"

    if not source.is_file():
        raise SystemExit(
            "Missing sample DXF: data/input/sample.dxf"
        )

    secret_key = key_path.read_text(
        encoding="utf-8"
    ).strip()

    processor = CADProcessor(secret_key)

    count = processor.process(
        source,
        destination,
    )

    print("CAD processing completed.")
    print(f"Replacements: {count}")
    print(f"Output: {destination}")


if __name__ == "__main__":
    main()
