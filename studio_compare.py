from pathlib import Path

import streamlit as st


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

        st.caption(
            "Compare a processed artifact with an original "
            "file that you explicitly select."
        )

        chosen = st.selectbox(
            "Processed artifact",
            list(artifacts),
            key=f"{namespace}_artifact",
        )

        artifact = artifacts[chosen]
        kind = file_kind(chosen)

        scope = f"{namespace}_{chosen}"

        permission = st.checkbox(
            "I have permission to display the original "
            "file locally for private comparison.",
            key=f"{scope}_permission",
        )

        if not permission:
            return

        st.warning(
            "The original may contain sensitive information. "
            "Remove it from the uploader after reviewing."
        )

        original = st.file_uploader(
            "Select the corresponding original file",
            type=UPLOAD_TYPES[kind],
            accept_multiple_files=False,
            max_upload_size=LIMITS_MIB[kind],
            key=f"{scope}_original",
        )

        st.caption(
            "Pairing is selected by you and is not "
            "automatically verified."
        )

        if original is None:
            return

        if file_kind(original.name) != kind:
            st.error("File formats do not match.")
            return

        limit = LIMITS_MIB[kind] * 1024 * 1024

        if original.size > limit:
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
                        original.getvalue(),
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
                original.getvalue(),
                artifact.content,
            )
