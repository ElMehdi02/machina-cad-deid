from pathlib import Path

import streamlit as st
from studio_demo_models import load_demo_model


FORMAT_GROUPS = {
    ".step": "step",
    ".stp": "step",
    ".dxf": "dxf",
    ".pdf": "pdf",
    ".png": "png",
    ".jpg": "jpeg",
    ".jpeg": "jpeg",
}

UPLOAD_TYPES = {
    "step": ["step", "stp"],
    "dxf": ["dxf"],
    "pdf": ["pdf"],
    "png": ["png"],
    "jpeg": ["jpg", "jpeg"],
}

LIMITS_MIB = {
    "step": 64,
    "dxf": 8,
    "pdf": 16,
    "png": 16,
    "jpeg": 16,
}


def file_kind(path):
    return FORMAT_GROUPS.get(
        Path(path).suffix.lower()
    )


def render_visual(kind, data, preview_function, key, color="#2dd4bf"):

    config = {
        "scrollZoom": True,
        "displaylogo": False,
        "modeBarButtonsToRemove": ["toImage"],
    }

    if kind == "step":
        from studio_mesh import (
            build_step_mesh,
            make_step_figure,
        )

        mesh = build_step_mesh(data)

        figure = make_step_figure(mesh, color=color, height=420)

        st.plotly_chart(
            figure,
            width="stretch",
            theme=None,
            config=config,
            key=key,
        )

    elif kind == "dxf":
        from studio_dxf import (
            build_dxf_preview,
            make_dxf_figure,
        )

        preview = build_dxf_preview(data)

        figure = make_dxf_figure(preview)
        figure.update_layout(height=360)

        st.plotly_chart(
            figure,
            width="stretch",
            theme=None,
            config=config,
            key=key,
        )

        st.caption(
            f"Eligible entities: {preview.eligible} · "
            f"Excluded entities: {preview.skipped}"
        )

    else:
        suffix = UPLOAD_TYPES[kind][0]

        preview = preview_function(
            f"comparison.{suffix}",
            data,
        )

        if preview is None:
            st.warning("Preview unavailable.")
        else:
            st.image(preview)


def render_comparison(result, preview_function):
    model = st.session_state.get('studio_demo_model')
    if not model or len(result.artifacts) != 1:
        return

    artifacts = {
        artifact.path: artifact
        for artifact in result.artifacts
        if file_kind(artifact.path) is not None
    }

    if not artifacts:
        return

    namespace = f"compare_{result.run_id}"

    with st.expander(
        "Before-and-after comparison",
        expanded=False,
    ):

        chosen, artifact = next(iter(artifacts.items()))
        kind = file_kind(chosen)
        scope = f"{namespace}_{chosen}"

        filename, original_bytes = load_demo_model(model)

        if kind != "step" or file_kind(filename) != kind:
            st.warning("Comparison unavailable for this result.")
            return

        st.caption(
            f"Original synthetic model: {filename}. "
            "Paired with the output of this run."
        )

        limit = LIMITS_MIB[kind] * 1024 * 1024

        if len(original_bytes) > limit:
            st.error("Original exceeds comparison limits.")
            return

        if len(artifact.content) > limit:
            st.error("Processed file exceeds comparison limits.")
            return

        if not st.button(
            "Render comparison",
            type="primary",
            key=f"{scope}_render",
        ):
            return

        before, after = st.columns(2)

        with before:
            st.subheader("Original")

            try:
                with st.spinner("Rendering original..."):
                    render_visual(
                        kind,
                        original_bytes,
                        preview_function,
                        f"{scope}_before_chart",
                        color="#94a9c2",
                    )

            except Exception:
                st.warning(
                    "Original preview could not be generated."
                )

        with after:
            st.subheader("De-identified")

            try:
                with st.spinner("Rendering processed file..."):
                    render_visual(
                        kind,
                        artifact.content,
                        preview_function,
                        f"{scope}_after_chart",
                    )

            except Exception:
                st.warning(
                    "Processed preview could not be generated."
                )

        st.info(
            "These are independent visual previews, "
            "not proof of geometry equivalence or privacy."
        )


        if kind == "step":

            from studio_geometry import (
                render_step_geometry_dashboard,
            )

            render_step_geometry_dashboard(
                original_bytes,
                artifact.content,
            )
