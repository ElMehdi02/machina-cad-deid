
"""Historical benchmark overview for Machina Studio."""

import json
import math

from pathlib import Path

import streamlit as st


def format_percentage(value):

    if type(value) not in (int, float):
        raise ValueError("Invalid benchmark value.")

    if not math.isfinite(value) or not 0 <= value <= 100:
        raise ValueError("Invalid benchmark percentage.")

    return f"{value:.2f}%"


def render_overview(benchmark_path):

    st.caption("HISTORICAL BENCHMARK EVIDENCE")

    try:

        history = json.loads(
            Path(benchmark_path).read_text(
                encoding="utf-8"
            )
        )

        tables = history["figure_tables"]

        overall = {
            row["metric"]: row["rate_percent"]
            for row in tables["02_holdout_overall"]
        }

        precision = format_percentage(
            overall["Precision"]
        )

        recall = format_percentage(
            overall["Recall"]
        )

        f1 = format_percentage(
            overall["F1 score"]
        )

    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
    ):

        st.info(
            "Historical benchmark evidence is unavailable."
        )

        return

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "Holdout precision",
        precision,
        help="Exact-span identifier detection precision.",
    )

    c2.metric(
        "Holdout recall",
        recall,
        help="Exact-span identifier detection recall.",
    )

    c3.metric(
        "Holdout F1 score",
        f1,
        help="Harmonic mean of precision and recall.",
    )

    c4.metric(
        "Processing mode",
        "Hosted",
        help="Processing runs on Streamlit Community Cloud.",
    )

    st.caption(
        "Frozen synthetic benchmark results. "
        "These metrics do not establish the privacy "
        "or release readiness of new processing results."
    )
