import json
import math
import subprocess
import tempfile
from pathlib import Path

import plotly.graph_objects as go


MAX_INPUT_BYTES = 64 * 1024 * 1024
MAX_MESH_BYTES = 32 * 1024 * 1024
MAX_VERTICES = 200_000
MAX_TRIANGLES = 200_000


class MeshPreviewError(Exception):
    """A STEP visualization could not be generated."""


def validate_mesh(mesh):
    """Validate mesh coordinates and triangle indices."""

    vertices = mesh.get("vertices")
    triangles = mesh.get("triangles")

    if not isinstance(vertices, list):
        raise MeshPreviewError("Invalid vertices.")

    if not isinstance(triangles, list):
        raise MeshPreviewError("Invalid triangles.")

    if not 0 < len(vertices) <= MAX_VERTICES:
        raise MeshPreviewError("Vertex limit exceeded or empty mesh.")

    if not 0 < len(triangles) <= MAX_TRIANGLES:
        raise MeshPreviewError("Triangle limit exceeded or empty mesh.")

    for vertex in vertices:
        if not isinstance(vertex, list) or len(vertex) != 3:
            raise MeshPreviewError("Invalid vertex.")

        for value in vertex:
            if type(value) not in (int, float):
                raise MeshPreviewError("Invalid coordinate.")

            if not math.isfinite(value):
                raise MeshPreviewError("Non-finite coordinate.")

    for triangle in triangles:
        if not isinstance(triangle, list) or len(triangle) != 3:
            raise MeshPreviewError("Invalid triangle.")

        for index in triangle:
            if type(index) is not int:
                raise MeshPreviewError("Invalid triangle index.")

            if not 0 <= index < len(vertices):
                raise MeshPreviewError("Triangle index out of range.")

    return mesh


def build_step_mesh(data, freecad_cmd=None, timeout=60):
    """Generate a temporary visualization mesh using FreeCAD."""

    from studio_backend import find_freecad

    if not isinstance(data, bytes):
        raise MeshPreviewError("Expected STEP file bytes.")

    if not 0 < len(data) <= MAX_INPUT_BYTES:
        raise MeshPreviewError("Invalid STEP file size.")

    command = freecad_cmd or find_freecad()

    if not command:
        raise MeshPreviewError("FreeCAD was not detected.")

    with tempfile.TemporaryDirectory(
        prefix="machina_mesh_"
    ) as directory:

        directory = Path(directory)

        input_path = directory / "model.step"
        output_path = directory / "mesh.json"
        launcher_path = directory / "mesh_worker.py"

        input_path.write_bytes(data)

        launcher = f"""
import json
import math
import Part

shape = Part.read({str(input_path)!r})

if shape.isNull() or not shape.Faces:
    raise ValueError("No importable faces.")

if len(shape.Faces) > 20000:
    raise ValueError("Face limit exceeded.")

bounds = shape.BoundBox

size = max(
    bounds.XLength,
    bounds.YLength,
    bounds.ZLength,
)

if not math.isfinite(size) or size <= 0:
    raise ValueError("Invalid model dimensions.")

tolerance = max(0.001, size / 500.0)

vertices, triangles = shape.tessellate(tolerance)

if not 0 < len(vertices) <= {MAX_VERTICES}:
    raise ValueError("Vertex limit exceeded.")

if not 0 < len(triangles) <= {MAX_TRIANGLES}:
    raise ValueError("Triangle limit exceeded.")

mesh = {{
    "vertices": [
        [float(v.x), float(v.y), float(v.z)]
        for v in vertices
    ],
    "triangles": [
        [int(index) for index in triangle]
        for triangle in triangles
    ],
}}

with open({str(output_path)!r}, "w", encoding="utf-8") as target:
    json.dump(mesh, target, allow_nan=False)
"""

        launcher_path.write_text(
            launcher,
            encoding="utf-8",
        )

        try:
            completed = subprocess.run(
                [
                    str(command),
                    "-c",
                    str(launcher_path),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                timeout=timeout,
                check=False,
            )

        except subprocess.TimeoutExpired:
            raise MeshPreviewError(
                "FreeCAD mesh generation timed out."
            ) from None

        except OSError:
            raise MeshPreviewError(
                "Unable to launch FreeCAD."
            ) from None

        if completed.returncode != 0:
            raise MeshPreviewError(
                "FreeCAD could not generate the mesh."
            )

        if not output_path.is_file():
            raise MeshPreviewError("Mesh output was not generated.")

        if output_path.stat().st_size > MAX_MESH_BYTES:
            raise MeshPreviewError("Mesh output is too large.")

        try:
            mesh = json.loads(
                output_path.read_text(encoding="utf-8")
            )

            if not isinstance(mesh, dict):
                raise MeshPreviewError("Invalid mesh output.")

        except (OSError, ValueError):
            raise MeshPreviewError(
                "Unable to read mesh output."
            ) from None

        return validate_mesh(mesh)


def make_step_figure(mesh, color="#2dd4bf", height=600):
    """Create an interactive, proportional CAD visualization."""

    validate_mesh(mesh)

    x, y, z = zip(*mesh["vertices"])
    i, j, k = zip(*mesh["triangles"])

    figure = go.Figure(
        data=[
            go.Mesh3d(
                x=x,
                y=y,
                z=z,
                i=i,
                j=j,
                k=k,
                color=color,
                opacity=1.0,
                flatshading=True,
                hoverinfo="skip",
                lighting=dict(
                    ambient=0.55,
                    diffuse=0.85,
                    specular=0.35,
                    roughness=0.5,
                ),
            )
        ]
    )

    figure.update_layout(
        template="plotly_dark",
        paper_bgcolor="#142335",
        plot_bgcolor="#142335",
        font=dict(color="#e2e8f0"),
        height=height,
        margin=dict(l=12, r=12, t=20, b=12),
        scene=dict(
            aspectmode="data",
            bgcolor="#142335",
            dragmode="orbit",
            xaxis=dict(backgroundcolor="#101e2e", gridcolor="#3d5369", showbackground=True, zerolinecolor="#64748b"),
            yaxis=dict(backgroundcolor="#101e2e", gridcolor="#3d5369", showbackground=True, zerolinecolor="#64748b"),
            zaxis=dict(backgroundcolor="#101e2e", gridcolor="#3d5369", showbackground=True, zerolinecolor="#64748b"),
            xaxis_title="X (mm)",
            yaxis_title="Y (mm)",
            zaxis_title="Z (mm)",
            camera=dict(
                eye=dict(x=2.8, y=2.8, z=2.1),
                projection=dict(type="perspective")
            ),
        ),
    )

    return figure
