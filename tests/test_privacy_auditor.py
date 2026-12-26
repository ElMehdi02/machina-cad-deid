
import shutil

import fitz
import pytest

from PIL import Image
from PIL.PngImagePlugin import PngInfo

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

    assert report["filename"] == "REDACTED"
    assert report["extension"] == ".step"
    assert report["finding_count"] == 1


def test_unsupported_file_rejected(tmp_path):
    source = tmp_path / "model.bin"

    source.write_bytes(b"binary data")

    with pytest.raises(ValueError):
        PrivacyAuditor().audit_file(source)


def test_detects_account_number():
    report = PrivacyAuditor().audit_text(
        "Account: 12345678"
    )

    assert any(
        item["category"] == "ACCOUNT"
        for item in report["findings"]
    )

    assert report["status"] == "REVIEW_REQUIRED"


def test_detects_website():
    report = PrivacyAuditor().audit_text(
        "Website: https://private-company.example"
    )

    assert any(
        item["category"] == "WEBSITE"
        for item in report["findings"]
    )


def test_confidential_filename_not_exposed(tmp_path):
    source = (
        tmp_path / "confidential_customer.step"
    )

    source.write_text(
        "Material: Aluminum 6061",
        encoding="utf-8",
    )

    report = PrivacyAuditor().audit_file(source)

    assert source.name not in str(report)
    assert "confidential_customer" not in str(report)


def test_utf16_text_audit(tmp_path):
    source = tmp_path / "document.txt"

    source.write_text(
        "Engineer: john@example.com",
        encoding="utf-16",
    )

    report = PrivacyAuditor().audit_file(source)

    assert report["finding_count"] == 1
    assert report["status"] == "REVIEW_REQUIRED"


def test_generated_pseudonyms_not_auto_trusted():
    report = PrivacyAuditor().audit_text(
        "email_0123456789abcdef@redacted.invalid"
    )

    assert report["status"] == "REVIEW_REQUIRED"

    assert report["finding_count"] >= 1


def test_pdf_content_audit(tmp_path):
    source = tmp_path / "document.pdf"

    with fitz.open() as document:
        page = document.new_page()

        page.insert_text(
            (72, 72),
            "Engineer: john@example.com",
        )

        document.save(source)

    report = PrivacyAuditor().audit_file(source)

    assert report["status"] == "REVIEW_REQUIRED"

    assert any(
        item["category"] == "EMAIL"
        for item in report["findings"]
    )

    assert "john@example.com" not in str(report)


@pytest.mark.skipif(
    shutil.which("tesseract") is None,
    reason="Tesseract OCR is not installed",
)
def test_image_metadata_audit(tmp_path):
    source = tmp_path / "document.png"

    image = Image.new(
        "RGB",
        (600, 400),
        "white",
    )

    metadata = PngInfo()

    metadata.add_text(
        "Author",
        "Confidential Engineer",
    )

    image.save(
        source,
        pnginfo=metadata,
    )

    report = PrivacyAuditor().audit_file(source)

    assert report["status"] == "REVIEW_REQUIRED"

    assert any(
        item["category"] == "IMAGE_TEXT_METADATA"
        for item in report["findings"]
    )

    assert "Confidential Engineer" not in str(report)


def test_dxf_numeric_properties_not_flagged(tmp_path):
    source = tmp_path / "drawing.dxf"

    source.write_text(
        "0\nSECTION\n"
        "2\nENTITIES\n"
        "91\n-1234567890\n"
        "93\n-1234567890\n"
        "94\n-1234567890\n"
        "0\nENDSEC\n"
        "0\nEOF\n",
        encoding="utf-8",
    )

    report = PrivacyAuditor().audit_file(source)

    assert report["finding_count"] == 0


def test_dxf_real_phone_still_detected(tmp_path):
    source = tmp_path / "drawing.dxf"

    source.write_text(
        "0\nSECTION\n"
        "2\nENTITIES\n"
        "0\nTEXT\n"
        "1\nPhone: 412-555-0198\n"
        "0\nENDSEC\n"
        "0\nEOF\n",
        encoding="utf-8",
    )

    report = PrivacyAuditor().audit_file(source)

    assert report["finding_count"] == 1
    assert report["findings"][0]["category"] == "PHONE"


def test_dxf_numeric_text_still_detected(tmp_path):
    source = tmp_path / "drawing.dxf"

    source.write_text(
        "0\nSECTION\n"
        "2\nENTITIES\n"
        "0\nTEXT\n"
        "1\n4125550198\n"
        "0\nENDSEC\n"
        "0\nEOF\n",
        encoding="utf-8",
    )

    report = PrivacyAuditor().audit_file(source)

    assert report["finding_count"] == 1
    assert report["status"] == "REVIEW_REQUIRED"

def test_zip_audit_clean_content(tmp_path):
    from zipfile import ZipFile, ZipInfo

    source = tmp_path / "clean.zip"

    info = ZipInfo(
        "FILE_0123456789abcdef01234567.dxf",
        date_time=(1980, 1, 1, 0, 0, 0),
    )

    content = (
        "0\nSECTION\n"
        "2\nENTITIES\n"
        "0\nTEXT\n"
        "1\nMaterial: Aluminum 6061\n"
        "0\nENDSEC\n"
        "0\nEOF\n"
    )

    with ZipFile(source, "w") as archive:
        archive.writestr(info, content)

    report = PrivacyAuditor().audit_file(source)

    assert report["finding_count"] == 0
    assert report["status"] == "NO_PATTERN_MATCHES"


def test_zip_audit_detects_sensitive_content(tmp_path):
    from zipfile import ZipFile, ZipInfo

    source = tmp_path / "sensitive.zip"

    info = ZipInfo(
        "FILE_0123456789abcdef01234567.dxf"
    )

    content = (
        "0\nSECTION\n"
        "2\nENTITIES\n"
        "0\nTEXT\n"
        "1\nEmail: john@example.com\n"
        "0\nENDSEC\n"
        "0\nEOF\n"
    )

    with ZipFile(source, "w") as archive:
        archive.writestr(info, content)

    report = PrivacyAuditor().audit_file(source)

    assert report["status"] == "REVIEW_REQUIRED"

    assert any(
        item["category"] == "EMAIL"
        for item in report["findings"]
    )

    assert "john@example.com" not in str(report)


def test_zip_audit_detects_metadata(tmp_path):
    from zipfile import ZipFile, ZipInfo

    source = tmp_path / "metadata.zip"

    info = ZipInfo(
        "confidential_drawing.dxf",
        date_time=(2026, 1, 1, 0, 0, 0),
    )

    info.comment = b"Private engineering project"

    content = "0\nEOF\n"

    with ZipFile(source, "w") as archive:
        archive.comment = b"Confidential archive"
        archive.writestr(info, content)

    report = PrivacyAuditor().audit_file(source)

    categories = {
        item["category"]
        for item in report["findings"]
    }

    assert "ZIP_FILENAME_REVIEW" in categories
    assert "ZIP_MEMBER_COMMENT" in categories
    assert "ZIP_ARCHIVE_COMMENT" in categories
    assert "ZIP_TIMESTAMP" in categories

    assert "confidential_drawing" not in str(report)


def test_zip_audit_rejects_unsafe_path(tmp_path):
    from zipfile import ZipFile
    import pytest

    source = tmp_path / "unsafe.zip"

    with ZipFile(source, "w") as archive:
        archive.writestr(
            "../private.dxf",
            "0\nEOF\n",
        )

    with pytest.raises(
        ValueError,
        match="Unsafe ZIP entry",
    ):
        PrivacyAuditor().audit_file(source)


def test_zip_audit_rejects_nested_archive(tmp_path):
    from zipfile import ZipFile
    import pytest

    source = tmp_path / "nested.zip"

    with ZipFile(source, "w") as archive:
        archive.writestr(
            "nested.zip",
            b"nested archive",
        )

    with pytest.raises(
        ValueError,
        match="Unsupported ZIP member",
    ):
        PrivacyAuditor().audit_file(source)
        
def test_audit_registered_pseudonym():
    from src.pseudonymizer import (
        Pseudonymizer,
        provenance_scope,
    )

    anonymizer = Pseudonymizer("test-key")

    with provenance_scope() as provenance:
        replacement = anonymizer.replace_identifier(
            "EMAIL",
            "john@example.com",
        )

        auditor = PrivacyAuditor(
            provenance=provenance
        )

        report = auditor.audit_text(replacement)

        assert report["finding_count"] == 1

        assert (
            report["findings"][0]["classification"]
            == "REGISTERED_PSEUDONYM"
        )

        assert report["status"] == "REVIEW_REQUIRED"


def test_audit_unregistered_pseudonym():
    from src.pseudonymizer import provenance_scope

    with provenance_scope() as provenance:
        auditor = PrivacyAuditor(
            provenance=provenance
        )

        report = auditor.audit_text(
            "email_0123456789abcdef@redacted.invalid"
        )

        assert report["status"] == "REVIEW_REQUIRED"

        assert (
            report["findings"][0]["classification"]
            == "UNVERIFIED"
        )


def test_audit_original_identifier_still_flagged():
    from src.pseudonymizer import (
        Pseudonymizer,
        provenance_scope,
    )

    anonymizer = Pseudonymizer("test-key")

    with provenance_scope() as provenance:
        anonymizer.replace_identifier(
            "EMAIL",
            "john@example.com",
        )

        auditor = PrivacyAuditor(
            provenance=provenance
        )

        report = auditor.audit_text(
            "john@example.com"
        )

        assert report["status"] == "REVIEW_REQUIRED"

        assert (
            report["findings"][0]["classification"]
            == "UNVERIFIED"
        )


def test_audit_without_provenance():
    report = PrivacyAuditor().audit_text(
        "email_0123456789abcdef@redacted.invalid"
    )

    assert report["status"] == "REVIEW_REQUIRED"

    assert (
        report["findings"][0]["classification"]
        == "UNVERIFIED"
    )
    
def test_zip_preserves_registered_provenance(tmp_path):
    from zipfile import ZipFile, ZipInfo
    from src.pseudonymizer import (
        Pseudonymizer,
        provenance_scope,
    )

    source = tmp_path / "registered.zip"

    info = ZipInfo(
        "FILE_0123456789abcdef01234567.dxf"
    )

    with provenance_scope() as provenance:
        replacement = Pseudonymizer(
            "test-key"
        ).replace_identifier(
            "EMAIL",
            "john@example.com",
        )

        content = (
            "0\nSECTION\n"
            "2\nENTITIES\n"
            "0\nTEXT\n"
            f"1\n{replacement}\n"
            "0\nENDSEC\n"
            "0\nEOF\n"
        )

        with ZipFile(source, "w") as archive:
            archive.writestr(info, content)

        report = PrivacyAuditor(
            provenance=provenance
        ).audit_file(source)

        assert any(
            item["category"] == "EMAIL"
            and item["classification"]
            == "REGISTERED_PSEUDONYM"
            and item["member_index"] == 0
            for item in report["findings"]
        )

        assert report["status"] == "REVIEW_REQUIRED"


def test_zip_preserves_unverified_classification(tmp_path):
    from zipfile import ZipFile, ZipInfo

    source = tmp_path / "unverified.zip"

    info = ZipInfo(
        "FILE_0123456789abcdef01234567.dxf"
    )

    content = (
        "0\nSECTION\n"
        "2\nENTITIES\n"
        "0\nTEXT\n"
        "1\njohn@example.com\n"
        "0\nENDSEC\n"
        "0\nEOF\n"
    )

    with ZipFile(source, "w") as archive:
        archive.writestr(info, content)

    report = PrivacyAuditor().audit_file(source)

    assert any(
        item["category"] == "EMAIL"
        and item["classification"] == "UNVERIFIED"
        for item in report["findings"]
    )

    assert report["status"] == "REVIEW_REQUIRED"
    assert "john@example.com" not in str(report)
    
def test_audit_international_uk_phone():
    report = PrivacyAuditor().audit_text(
        "Contact: +44 20 7946 0958"
    )

    assert any(
        item["category"] == "PHONE"
        for item in report["findings"]
    )


def test_audit_international_french_phone():
    report = PrivacyAuditor().audit_text(
        "Contact: +33 1 99 00 12 34"
    )

    assert any(
        item["category"] == "PHONE"
        for item in report["findings"]
    )


def test_audit_alphanumeric_account():
    report = PrivacyAuditor().audit_text(
        "ACCOUNT-AB123456"
    )

    assert any(
        item["category"] == "ACCOUNT"
        for item in report["findings"]
    )


def test_audit_prj_identifier():
    report = PrivacyAuditor().audit_text(
        "PRJ-ALPHA-2027"
    )

    assert any(
        item["category"] == "PROJECT_ID"
        for item in report["findings"]
    )


def test_audit_registered_phone_pseudonym():
    from src.pseudonymizer import (
        Pseudonymizer,
        provenance_scope,
    )

    with provenance_scope() as provenance:
        replacement = Pseudonymizer(
            "test-key"
        ).replace_identifier(
            "PHONE",
            "412-555-0198",
        )

        report = PrivacyAuditor(
            provenance=provenance
        ).audit_text(replacement)

        assert any(
            item["category"] == "PHONE"
            and item["classification"]
            == "REGISTERED_PSEUDONYM"
            for item in report["findings"]
        )


def test_audit_registered_account_pseudonym():
    from src.pseudonymizer import (
        Pseudonymizer,
        provenance_scope,
    )

    with provenance_scope() as provenance:
        replacement = Pseudonymizer(
            "test-key"
        ).replace_identifier(
            "ACCOUNT",
            "ACCOUNT-AB123456",
        )

        report = PrivacyAuditor(
            provenance=provenance
        ).audit_text(replacement)

        assert any(
            item["category"] == "ACCOUNT"
            and item["classification"]
            == "REGISTERED_PSEUDONYM"
            for item in report["findings"]
        )


def test_audit_unknown_phone_pseudonym():
    report = PrivacyAuditor().audit_text(
        "PHONE_0123456789abcdef"
    )

    assert report["status"] == "REVIEW_REQUIRED"

    assert any(
        item["category"] == "PHONE"
        and item["classification"] == "UNVERIFIED"
        for item in report["findings"]
    )


def test_audit_unknown_account_pseudonym():
    report = PrivacyAuditor().audit_text(
        "ACCOUNT_0123456789abcdef"
    )

    assert report["status"] == "REVIEW_REQUIRED"

    assert any(
        item["category"] == "ACCOUNT"
        and item["classification"] == "UNVERIFIED"
        for item in report["findings"]
    )
    

@pytest.mark.parametrize(
    "text, category, expected",
    [
        (
            "Telephone: +44 (20) 7946 0950",
            "PHONE",
            "+44 (20) 7946 0950",
        ),
        (
            "Telephone: 020 7946 0951",
            "PHONE",
            "020 7946 0951",
        ),
        (
            "Reference: (https://example.com/a,b).",
            "WEBSITE",
            "https://example.com/a,b",
        ),
        (
            "Reference: (https://example.org/path;version=2).",
            "WEBSITE",
            "https://example.org/path;version=2",
        ),
        (
            "PROJECT: NEPTUNE",
            "PROJECT_ID",
            "PROJECT: NEPTUNE",
        ),
        (
            "Project ID: AURORA-2028",
            "PROJECT_ID",
            "Project ID: AURORA-2028",
        ),
        (
            "Project: PRJ-STEEL-2028",
            "PROJECT_ID",
            "PRJ-STEEL-2028",
        ),
        (
            "ACCOUNT-AB-123456",
            "ACCOUNT",
            "ACCOUNT-AB-123456",
        ),
        (
            "ACCOUNT_ID_987654",
            "ACCOUNT",
            "ACCOUNT_ID_987654",
        ),
        (
            "Account: ACCT-12345",
            "ACCOUNT",
            "ACCT-12345",
        ),
    ],
)
def test_extended_privacy_detection(
    text, category, expected
):
    report = PrivacyAuditor().audit_text(text)

    matches = [
        item
        for item in report["findings"]
        if item["category"] == category
    ]

    assert len(matches) == 1

    finding = matches[0]

    assert (
        text[finding["start"]:finding["end"]]
        == expected
    )

    assert finding["classification"] == "UNVERIFIED"
    assert report["status"] == "REVIEW_REQUIRED"
    assert expected not in str(report)


@pytest.mark.parametrize(
    "category, original, template",
    [
        (
            "EMAIL",
            "engineer@example.com",
            "Email: {}",
        ),
        (
            "PHONE",
            "+44 20 7946 0950",
            "Telephone: {}",
        ),
        (
            "PROJECT_ID",
            "PROJ-ALPHA-2028",
            "Project: {}",
        ),
        (
            "ACCOUNT",
            "ACCT-12345678",
            "Account: {}",
        ),
        (
            "WEBSITE",
            "https://example.org/private",
            "Reference: ({}).",
        ),
    ],
)
def test_registered_pseudonym_with_context(
    category, original, template
):
    from src.pseudonymizer import (
        Pseudonymizer,
        provenance_scope,
    )

    with provenance_scope() as provenance:
        replacement = Pseudonymizer(
            "fictional-test-key"
        ).replace_identifier(
            category,
            original,
        )

        text = template.format(replacement)

        report = PrivacyAuditor(
            provenance=provenance
        ).audit_text(text)

        matches = [
            item
            for item in report["findings"]
            if item["category"] == category
        ]

        assert len(matches) == 1

        finding = matches[0]

        assert (
            finding["classification"]
            == "REGISTERED_PSEUDONYM"
        )

        assert (
            text[finding["start"]:finding["end"]]
            == replacement
        )

        assert report["status"] == "REVIEW_REQUIRED"
        assert replacement not in str(report)


def test_auditor_remains_conservative():
    report = PrivacyAuditor().audit_text(
        "Volume: 9876543210 mm3"
    )

    assert report["status"] == "REVIEW_REQUIRED"

    assert any(
        item["category"] == "PHONE"
        and item["classification"] == "UNVERIFIED"
        for item in report["findings"]
    )


def test_audit_repeated_identifiers():
    text = (
        "Primary: engineer@example.org; "
        "Backup: engineer@example.org"
    )

    report = PrivacyAuditor().audit_text(text)

    assert report["finding_count"] == 2

    first, second = report["findings"]

    assert first["start"] != second["start"]

    assert (
        first["classification"]
        == second["classification"]
        == "UNVERIFIED"
    )


def test_registered_url_does_not_hide_original():
    from src.pseudonymizer import (
        Pseudonymizer,
        provenance_scope,
    )

    with provenance_scope() as provenance:
        replacement = Pseudonymizer(
            "fictional-test-key"
        ).replace_identifier(
            "WEBSITE",
            "https://example.org/private",
        )

        text = (
            f"Reference: ({replacement}). "
            "Original: https://example.org/private"
        )

        report = PrivacyAuditor(
            provenance=provenance
        ).audit_text(text)

        classifications = [
            item["classification"]
            for item in report["findings"]
            if item["category"] == "WEBSITE"
        ]

        assert classifications == [
            "REGISTERED_PSEUDONYM",
            "UNVERIFIED",
        ]

        assert report["status"] == "REVIEW_REQUIRED"
