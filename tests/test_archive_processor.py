
from zipfile import ZipFile, ZIP_DEFLATED

import ezdxf
import pytest

from src.archive_processor import ArchiveProcessor


def test_archive_deidentification(tmp_path):
    source = tmp_path / "original.zip"
    output = tmp_path / "cleaned.zip"

    drawing = tmp_path / "drawing.dxf"

    # Create a fictional engineering drawing.
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    msp.add_circle((10, 10), radius=5)
    msp.add_text("Email: john@example.com")
    msp.add_text("Material: Aluminum 6061")

    doc.saveas(drawing)

    # Create a ZIP containing the original drawing.
    with ZipFile(source, "w", ZIP_DEFLATED) as archive:
        archive.write(
            drawing,
            arcname="drawing.dxf",
        )

    processor = ArchiveProcessor("fictional-test-key")

    count = processor.process(
        source,
        output,
    )

    assert count == 1
    assert output.exists()

    # Verify the cleaned ZIP.
    with ZipFile(output) as archive:
        assert archive.testzip() is None

        names = archive.namelist()

        # Original filenames must be anonymized.
        assert len(names) == 1
        assert names[0].startswith("FILE_")
        assert names[0].endswith(".dxf")
        assert names[0] != "drawing.dxf"

        assert names[0] == (
            processor.anonymize_member_name(
                "drawing.dxf"
            )
        )

        # Verify ZIP metadata was sanitized.
        member = archive.infolist()[0]

        assert member.date_time == (
            1980, 1, 1, 0, 0, 0
        )
        assert member.comment == b""
        assert archive.comment == b""
        assert member.extra == b""

        # Read using the anonymized filename.
        cleaned_path = tmp_path / "verified.dxf"

        cleaned_path.write_bytes(
            archive.read(names[0])
        )

    # Verify the processed DXF remains readable.
    cleaned_doc = ezdxf.readfile(cleaned_path)

    texts = [
        entity.dxf.text
        for entity in cleaned_doc.modelspace()
        if entity.dxftype() == "TEXT"
    ]

    combined_text = "\n".join(texts)

    # Sensitive identifier should be removed.
    assert "john@example.com" not in combined_text

    # Engineering material information remains.
    assert "Material: Aluminum 6061" in combined_text

    # Original geometry remains present.
    circles = [
        entity
        for entity in cleaned_doc.modelspace()
        if entity.dxftype() == "CIRCLE"
    ]

    assert len(circles) == 1
    assert circles[0].dxf.radius == 5


def test_archive_rejects_unsupported_files(tmp_path):
    source = tmp_path / "unsupported.zip"
    output = tmp_path / "cleaned.zip"

    with ZipFile(source, "w", ZIP_DEFLATED) as archive:
        archive.writestr(
            "private_notes.txt",
            "Confidential information",
        )

    processor = ArchiveProcessor("fictional-test-key")

    with pytest.raises(
        ValueError,
        match="Unsupported ZIP member",
    ):
        processor.process(
            source,
            output,
        )

    # Rejected archives must not be published.
    assert not output.exists()


def test_archive_rejects_unsafe_paths(tmp_path):
    source = tmp_path / "unsafe.zip"
    output = tmp_path / "cleaned.zip"

    # Attempt directory traversal.
    with ZipFile(source, "w", ZIP_DEFLATED) as archive:
        archive.writestr(
            "../private.dxf",
            "Unsafe archive content",
        )

    processor = ArchiveProcessor("fictional-test-key")

    with pytest.raises(
        ValueError,
        match="Unsafe ZIP entry path",
    ):
        processor.process(
            source,
            output,
        )

    # Unsafe archives must not be published.
    assert not output.exists()
def test_archive_rejects_duplicate_entries(tmp_path):
    source = tmp_path / "duplicate.zip"
    output = tmp_path / "cleaned.zip"

    with ZipFile(source, "w") as archive:
        archive.writestr("drawing.dxf", "sample")
        archive.writestr("drawing.dxf", "duplicate")

    processor = ArchiveProcessor("test-key")

    with pytest.raises(
        ValueError,
        match="Duplicate ZIP entry",
    ):
        processor.process(source, output)

    assert not output.exists()


def test_archive_rejects_symlinks(tmp_path):
    import stat
    from zipfile import ZipInfo

    source = tmp_path / "symlink.zip"
    output = tmp_path / "cleaned.zip"

    info = ZipInfo("drawing.dxf")
    info.create_system = 3
    info.external_attr = (
        stat.S_IFLNK | 0o777
    ) << 16

    with ZipFile(source, "w") as archive:
        archive.writestr(info, "private.dxf")

    processor = ArchiveProcessor("test-key")

    with pytest.raises(
        ValueError,
        match="ZIP symlinks unsupported",
    ):
        processor.process(source, output)

    assert not output.exists()


def test_archive_expanded_size_limit(
    tmp_path, monkeypatch
):
    source = tmp_path / "large.zip"
    output = tmp_path / "cleaned.zip"

    with ZipFile(source, "w") as archive:
        archive.writestr(
            "drawing.dxf",
            "A" * 200,
        )

    processor = ArchiveProcessor("test-key")

    monkeypatch.setattr(
        processor,
        "MAX_EXPANDED_SIZE",
        100,
    )

    with pytest.raises(
        ValueError,
        match="ZIP expands beyond",
    ):
        processor.process(source, output)

    assert not output.exists()


def test_archive_member_count_limit(
    tmp_path, monkeypatch
):
    source = tmp_path / "many_files.zip"
    output = tmp_path / "cleaned.zip"

    with ZipFile(source, "w") as archive:
        archive.writestr("first.dxf", "sample")
        archive.writestr("second.dxf", "sample")

    processor = ArchiveProcessor("test-key")

    monkeypatch.setattr(
        processor,
        "MAX_MEMBERS",
        1,
    )

    with pytest.raises(
        ValueError,
        match="Too many ZIP members",
    ):
        processor.process(source, output)

    assert not output.exists()
    
def test_archive_preserves_existing_output(tmp_path):
    source = tmp_path / "original.zip"
    output = tmp_path / "cleaned.zip"
    drawing = tmp_path / "drawing.dxf"

    doc = ezdxf.new("R2010")
    doc.modelspace().add_circle((0, 0), radius=5)
    doc.saveas(drawing)

    with ZipFile(source, "w") as archive:
        archive.write(drawing, "drawing.dxf")

    output.write_bytes(b"existing content")

    processor = ArchiveProcessor("test-key")

    with pytest.raises(FileExistsError):
        processor.process(source, output)

    assert output.read_bytes() == b"existing content"


def test_archive_failed_publish_leaves_no_output(
    tmp_path, monkeypatch
):
    source = tmp_path / "original.zip"
    output = tmp_path / "cleaned.zip"
    drawing = tmp_path / "drawing.dxf"

    doc = ezdxf.new("R2010")
    doc.modelspace().add_circle((0, 0), radius=5)
    doc.saveas(drawing)

    with ZipFile(source, "w") as archive:
        archive.write(drawing, "drawing.dxf")

    def failed_publish(*args, **kwargs):
        raise OSError("Simulated publishing failure")

    monkeypatch.setattr(
        "src.archive_processor.os.link",
        failed_publish,
    )

    processor = ArchiveProcessor("test-key")

    with pytest.raises(
        OSError,
        match="Simulated publishing failure",
    ):
        processor.process(source, output)

    assert not output.exists()
    assert not list(
        tmp_path.glob(".machina_publish_*")
    )
    
def test_archive_preserves_existing_output(tmp_path):
    source = tmp_path / "original.zip"
    output = tmp_path / "cleaned.zip"
    drawing = tmp_path / "drawing.dxf"

    doc = ezdxf.new("R2010")
    doc.modelspace().add_circle((0, 0), radius=5)
    doc.saveas(drawing)

    with ZipFile(source, "w") as archive:
        archive.write(drawing, "drawing.dxf")

    output.write_bytes(b"existing content")

    processor = ArchiveProcessor("test-key")

    with pytest.raises(FileExistsError):
        processor.process(source, output)

    assert output.read_bytes() == b"existing content"


def test_archive_failed_publish_leaves_no_output(
    tmp_path, monkeypatch
):
    source = tmp_path / "original.zip"
    output = tmp_path / "cleaned.zip"
    drawing = tmp_path / "drawing.dxf"

    doc = ezdxf.new("R2010")
    doc.modelspace().add_circle((0, 0), radius=5)
    doc.saveas(drawing)

    with ZipFile(source, "w") as archive:
        archive.write(drawing, "drawing.dxf")

    def failed_publish(*args, **kwargs):
        raise OSError("Simulated publishing failure")

    monkeypatch.setattr(
        "src.archive_processor.os.link",
        failed_publish,
    )

    processor = ArchiveProcessor("test-key")

    with pytest.raises(
        OSError,
        match="Simulated publishing failure",
    ):
        processor.process(source, output)

    assert not output.exists()
    assert not list(
        tmp_path.glob(".machina_publish_*")
    )