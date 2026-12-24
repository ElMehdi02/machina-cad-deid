
import re

import pytest

from src.step_data_processor import STEPDataProcessor
from src.step_product_anonymizer import STEPProductAnonymizer


SAMPLE = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('Synthetic validation test'),'2;1');
FILE_NAME('sample.step','2026-12-24',
('Test Author'),('Test Organization'),
'Exporter','CAD','');
FILE_SCHEMA(('AUTOMOTIVE_DESIGN'));
ENDSEC;
DATA;
#1=PRODUCT('PROJ-FALCON-2026',
'Private Bracket',
'Private engineering project',(#5));
#2=CARTESIAN_POINT('',(120.,20.,30.));
#3=CARTESIAN_POINT('',(0.,0.,0.));
#4=DIRECTION('',(0.,0.,1.));
#5=PRODUCT_CONTEXT('',#6,'mechanical');
#6=APPLICATION_CONTEXT('mechanical design');
ENDSEC;
END-ISO-10303-21;
"""


def prepare(tmp_path):
    source = tmp_path / "original.step"
    output = tmp_path / "cleaned.step"

    source.write_text(SAMPLE, encoding="latin-1")

    STEPProductAnonymizer("test-secret").process(
        source, output
    )

    parser = STEPDataProcessor()

    return (
        source,
        output,
        parser.parse(source),
        parser.parse(output),
    )


def test_entity_ids_preserved(tmp_path):
    _, _, before, after = prepare(tmp_path)

    before_ids = [
        entity["id"] for entity in before["entities"]
    ]

    after_ids = [
        entity["id"] for entity in after["entities"]
    ]

    assert before_ids == after_ids


def test_geometry_statements_unchanged(tmp_path):
    _, _, before, after = prepare(tmp_path)

    for original, cleaned in zip(
        before["entities"], after["entities"]
    ):
        if original["type"] != "PRODUCT":
            assert (
                original["statement"]
                == cleaned["statement"]
            )


def test_product_references_unchanged(tmp_path):
    _, _, before, after = prepare(tmp_path)

    original_product = next(
        entity for entity in before["entities"]
        if entity["type"] == "PRODUCT"
    )

    cleaned_product = next(
        entity for entity in after["entities"]
        if entity["type"] == "PRODUCT"
    )

    references = re.compile(r"#\d+")

    assert references.findall(
        original_product["statement"]
    ) == references.findall(
        cleaned_product["statement"]
    )


def test_header_unchanged(tmp_path):
    source, output, _, _ = prepare(tmp_path)

    original = source.read_bytes()
    cleaned = output.read_bytes()

    assert original.split(b"DATA;", 1)[0] == (
        cleaned.split(b"DATA;", 1)[0]
    )


def test_source_file_unchanged(tmp_path):
    source = tmp_path / "original.step"
    output = tmp_path / "cleaned.step"

    source.write_text(SAMPLE, encoding="latin-1")
    original_bytes = source.read_bytes()

    STEPProductAnonymizer("test-secret").process(
        source, output
    )

    assert source.read_bytes() == original_bytes
    assert output.exists()


def test_rejects_overwriting_source(tmp_path):
    source = tmp_path / "original.step"
    source.write_text(SAMPLE, encoding="latin-1")

    with pytest.raises(ValueError):
        STEPProductAnonymizer("test-secret").process(
            source, source
        )
