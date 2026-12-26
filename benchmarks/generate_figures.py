"""Generate matched PNG, SVG and standalone interactive HTML charts.

    python -m benchmarks.generate_figures
    python -m benchmarks.generate_figures --input machina_benchmark_data.json

The PNG and SVG use Matplotlib; HTML uses Plotly with bundled JavaScript.
All chart values come from the historical reference reports.
"""
import argparse
import html
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter, MaxNLocator
import numpy as np
import plotly.graph_objects as go

from benchmarks.export_results import (
    DEFAULT_INPUT, ROOT, export_results,
)

DEFAULT_PLOTS = ROOT / "benchmarks/plots"
COLORS = ("#146C94", "#D97706", "#008A78", "#7852A9")
INK = "#172B40"
MUTED = "#53677C"
GRID = "#E1E9F0"
BG = "#FFFFFF"


def trace(name, y, x=None, hover=None, low=None, high=None, labels=None):
    return dict(name=name, x=x, y=y, hover=hover, low=low, high=high, labels=labels)


def metric_hover(r):
    return (f'TP: {r["true_positives"]} | FP: {r["false_positives"]} | '
            f'FN: {r["false_negatives"]}')


def sample_hover(r, step=False):
    count = r["batch_size" if step else "file_count"]
    return (f'{count} files per batch | {r["repetitions"]} repetitions | '
            f'Median time: {r["median_seconds"]:.6f} s | '
            f'Success: {r["success_rate_percent"]:.2f}%')


def chart_specs(t):
    """Translate exported tables into chart specifications, with no measured constants."""
    dev = t["01_detector_improvement"]
    a = [r for r in dev if r["dataset"] == "Development A"]
    b = [r for r in dev if r["dataset"] == "Development B"]
    versions = list(dict.fromkeys(r["detector_version"] for r in a + b))
    labels = ["v" + v for v in versions]
    def dev_trace(rows, name):
        indexed = {r["detector_version"]: r for r in rows}
        return trace(name, [indexed[v]["f1_percent"] if v in indexed else None for v in versions],
                     hover=[metric_hover(indexed[v]) if v in indexed else "" for v in versions])

    overall = t["02_holdout_overall"]
    cats = t["03_holdout_by_category"]
    errs = t["04_detection_errors"]
    hold = errs[-1]
    scope = f'{hold["cases"]} cases · {hold["expected_identifiers"]} expected identifiers'
    specs = []
    def add(name, title, subtitle, note, kind, x, series, ylabel, **kwargs):
        specs.append(dict(name=name, title=title, subtitle=subtitle, note=note,
                          kind=kind, x=x, series=series, ylabel=ylabel, **kwargs))
    add("01_detector_improvement", "Detector development across versions",
        f'Exact-span F1 · Development A: {a[0]["cases"]} cases · Development B: {b[0]["cases"]} cases',
        "Both datasets were used to tune the detector; the frozen holdout is shown separately.",
        "line", labels, [dev_trace(a, "Development A"), dev_trace(b, "Development B")],
        "F1 score (%)", percentage=True, ymin=max(0, min(r["f1_percent"] for r in dev) - 5),
        xlabel="Detector version", show_values=True)
    add("02_holdout_overall", "Frozen holdout: detection performance",
        f'{scope} · Detector v{hold["detector_version"]}',
        "Frozen synthetic evaluation; not evidence of generalization to industrial CAD files.",
        "bar", [r["metric"] for r in overall], [trace("Score", [r["rate_percent"] for r in overall],
            hover=[f'Formula numerator: {r["numerator"]} | denominator: {r["denominator"]}' for r in overall])],
        "Score (%)", percentage=True, show_values=True)
    add("03_holdout_by_category", "Frozen holdout: performance by identifier",
        f'{scope} · Exact-span matching',
        "Synthetic evaluation; category-level precision and recall expose the remaining phone-number errors.",
        "bar", [r["category"] for r in cats], [
            trace(label, [r[key] for r in cats], hover=[metric_hover(r) + f' | Expected: {r["expected_identifiers"]}' for r in cats])
            for label, key in (("Precision", "precision_percent"), ("Recall", "recall_percent"), ("F1", "f1_percent"))],
        "Score (%)", percentage=True, show_values=True)
    error_labels = [
        ("A" if r["dataset"] == "Development A" else "B" if r["dataset"] == "Development B" else "Holdout")
        + " / v" + r["detector_version"] for r in errs
    ]
    add("04_detection_errors", "Detection errors by evaluation",
        f'A: {a[0]["cases"]} cases · B: {b[0]["cases"]} cases · Holdout: {hold["cases"]} cases',
        "Raw error counts; datasets differ in size and difficulty. A and B are development sets.",
        "bar", error_labels, [
            trace(label, [r[key] for r in errs], hover=[f'{r["cases"]} cases | {r["expected_identifiers"]} expected identifiers' for r in errs])
            for label, key in (("False positives", "false_positives"), ("False negatives", "false_negatives"))],
        "Number of errors", integer=True, show_values=True, rotate=True)
    for name, title, subtitle, note in (
        ("05_privacy_effectiveness", "Privacy checks on synthetic files",
         "Observable planted identifiers, engineering text, metadata and source integrity",
         "Denominators differ by metric; ZIP repeats documents. OCR and hidden content may escape detection."),
        ("06_geometry_preservation", "STEP geometry preservation checks",
         "Synthetic FreeCAD models and deliberately altered negative controls",
         "Metric and topology count matches do not prove geometric identity or identical connectivity."),
    ):
        rows = t[name]
        add(name, title, subtitle, note, "hbar", [r["metric"] for r in rows],
            [trace("Checks passed", [r["rate_percent"] for r in rows],
                   hover=[f'{r["successful_checks"]}/{r["total_checks"]} checks' for r in rows],
                   labels=[f'{r["rate_percent"]:.1f}% ({r["successful_checks"]}/{r["total_checks"]})' for r in rows])],
            "Checks passed (%)", percentage=True, show_values=True)

    mixed = t["07_processing_scalability"]
    fx = t["08_throughput_by_format"]
    step = t["10_step_scalability"]
    mix_sub = "Mixed PDF, DXF, PNG and ZIP batches · " + str(mixed[0]["repetitions"]) + " repetitions per size"
    step_sub = "Sequential STEP pipeline + FreeCAD validation · " + str(step[0]["repetitions"]) + " repetitions per size"
    memory_note = "Sampled RSS may miss short-lived peaks and may double-count shared memory."
    def add_time(name, title, subtitle, rows, is_step):
        key = "batch_size" if is_step else "file_count"
        add(name, title, subtitle,
            "Whiskers show observed minimum and maximum processing times; repeated synthetic file operations.",
            "line", [r[key] for r in rows], [
                trace("Median processing time", [r["median_seconds"] for r in rows],
                      hover=[sample_hover(r, is_step) for r in rows],
                      low=[r["minimum_seconds"] for r in rows],
                      high=[r["maximum_seconds"] for r in rows])],
            "Processing time (s)", xlabel="Files per batch", numeric=True, show_values=True)
    add_time("07_processing_scalability", "General processing scales with batch size", mix_sub, mixed, False)
    counts = sorted({r["file_count"] for r in fx})
    fmt_sub = " · ".join([", ".join(str(c) for c in counts) + " files per format batch",
                          str(fx[0]["repetitions"]) + " repetitions"])
    add("08_throughput_by_format", "Processing throughput differs by file format",
        fmt_sub, "Throughput counts top-level files; one ZIP can contain multiple documents. Synthetic workload.",
        "hbar", [r["workload"].upper() for r in fx],
        [trace("Median throughput", [r["median_files_per_second"] for r in fx],
               hover=[sample_hover(r) for r in fx])],
        "Top-level files per second", show_values=True)
    add("09_general_memory", "General processing memory by batch size", mix_sub,
        memory_note, "line", [r["file_count"] for r in mixed],
        [trace("Maximum sampled RSS", [r["maximum_sampled_rss_mib"] for r in mixed],
               hover=[sample_hover(r) for r in mixed])],
        "Sampled RSS (MiB)", xlabel="Files per batch", numeric=True, show_values=True)
    add_time("10_step_scalability", "STEP processing and validation time", step_sub, step, True)
    add("11_step_throughput", "STEP processing throughput by batch size", step_sub,
        "Median successful files per second. Processing success does not authorize release.",
        "line", [r["batch_size"] for r in step],
        [trace("Median successful throughput", [r["median_files_per_second"] for r in step],
               hover=[sample_hover(r, True) for r in step])],
        "Successful files per second", xlabel="STEP files per batch", numeric=True, show_values=True)
    add("12_step_memory", "STEP memory by batch size", step_sub,
        memory_note, "line", [r["batch_size"] for r in step], [
            trace(label, [r[key] for r in step], hover=[sample_hover(r, True) for r in step])
            for label, key in (("Median peak RSS", "median_peak_sampled_rss_mib"),
                               ("Maximum peak RSS", "maximum_peak_sampled_rss_mib"))],
        "Sampled RSS (MiB)", xlabel="STEP files per batch", numeric=True, show_values=False)
    return specs


def value_text(v, spec, compact=False):
    if v is None:
        return ""
    if spec.get("percentage"):
        return ("100%" if v == 100 and compact else f"{v:.1f}%" if compact else f"{v:.2f}%")
    if spec.get("integer"):
        return f"{v:.0f}"
    if v == 0:
        return "0"
    if abs(v) < 0.1:
        return f"{v:.3f}"
    return f"{v:.2f}"


def limits(spec):
    if spec.get("percentage"):
        return spec.get("ymin", 0), 112 if spec["kind"] == "hbar" else 108
    vals = [v for s in spec["series"] for v in s["y"] if v is not None]
    vals += [v for s in spec["series"] for v in (s["high"] or [])]
    maximum = max(vals) if vals else 0
    return 0, max(1, maximum * (1.28 if spec["kind"] == "hbar" else 1.18))


def plot_static(spec, png_path, svg_path):
    horizontal = spec["kind"] == "hbar"
    line = spec["kind"] == "line"
    numeric = spec.get("numeric", False)
    multiple = len(spec["series"]) > 1
    fig, ax = plt.subplots(figsize=(11.5, 6.4), facecolor=BG)
    fig.subplots_adjust(left=0.34 if horizontal else 0.10,
                        right=0.95, top=0.76 if multiple else 0.81,
                        bottom=0.25 if spec.get("rotate") else 0.17)
    fig.text(0.06, 0.965, "MACHINA CAD DE-ID  /  BENCHMARK EVIDENCE",
             fontsize=9, weight="bold", color=COLORS[0], va="top")
    fig.text(0.06, 0.918, spec["title"], fontsize=21, weight="bold", color=INK, va="top")
    fig.text(0.06, 0.856, spec["subtitle"], fontsize=11, color=MUTED, va="top")
    fig.text(0.06, 0.035, textwrap.fill(spec["note"], 130), fontsize=9, color=MUTED, va="bottom")
    ax.set_facecolor(BG)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(axis="both", colors=MUTED, length=0, labelsize=10, pad=7)
    xs = np.array(spec["x"]) if numeric else np.arange(len(spec["x"]))
    ymin, ymax = limits(spec)
    width = 0.72 / len(spec["series"])
    for i, s in enumerate(spec["series"]):
        y = np.array([np.nan if v is None else float(v) for v in s["y"]])
        color = COLORS[i % len(COLORS)]
        offset = (i - (len(spec["series"]) - 1) / 2) * width
        if horizontal:
            bars = ax.barh(xs, y, height=0.48, color=color, label=s["name"])
            if spec.get("show_values"):
                for j, bar in enumerate(bars):
                    label = s["labels"][j] if s["labels"] else value_text(s["y"][j], spec)
                    # Percent count labels sit inside long bars with high contrast.
                    inside = bool(spec.get("percentage") and y[j] >= 55)
                    ax.text(y[j] - 1.4 if inside else y[j] + (ymax - ymin) * .012,
                            bar.get_y() + bar.get_height()/2, label,
                            va="center", ha="right" if inside else "left",
                            fontsize=11, weight="bold", color="white" if inside else INK)
        elif line:
            ax.plot(xs, y, color=color, marker="o", markersize=7, linewidth=2.6, label=s["name"])
            if s["low"] is not None:
                ax.errorbar(xs, y, yerr=[y - np.array(s["low"]), np.array(s["high"]) - y],
                            fmt="none", color=color, capsize=4, alpha=0.8, linewidth=1.3)
            if spec.get("show_values"):
                for j, v in enumerate(s["y"]):
                    if v is None:
                        continue
                    # For coincident series, move labels to opposite sides.
                    dy = -15 if multiple and i else 12
                    dx, align = 0, "center"
                    label = value_text(v, spec, compact=True)
                    if numeric and max(xs) >= 250 and j in (0, 1):
                        # The first two points are close on a linear file-count axis.
                        dx, align = 6, "left"
                        if j == 0:
                            label = f"{xs[j]} file: {label}"
                            dy = 43 if spec["name"] == "07_processing_scalability" else 27
                        else:
                            dy = 8
                    ax.annotate(label, (xs[j], y[j]),
                                xytext=(dx, dy), textcoords="offset points", ha=align,
                                va="top" if dy < 0 else "bottom",
                                fontsize=9, color=color, weight="bold")
        else:
            bars = ax.bar(xs + offset, y, width=width * 0.90, color=color, label=s["name"])
            if spec.get("show_values"):
                for j, bar in enumerate(bars):
                    v = s["y"][j]
                    if v == 0 and spec.get("integer"):
                        continue
                    ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + (ymax-ymin)*.014,
                            value_text(v, spec, compact=multiple), ha="center", va="bottom",
                            fontsize=7.5 if multiple else 12, color=INK, weight="bold")
    if horizontal:
        ax.set_yticks(xs, spec["x"])
        ax.invert_yaxis()
        ax.set_xlim(ymin, ymax)
        ax.set_xlabel(spec["ylabel"], color=MUTED, labelpad=10)
        ax.grid(axis="x", color=GRID)
        if spec.get("percentage"):
            ax.set_xticks(np.arange(0, 101, 20))
            ax.xaxis.set_major_formatter(PercentFormatter(100, decimals=0))
    else:
        ax.set_ylim(ymin, ymax)
        if not numeric:
            ax.set_xticks(xs, spec["x"], rotation=24 if spec.get("rotate") else 0,
                          ha="right" if spec.get("rotate") else "center")
        else:
            ax.set_xticks(xs)
            # Avoid crowded labels for 1 and 10 files on the 500-file scale.
            if max(xs) >= 250:
                ax.set_xticks([x for x in xs if x != 1])
        ax.set_ylabel(spec["ylabel"], color=MUTED, labelpad=10)
        if spec.get("xlabel"):
            ax.set_xlabel(spec["xlabel"], color=MUTED, labelpad=8)
        ax.grid(axis="y", color=GRID)
        if spec.get("percentage"):
            ax.yaxis.set_major_formatter(PercentFormatter(100, decimals=0))
            if not line:
                ax.set_yticks(np.arange(0, 101, 20))
        if spec.get("integer"):
            ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    if multiple:
        ax.legend(loc="lower left", bbox_to_anchor=(0, 1.025), ncol=len(spec["series"]),
                  frameon=False, fontsize=10, labelcolor=INK, borderaxespad=0)
    fig.savefig(png_path, dpi=300, facecolor=BG)
    # Preserve text in the SVG for selection/editing.
    with matplotlib.rc_context({"svg.fonttype": "none"}):
        fig.savefig(svg_path, facecolor=BG)
    plt.close(fig)


def plot_interactive(spec, path):
    horizontal = spec["kind"] == "hbar"
    line = spec["kind"] == "line"
    multiple = len(spec["series"]) > 1
    fig = go.Figure()
    ymin, ymax = limits(spec)
    for i, s in enumerate(spec["series"]):
        color = COLORS[i % len(COLORS)]
        hover = s["hover"] or [""] * len(spec["x"])
        labels = s["labels"] or [value_text(v, spec, compact=multiple) for v in s["y"]]
        if spec.get("integer"):
            labels = ["" if v == 0 else text for v, text in zip(s["y"], labels)]
        val = "%{x}" if horizontal else "%{y}"
        category = "%{y}" if horizontal else "%{x}"
        tooltip = category + "<br><b>" + s["name"] + ": " + val + "</b><br>%{customdata}<extra></extra>"
        if line:
            error = None
            if s["low"] is not None:
                error = dict(type="data", symmetric=False,
                             array=[hi-v for hi,v in zip(s["high"], s["y"])],
                             arrayminus=[v-lo for lo,v in zip(s["low"], s["y"])],
                             color=color, thickness=1.5)
            fig.add_trace(go.Scatter(x=spec["x"], y=s["y"], name=s["name"],
                mode="lines+markers", marker=dict(color=color, size=8),
                line=dict(color=color, width=3), error_y=error, customdata=hover,
                hovertemplate=tooltip, connectgaps=False))
        else:
            fig.add_trace(go.Bar(
                x=s["y"] if horizontal else spec["x"],
                y=spec["x"] if horizontal else s["y"],
                orientation="h" if horizontal else "v",
                name=s["name"], marker_color=color, customdata=hover,
                text=labels if spec.get("show_values") else None,
                textposition="inside" if horizontal and spec.get("percentage") and all(v >= 55 for v in s["y"]) else "outside",
                insidetextfont=dict(color="white"),
                cliponaxis=False, hovertemplate=tooltip))
    axis = dict(showgrid=True, gridcolor=GRID, zeroline=False, color=MUTED)
    if horizontal:
        fig.update_xaxes(**axis, title=spec["ylabel"], range=[ymin, ymax],
                         ticksuffix="%" if spec.get("percentage") else "")
        fig.update_yaxes(showgrid=False, color=MUTED, autorange="reversed",
                         categoryorder="array", categoryarray=spec["x"])
    else:
        fig.update_yaxes(**axis, title=spec["ylabel"], range=[ymin, ymax],
                         ticksuffix="%" if spec.get("percentage") else "")
        fig.update_xaxes(showgrid=False, color=MUTED, title=spec.get("xlabel", ""),
                         type="linear" if spec.get("numeric") else "category",
                         tickangle=-24 if spec.get("rotate") else 0)
    fig.update_layout(
        template="plotly_white", paper_bgcolor=BG, plot_bgcolor=BG,
        font=dict(family="Arial, sans-serif", color=INK, size=13),
        title=dict(text="<b>" + html.escape(spec["title"]) + "</b><br><sup>" +
                   html.escape(spec["subtitle"]) + "</sup>", x=0.04, y=0.97,
                   xanchor="left", yanchor="top"),
        margin=dict(l=270 if horizontal else 85, r=45,
                    t=130 if multiple else 110, b=130 if spec.get("rotate") else 105),
        height=590, showlegend=multiple, barmode="group", bargap=0.25,
        legend=dict(orientation="h", x=0, y=1.02, xanchor="left", yanchor="bottom"),
        hoverlabel=dict(bgcolor="white", font_size=13),
        annotations=[dict(text="<br>".join(html.escape(s) for s in textwrap.wrap(spec["note"], 100)),
                          xref="paper", yref="paper", x=0, y=-0.22,
                          xanchor="left", yanchor="top", showarrow=False,
                          align="left", font=dict(size=11, color=MUTED))],
    )
    fig.write_html(str(path), include_plotlyjs=True, full_html=True,
                   config={"responsive": True, "displaylogo": False,
                           "toImageButtonOptions": {"format": "svg", "filename": spec["name"]}})


def generate_figures(input_path, output_dir):
    output_dir = Path(output_dir)
    summary, tables = export_results(input_path, output_dir / "exports")
    dirs = {fmt: output_dir / fmt for fmt in ("png", "svg", "html")}
    for folder in dirs.values():
        folder.mkdir(parents=True, exist_ok=True)
    specs = chart_specs(tables)
    for spec in specs:
        name = spec["name"]
        plot_static(spec, dirs["png"] / (name + ".png"), dirs["svg"] / (name + ".svg"))
        plot_interactive(spec, dirs["html"] / (name + ".html"))
        print("Generated:", name)
    return summary, specs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_PLOTS)
    args = parser.parse_args()
    summary, specs = generate_figures(args.input, args.output_dir)
    print("\nMACHINA CAD DE-ID — VISUALIZATION COMPLETE")
    print(f"{len(specs)} PNG, {len(specs)} SVG, {len(specs)} standalone HTML charts")
    print(f"CSV and JSON export: {summary}")
    print("Historical reports were not modified or rerun.")


if __name__ == "__main__":
    main()
