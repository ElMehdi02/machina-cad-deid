
import hashlib
import shutil

import pytest
import pytesseract

from PIL import Image, ImageDraw, ImageFont
from PIL.PngImagePlugin import PngInfo

from src.image_processor import ImageProcessor


requires_ocr = pytest.mark.skipif(
    shutil.which("tesseract") is None,
    reason="Tesseract OCR is not installed",
)


@requires_ocr
def test_image_deidentification(tmp_path):
    source = tmp_path / "original.png"
    output = tmp_path / "cleaned.png"

    image = Image.new("RGB", (1200, 650), "white")
    draw = ImageDraw.Draw(image)

    font_path = (
        "/System/Library/Fonts/Supplemental/Arial.ttf"
    )

    try:
        font = ImageFont.truetype(font_path, 30)
    except OSError:
        pytest.skip("Arial test font is unavailable")

    lines = [
        "Email: john@example.com",
        "Phone: 412-555-0198",
        "Project: PROJ-12345",
        "Material: Aluminum 6061",
        "Dimension: 120 mm",
    ]

    for index, line in enumerate(lines):
        draw.text(
            (70, 70 + index * 90),
            line,
            fill="black",
            font=font,
        )

    image.save(source)

    processor = ImageProcessor("fictional-test-key")
    count = processor.process(source, output)

    assert count == 3
    assert output.exists()

    with Image.open(output) as cleaned:
        assert cleaned.size == image.size

        text = pytesseract.image_to_string(
            cleaned,
            config="--psm 6",
        )

    assert "john@example.com" not in text
    assert "412-555-0198" not in text
    assert "PROJ-12345" not in text
    assert "Aluminum 6061" in text
    assert "120 mm" in text


@requires_ocr
def test_png_metadata_removed(tmp_path):
    source = tmp_path / "original.png"
    output = tmp_path / "cleaned.png"

    image = Image.new("RGB", (600, 400), "white")

    metadata = PngInfo()

    metadata.add_text(
        "Author",
        "Confidential Engineer",
    )

    metadata.add_text(
        "Description",
        "Private Customer Project",
    )

    metadata.add_text(
        "Comment",
        "engineer@example.com",
    )

    image.save(source, pnginfo=metadata)

    processor = ImageProcessor("fictional-test-key")
    processor.process(source, output)

    with Image.open(output) as cleaned:
        assert not cleaned.text
        assert not cleaned.getexif()

    raw = output.read_bytes()

    assert b"Confidential Engineer" not in raw
    assert b"Private Customer Project" not in raw
    assert b"engineer@example.com" not in raw


@requires_ocr
def test_jpeg_exif_removed(tmp_path):
    source = tmp_path / "original.jpg"
    output = tmp_path / "cleaned.jpg"

    image = Image.new("RGB", (600, 400), "white")

    exif = image.getexif()

    exif[271] = "Confidential Camera"
    exif[272] = "Private Device"
    exif[315] = "Confidential Engineer"
    exif[270] = "Private Customer Project"

    image.save(source, exif=exif.tobytes())

    processor = ImageProcessor("fictional-test-key")
    processor.process(source, output)

    with Image.open(output) as cleaned:
        assert not cleaned.getexif()
        assert "exif" not in cleaned.info

    raw = output.read_bytes()

    assert b"Confidential Camera" not in raw
    assert b"Private Device" not in raw
    assert b"Confidential Engineer" not in raw
    assert b"Private Customer Project" not in raw


@requires_ocr
def test_image_orientation_preserved(tmp_path):
    source = tmp_path / "original.jpg"
    output = tmp_path / "cleaned.jpg"

    image = Image.new("RGB", (600, 400), "white")

    exif = image.getexif()

    # EXIF orientation: rotate 90 degrees clockwise.
    exif[274] = 6

    image.save(source, exif=exif.tobytes())

    processor = ImageProcessor("fictional-test-key")
    processor.process(source, output)

    with Image.open(output) as cleaned:
        assert cleaned.size == (400, 600)
        assert not cleaned.getexif()


def test_multiframe_image_rejected(tmp_path):
    source = tmp_path / "original.tiff"
    output = tmp_path / "cleaned.tiff"

    first = Image.new("RGB", (300, 300), "white")
    second = Image.new("RGB", (300, 300), "black")

    first.save(
        source,
        save_all=True,
        append_images=[second],
    )

    processor = ImageProcessor("fictional-test-key")

    with pytest.raises(
        ValueError,
        match="Multi-frame",
    ):
        processor.process(source, output)

    assert not output.exists()


@requires_ocr
def test_original_image_preserved(tmp_path):
    source = tmp_path / "original.png"
    output = tmp_path / "cleaned.png"

    image = Image.new("RGB", (600, 400), "white")
    image.save(source)

    original_hash = hashlib.sha256(
        source.read_bytes()
    ).hexdigest()

    processor = ImageProcessor("fictional-test-key")
    processor.process(source, output)

    final_hash = hashlib.sha256(
        source.read_bytes()
    ).hexdigest()

    assert original_hash == final_hash
    assert output.exists()


@requires_ocr
def test_failed_validation_prevents_output(
    tmp_path,
    monkeypatch,
):
    source = tmp_path / "original.png"
    output = tmp_path / "cleaned.png"

    image = Image.new("RGB", (600, 400), "white")
    image.save(source)

    processor = ImageProcessor("fictional-test-key")

    def fail_validation(path):
        raise RuntimeError(
            "Simulated privacy validation failure."
        )

    monkeypatch.setattr(
        processor,
        "_validate_ocr",
        fail_validation,
    )

    with pytest.raises(
        RuntimeError,
        match="privacy validation failure",
    ):
        processor.process(source, output)

    assert not output.exists()
