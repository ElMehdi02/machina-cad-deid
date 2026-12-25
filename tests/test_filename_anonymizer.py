
import pytest

from src.filename_anonymizer import FilenameAnonymizer


def test_filename_is_anonymized():
    anonymizer = FilenameAnonymizer("test-secret")

    result = anonymizer.anonymize_name(
        "confidential_bracket.step"
    )

    assert result.startswith("FILE_")
    assert result.endswith(".step")
    assert "confidential" not in result


def test_same_filename_same_identifier():
    anonymizer = FilenameAnonymizer("test-secret")

    first = anonymizer.anonymize_name("part.step")
    second = anonymizer.anonymize_name("part.step")

    assert first == second


def test_different_names_have_different_ids():
    anonymizer = FilenameAnonymizer("test-secret")

    first = anonymizer.anonymize_name("part_a.step")
    second = anonymizer.anonymize_name("part_b.step")

    assert first != second


def test_extension_is_preserved():
    anonymizer = FilenameAnonymizer("test-secret")

    assert anonymizer.anonymize_name(
        "drawing.pdf"
    ).endswith(".pdf")


def test_unsupported_extension_rejected():
    anonymizer = FilenameAnonymizer("test-secret")

    with pytest.raises(ValueError):
        anonymizer.anonymize_name("model.exe")


def test_missing_secret_rejected():
    with pytest.raises(ValueError):
        FilenameAnonymizer("")


def test_output_path(tmp_path):
    anonymizer = FilenameAnonymizer("test-secret")

    result = anonymizer.output_path(
        "private_part.step",
        tmp_path
    )

    assert result.parent == tmp_path
    assert result.suffix == ".step"
    assert result.name.startswith("FILE_")
