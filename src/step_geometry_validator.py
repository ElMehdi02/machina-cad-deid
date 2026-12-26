
import json
import sys
from pathlib import Path


class NoGeometryError(ValueError):
    """The STEP file has no importable solid geometry."""


class GeometryMismatchError(ValueError):
    """The cleaned geometry differs from the original."""


def inspect_geometry(path):
    """
    Inspect solid geometry inside a STEP file.

    This function must run inside FreeCAD's Python
    environment.
    """
    import FreeCAD
    import Part

    path = Path(path).resolve()

    if not path.is_file():
        raise FileNotFoundError(path)

    document = FreeCAD.newDocument("GeometryValidation")

    try:
        try:
            Part.insert(str(path), document.Name)
        except OSError as error:
            if "no shapes found in file" in str(error).lower():
                raise NoGeometryError(
                    "STEP file has no importable shapes."
                ) from error

            raise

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
            raise NoGeometryError(
                "STEP file has no importable solid geometry."
            )

        compound = Part.makeCompound(solids)
        bbox = compound.BoundBox

        return {
            "solid_count": len(solids),
            "valid": all(
                solid.isValid()
                for solid in solids
            ),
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
    """
    Compare geometry measurements.

    NoGeometryError:
        Original STEP file has no usable solids.

    GeometryMismatchError:
        Cleaned STEP file lost its geometry, or
        geometric measurements no longer match.
    """

    # Inspect the original STEP first.
    # NoGeometryError here means the original
    # cannot be geometrically verified.
    before = inspect_geometry(original)

    # A cleaned file with missing geometry must
    # never be reported as NO_GEOMETRY.
    try:
        after = inspect_geometry(cleaned)
    except NoGeometryError as error:
        raise GeometryMismatchError(
            "Cleaned STEP file lost its solid geometry."
        ) from error
    
    
    
    if not before["valid"]:
        raise GeometryMismatchError(
        "Invalid solid geometry in original STEP file."
    )

    if not after["valid"]:
        raise GeometryMismatchError(
        "Invalid solid geometry in cleaned STEP file."
    )

    
   

    if before["solid_count"] != after["solid_count"]:
        raise GeometryMismatchError(
            "Solid count changed."
        )

    for key in ("volume", "surface_area"):
        a = before[key]
        b = after[key]

        tolerance = max(
            1e-6,
            abs(a) * 1e-9,
        )

        if abs(a - b) > tolerance:
            raise GeometryMismatchError(
                f"{key} changed."
            )

    for axis in ("x", "y", "z"):
        a = before["bounding_box"][axis]
        b = after["bounding_box"][axis]

        if abs(a - b) > 1e-6:
            raise GeometryMismatchError(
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
