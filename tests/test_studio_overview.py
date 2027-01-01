
"""Tests for the historical benchmark overview."""

import json
from unittest.mock import MagicMock

import pytest

import studio_overview
from studio_overview import (
    format_percentage,
    render_overview,
)


@pytest.mark.parametrize(
    "value, expected",
    [
        (0, "0.00%"),
        (100, "100.00%"),
        (99.5465, "99.55%"),
        (97.5556, "97.56%"),
        (98.5410, "98.54%"),
    ],
)
def test_format_percentage(value, expected):

    assert format_percentage(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        -1,
        101,
        float("nan"),
        float("inf"),
        float("-inf"),
        None,
        "99.55",
        True,
        False,
        [],
        {},
    ],
)
def test_invalid_percentage(value):

    with pytest.raises(ValueError):
        format_percentage(value)


@pytest.fixture
def mock_streamlit(monkeypatch):

    mock = MagicMock()

    mock.columns.return_value = [
        MagicMock(),
        MagicMock(),
        MagicMock(),
        MagicMock(),
    ]

    monkeypatch.setattr(
        studio_overview,
        "st",
        mock,
    )

    return mock


def test_valid_benchmark(tmp_path, mock_streamlit):

    path = tmp_path / "benchmark_summary.json"

    data = {
        "figure_tables": {
            "02_holdout_overall": [
                {
                    "metric": "Precision",
                    "rate_percent": 99.5465,
                },
                {
                    "metric": "Recall",
                    "rate_percent": 97.5556,
                },
                {
                    "metric": "F1 score",
                    "rate_percent": 98.5410,
                },
            ]
        }
    }

    path.write_text(
        json.dumps(data),
        encoding="utf-8",
    )

    render_overview(path)

    mock_streamlit.columns.assert_called_once_with(4)

    columns = mock_streamlit.columns.return_value

    expected = [
        ("Holdout precision", "99.55%"),
        ("Holdout recall", "97.56%"),
        ("Holdout F1 score", "98.54%"),
        ("Processing mode", "Hosted"),
    ]

    for column, (label, value) in zip(columns, expected):

        column.metric.assert_called_once()

        args = column.metric.call_args.args

        assert args == (label, value)

    mock_streamlit.info.assert_not_called()


def test_missing_benchmark(tmp_path, mock_streamlit):

    render_overview(tmp_path / "missing.json")

    mock_streamlit.info.assert_called_once()
    mock_streamlit.columns.assert_not_called()


@pytest.mark.parametrize(
    "content",
    [
        "",
        "invalid json",
        "{}",
        "null",
        "[]",
        '{"figure_tables": {}}',
    ],
)
def test_invalid_benchmark(
    tmp_path,
    mock_streamlit,
    content,
):

    path = tmp_path / "invalid.json"

    path.write_text(
        content,
        encoding="utf-8",
    )

    render_overview(path)

    mock_streamlit.info.assert_called_once()
    mock_streamlit.columns.assert_not_called()


def test_invalid_benchmark_percentage(
    tmp_path,
    mock_streamlit,
):

    path = tmp_path / "benchmark.json"

    data = {
        "figure_tables": {
            "02_holdout_overall": [
                {
                    "metric": "Precision",
                    "rate_percent": 150,
                },
                {
                    "metric": "Recall",
                    "rate_percent": 97.56,
                },
                {
                    "metric": "F1 score",
                    "rate_percent": 98.54,
                },
            ]
        }
    }

    path.write_text(
        json.dumps(data),
        encoding="utf-8",
    )

    render_overview(path)

    mock_streamlit.info.assert_called_once()
    mock_streamlit.columns.assert_not_called()
