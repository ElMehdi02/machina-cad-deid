
import pytest

from src.step_product_anonymizer import STEPProductAnonymizer
from src.step_data_processor import STEPDataProcessor


SAMPLE = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('Synthetic test'),'2;1');
FILE_NAME('sample.step','2026-12-24',
('Test'),('Test'),'Exporter','CAD','');
FILE_SCHEMA(('AUTOMOTIVE_DESIGN'));
ENDSEC;
DATA;
#1=PRODUCT('PROJ-FALCON-2026',
'Private Bracket',
'Designed for ABC Manufacturing',());
#2=CARTESIAN_POINT('',(120.,20.,30.));
#3=CARTESIAN_POINT('',(0.,0.,0.));
#4=PRODUCT('PROJ-FALCON-2026',
'Private Bracket',
'Designed for ABC Manufacturing',());
ENDSEC;
END-ISO-10303-21;
"""


def test_product_anonymization(tmp_path):
    source = tmp_path / "original.step"
    output = tmp_path / "cleaned.step"

    source.write_text(SAMPLE, encoding="latin-1")

    processor = STEPProductAnonymizer(
        "fictional-secret-key"
    )

    count = processor.process(source, output)
    cleaned = output.read_text(encoding="latin-1")

    assert count == 6

    assert "PROJ-FALCON-2026" not in cleaned
    assert "Private Bracket" not in cleaned
    assert "ABC Manufacturing" not in cleaned

    assert "PRODUCT_ID_" in cleaned
    assert "PRODUCT_NAME_" in cleaned
    assert "PRODUCT_DESC_" in cleaned


def test_geometry_unchanged(tmp_path):
    source = tmp_path / "original.step"
    output = tmp_path / "cleaned.step"

    source.write_text(SAMPLE, encoding="latin-1")

    processor = STEPProductAnonymizer("test-key")
    processor.process(source, output)

    parser = STEPDataProcessor()

    before = parser.parse(source)
    after = parser.parse(output)

    before_geometry = [
        item["statement"]
        for item in before["entities"]
        if item["type"] == "CARTESIAN_POINT"
    ]

    after_geometry = [
        item["statement"]
        for item in after["entities"]
        if item["type"] == "CARTESIAN_POINT"
    ]

    assert before_geometry == after_geometry


def test_consistent_product_names(tmp_path):
    source = tmp_path / "original.step"
    output = tmp_path / "cleaned.step"

    source.write_text(SAMPLE, encoding="latin-1")

    STEPProductAnonymizer("test-key").process(
        source, output
    )

    parsed = STEPDataProcessor().parse(output)

    products = [
        item for item in parsed["entities"]
        if item["type"] == "PRODUCT"
    ]

    assert len(products) == 2
    assert products[0]["strings"] == products[1]["strings"]


def test_unsupported_product_rejected(tmp_path):
    source = tmp_path / "invalid.step"
    output = tmp_path / "cleaned.step"

    source.write_text(
        SAMPLE.replace(
            "'Private Bracket'",
            "$",
        ),
        encoding="latin-1",
    )

    with pytest.raises(ValueError):
        STEPProductAnonymizer("test-key").process(
            source, output
        )

    assert not output.exists()
