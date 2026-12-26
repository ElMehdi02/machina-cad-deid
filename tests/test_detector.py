
import pytest

from src.detector import SensitiveInfoDetector


@pytest.mark.parametrize(
    "text, category, expected",
    [
        (
            "Supplier telephone: +44 (20) 7946 0950",
            "PHONE",
            "+44 (20) 7946 0950",
        ),
        (
            "Supplier telephone: 020 7946 0951",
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
            "Internal reference: PROJECT: NEPTUNE",
            "PROJECT_ID",
            "PROJECT: NEPTUNE",
        ),
        (
            "Internal reference: Project ID: AURORA-2028",
            "PROJECT_ID",
            "Project ID: AURORA-2028",
        ),
        (
            "Billing reference: ACCOUNT-AB-123456",
            "ACCOUNT",
            "ACCOUNT-AB-123456",
        ),
        (
            "Billing reference: ACCOUNT_ID_987654",
            "ACCOUNT",
            "ACCOUNT_ID_987654",
        ),
    ],
)
def test_detector_v3_identifier(
    text, category, expected
):
    detections = SensitiveInfoDetector().detect(text)

    assert len(detections) == 1

    detection = detections[0]

    assert detection.type == category
    assert detection.value == expected

    assert (
        text[detection.start:detection.end]
        == expected
    )


@pytest.mark.parametrize(
    "text",
    [
        "Volume: 9876543210 mm3",
        "Surface area: 1234567890 mm2",
        "Project-based manufacturing workflow",
        "Batch number: 1234567890",
        "Order quantity: 1234567890",
    ],
)
def test_detector_v3_preserves_engineering(text):
    detections = SensitiveInfoDetector().detect(text)

    assert detections == []


def test_detector_v3_repeated_identifiers():
    text = (
        "Primary: team@example.org; "
        "Backup: team@example.org"
    )

    detections = SensitiveInfoDetector().detect(text)

    assert len(detections) == 2

    assert detections[0].value == detections[1].value

    assert detections[0].start != detections[1].start


def test_detector_v3_mixed_content():
    text = (
        "Volume: 9876543210 mm3; "
        "Phone: 202-555-0191"
    )

    detections = SensitiveInfoDetector().detect(text)

    assert len(detections) == 1
    assert detections[0].type == "PHONE"
    assert detections[0].value == "202-555-0191"

@pytest.mark.parametrize(
    "text, category, expected",
    [
        (
            "Account: ACCT-12345",
            "ACCOUNT",
            "ACCT-12345",
        ),
        (
            "Project: PRJ-STEEL-2028",
            "PROJECT_ID",
            "PRJ-STEEL-2028",
        ),
        (
            "Project: PROJ-DELTA-2028",
            "PROJECT_ID",
            "PROJ-DELTA-2028",
        ),
        (
            "Internal project: PROJECT-NOVA",
            "PROJECT_ID",
            "PROJECT-NOVA",
        ),
        (
            "Account: ACCT-QA123456",
            "ACCOUNT",
            "ACCT-QA123456",
        ),
        (
            "PROJECT: NEPTUNE",
            "PROJECT_ID",
            "PROJECT: NEPTUNE",
        ),
    ],
)
def test_detector_v31_boundaries(
    text, category, expected
):
    detections = SensitiveInfoDetector().detect(text)

    assert len(detections) == 1

    detection = detections[0]

    assert detection.type == category
    assert detection.value == expected
    assert text[detection.start:detection.end] == expected