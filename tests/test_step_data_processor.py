
import pytest

from src.step_data_processor import STEPDataProcessor


def make_step(path, data):
    content = f"""ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('Test'),'2;1');
FILE_NAME('test.step','2026-12-24',
('Test'),('Test'),'Exporter','CAD','');
FILE_SCHEMA(('AUTOMOTIVE_DESIGN'));
ENDSEC;
DATA;
{data}
ENDSEC;
END-ISO-10303-21;
"""
    path.write_text(content, encoding="latin-1")


def test_multiline_entities(tmp_path):
    source = tmp_path / "multiline.step"

    make_step(
        source,
        """#1=PRODUCT(
'PART-123',
'Example Bracket',
'Engineering description',
()
);
#2=CARTESIAN_POINT('',(10.,20.,30.));
""",
    )

    result = STEPDataProcessor().parse(source)

    assert result["entity_count"] == 2
    assert result["entities"][0]["type"] == "PRODUCT"
    assert "PART-123" in result["entities"][0]["strings"]


def test_escaped_quotes(tmp_path):
    source = tmp_path / "quotes.step"

    make_step(
        source,
        "#1=PRODUCT('PART','John''s Bracket','',());",
    )

    result = STEPDataProcessor().parse(source)

    assert "John's Bracket" in (
        result["entities"][0]["strings"]
    )


def test_semicolon_inside_string(tmp_path):
    source = tmp_path / "semicolon.step"

    make_step(
        source,
        "#1=PRODUCT('A','Part; Version 2','',());",
    )

    result = STEPDataProcessor().parse(source)

    assert result["entity_count"] == 1
    assert "Part; Version 2" in (
        result["entities"][0]["strings"]
    )


def test_duplicate_entities_rejected(tmp_path):
    source = tmp_path / "duplicate.step"

    make_step(
        source,
        """#1=CARTESIAN_POINT('',(0.,0.,0.));
#1=CARTESIAN_POINT('',(1.,0.,0.));
""",
    )

    with pytest.raises(ValueError):
        STEPDataProcessor().parse(source)
