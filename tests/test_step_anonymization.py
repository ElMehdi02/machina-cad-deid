
from src.step_processor import anonymize_step_header


SAMPLE = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('Synthetic test'),'2;1');
FILE_NAME('private.step','2026-12-23T12:00:00',
('John Smith'),('ABC Manufacturing'),
'Private Exporter','Private CAD System','Approved');
FILE_SCHEMA(('AUTOMOTIVE_DESIGN'));
ENDSEC;
DATA;
#1=CARTESIAN_POINT('',(0.,0.,0.));
#2=CARTESIAN_POINT('',(10.,0.,0.));
ENDSEC;
END-ISO-10303-21;
"""


def test_step_header_deidentification(tmp_path):
    source = tmp_path / "original.step"
    destination = tmp_path / "cleaned.step"

    source.write_text(SAMPLE, encoding="latin-1")

    anonymize_step_header(
        source, destination, "fictional-test-secret"
    )

    result = destination.read_text(encoding="latin-1")

    assert "John Smith" not in result
    assert "ABC Manufacturing" not in result
    assert "private.step" not in result
    assert "Private Exporter" not in result

    assert "AUTHOR_" in result
    assert "ORGANIZATION_" in result


def test_step_geometry_text_unchanged(tmp_path):
    source = tmp_path / "original.step"
    destination = tmp_path / "cleaned.step"

    source.write_text(SAMPLE, encoding="latin-1")

    anonymize_step_header(
        source, destination, "fictional-test-secret"
    )

    cleaned = destination.read_text(encoding="latin-1")

    original_data = SAMPLE.split("DATA;", 1)[1]
    cleaned_data = cleaned.split("DATA;", 1)[1]

    assert original_data == cleaned_data


def test_consistent_step_pseudonyms(tmp_path):
    source = tmp_path / "original.step"
    first = tmp_path / "first.step"
    second = tmp_path / "second.step"

    source.write_text(SAMPLE, encoding="latin-1")

    anonymize_step_header(source, first, "test-key")
    anonymize_step_header(source, second, "test-key")

    assert first.read_bytes() == second.read_bytes()
