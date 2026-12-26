from src.pseudonymizer import provenance_scope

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


def test_provenance_records_generated_identifier():
    anonymizer = make_anonymizer()

    with provenance_scope() as provenance:
        replacement = anonymizer.replace_identifier(
            "EMAIL",
            "john@example.com",
        )

        assert provenance.contains(
            "EMAIL",
            replacement,
        )

        assert provenance.count() == 1


def test_provenance_does_not_store_original_values():
    anonymizer = make_anonymizer()

    with provenance_scope() as provenance:
        anonymizer.anonymize_text(
            "john@example.com"
        )

        records = str(provenance.snapshot())

        assert "john@example.com" not in records
        assert "fictional-test-secret" not in records


def test_provenance_rejects_unknown_pseudonym():
    with provenance_scope() as provenance:
        assert not provenance.contains(
            "EMAIL",
            "email_0123456789abcdef@redacted.invalid",
        )


def test_provenance_deduplicates_records():
    anonymizer = make_anonymizer()

    with provenance_scope() as provenance:
        anonymizer.anonymize_text(
            "john@example.com"
        )

        anonymizer.anonymize_text(
            "john@example.com"
        )

        assert provenance.count() == 1


def test_provenance_isolated_between_operations():
    anonymizer = make_anonymizer()

    with provenance_scope() as first:
        replacement = anonymizer.replace_identifier(
            "EMAIL",
            "john@example.com",
        )

        assert first.contains(
            "EMAIL",
            replacement,
        )

    with provenance_scope() as second:
        assert second.count() == 0

        assert not second.contains(
            "EMAIL",
            replacement,
        )


def test_provenance_shared_between_processors():
    first = make_anonymizer()
    second = make_anonymizer()

    with provenance_scope() as provenance:
        first.replace_identifier(
            "EMAIL",
            "john@example.com",
        )

        second.replace_identifier(
            "PROJECT_ID",
            "PROJ-FALCON-2026",
        )

        assert provenance.count() == 2