
"""Generate synthetic STEP models inside FreeCAD."""

import json
import sys
from pathlib import Path


def generate_models(output_dir):
    import FreeCAD
    import Part

    from FreeCAD import Vector

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    models = {
        "box": Part.makeBox(100, 50, 20),

        "cylinder": Part.makeCylinder(20, 60),

        "sphere": Part.makeSphere(25),

        "drilled_block": Part.makeBox(
            100, 60, 20
        ).cut(
            Part.makeCylinder(
                10, 30, Vector(50, 30, -5)
            )
        ),

        "bracket": Part.makeBox(
            80, 30, 10
        ).fuse(
            Part.makeBox(10, 30, 60)
        ).removeSplitter(),

        "multiple_solids": Part.makeCompound([
            Part.makeBox(30, 30, 20),
            Part.makeCylinder(
                10, 40, Vector(70, 15, 0)
            ),
        ]),
    }

    controls = {
        "changed_box": Part.makeBox(
            110, 50, 20
        ),

        "missing_solid": Part.makeBox(
            30, 30, 20
        ),
    }

    manifest = {
        "freecad_version": list(FreeCAD.Version()),
        "models": [],
        "controls": [],
    }

    def export_model(name, shape, control=False):
        if shape.isNull() or not shape.isValid():
            raise RuntimeError(
                f"Invalid generated shape: {name}"
            )

        document = FreeCAD.newDocument(
            f"Benchmark_{name}"
        )

        try:
            obj = document.addObject(
                "Part::Feature",
                "BenchmarkPart",
            )

            obj.Label = (
                f"PROJ-BENCHMARK-{name.upper()}"
            )

            obj.Shape = shape
            document.recompute()

            destination = output_dir / f"{name}.step"

            Part.export(
                [obj],
                str(destination),
            )

            if not destination.is_file():
                raise RuntimeError(
                    "STEP export failed."
                )

            bbox = shape.BoundBox

            return {
                "name": name,
                "filename": destination.name,
                "control": control,
                "solid_count": len(shape.Solids),
                "face_count": len(shape.Faces),
                "edge_count": len(shape.Edges),
                "volume": shape.Volume,
                "surface_area": shape.Area,
                "bounding_box": {
                    "x": bbox.XLength,
                    "y": bbox.YLength,
                    "z": bbox.ZLength,
                },
                "valid": shape.isValid(),
            }

        finally:
            FreeCAD.closeDocument(document.Name)

    for name, shape in models.items():
        manifest["models"].append(
            export_model(name, shape)
        )

    for name, shape in controls.items():
        manifest["controls"].append(
            export_model(
                name,
                shape,
                control=True,
            )
        )

    manifest_path = output_dir / "manifest.json"

    manifest_path.write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8",
    )

    return manifest


if __name__ == "__main__":
    generate_models(sys.argv[1])
