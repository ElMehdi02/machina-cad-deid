
import pytest

from src.step_data_scanner import STEPDataScanner


SAMPLE_STEP = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('Synthetic test'),'2;1');
FILE_NAME('sample.step','2026-12-24T09:00:00',
('Test Author'),('Test Organization'),
'Test Exporter','Test CAD','');
FILE_SCHEMA(('AUTOMOTIVE_DESIGN'));
ENDSEC;
DATA;
#1=PRODUCT('PROJ-FALCON-2026','Test Bracket',
'Contact engineer@example.com',());
#2=CARTESIAN_POINT('',(0.,0.,0.));
#3=CARTESIAN_POINT('',(120.,0.,0.));
ENDSEC;
END-ISO-10303-21;
"""


def test_detects_product_identifiers(tmp_path):
    source = tmp_path / "sample.step"
    source.write_text(
        SAMPLE_STEP,
        encoding="latin-1",
    )

    original = source.read_bytes()

    scanner = STEPDataScanner()
    result = scanner.scan(source)

    assert result["inspection_only"] is True
    assert result["candidate_entities"] >= 1

    product = next(
        finding
        for finding in result["findings"]
        if finding["entity_type"] == "PRODUCT"
    )

    assert "EMAIL" in product["detected_categories"]
    assert "PROJECT_ID" in product["detected_categories"]
    assert product["requires_review"] is True

    # Scanner must not modify the original STEP file.
    assert source.read_bytes() == original


def test_rejects_missing_data_section(tmp_path):
    source = tmp_path / "invalid.step"

    source.write_text(
        "ISO-10303-21;\nHEADER;\nENDSEC;",
        encoding="latin-1",
    )

    scanner = STEPDataScanner()

    with pytest.raises(ValueError):
        scanner.scan(source)
