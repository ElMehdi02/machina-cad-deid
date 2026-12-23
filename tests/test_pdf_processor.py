
import fitz
from src.pdf_processor import PDFProcessor


def test_pdf_deidentification(tmp_path):
    source = tmp_path / "original.pdf"
    output = tmp_path / "cleaned.pdf"

    doc = fitz.open()
    page = doc.new_page()

    lines = [
        "Email: john.smith@example.com",
        "Phone: 412-555-0198",
        "Project: PROJ-FALCON-2026",
        "Material: Aluminum 6061",
        "Dimension: 120 mm",
    ]

    for index, line in enumerate(lines):
        page.insert_text(
            (72, 100 + index * 30),
            line,
            fontsize=11,
        )

    doc.save(source)
    doc.close()

    processor = PDFProcessor("fictional-test-key")
    count = processor.process(source, output)

    assert count == 3
    assert output.exists()

    with fitz.open(output) as cleaned:
        text = "\n".join(
            page.get_text()
            for page in cleaned
        )

        assert "john.smith@example.com" not in text
        assert "412-555-0198" not in text
        assert "PROJ-FALCON-2026" not in text

        assert "Aluminum 6061" in text
        assert "120 mm" in text

        assert "redacted.invalid" in text
        assert "PROJECT_" in text
        assert "PHONE_" in text
