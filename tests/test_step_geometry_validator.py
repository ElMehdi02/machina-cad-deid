
import pytest

from src.step_geometry_validator import compare_geometry


def test_identical_geometry_passes(monkeypatch):
    geometry = {
        "solid_count": 1,
        "valid": True,
        "volume": 100000.0,
        "surface_area": 16000.0,
        "bounding_box": {
            "x": 100.0,
            "y": 50.0,
            "z": 20.0,
        },
    }

    monkeypatch.setattr(
        "src.step_geometry_validator.inspect_geometry",
        lambda path: geometry.copy(),
    )

    result = compare_geometry(
        "original.step",
        "cleaned.step",
    )

    assert result["geometry_preserved"] is True


def test_changed_volume_rejected(monkeypatch):
    original = {
        "solid_count": 1,
        "valid": True,
        "volume": 100000.0,
        "surface_area": 16000.0,
        "bounding_box": {
            "x": 100.0,
            "y": 50.0,
            "z": 20.0,
        },
    }

    modified = {
        **original,
        "volume": 110000.0,
    }

    def fake_inspect(path):
        return (
            original
            if path == "original.step"
            else modified
        )

    monkeypatch.setattr(
        "src.step_geometry_validator.inspect_geometry",
        fake_inspect,
    )

    with pytest.raises(ValueError, match="volume changed"):
        compare_geometry(
            "original.step",
            "cleaned.step",
        )


def test_changed_solid_count_rejected(monkeypatch):
    original = {
        "solid_count": 1,
        "valid": True,
        "volume": 100000.0,
        "surface_area": 16000.0,
        "bounding_box": {
            "x": 100.0,
            "y": 50.0,
            "z": 20.0,
        },
    }

    modified = {
        **original,
        "solid_count": 2,
    }

    def fake_inspect(path):
        return (
            original
            if path == "original.step"
            else modified
        )

    monkeypatch.setattr(
        "src.step_geometry_validator.inspect_geometry",
        fake_inspect,
    )

    with pytest.raises(
        ValueError,
        match="Solid count changed",
    ):
        compare_geometry(
            "original.step",
            "cleaned.step",
        )


def test_changed_bounding_box_rejected(monkeypatch):
    original = {
        "solid_count": 1,
        "valid": True,
        "volume": 100000.0,
        "surface_area": 16000.0,
        "bounding_box": {
            "x": 100.0,
            "y": 50.0,
            "z": 20.0,
        },
    }

    modified = {
        **original,
        "bounding_box": {
            "x": 101.0,
            "y": 50.0,
            "z": 20.0,
        },
    }

    def fake_inspect(path):
        return (
            original
            if path == "original.step"
            else modified
        )

    monkeypatch.setattr(
        "src.step_geometry_validator.inspect_geometry",
        fake_inspect,
    )

    with pytest.raises(
        ValueError,
        match="Bounding box changed",
    ):
        compare_geometry(
            "original.step",
            "cleaned.step",
        )


def test_invalid_geometry_rejected(monkeypatch):
    geometry = {
        "solid_count": 1,
        "valid": False,
        "volume": 100000.0,
        "surface_area": 16000.0,
        "bounding_box": {
            "x": 100.0,
            "y": 50.0,
            "z": 20.0,
        },
    }

    monkeypatch.setattr(
        "src.step_geometry_validator.inspect_geometry",
        lambda path: geometry.copy(),
    )

    with pytest.raises(
        ValueError,
        match="Invalid solid geometry",
    ):
        compare_geometry(
            "original.step",
            "cleaned.step",
        )

def test_original_without_geometry(monkeypatch):
    from src.step_geometry_validator import (
        NoGeometryError,
        compare_geometry,
    )

    def fake_inspect(path):
        if path == "original.step":
            raise NoGeometryError("No solid geometry found.")
        raise AssertionError("Cleaned file should not be inspected")

    monkeypatch.setattr(
        "src.step_geometry_validator.inspect_geometry",
        fake_inspect,
    )

    with pytest.raises(NoGeometryError):
        compare_geometry("original.step", "cleaned.step")


def test_cleaned_geometry_loss_rejected(monkeypatch):
    from src.step_geometry_validator import (
        NoGeometryError,
        GeometryMismatchError,
        compare_geometry,
    )

    valid_geometry = {
        "solid_count": 1,
        "valid": True,
        "volume": 100000.0,
        "surface_area": 16000.0,
        "bounding_box": {
            "x": 100.0,
            "y": 50.0,
            "z": 20.0,
        },
    }

    def fake_inspect(path):
        if path == "original.step":
            return valid_geometry.copy()

        raise NoGeometryError("No solid geometry found.")

    monkeypatch.setattr(
        "src.step_geometry_validator.inspect_geometry",
        fake_inspect,
    )

    with pytest.raises(
        GeometryMismatchError,
        match="lost its solid geometry",
    ):
        compare_geometry("original.step", "cleaned.step")
