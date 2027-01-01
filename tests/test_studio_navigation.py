from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest


APP = Path(__file__).resolve().parent.parent / "app.py"


@pytest.mark.parametrize("page", [
    "Overview",
    "Process files",
    "Review results",
    "CAD inspection",
    "Benchmark evidence",
    "Guide",
])
def test_workspace_navigation(page):
    test = AppTest.from_file(
        str(APP),
        default_timeout=30,
    ).run()

    test.radio(key="studio_page").set_value(page).run()

    assert not test.exception
    assert test.radio(key="studio_page").value == page

    assert any(
        "Manual review is mandatory" in w.value
        for w in test.warning
    )

    run_buttons = [
        b for b in test.button
        if b.label == "Run de-identification"
    ]

    if page == "Process files":
        assert len(run_buttons) == 1
        assert run_buttons[0].disabled
    else:
        assert not run_buttons

    if page in ("Review results", "CAD inspection"):
        assert any(
            "No run in this session" in i.value
            for i in test.info
        )


def test_review_result_survives_navigation_and_clear():
    from io import StringIO

    import ezdxf

    from studio_backend import Upload, new_run_key, run_batch

    document = ezdxf.new()
    document.modelspace().add_line((0, 0), (100, 0))

    buffer = StringIO()
    document.write(buffer)

    result = run_batch(
        (Upload("navigation_sample.dxf", buffer.getvalue().encode("utf-8")),),
        new_run_key(),
    )

    assert len(result.artifacts) == 1

    test = AppTest.from_file(
        str(APP), default_timeout=30
    ).run()

    test.session_state["studio_result"] = result

    test.run()
    next(b for b in test.button if b.label == "Next: review results").click().run()

    assert not test.exception
    assert test.session_state["studio_result"].run_id == result.run_id
    assert not test.checkbox(key=f"ack_{result.run_id}").value

    test.checkbox(key=f"ack_{result.run_id}").check().run()

    next(b for b in test.button if b.label == "Next: inspect artifacts").click().run()

    assert not test.exception
    assert test.session_state["studio_result"].run_id == result.run_id
    assert not test.checkbox(
        key=f"inspection_ack_{result.run_id}"
    ).value
    next(b for b in test.button if b.label == "Back to review results").click().run()
    assert test.radio(key="studio_page").value == "Review results"

    test.button(key="studio_clear_session").click().run()

    assert not test.exception
    assert test.session_state["studio_result"] is None

def test_guided_start_and_empty_review():
    test = AppTest.from_file(str(APP), default_timeout=30).run()
    assert next(b for b in test.button if b.label == "Next: review results").disabled
    test.radio(key="studio_page").set_value("Overview").run()
    next(b for b in test.button if b.label == "Start: process files").click().run()
    assert test.radio(key="studio_page").value == "Process files"
    test.radio(key="studio_page").set_value("Review results").run()
    next(b for b in test.button if b.label == "Go to process files").click().run()
    assert test.radio(key="studio_page").value == "Process files"
    assert not test.exception
