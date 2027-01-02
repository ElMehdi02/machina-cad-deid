from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

from studio_demo_models import DEMO_MODELS, load_demo_model

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app.py"


def test_all_bundled_models():
    assert len(DEMO_MODELS) == 6

    for label in DEMO_MODELS:
        filename, data = load_demo_model(label)
        assert filename.endswith(".step")
        assert data.startswith(b"ISO-10303-21;")


@pytest.mark.parametrize("label", [
    "../private/key.txt",
    "/etc/passwd",
    "unknown-model",
])
def test_reject_external_paths(label):
    with pytest.raises(ValueError):
        load_demo_model(label)


def test_hosted_uploaders_disabled():
    for filename in ("app.py", "studio_compare.py"):
        source = (ROOT / filename).read_text()
        assert "st.file_uploader(" not in source

    source = APP.read_text()
    assert "load_project_key" not in source
    assert "PROJECT_KEY" not in source


def test_hosted_model_selection(monkeypatch):
    import studio_backend

    calls = []
    test_key = b"synthetic-test-key"

    def fake_batch(uploads, secret, freecad_cmd=None):
        calls.append((uploads, secret))
        return SimpleNamespace(run_id="synthetic-test")

    monkeypatch.setattr(studio_backend, "run_batch", fake_batch)
    monkeypatch.setattr(
        studio_backend, "new_run_key", lambda: test_key
    )

    test = AppTest.from_file(
        str(APP), default_timeout=30
    ).run()

    button = next(
        b for b in test.button
        if b.label == "Run de-identification"
    )
    assert button.disabled

    test.selectbox(
        key="studio_demo_0"
    ).set_value("Box").run()

    button = next(
        b for b in test.button
        if b.label == "Run de-identification"
    )

    assert not button.disabled
    button.click().run()

    assert not test.exception
    assert len(calls) == 1
    assert len(calls[0][0]) == 1
    assert calls[0][1] == test_key
    assert test.session_state["studio_demo_model"] == "Box"
