from pathlib import Path

import json
from types import SimpleNamespace

from src import freecad_validation_runner as runner


def make_files(tmp_path):
    original = tmp_path / "original.step"
    cleaned = tmp_path / "cleaned.step"

    original.write_text(
        "Original test content",
        encoding="utf-8",
    )

    cleaned.write_text(
        "Cleaned test content",
        encoding="utf-8",
    )

    return original, cleaned


def test_missing_freecad_returns_pending(
    tmp_path, monkeypatch
):
    original, cleaned = make_files(tmp_path)

    monkeypatch.setattr(
        runner,
        "find_freecad_command",
        lambda: None,
    )

    result = runner.validate_with_freecad(
        original, cleaned
    )

    assert result["status"] == "PENDING_FREECAD"


def test_successful_validation(
    tmp_path, monkeypatch
):
    original, cleaned = make_files(tmp_path)

    def fake_run(command, **kwargs):
        report_path = Path(command[-1]).parent / "result.json"

        report = {
            "status": "MATCHED_METRICS",
            "original_sha256": runner.sha256_file(original),
            "cleaned_sha256": runner.sha256_file(cleaned),
            "metrics": {
                "geometry_preserved": True,
            },
        }

        with open(
            report_path, "w", encoding="utf-8"
        ) as destination:
            json.dump(report, destination)

        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(
        runner.subprocess,
        "run",
        fake_run,
    )

    result = runner.validate_with_freecad(
        original,
        cleaned,
        freecad_cmd="fake-freecad",
    )

    assert result["status"] == "MATCHED_METRICS"


def test_failed_geometry_comparison(
    tmp_path, monkeypatch
):
    original, cleaned = make_files(tmp_path)

    def fake_run(command, **kwargs):
        report = {
            "status": "FAILED",
            "original_sha256": runner.sha256_file(original),
            "cleaned_sha256": runner.sha256_file(cleaned),
        }

        with open(
            Path(command[-1]).parent / "result.json", "w", encoding="utf-8"
        ) as destination:
            json.dump(report, destination)

        return SimpleNamespace(returncode=1)

    monkeypatch.setattr(
        runner.subprocess,
        "run",
        fake_run,
    )

    result = runner.validate_with_freecad(
        original,
        cleaned,
        freecad_cmd="fake-freecad",
    )

    assert result["status"] == "FAILED"


def test_missing_validation_report(
    tmp_path, monkeypatch
):
    original, cleaned = make_files(tmp_path)

    monkeypatch.setattr(
        runner.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=1
        ),
    )

    result = runner.validate_with_freecad(
        original,
        cleaned,
        freecad_cmd="fake-freecad",
    )

    assert result["status"] == "ERROR"


def test_missing_input_rejected(tmp_path):
    import pytest

    with pytest.raises(FileNotFoundError):
        runner.validate_with_freecad(
            tmp_path / "missing.step",
            tmp_path / "other.step",
        )
