
from zipfile import ZipFile, ZIP_DEFLATED

import ezdxf
import pytest

from src.archive_processor import ArchiveProcessor


def test_archive_deidentification(tmp_path):
    source = tmp_path / "original.zip"
    output = tmp_path / "cleaned.zip"

    drawing = tmp_path / "drawing.dxf"

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    msp.add_circle((10, 10), radius=5)
    msp.add_text("Email: john@example.com")
    msp.add_text("Material: Aluminum 6061")

    doc.saveas(drawing)

    with ZipFile(source, "w", ZIP_DEFLATED) as archive:
        archive.write(drawing, arcname="drawing.dxf")

    processor = ArchiveProcessor("fictional-test-key")
    count = processor.process(source, output)

    assert count == 1
    assert output.exists()

    with ZipFile(output) as archive:
        assert archive.testzip() is None
        assert archive.namelist() == ["drawing.dxf"]

        cleaned_path = tmp_path / "verified.dxf"
        cleaned_path.write_bytes(
            archive.read("drawing.dxf")
        )

    cleaned = ezdxf.readfile(cleaned_path)
    model = cleaned.modelspace()

    texts = [
        entity.dxf.text
        for entity in model.query("TEXT")
    ]

    combined = "\n".join(texts)

    assert "john@example.com" not in combined
    assert "redacted.invalid" in combined
    assert "Aluminum 6061" in combined

    circles = list(model.query("CIRCLE"))
    assert len(circles) == 1
    assert circles[0].dxf.radius == 5


def test_archive_rejects_unsupported_files(tmp_path):
    source = tmp_path / "unsupported.zip"
    output = tmp_path / "cleaned.zip"

    with ZipFile(source, "w") as archive:
        archive.writestr(
            "private_notes.txt",
            "Confidential information"
        )

    processor = ArchiveProcessor("fictional-test-key")

    with pytest.raises(ValueError):
        processor.process(source, output)

    assert not output.exists()


def test_archive_rejects_unsafe_paths(tmp_path):
    source = tmp_path / "unsafe.zip"
    output = tmp_path / "cleaned.zip"

    with ZipFile(source, "w") as archive:
        archive.writestr(
            "../outside.pdf",
            b"unsafe content"
        )

    processor = ArchiveProcessor("fictional-test-key")

    with pytest.raises(ValueError):
        processor.process(source, output)

    assert not output.exists()

