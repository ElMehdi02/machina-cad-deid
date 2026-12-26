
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


def test_pdf_sensitive_metadata_removed(tmp_path):
    import fitz
    from src.pdf_processor import PDFProcessor

    source = tmp_path / "confidential.pdf"
    output = tmp_path / "cleaned.pdf"

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "Engineering drawing - Aluminum 6061",
    )

    doc.set_metadata({
        "title": "Confidential Customer Project",
        "author": "Private Engineer",
        "subject": "Internal Design",
        "creator": "Sensitive Company",
        "keywords": "private customer",
    })

    doc.save(source)
    doc.close()

    processor = PDFProcessor("fictional-test-key")
    processor.process(source, output)

    with fitz.open(output) as cleaned:
        metadata = cleaned.metadata

        for field in (
            "title",
            "author",
            "subject",
            "creator",
            "keywords",
            "producer",
        ):
            assert not metadata.get(field)

        assert not cleaned.get_xml_metadata()
        assert cleaned.embfile_count() == 0


def test_pdf_annotation_with_sensitive_information(tmp_path):
    import fitz
    from src.pdf_processor import PDFProcessor

    source = tmp_path / "annotated.pdf"
    output = tmp_path / "cleaned.pdf"

    doc = fitz.open()
    page = doc.new_page()

    page.insert_text(
        (72, 72),
        "Material: Aluminum 6061",
    )

    annotation = page.add_text_annot(
        (100, 100),
        "Confidential: engineer@example.com",
    )
    annotation.update()

    doc.save(source)
    doc.close()

    processor = PDFProcessor("fictional-test-key")
    processor.process(source, output)

    with fitz.open(output) as cleaned:
        annotations = list(
            cleaned[0].annots() or []
        )

        for item in annotations:
            content = str(item.info)
            assert "engineer@example.com" not in content


def test_pdf_with_form_field_rejected(tmp_path):
    import fitz
    import pytest

    from src.pdf_processor import PDFProcessor

    source = tmp_path / "form.pdf"
    output = tmp_path / "cleaned.pdf"

    doc = fitz.open()
    page = doc.new_page()

    widget = fitz.Widget()
    widget.field_name = "EmployeeEmail"
    widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
    widget.field_value = "employee@example.com"
    widget.rect = fitz.Rect(70, 70, 300, 100)

    page.add_widget(widget)

    doc.save(source)
    doc.close()

    processor = PDFProcessor("fictional-test-key")

    with pytest.raises(
        ValueError,
        match="PDF form fields require",
    ):
        processor.process(source, output)

    assert not output.exists()
