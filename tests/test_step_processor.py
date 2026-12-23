
import pytest

from src.step_processor import STEPProcessor


def test_step_inspection(tmp_path):
    source = tmp_path / "sample.step"

    source.write_text(
        """ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('Test'),'2;1');
FILE_NAME('sample.step','2026-12-23',
('John Smith'),('ABC Manufacturing'),
'Exporter','CAD Software','');
FILE_SCHEMA(('AUTOMOTIVE_DESIGN'));
ENDSEC;
DATA;
#1=CARTESIAN_POINT('',(0.,0.,0.));
#2=CARTESIAN_POINT('',(10.,0.,0.));
ENDSEC;
END-ISO-10303-21;
""",
        encoding="utf-8",
    )

    result = STEPProcessor().inspect(source)

    assert result["header_present"]
    assert result["data_present"]
    assert result["entity_count"] == 2
    assert not result["duplicate_entity_ids"]


def test_step_rejects_invalid_file(tmp_path):
    source = tmp_path / "invalid.step"
    source.write_text("Not a STEP file")

    with pytest.raises(ValueError):
        STEPProcessor().inspect(source)
