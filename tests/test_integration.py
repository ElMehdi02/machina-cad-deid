
import json

import ezdxf

from src.main import process_folder


def test_full_pipeline(tmp_path):
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "output"

    input_dir.mkdir()

    # Create a fictional engineering drawing.
    source = input_dir / "drawing.dxf"

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    msp.add_circle((20, 20), radius=5)
    msp.add_text("Email: engineer@example.com")
    msp.add_text("Material: Aluminum 6061")

    doc.saveas(source)

    # Create an unsupported file.
    (input_dir / "notes.txt").write_text(
        "Private notes",
        encoding="utf-8",
    )

    report = process_folder(
        input_dir,
        output_dir,
        "fictional-test-secret",
    )

    assert len(report["processed"]) == 1
    assert len(report["unsupported"]) == 1
    assert len(report["failed"]) == 0

    cleaned_path = output_dir / "drawing.dxf"
    assert cleaned_path.exists()
    assert not (output_dir / "notes.txt").exists()

    cleaned = ezdxf.readfile(cleaned_path)
    texts = [
        entity.dxf.text
        for entity in cleaned.modelspace().query("TEXT")
    ]

    content = "\n".join(texts)

    assert "engineer@example.com" not in content
    assert "redacted.invalid" in content
    assert "Aluminum 6061" in content

    circles = list(
        cleaned.modelspace().query("CIRCLE")
    )

    assert len(circles) == 1
    assert circles[0].dxf.radius == 5

    report_file = output_dir / "processing_report.json"
    assert report_file.exists()

    saved_report = json.loads(
        report_file.read_text(encoding="utf-8")
    )

    assert saved_report == report
