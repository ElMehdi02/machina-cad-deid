import math
import tempfile

from pathlib import Path


MAX_STEP_BYTES = 64 * 1024 * 1024


def measure_step_pair(original, processed):

    from src.freecad_validation_runner import (
        validate_with_freecad,
    )

    if not original or not processed:
        raise ValueError("Empty STEP input.")

    if (
        len(original) > MAX_STEP_BYTES
        or len(processed) > MAX_STEP_BYTES
    ):
        raise ValueError("STEP comparison limit exceeded.")

    with tempfile.TemporaryDirectory(
        prefix="machina_geometry_"
    ) as directory:

        root = Path(directory)

        before = root / "original.step"
        after = root / "processed.step"

        before.write_bytes(original)
        after.write_bytes(processed)

        return validate_with_freecad(before, after)


def checked_number(value):

    if type(value) not in (int, float):
        raise ValueError("Invalid geometry measurement.")

    if not math.isfinite(value) or value < 0:
        raise ValueError("Invalid geometry measurement.")

    return value


def geometry_rows(metrics):

    before = metrics["original"]
    after = metrics["cleaned"]

    measurements = [
        (
            "Solid count",
            "count",
            before["solid_count"],
            after["solid_count"],
        ),
        (
            "Volume",
            "mm³",
            before["volume"],
            after["volume"],
        ),
        (
            "Surface area",
            "mm²",
            before["surface_area"],
            after["surface_area"],
        ),
    ]

    for axis in ("x", "y", "z"):

        measurements.append((
            f"Bounding box {axis.upper()}",
            "mm",
            before["bounding_box"][axis],
            after["bounding_box"][axis],
        ))

    rows = []

    for name, unit, original, processed in measurements:

        original = checked_number(original)
        processed = checked_number(processed)

        rows.append({
            "Measurement": name,
            "Unit": unit,
            "Original": original,
            "Processed": processed,
            "Difference": processed - original,
        })

    return rows


def make_dimensions_chart(metrics):

    import plotly.graph_objects as go

    axes = ["X", "Y", "Z"]

    original = [
        checked_number(
            metrics["original"]["bounding_box"][axis.lower()]
        )
        for axis in axes
    ]

    processed = [
        checked_number(
            metrics["cleaned"]["bounding_box"][axis.lower()]
        )
        for axis in axes
    ]

    figure = go.Figure()

    figure.add_trace(
        go.Bar(
            name="Original",
            x=axes,
            y=original,
            marker_color="#94a3b8",
            text=original,
            textposition="auto",
            hovertemplate="%{y:.6f} mm<extra></extra>",
        )
    )

    figure.add_trace(
        go.Bar(
            name="De-identified",
            x=axes,
            y=processed,
            marker_color="#2dd4bf",
            text=processed,
            textposition="auto",
            hovertemplate="%{y:.6f} mm<extra></extra>",
        )
    )

    figure.update_layout(
        template="plotly_dark",
        paper_bgcolor="#142335",
        plot_bgcolor="#142335",
        font=dict(color="#e2e8f0"),
        barmode="group",
        yaxis=dict(gridcolor="#334155", zerolinecolor="#64748b"),
        height=350,
        margin=dict(l=20, r=20, t=30, b=20),
        xaxis_title="Bounding box axis",
        yaxis_title="Dimension (mm)",
        legend=dict(
            orientation="h",
            y=1.12,
        ),
    )

    return figure


def render_step_geometry_dashboard(original, processed):

    import streamlit as st

    st.divider()
    st.subheader("STEP geometry validation")

    st.caption(
        "Measured from imported FreeCAD solids, "
        "not from visualization meshes."
    )

    try:

        with st.spinner(
            "Comparing engineering geometry..."
        ):

            report = measure_step_pair(
                original,
                processed,
            )

        status = report.get("status")

        if status == "NO_GEOMETRY":

            st.warning(
                "The original contains no importable solids. "
                "Geometry could not be verified."
            )

            return

        if status == "FAILED":

            st.error(
                "The geometry validation checks failed."
            )

            st.caption(
                "The existing validator does not return "
                "complete measurement tables for failed checks."
            )

            return

        if status != "MATCHED_METRICS":

            st.warning(
                "Geometry validation could not be completed."
            )

            return

        metrics = report.get("metrics", {})

        if metrics.get("geometry_preserved") is not True:
            raise ValueError("Unconfirmed geometry status.")

        rows = geometry_rows(metrics)

        before = metrics["original"]
        after = metrics["cleaned"]

        if (
            before.get("valid") is not True
            or after.get("valid") is not True
        ):
            raise ValueError("Invalid solid geometry.")

        st.success(
            "The configured geometry measurements match."
        )

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "Volume",
            f"{after['volume']:,.6g} mm³",
        )

        c2.metric(
            "Surface area",
            f"{after['surface_area']:,.6g} mm²",
        )

        c3.metric(
            "Solid count",
            after["solid_count"],
        )

        st.table([
            {
                "Measurement": row["Measurement"],
                "Unit": row["Unit"],
                "Original": f"{row['Original']:.9g}",
                "Processed": f"{row['Processed']:.9g}",
                "Difference": f"{row['Difference']:.9g}",
            }
            for row in rows
        ])

        st.subheader("Bounding box comparison")

        st.plotly_chart(
            make_dimensions_chart(metrics),
            width="stretch",
            theme=None,
            config={
                "displaylogo": False,
                "modeBarButtonsToRemove": ["toImage"],
            },
        )

        st.caption(
            "Matching measurements do not establish "
            "complete geometric equivalence or privacy."
        )

    except Exception:

        st.warning(
            "Detailed geometry measurements are unavailable."
        )
