import base64
import json
import subprocess
import sys
import tempfile

from dataclasses import dataclass
from pathlib import Path


MAX_INPUT_BYTES = 8 * 1024 * 1024
MAX_ENTITIES = 5000
MAX_PREVIEW_BYTES = 8 * 1024 * 1024

SUPPORTED_TYPES = {
    "LINE",
    "CIRCLE",
    "ARC",
    "ELLIPSE",
    "LWPOLYLINE",
    "POINT",
    "TEXT",
    "MTEXT",
}


class DXFPreviewError(Exception):
    pass


@dataclass(frozen=True)
class DXFPreview:
    png: bytes
    eligible: int
    skipped: int


def render_worker(input_path, output_path, info_path):
    import ezdxf
    import matplotlib

    matplotlib.use("Agg")

    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    from ezdxf.addons.drawing.properties import LayoutProperties
    from ezdxf.addons.drawing.config import Configuration

    doc = ezdxf.readfile(input_path)
    msp = doc.modelspace()

    total = len(msp)

    if total > MAX_ENTITIES:
        raise DXFPreviewError("Too many DXF entities.")

    eligible = sum(
        entity.dxftype() in SUPPORTED_TYPES
        for entity in msp
    )

    if eligible == 0:
        raise DXFPreviewError(
            "No supported entities available."
        )

    fig = Figure(figsize=(10, 6), dpi=140)
    FigureCanvasAgg(fig)

    ax = fig.add_axes([0.04, 0.04, 0.92, 0.92])

    ctx = RenderContext(doc)

    properties = LayoutProperties.from_layout(msp)
    properties.set_colors("#142335")

    backend = MatplotlibBackend(ax)

    Frontend(ctx, backend, config=Configuration(min_lineweight=2.5)).draw_layout(
        msp,
        finalize=True,
        layout_properties=properties,
        filter_func=lambda entity: (
            entity.dxftype() in SUPPORTED_TYPES
        ),
    )

    fig.set_size_inches(10, 6, forward=False)
    ax.set_position([0.04, 0.04, 0.92, 0.92])
    ax.set_aspect("equal", adjustable="box")
    ax.set_axis_off()

    fig.savefig(
        output_path,
        dpi=140,
        facecolor="#142335",
        bbox_inches=None,
    )

    Path(info_path).write_text(
        json.dumps({
            "eligible": eligible,
            "skipped": total - eligible,
        }),
        encoding="utf-8",
    )


def build_dxf_preview(data: bytes, timeout=60):
    from PIL import Image

    if not data or len(data) > MAX_INPUT_BYTES:
        raise DXFPreviewError(
            "DXF exceeds the preview size limit "
            "or is empty."
        )

    with tempfile.TemporaryDirectory(
        prefix="machina_dxf_"
    ) as directory:

        root = Path(directory)

        source = root / "drawing.dxf"
        output = root / "preview.png"
        info = root / "info.json"

        source.write_bytes(data)

        try:
            completed = subprocess.run(
                [
                    sys.executable,
                    str(Path(__file__).resolve()),
                    str(source),
                    str(output),
                    str(info),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                timeout=timeout,
                check=False,
            )

        except subprocess.TimeoutExpired:
            raise DXFPreviewError(
                "DXF preview timed out."
            ) from None

        if (
            completed.returncode != 0
            or not output.is_file()
            or not info.is_file()
        ):
            raise DXFPreviewError(
                "DXF preview could not be generated."
            )

        if output.stat().st_size > MAX_PREVIEW_BYTES:
            raise DXFPreviewError(
                "Generated preview is too large."
            )

        with Image.open(output) as image:
            if (
                image.width > 2000
                or image.height > 2000
                or image.format != "PNG"
            ):
                raise DXFPreviewError(
                    "Unexpected preview dimensions or format."
                )

            image.verify()

        counts = json.loads(
            info.read_text(encoding="utf-8")
        )

        return DXFPreview(
            png=output.read_bytes(),
            eligible=counts["eligible"],
            skipped=counts["skipped"],
        )


def make_dxf_figure(preview: DXFPreview):
    import plotly.graph_objects as go

    encoded = base64.b64encode(
        preview.png
    ).decode("ascii")

    fig = go.Figure(
        go.Image(
            source="data:image/png;base64," + encoded,
            hoverinfo="skip",
        )
    )

    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#142335",
        plot_bgcolor="#142335",
        font=dict(color="#e2e8f0"),
        height=600,
        margin=dict(l=0, r=0, t=10, b=0),
        dragmode="pan",
        showlegend=False,
    )

    fig.update_xaxes(
        visible=False,
        constrain="domain",
    )

    fig.update_yaxes(
        visible=False,
        autorange="reversed",
        scaleanchor="x",
        scaleratio=1,
        constrain="domain",
    )

    return fig


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(
            "Usage: studio_dxf.py input output info"
        )

    render_worker(
        sys.argv[1],
        sys.argv[2],
        sys.argv[3],
    )
