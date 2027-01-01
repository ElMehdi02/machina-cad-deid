"""Machina CAD De-ID Studio — local-only Streamlit review application."""
from __future__ import annotations
from studio_overview import render_overview

import io
import json
import math
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

from studio_backend import (
    EXTENSIONS, MAX_FILES, MAX_FILE_BYTES, MAX_TOTAL_BYTES, MIB,
    RunResult, StudioError, Upload, find_freecad, load_project_key,
    new_run_key, run_batch,
)

ROOT = Path(__file__).resolve().parent
PROJECT_KEY = ROOT / "data" / "private" / "key.txt"
BENCHMARKS = ROOT / "docs" / "benchmark-data" / "benchmark_summary.json"
DASHBOARD = "https://elmehdi02.github.io/machina-cad-deid/"
KEY_PROJECT = "Existing project key (consistent across runs)"
KEY_ONCE = "New key for this run only"

st.set_page_config(page_title="Machina CAD De-ID Studio", page_icon="⬡", layout="wide")
from studio_theme import apply_theme, render_hero


apply_theme()
st.warning("Public hosted demo: uploads are sent to and processed on Streamlit Community Cloud, not on your device. Use only synthetic, non-sensitive files. This prototype has no authentication or secure-erasure guarantee.")

if "studio_epoch" not in st.session_state:
    st.session_state.studio_epoch = 0
if "studio_result" not in st.session_state:
    st.session_state.studio_result = None
if "studio_feedback" not in st.session_state:
    st.session_state.studio_feedback = ""


def mib(n: int) -> str:
    return f"{n / MIB:.2f} MiB"


def clear_session():
    st.session_state.studio_result = None
    st.session_state.studio_feedback = ""
    st.session_state.studio_epoch += 1

def go_to_page(page: str) -> None:
    st.session_state.studio_page = page

with st.sidebar:
    st.header("Workspace")
    studio_page = st.radio(
        "Workspace navigation",
        [
            "Overview",
            "Process files",
            "Review results",
            "CAD inspection",
            "Benchmark evidence",
            "Guide",
        ],
        index=1,
        key="studio_page",
        label_visibility="collapsed",
    )
    st.divider()

    if st.session_state.studio_result is None:
        st.info("No run in this session yet.")
    else:
        st.caption("A processing run is available for review.")
    st.button(
        "Clear session",
        on_click=clear_session,
        key="studio_clear_session",
        width="stretch",
        help="Discard the current review bundle and clear upload selections.",
    )

    st.warning("Hosted demo - synthetic data only")

    freecad_cmd = find_freecad()

    with st.expander("Environment and limits", expanded=False):

        st.caption(
            f"Python {sys.version.split()[0]} · "
            f"Streamlit {st.__version__}"
        )

        st.write("FreeCAD command")
        st.caption(
            "Detected" if freecad_cmd
            else "Not detected; STEP validation may be unavailable."
        )

        if PROJECT_KEY.is_file():
            st.caption("Existing project key found. Its value is never shown.")
        else:
            st.caption("No project key found. Use a one-time key.")

        st.divider()
        st.write("Batch limits")
        st.caption(
            "20 files · 64 MiB per file · 128 MiB total. "
            "ZIP limits also apply."
        )

        st.caption(
            "Use only synthetic, non-sensitive files in this hosted demo."
        )


if studio_page == "Overview":
    render_hero()
else:
    st.title(studio_page)

st.warning("Manual review is mandatory. Successful processing, no pattern matches and matching geometry are not release approval.", icon="⚠️")
if studio_page == "Overview":
    render_overview(BENCHMARKS)

    st.subheader("Start a demo review")
    st.write(
        "Select Process files to run de-identification. "
        "Use Review results and CAD inspection to examine outputs."
    )
    st.info("Steps: 1. Process files. 2. Review findings. 3. Inspect and compare artifacts. 4. Return to Review results for private downloads.")
    st.button("Start: process files", on_click=go_to_page, args=("Process files",), type="primary")

if studio_page == "Process files":
    st.info("Step 1: Choose files, select a key, confirm permission, then run de-identification. After the run, continue to Review results.")
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader("Upload engineering files")
        st.caption(
            "Changing sections clears unprocessed upload selections."
        )
        st.caption("PDF, DXF, PNG, JPEG, ZIP, STEP and STP. Native SolidWorks and Inventor files are not supported.")
        uploads = st.file_uploader(
            "Choose synthetic, non-sensitive files for this hosted demo", type=[x[1:] for x in EXTENSIONS],
            accept_multiple_files=True, key=f"studio_uploads_{st.session_state.studio_epoch}",
        )
        selected = len(uploads or [])
        input_size = sum(item.size for item in (uploads or []))
        a, b = st.columns(2)
        a.metric("Selected files", selected)
        b.metric("Batch size", mib(input_size))
        if uploads:
            st.caption("Original filenames are visible in the upload widget. Output names and reports are pseudonymous.")
        too_large = (selected > MAX_FILES or input_size > MAX_TOTAL_BYTES
                     or any(item.size > MAX_FILE_BYTES for item in (uploads or [])))
        if too_large:
            st.error("Your selection exceeds the Studio limits. Select a smaller batch.")
        if st.session_state.studio_feedback:
            st.success(st.session_state.studio_feedback)
    with right:
        st.subheader("Processing settings")
        key_mode = st.radio("Pseudonymization key", [KEY_PROJECT, KEY_ONCE],
                            index=0 if PROJECT_KEY.is_file() else 1)
        if key_mode == KEY_PROJECT:
            st.caption("Same existing project key supports consistent pseudonyms for identical detected values across runs.")
            if not PROJECT_KEY.is_file():
                st.error("Existing key not found. Choose a one-time key for synthetic testing.")
        else:
            st.info("A random private key is generated for this run only. Pseudonyms will differ between runs.")
        if uploads and any(Path(item.name).suffix.lower() in {".step", ".stp"} for item in uploads):
            st.caption("STEP files use the current FreeCAD validation workflow and remain review-only, regardless of the result.")
        confirmed = st.checkbox("I have permission to process these synthetic, non-sensitive files on Streamlit Community Cloud.", key=f"permission_{st.session_state.studio_epoch}")
        blocked = (not uploads or too_large or not confirmed
                   or (key_mode == KEY_PROJECT and not PROJECT_KEY.is_file()))
        if st.button("Run de-identification", type="primary", disabled=blocked):
            # Never show a stale previous run if a new one fails.
            st.session_state.studio_result = None
            st.session_state.studio_feedback = ""
            try:
                secret = load_project_key(PROJECT_KEY) if key_mode == KEY_PROJECT else new_run_key()
                with st.spinner("Running the existing privacy and geometry pipeline…"):
                    result = run_batch(tuple(Upload(item.name, item.getvalue()) for item in uploads),
                                       secret, freecad_cmd=freecad_cmd)
                st.session_state.studio_result = result
                st.session_state.studio_feedback = (
                    f"Run {result.run_id} finished. Open Review results to inspect the outcome. "
                    "The upload selection has been cleared."
                )
                st.session_state.studio_epoch += 1
                st.rerun()
            except StudioError as exc:
                st.error(str(exc))
            except Exception:
                st.error("Processing failed. No new review bundle was retained.")
        st.caption("Temporary raw files are cleaned up when the run returns. Output artifacts remain in browser-session memory until cleared or the session ends.")
        st.button("Next: review results", on_click=go_to_page, args=("Review results",), disabled=st.session_state.studio_result is None)


def artifact_rows(result: RunResult):
    rows = []
    sizes = {a.path: len(a.content) for a in result.artifacts}
    for group, name_key in (("processed", "file"), ("review_required", "output")):
        for row in result.report[group]:
            rows.append({"Output file": row[name_key], "Format": Path(row[name_key]).suffix[1:].upper(),
                         "Replacements": row["replacements"], "Privacy audit": row["privacy_status"],
                         "Findings": row["privacy_findings"], "Registered": row["registered_pseudonyms"],
                         "Unverified": row["unverified_findings"],
                         "Geometry": row.get("geometry_validation", "Not applicable"),
                         "Release": "REVIEW_REQUIRED", "Size (MiB)": round(sizes[row[name_key]] / MIB, 3)})
    return rows


def make_preview(path: str, data: bytes) -> bytes | None:
    """Render only selected output, as pixels; never execute PDF attachment content."""
    suffix = Path(path).suffix.lower()
    if suffix == ".pdf":
        import fitz
        with fitz.open(stream=data, filetype="pdf") as document:
            if document.needs_pass or not len(document):
                return None
            page = document[0]
            width, height = page.rect.width, page.rect.height
            if not (math.isfinite(width) and math.isfinite(height) and width > 0 and height > 0):
                return None
            scale = min(1.6, 1200 / width, 1400 / height)
            return page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False).tobytes("png")
    if suffix in {".png", ".jpg", ".jpeg"}:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as picture:
            if picture.width * picture.height > 30_000_000:
                return None
            picture.thumbnail((1200, 1400))
            buf = io.BytesIO()
            picture.convert("RGB").save(buf, format="PNG")
            return buf.getvalue()
    return None


if studio_page == "Review results":
    st.info("Step 2: Check findings, exceptions and the file-level review. Inspect artifacts next; private downloads are below.")
    result = st.session_state.studio_result
    if result is None:
        st.subheader("Review a processing run")
        st.info("No run in this session yet. Upload files and run de-identification first.")
        st.button("Go to process files", on_click=go_to_page, args=("Process files",))
    else:
        report = result.report
        records = report["processed"] + report["review_required"]
        st.subheader("Run results")
        st.caption(f"Run {result.run_id} · {result.created_utc} · {result.elapsed_seconds:.2f} seconds (app processing and packaging)")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Input files", result.input_count)
        c2.metric("Review artifacts", len(result.artifacts))
        c3.metric("Replacements", sum(r["replacements"] for r in records))
        c4.metric("Failed / unsupported", result.not_processed)
        if result.not_processed:
            st.warning("This is a partial run. Failed or unsupported inputs were not copied into the review bundle.")
        if not result.artifacts:
            st.error("No review artifacts were produced. Inspect the report before retrying.")
        a, b, c = st.columns(3)
        a.metric("Unverified findings", sum(r["unverified_findings"] for r in records))
        b.metric("Registered pseudonyms", sum(r["registered_pseudonyms"] for r in records))
        step_rows = report["review_required"]
        matches = sum(r["geometry_validation"] == "MATCHED_METRICS" for r in step_rows)
        c.metric("STEP metric matches", f"{matches}/{len(step_rows)}" if step_rows else "Not applicable")
        st.caption(f"Input: {mib(result.input_bytes)} · output artifacts: {mib(result.output_bytes)}. Sizes are descriptive, not a preservation metric.")
        if records:
            st.subheader("File-level review")
            st.dataframe(
                artifact_rows(result),
                hide_index=True,
                width="stretch",
                column_config={
                    "Output file": st.column_config.TextColumn(
                        "Output file",
                        width="medium",
                    ),
                    "Format": st.column_config.TextColumn(
                        "Format",
                        width="small",
                    ),
                    "Replacements": st.column_config.NumberColumn(
                        "Replacements",
                        width="small",
                    ),
                    "Privacy audit": st.column_config.TextColumn(
                        "Privacy audit",
                        width="medium",
                    ),
                },
            )
            counts = {}
            for row in records:
                for category, count in row["privacy_categories"].items():
                    counts[category] = counts.get(category, 0) + count
            if counts:
                st.subheader("Audit findings by category")
                st.bar_chart(pd.DataFrame({"Category": list(counts), "Findings": list(counts.values())}),
                             x="Category", y="Findings", color="#087f76")
            else:
                st.info("The configured audit returned no pattern matches for the produced artifacts. Other identifying content can remain.")
        if report["failed"] or report["unsupported"]:
            st.subheader("Exceptions")
            st.dataframe(report["failed"] + report["unsupported"], hide_index=True)
        st.divider()
        with st.container():
            st.subheader("Private review downloads")
            st.caption("The report contains status and counts, not original identifiers. The output bundle may still contain sensitive information.")
            st.download_button("Download processing report (JSON)", result.report_bytes,
                               file_name="processing_report.json", mime="application/json",
                               key=f"report_{result.run_id}")
            ack = st.checkbox("I understand these artifacts require manual review and must remain private.",
                              key=f"ack_{result.run_id}")
            if ack and result.artifacts:
                st.download_button("Download private review bundle (ZIP)", result.bundle_bytes,
                                   file_name=f"machina_review_{result.run_id}.zip", mime="application/zip",
                                   type="primary", key=f"bundle_{result.run_id}")
            elif result.artifacts:
                st.caption("Acknowledge the review requirement to enable artifact downloads.")
        st.button("Next: inspect artifacts", on_click=go_to_page, args=("CAD inspection",))
if studio_page == "CAD inspection":
    st.info("Step 3: Select an output to inspect and compare files as needed. Return to Review results for private downloads.")
    st.button("Back to review results", on_click=go_to_page, args=("Review results",))
    result = st.session_state.studio_result

    if result is None:
        st.info("No run in this session yet. Process files first.")
        st.button("Go to process files", on_click=go_to_page, args=("Process files",))

    else:
        ack = st.checkbox(
            "I understand these artifacts require manual review and must remain private.",
            key=f"inspection_ack_{result.run_id}",
        )

        step_preview_item = None
        dxf_preview_item = None

        with st.container():
            st.subheader("Inspect a review artifact")
            if result.artifacts:
                paths = {a.path: a for a in result.artifacts}
                chosen = st.selectbox("Pseudonymous output", list(paths), key=f"select_{result.run_id}")
                item = paths[chosen]
                if Path(chosen).suffix.lower() in {".step", ".stp"}:
                    if st.checkbox(
                        "Render interactive 3D STEP preview",
                        key=f"step_preview_{result.run_id}_{chosen}",
                    ):
                        step_preview_item = item
                elif Path(chosen).suffix.lower() == ".dxf":
                    if st.checkbox(
                        "Render interactive 2D DXF preview",
                        key=f"dxf_preview_{result.run_id}_{chosen}",
                    ):
                        dxf_preview_item = item
                else:
                    if st.checkbox("Render a PDF/image preview", key=f"preview_{result.run_id}"):
                        try:
                            preview = make_preview(chosen, item.content)
                            if preview is not None:
                                st.image(preview, caption="Processed output preview; not an audit or release approval.")
                            else:
                                st.caption("No preview for this file. Inspect CAD and ZIP outputs using trusted local tools.")
                        except Exception:
                            st.warning("Preview could not be rendered. Inspect the artifact locally.")
                if ack:
                    st.download_button("Download selected review artifact", item.content,
                                       file_name=Path(item.path).name, mime="application/octet-stream",
                                       key=f"artifact_{result.run_id}")
            else:
                st.caption("No artifact available for inspection.")


        if step_preview_item is not None:
            st.divider()
            st.subheader("Interactive 3D CAD viewer")
            st.caption(
                "Private visualization of a processed STEP artifact. "
                "The mesh is approximate and is not release approval."
            )

            try:
                from studio_mesh import build_step_mesh, make_step_figure

                with st.spinner("Generating STEP visualization..."):
                    mesh = build_step_mesh(step_preview_item.content)
                    figure = make_step_figure(mesh)

                c1, c2 = st.columns(2)

                c1.metric("Mesh vertices", f"{len(mesh['vertices']):,}")
                c2.metric("Mesh triangles", f"{len(mesh['triangles']):,}")

                st.plotly_chart(
                    figure,
                    width="stretch",
                    theme=None,
                    config={
                        "displaylogo": False,
                        "scrollZoom": True,
                        "modeBarButtonsToRemove": ["toImage"],
                    },
                )

                st.caption("Drag to rotate. Scroll to zoom.")

            except Exception:
                st.warning(
                    "The 3D preview could not be generated. "
                    "Inspect the STEP artifact using FreeCAD."
                )


        if dxf_preview_item is not None:
            st.divider()
            st.subheader("Interactive 2D CAD viewer")

            st.caption(
                "Private preview of the processed DXF drawing. "
                "Only supported modelspace entities are displayed."
            )

            try:
                from studio_dxf import build_dxf_preview, make_dxf_figure

                with st.spinner("Rendering DXF drawing..."):
                    preview = build_dxf_preview(
                        dxf_preview_item.content
                    )
                    figure = make_dxf_figure(preview)

                c1, c2 = st.columns(2)

                c1.metric(
                    "Eligible entities",
                    preview.eligible,
                )

                c2.metric(
                    "Excluded entities",
                    preview.skipped,
                )

                if preview.skipped:
                    st.warning(
                        "Some drawing entities are not supported "
                        "by this preview."
                    )

                st.plotly_chart(
                    figure,
                    width="stretch",
                    theme=None,
                    config={
                        "scrollZoom": True,
                        "displaylogo": False,
                        "modeBarButtonsToRemove": ["toImage"],
                    },
                )

                st.caption(
                    "Drag to pan. Scroll to zoom. "
                    "Visual inspection does not replace privacy auditing."
                )

            except Exception:
                st.warning(
                    "The DXF preview could not be generated. "
                    "Inspect the drawing using a trusted local CAD tool."
                )


        from studio_compare import render_comparison
        render_comparison(result, make_preview)

if studio_page == "Benchmark evidence":
    st.subheader("Historical benchmark evidence")
    st.caption("Frozen synthetic results from the project's tracked aggregate export, not from the files uploaded in Studio.")
    try:
        history = json.loads(BENCHMARKS.read_text(encoding="utf-8"))
        tables = history["figure_tables"]
        overall = {row["metric"]: row["rate_percent"] for row in tables["02_holdout_overall"]}
        a, b, c = st.columns(3)
        a.metric("Exact-span precision", f"{overall['Precision']:.2f}%")
        b.metric("Exact-span recall", f"{overall['Recall']:.2f}%")
        c.metric("Exact-span F1", f"{overall['F1 score']:.2f}%")
        st.subheader("Detection by identifier category")
        categories = pd.DataFrame(tables["03_holdout_by_category"])
        st.bar_chart(categories, x="category", y="recall_percent", color="#087f76")
        st.dataframe(categories[["category", "expected_identifiers", "true_positives", "false_positives", "false_negatives", "f1_percent"]], hide_index=True)
        a, b = st.columns(2)
        with a:
            st.subheader("Controlled privacy checks")
            st.dataframe(tables["05_privacy_effectiveness"], hide_index=True)
        with b:
            st.subheader("Synthetic geometry checks")
            st.dataframe(tables["06_geometry_preservation"], hide_index=True)
        st.caption(history["limitations"]["holdout"] + " " + history["limitations"]["release"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        st.info("The historical aggregate export is unavailable or has an incompatible schema. The processing pipeline remains available.")
    st.link_button("Open benchmark explorer (website)", DASHBOARD)

if studio_page == "Guide":
    st.subheader("Review workflow")
    st.markdown("""
1. Select supported files that you are authorized to process. Begin with synthetic examples.
2. Use the existing private key for consistency across runs, or a one-time key for an isolated test.
3. Run the pipeline. Each run uses its own temporary folders and leaves the source files unchanged.
4. Inspect all reported findings, failed files and STEP metric statuses. Review output in trusted local tools.
5. Download review artifacts only for authorized private inspection. Clear the session afterward.
""")
    st.subheader("Scope and limitations")
    st.markdown("""
- OCR and pattern-based auditing can miss identifiers, including names, labels, logos, hidden content and identifying geometry.
- Native SolidWorks and Inventor, complete assembly-reference rewriting, BOMs and arbitrary nested archives are not supported.
- STEP metric agreement does not establish identical geometry or connectivity.
- Preview supports images, first-page PDFs, interactive STEP and DXF visualization, and private before-and-after comparison. Visual previews do not establish privacy or geometric equivalence.
- This is a hosted single-user prototype. It has no authentication, durable job queue, secure-erasure guarantee and is not suitable for sensitive data.
- Use only trusted, authorized files. The UI imposes batch limits but does not provide a sandbox for untrusted file parsers or cap every intermediate operation.
""")
    st.info("The original full Machina challenge and official scoring are not part of this hosted demo.")
