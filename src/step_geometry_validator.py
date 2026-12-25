
import json
import sys
from pathlib import Path


def inspect_geometry(path):
    import FreeCAD
    import Part

    path = Path(path).resolve()

    if not path.is_file():
        raise FileNotFoundError(path)

    document = FreeCAD.newDocument("GeometryValidation")

    try:
        Part.insert(str(path), document.Name)
        document.recompute()

        shapes = [
            obj.Shape
            for obj in document.Objects
            if hasattr(obj, "Shape")
            and not obj.Shape.isNull()
        ]

        solids = [
            solid
            for shape in shapes
            for solid in shape.Solids
        ]

        if not solids:
            raise ValueError("No solid geometry found.")

        compound = Part.makeCompound(solids)
        bbox = compound.BoundBox

        return {
            "solid_count": len(solids),
            "valid": all(s.isValid() for s in solids),
            "volume": compound.Volume,
            "surface_area": compound.Area,
            "bounding_box": {
                "x": bbox.XLength,
                "y": bbox.YLength,
                "z": bbox.ZLength,
            },
        }
    finally:
        FreeCAD.closeDocument(document.Name)


def compare_geometry(original, cleaned):
    before = inspect_geometry(original)
    after = inspect_geometry(cleaned)

    if not before["valid"] or not after["valid"]:
        raise ValueError("Invalid solid geometry.")

    if before["solid_count"] != after["solid_count"]:
        raise ValueError("Solid count changed.")

    for key in ("volume", "surface_area"):
        a = before[key]
        b = after[key]

        if abs(a - b) > max(1e-6, abs(a) * 1e-9):
            raise ValueError(f"{key} changed.")

    for axis in ("x", "y", "z"):
        a = before["bounding_box"][axis]
        b = after["bounding_box"][axis]

        if abs(a - b) > 1e-6:
            raise ValueError(
                f"Bounding box changed on axis {axis}."
            )

    return {
        "geometry_preserved": True,
        "original": before,
        "cleaned": after,
    }


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(
            "Usage: validator.py original.step cleaned.step"
        )

    result = compare_geometry(
        sys.argv[1],
        sys.argv[2],
    )

    print(json.dumps(result, indent=2))
