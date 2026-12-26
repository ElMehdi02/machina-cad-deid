
import ezdxf
import pytest

from src.cad_processor import (
    CADProcessor,
    read_raw_dxf_timestamps,
)


def test_cad_deidentification(tmp_path):
    source = tmp_path / "original.dxf"
    output = tmp_path / "cleaned.dxf"

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    msp.add_line((0, 0), (120, 0))
    msp.add_circle((60, 30), radius=10)

    msp.add_text("Email: john@example.com")
    msp.add_text("Project: PROJ-12345")
    msp.add_text("Material: Aluminum 6061")

    doc.saveas(source)

    processor = CADProcessor("fictional-test-key")
    count = processor.process(source, output)

    assert count == 2
    assert output.exists()

    cleaned = ezdxf.readfile(output)
    model = cleaned.modelspace()

    texts = [
        entity.dxf.text
        for entity in model.query("TEXT")
    ]

    combined = "\n".join(texts)

    assert "john@example.com" not in combined
    assert "PROJ-12345" not in combined
    assert "redacted.invalid" in combined
    assert "PROJECT_" in combined
    assert "Aluminum 6061" in combined

    lines = list(model.query("LINE"))
    circles = list(model.query("CIRCLE"))

    assert len(lines) == 1
    assert len(circles) == 1

    assert tuple(lines[0].dxf.start) == (
        0.0, 0.0, 0.0
    )

    assert tuple(lines[0].dxf.end) == (
        120.0, 0.0, 0.0
    )

    assert circles[0].dxf.radius == 10


def test_cad_sensitive_metadata_removed(tmp_path):
    source = tmp_path / "original.dxf"
    output = tmp_path / "cleaned.dxf"

    doc = ezdxf.new("R2010")

    doc.header["$LASTSAVEDBY"] = "Confidential Engineer"
    doc.header["$PROJECTNAME"] = "Private Customer Project"

    doc.modelspace().add_circle((10, 10), radius=5)

    doc.saveas(source)

    original = ezdxf.readfile(source)

    original_guid = original.header.get(
        "$FINGERPRINTGUID"
    )

    processor = CADProcessor("fictional-test-key")
    processor.process(source, output)

    cleaned = ezdxf.readfile(output)

    assert cleaned.header.get(
        "$PROJECTNAME"
    ) in ("", None)

    assert cleaned.header.get("$LASTSAVEDBY") in (
        "",
        None,
        "ezdxf",
        "Machina CAD De-ID",
    )

    assert cleaned.header.get(
        "$FINGERPRINTGUID"
    ) != original_guid

    assert cleaned.header.get(
        "$VERSIONGUID"
    ) != original.header.get("$VERSIONGUID")


def test_cad_block_text_anonymized(tmp_path):
    source = tmp_path / "original.dxf"
    output = tmp_path / "cleaned.dxf"

    doc = ezdxf.new("R2010")

    block = doc.blocks.new(name="TITLE_BLOCK")

    block.add_text("Email: engineer@example.com")
    block.add_text("Material: Aluminum 6061")
    block.add_line((0, 0), (100, 0))

    doc.modelspace().add_blockref(
        "TITLE_BLOCK",
        (0, 0),
    )

    doc.saveas(source)

    processor = CADProcessor("fictional-test-key")
    processor.process(source, output)

    cleaned = ezdxf.readfile(output)
    cleaned_block = cleaned.blocks.get("TITLE_BLOCK")

    combined = "\n".join(
        entity.dxf.text
        for entity in cleaned_block.query("TEXT")
    )

    assert "engineer@example.com" not in combined
    assert "redacted.invalid" in combined
    assert "Aluminum 6061" in combined

    lines = list(cleaned_block.query("LINE"))

    assert len(lines) == 1

    assert tuple(lines[0].dxf.start) == (
        0.0, 0.0, 0.0
    )

    assert tuple(lines[0].dxf.end) == (
        100.0, 0.0, 0.0
    )


def test_cad_formatted_mtext_rejected(tmp_path):
    source = tmp_path / "original.dxf"
    output = tmp_path / "cleaned.dxf"

    doc = ezdxf.new("R2010")

    doc.modelspace().add_mtext(
        r"{\C1;Email: engineer@example.com}"
    )

    doc.saveas(source)

    processor = CADProcessor("fictional-test-key")

    with pytest.raises(
        ValueError,
        match="Formatted MTEXT",
    ):
        processor.process(source, output)

    assert not output.exists()


def test_cad_timestamps_sanitized(tmp_path):
    source = tmp_path / "original.dxf"
    output = tmp_path / "cleaned.dxf"

    doc = ezdxf.new("R2010")
    doc.modelspace().add_circle((10, 10), radius=5)
    doc.saveas(source)

    processor = CADProcessor("fictional-test-key")
    processor.process(source, output)

    assert output.exists()

    # Read the actual stored timestamps.
    timestamps = read_raw_dxf_timestamps(output)

    for field in (
        "$TDCREATE",
        "$TDUPDATE",
        "$TDUCREATE",
        "$TDUUPDATE",
    ):
        assert field in timestamps

        assert timestamps[field] == pytest.approx(
            2440587.5,
            rel=0,
            abs=1e-6,
        )

    # Independently verify the drawing remains readable.
    cleaned = ezdxf.readfile(output)

    assert not cleaned.audit().has_errors

    circles = list(
        cleaned.modelspace().query("CIRCLE")
    )

    assert len(circles) == 1
    assert circles[0].dxf.radius == 5
