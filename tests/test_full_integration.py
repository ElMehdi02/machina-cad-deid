import pytest
from pathlib import Path

from src.main import (
    process_folder,
    anonymized_step_name,
)


@pytest.fixture(autouse=True)
def mock_freecad_validation(monkeypatch):
    """
    Keep integration tests deterministic.

    Actual FreeCAD validation is tested separately.
    """
    def fake_validation(
        original,
        cleaned,
        freecad_cmd=None,
    ):
        return {
            "status": "PENDING_FREECAD",
            "reason": "Mocked for integration testing",
        }

    monkeypatch.setattr(
        "src.main.validate_with_freecad",
        fake_validation,
    )


SAMPLE_STEP = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('Test model'),'2;1');
FILE_NAME(
    'private_bracket.step',
    '2026-12-25T12:00:00',
    ('Test Author'),
    ('Test Organization'),
    'Test Software',
    'Test System',
    'Authorized'
);
FILE_SCHEMA(('AUTOMOTIVE_DESIGN'));
ENDSEC;
DATA;
#1=PRODUCT(
    'PROJ-FALCON-2026',
    'Private Bracket',
    'Contact engineer@example.com',
    ()
);
ENDSEC;
END-ISO-10303-21;
"""


def test_step_enters_review_workflow(tmp_path):
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "output"

    input_dir.mkdir()

    source = input_dir / "private_bracket.step"
    source.write_text(
        SAMPLE_STEP,
        encoding="latin-1",
    )

    report = process_folder(
        input_dir,
        output_dir,
        "fictional-test-secret",
    )

    assert len(report["review_required"]) == 1
    assert len(report["failed"]) == 0

    item = report["review_required"][0]

    assert item["status"] == "REVIEW_REQUIRED"
    assert (
        item["geometry_validation"]
        == "PENDING_FREECAD"
    )

    assert item["output"].startswith(
        "review_required/"
    )

    assert "private_bracket" not in item["output"]

    cleaned = output_dir / item["output"]

    assert cleaned.is_file()


def test_invalid_step_rejected(tmp_path):
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "output"

    input_dir.mkdir()

    source = input_dir / "broken.step"
    source.write_text(
        "This is not a STEP file.",
        encoding="utf-8",
    )

    report = process_folder(
        input_dir,
        output_dir,
        "fictional-test-secret",
    )

    assert len(report["failed"]) == 1
    assert len(report["review_required"]) == 0

    assert report["failed"][0]["error"] == "ValueError"


def test_original_step_not_modified(tmp_path):
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "output"

    input_dir.mkdir()

    source = input_dir / "original.step"
    source.write_text(
        SAMPLE_STEP,
        encoding="latin-1",
    )

    original_bytes = source.read_bytes()

    process_folder(
        input_dir,
        output_dir,
        "fictional-test-secret",
    )

    assert source.read_bytes() == original_bytes


def test_anonymized_names_distinguish_paths():
    key = "fictional-test-secret"

    first = anonymized_step_name(
        Path("project_a/part.step"),
        key,
    )

    second = anonymized_step_name(
        Path("project_b/part.step"),
        key,
    )

    assert first != second
    assert first.endswith(".step")
    assert second.endswith(".step")


def test_report_contains_no_original_step_name(
    tmp_path,
):
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "output"

    input_dir.mkdir()

    source = input_dir / "secret_customer.step"
    source.write_text(
        SAMPLE_STEP,
        encoding="latin-1",
    )

    process_folder(
        input_dir,
        output_dir,
        "fictional-test-secret",
    )

    report_path = (
        output_dir / "processing_report.json"
    )

    report_text = report_path.read_text(
        encoding="utf-8"
    )

    assert "secret_customer.step" not in report_text
    assert "secret_customer" not in report_text
    assert "fictional-test-secret" not in report_text


def test_no_step_auto_approved(tmp_path):
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "output"

    input_dir.mkdir()

    source = input_dir / "test.step"
    source.write_text(
        SAMPLE_STEP,
        encoding="latin-1",
    )

    report = process_folder(
        input_dir,
        output_dir,
        "fictional-test-secret",
    )

    assert not any(
        item["type"] == "step"
        for item in report["processed"]
    )

    for item in report["review_required"]:
        assert item["status"] == "REVIEW_REQUIRED"
        assert (
            item["geometry_validation"]
            == "PENDING_FREECAD"
        )
