
import shutil

import pytest
import pytesseract
from PIL import Image, ImageDraw, ImageFont

from src.image_processor import ImageProcessor


@pytest.mark.skipif(
    shutil.which("tesseract") is None,
    reason="Tesseract OCR is not installed",
)
def test_image_deidentification(tmp_path):
    source = tmp_path / "original.png"
    output = tmp_path / "cleaned.png"

    image = Image.new("RGB", (1200, 650), "white")
    draw = ImageDraw.Draw(image)

    font_path = "/System/Library/Fonts/Supplemental/Arial.ttf"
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
