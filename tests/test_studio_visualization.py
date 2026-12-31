from io import BytesIO
from pathlib import Path

import ezdxf
import pytest


@pytest.fixture
def synthetic_dxf(tmp_path):

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    msp.add_lwpolyline(
        [
            (0, 0),
            (100, 0),
            (100, 50),
            (0, 50),
        ],
        close=True,
    )

    msp.add_circle(
        (50, 25),
        radius=8,
    )

    msp.add_text(
        "Email: john@example.com",
        dxfattribs={
            "height": 2.5,
            "insert": (0, 65),
        },
    )

    msp.add_text(
        "Project: PROJ-12345",
        dxfattribs={
            "height": 2.5,
            "insert": (0, 60),
        },
    )

    msp.add_text(
        "Material: Aluminum 6061",
        dxfattribs={
            "height": 2.5,
            "insert": (0, 55),
        },
    )

    path = tmp_path / "synthetic.dxf"

    doc.saveas(path)

    return path


def test_dxf_preview(synthetic_dxf):

    pytest.importorskip("matplotlib")
    pytest.importorskip("plotly")

    from PIL import Image
    from studio_dxf import build_dxf_preview

    preview = build_dxf_preview(
        synthetic_dxf.read_bytes()
    )

    assert preview.eligible == 5
    assert preview.skipped == 0

    with Image.open(BytesIO(preview.png)) as image:
        assert image.format == "PNG"
        assert image.width > 0
        assert image.height > 0

        # Reject an entirely blank preview.
        extrema = image.convert("L").getextrema()
        assert extrema[0] < extrema[1]


def test_dxf_plotly_figure(synthetic_dxf):

    pytest.importorskip("matplotlib")
    pytest.importorskip("plotly")

    from studio_dxf import (
        build_dxf_preview,
        make_dxf_figure,
    )

    preview = build_dxf_preview(
        synthetic_dxf.read_bytes()
    )

    figure = make_dxf_figure(preview)

    assert len(figure.data) == 1
    assert figure.data[0].type == "image"

    assert figure.data[0].source.startswith(
        "data:image/png;base64,"
    )


def test_empty_dxf_rejected():

    from studio_dxf import (
        build_dxf_preview,
        DXFPreviewError,
    )

    with pytest.raises(DXFPreviewError):
        build_dxf_preview(b"")


def test_invalid_dxf_rejected():

    pytest.importorskip("matplotlib")

    from studio_dxf import (
        build_dxf_preview,
        DXFPreviewError,
    )

    with pytest.raises(DXFPreviewError):
        build_dxf_preview(b"This is not a DXF file.")


def test_dxf_geometry_preservation(synthetic_dxf, tmp_path):

    from studio_backend import (
        Upload,
        run_batch,
        new_run_key,
    )

    result = run_batch(
        [
            Upload(
                "synthetic.dxf",
                synthetic_dxf.read_bytes(),
            )
        ],
        new_run_key(),
    )

    artifacts = [
        item
        for item in result.artifacts
        if item.path.lower().endswith(".dxf")
    ]

    assert len(artifacts) == 1

    target = tmp_path / "processed.dxf"
    target.write_bytes(artifacts[0].content)

    before = ezdxf.readfile(synthetic_dxf)
    after = ezdxf.readfile(target)

    before_msp = before.modelspace()
    after_msp = after.modelspace()

    assert len(before_msp) == len(after_msp) == 5

    before_circle = before_msp.query("CIRCLE")[0]
    after_circle = after_msp.query("CIRCLE")[0]

    assert tuple(before_circle.dxf.center) == tuple(
        after_circle.dxf.center
    )

    assert before_circle.dxf.radius == after_circle.dxf.radius

    before_polyline = before_msp.query("LWPOLYLINE")[0]
    after_polyline = after_msp.query("LWPOLYLINE")[0]

    assert list(before_polyline.get_points("xyseb")) == list(
        after_polyline.get_points("xyseb")
    )

    assert before_polyline.closed == after_polyline.closed

    text = " ".join(
        entity.dxf.text
        for entity in after_msp.query("TEXT")
    )

    assert "john@example.com" not in text
    assert "PROJ-12345" not in text
    assert "Aluminum 6061" in text


@pytest.mark.parametrize(
    "filename,expected",
    [
        ("model.step", "step"),
        ("model.stp", "step"),
        ("drawing.dxf", "dxf"),
        ("document.pdf", "pdf"),
        ("image.png", "png"),
        ("image.jpeg", "jpeg"),
        ("archive.zip", None),
    ],
)
def test_comparison_formats(filename, expected):

    pytest.importorskip("streamlit")

    from studio_compare import file_kind

    assert file_kind(filename) == expected