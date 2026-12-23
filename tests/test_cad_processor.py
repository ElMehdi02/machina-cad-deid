
import ezdxf

from src.cad_processor import CADProcessor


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
