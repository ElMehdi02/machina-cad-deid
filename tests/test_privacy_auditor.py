
import pytest

from src.privacy_auditor import PrivacyAuditor


def test_detects_email():
    report = PrivacyAuditor().audit_text(
        "Engineer: john@example.com"
    )

    assert report["finding_count"] == 1
    assert report["findings"][0]["category"] == "EMAIL"


def test_detects_phone():
    report = PrivacyAuditor().audit_text(
        "Phone: 412-555-0198"
    )

    assert report["finding_count"] == 1
    assert report["findings"][0]["category"] == "PHONE"


def test_detects_project_identifier():
    report = PrivacyAuditor().audit_text(
        "Project: PROJ-FALCON-2026"
    )

    assert report["finding_count"] == 1
    assert (
        report["findings"][0]["category"]
        == "PROJECT_ID"
    )


def test_detects_multiple_identifiers():
    report = PrivacyAuditor().audit_text(
        "Email john@example.com\n"
        "Phone 412-555-0198\n"
        "Project PROJ-FALCON-2026"
    )

    assert report["finding_count"] == 3
    assert report["status"] == "REVIEW_REQUIRED"


def test_preserves_engineering_measurements():
    report = PrivacyAuditor().audit_text(
        "Material: Aluminum 6061\n"
        "Dimension: 120 mm\n"
        "Volume: 100000 mm3"
    )

    assert report["finding_count"] == 0
    assert report["status"] == "NO_PATTERN_MATCHES"


def test_no_sensitive_values_in_report():
    secret = "john@example.com"

    report = PrivacyAuditor().audit_text(
        f"Engineer: {secret}"
    )

    assert secret not in str(report)


def test_file_audit(tmp_path):
    source = tmp_path / "sample.step"
    source.write_text(
        "ISO-10303-21;\n"
        "Engineer: john@example.com\n",
        encoding="latin-1",
    )

    report = PrivacyAuditor().audit_file(source)

    assert report["filename"] == "sample.step"
    assert report["finding_count"] == 1


def test_unsupported_file_rejected(tmp_path):
    source = tmp_path / "model.bin"
    source.write_bytes(b"binary data")

    with pytest.raises(ValueError):
        PrivacyAuditor().audit_file(source)
