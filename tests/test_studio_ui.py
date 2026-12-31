"""Streamlit smoke test for a fresh, empty local session."""
from pathlib import Path
from streamlit.testing.v1 import AppTest


def test_studio_initializes_without_upload():
    app = Path(__file__).resolve().parent.parent / "app.py"
    test = AppTest.from_file(str(app), default_timeout=30).run()
    assert not test.exception
    assert any("No run in this session" in element.value for element in test.info)
    run_button = next(b for b in test.button if b.label == "Run de-identification")
    assert run_button.disabled
