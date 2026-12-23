
from src.pseudonymizer import Pseudonymizer


def make_anonymizer():
    return Pseudonymizer("fictional-test-secret")


def test_consistent_replacement():
    anonymizer = make_anonymizer()

    first = anonymizer.anonymize_text(
        "john@example.com"
    )
    second = anonymizer.anonymize_text(
        "john@example.com"
    )

    assert first == second
    assert "john@example.com" not in first


def test_different_identifiers():
    anonymizer = make_anonymizer()

    first = anonymizer.anonymize_text(
        "john@example.com"
    )
    second = anonymizer.anonymize_text(
        "jane@example.com"
    )

    assert first != second


def test_preserve_engineering_data():
    anonymizer = make_anonymizer()

    original = "Material: Aluminum 6061, Dimension: 120 mm"
    result = anonymizer.anonymize_text(original)

    assert result == original


def test_replacement_across_documents():
    anonymizer = make_anonymizer()

    document_one = "Contact: john@example.com"
    document_two = "Owner: john@example.com"

    result_one = anonymizer.anonymize_text(document_one)
    result_two = anonymizer.anonymize_text(document_two)

    replacement = anonymizer.replace_identifier(
        "EMAIL", "john@example.com"
    )

    assert replacement in result_one
    assert replacement in result_two


def test_project_replacement():
    anonymizer = make_anonymizer()

    result = anonymizer.anonymize_text(
        "Project: PROJ-FALCON-2026"
    )

    assert "PROJ-FALCON-2026" not in result
    assert "PROJECT_" in result
