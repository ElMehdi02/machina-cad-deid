
from src.detector import SensitiveInfoDetector


def test_email_detection():
    detector = SensitiveInfoDetector()
    matches = detector.detect("Email: engineer@example.com")

    assert len(matches) == 1
    assert matches[0].type == "EMAIL"


def test_phone_detection():
    detector = SensitiveInfoDetector()
    matches = detector.detect("Call 412-555-0198")

    assert len(matches) == 1
    assert matches[0].type == "PHONE"


def test_project_detection():
    detector = SensitiveInfoDetector()
    matches = detector.detect("Project PROJ-FALCON-2026")

    assert len(matches) == 1
    assert matches[0].type == "PROJECT_ID"


def test_preserve_engineering_values():
    detector = SensitiveInfoDetector()
    matches = detector.detect(
        "Material Aluminum 6061, Dimension 120 mm"
    )

    assert matches == []


def test_multiple_detections():
    detector = SensitiveInfoDetector()
    matches = detector.detect(
        "Email: test@example.com, Phone: 412-555-0198"
    )

    assert len(matches) == 2
