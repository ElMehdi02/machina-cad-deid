
from contextlib import nullcontext
from unittest.mock import MagicMock

import pytest

import studio_geometry

from studio_geometry import (
    checked_number,
    geometry_rows,
    make_dimensions_chart,
    measure_step_pair,
    render_step_geometry_dashboard,
)


@pytest.fixture
def metrics():
    return {
        "geometry_preserved": True,
        "original": {
            "solid_count": 1,
            "valid": True,
            "volume": 100000.0,
            "surface_area": 16000.0,
            "bounding_box": {
                "x": 100.0,
                "y": 50.0,
                "z": 20.0,
            },
        },
        "cleaned": {
            "solid_count": 1,
            "valid": True,
            "volume": 100000.0,
            "surface_area": 16000.0,
            "bounding_box": {
                "x": 100.0,
                "y": 50.0,
                "z": 20.0,
            },
        },
    }


@pytest.mark.parametrize("value", [0, 1, 20.5, 100000.0])
def test_valid_measurements(value):
    assert checked_number(value) == value


@pytest.mark.parametrize(
    "value",
    [
        -1,
        -0.5,
        float("nan"),
        float("inf"),
        float("-inf"),
        "100",
        None,
        True,
        False,
    ],
)
def test_invalid_measurements_rejected(value):
    with pytest.raises(ValueError):
        checked_number(value)


def test_geometry_rows_matching(metrics):
    rows = geometry_rows(metrics)

    assert len(rows) == 6

    assert [row["Measurement"] for row in rows] == [
        "Solid count",
        "Volume",
        "Surface area",
        "Bounding box X",
        "Bounding box Y",
        "Bounding box Z",
    ]

    assert all(
        row["Difference"] == 0
        for row in rows
    )


def test_geometry_rows_changed_volume(metrics):
    metrics["cleaned"]["volume"] = 95000.0

    rows = geometry_rows(metrics)

    volume = next(
        row for row in rows
        if row["Measurement"] == "Volume"
    )

    assert volume["Original"] == 100000.0
    assert volume["Processed"] == 95000.0
    assert volume["Difference"] == -5000.0


def test_geometry_rows_changed_dimension(metrics):
    metrics["cleaned"]["bounding_box"]["x"] = 110.0

    rows = geometry_rows(metrics)

    x_row = next(
        row for row in rows
        if row["Measurement"] == "Bounding box X"
    )

    assert x_row["Difference"] == 10.0


def test_geometry_rows_invalid_measurement(metrics):
    metrics["cleaned"]["volume"] = float("nan")

    with pytest.raises(ValueError):
        geometry_rows(metrics)


def test_geometry_rows_missing_measurement(metrics):
    del metrics["cleaned"]["surface_area"]

    with pytest.raises(KeyError):
        geometry_rows(metrics)


def test_dimensions_chart(metrics):
    figure = make_dimensions_chart(metrics)

    assert len(figure.data) == 2

    assert figure.data[0].name == "Original"
    assert figure.data[1].name == "De-identified"

    assert list(figure.data[0].x) == ["X", "Y", "Z"]
    assert list(figure.data[0].y) == [100.0, 50.0, 20.0]
    assert list(figure.data[1].y) == [100.0, 50.0, 20.0]

    assert figure.layout.barmode == "group"


def test_dimensions_chart_invalid_value(metrics):
    metrics["cleaned"]["bounding_box"]["z"] = -20

    with pytest.raises(ValueError):
        make_dimensions_chart(metrics)


@pytest.mark.parametrize(
    "original, processed",
    [
        (b"", b"STEP"),
        (b"STEP", b""),
        (b"", b""),
    ],
)
def test_empty_step_rejected(original, processed):
    with pytest.raises(ValueError, match="Empty STEP"):
        measure_step_pair(original, processed)


@pytest.mark.parametrize(
    "original, processed",
    [
        (b"12345", b"1234"),
        (b"1234", b"12345"),
    ],
)
def test_step_size_limit(
    monkeypatch,
    original,
    processed,
):
    monkeypatch.setattr(
        studio_geometry,
        "MAX_STEP_BYTES",
        4,
    )

    with pytest.raises(ValueError, match="limit exceeded"):
        measure_step_pair(original, processed)


def test_measure_step_pair(monkeypatch, metrics):
    paths = []

    def fake_validator(before, after):
        assert before.read_bytes() == b"original STEP"
        assert after.read_bytes() == b"processed STEP"

        paths.extend([before, after])

        return {
            "status": "MATCHED_METRICS",
            "metrics": metrics,
        }

    monkeypatch.setattr(
        "src.freecad_validation_runner.validate_with_freecad",
        fake_validator,
    )

    result = measure_step_pair(
        b"original STEP",
        b"processed STEP",
    )

    assert result["status"] == "MATCHED_METRICS"
    assert result["metrics"] == metrics

    assert len(paths) == 2
    assert all(not path.exists() for path in paths)
    assert not paths[0].parent.exists()


def test_temporary_cleanup_after_failure(monkeypatch):
    paths = []

    def failing_validator(before, after):
        paths.extend([before, after])
        raise RuntimeError("Simulated validation failure")

    monkeypatch.setattr(
        "src.freecad_validation_runner.validate_with_freecad",
        failing_validator,
    )

    with pytest.raises(RuntimeError):
        measure_step_pair(b"original", b"processed")

    assert len(paths) == 2
    assert all(not path.exists() for path in paths)
    assert not paths[0].parent.exists()


@pytest.fixture
def fake_streamlit(monkeypatch):
    fake = MagicMock()

    fake.spinner.return_value = nullcontext()

    fake.columns.return_value = [
        MagicMock(),
        MagicMock(),
        MagicMock(),
    ]

    monkeypatch.setitem(
        __import__("sys").modules,
        "streamlit",
        fake,
    )

    return fake


def test_dashboard_matching(
    monkeypatch,
    metrics,
    fake_streamlit,
):
    monkeypatch.setattr(
        studio_geometry,
        "measure_step_pair",
        lambda *args: {
            "status": "MATCHED_METRICS",
            "metrics": metrics,
        },
    )

    render_step_geometry_dashboard(
        b"original",
        b"processed",
    )

    fake_streamlit.success.assert_called_once()
    fake_streamlit.table.assert_called_once()
    fake_streamlit.plotly_chart.assert_called_once()
    fake_streamlit.warning.assert_not_called()
    fake_streamlit.error.assert_not_called()

    table = fake_streamlit.table.call_args.args[0]

    assert len(table) == 6

    assert all(
        row["Difference"] == "0"
        for row in table
    )


@pytest.mark.parametrize(
    "status",
    [
        "NO_GEOMETRY",
        "ERROR",
        "PENDING_FREECAD",
        "UNKNOWN",
    ],
)
def test_dashboard_unverified(
    monkeypatch,
    fake_streamlit,
    status,
):
    monkeypatch.setattr(
        studio_geometry,
        "measure_step_pair",
        lambda *args: {"status": status},
    )

    render_step_geometry_dashboard(
        b"original",
        b"processed",
    )

    fake_streamlit.warning.assert_called_once()
    fake_streamlit.success.assert_not_called()
    fake_streamlit.table.assert_not_called()
    fake_streamlit.plotly_chart.assert_not_called()


def test_dashboard_failed_geometry(
    monkeypatch,
    fake_streamlit,
):
    monkeypatch.setattr(
        studio_geometry,
        "measure_step_pair",
        lambda *args: {"status": "FAILED"},
    )

    render_step_geometry_dashboard(
        b"original",
        b"processed",
    )

    fake_streamlit.error.assert_called_once()
    fake_streamlit.success.assert_not_called()
    fake_streamlit.table.assert_not_called()
    fake_streamlit.plotly_chart.assert_not_called()


@pytest.mark.parametrize(
    "problem",
    [
        "unconfirmed",
        "invalid_original",
        "invalid_processed",
        "invalid_measurement",
        "missing_measurement",
    ],
)
def test_dashboard_invalid_metrics(
    monkeypatch,
    metrics,
    fake_streamlit,
    problem,
):
    if problem == "unconfirmed":
        metrics["geometry_preserved"] = False

    elif problem == "invalid_original":
        metrics["original"]["valid"] = False

    elif problem == "invalid_processed":
        metrics["cleaned"]["valid"] = False

    elif problem == "invalid_measurement":
        metrics["cleaned"]["volume"] = float("nan")

    elif problem == "missing_measurement":
        del metrics["cleaned"]["volume"]

    monkeypatch.setattr(
        studio_geometry,
        "measure_step_pair",
        lambda *args: {
            "status": "MATCHED_METRICS",
            "metrics": metrics,
        },
    )

    render_step_geometry_dashboard(
        b"original",
        b"processed",
    )

    fake_streamlit.warning.assert_called_once()
    fake_streamlit.success.assert_not_called()
    fake_streamlit.table.assert_not_called()
    fake_streamlit.plotly_chart.assert_not_called()


def test_dashboard_validation_exception(
    monkeypatch,
    fake_streamlit,
):
    def fail(*args):
        raise RuntimeError("Validation unavailable")

    monkeypatch.setattr(
        studio_geometry,
        "measure_step_pair",
        fail,
    )

    render_step_geometry_dashboard(
        b"original",
        b"processed",
    )

    fake_streamlit.warning.assert_called_once()
    fake_streamlit.success.assert_not_called()
    fake_streamlit.table.assert_not_called()
    fake_streamlit.plotly_chart.assert_not_called()
