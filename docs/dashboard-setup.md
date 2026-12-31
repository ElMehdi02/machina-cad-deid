# Benchmark explorer — maintenance

This static site is designed for the repository's `docs/` GitHub Pages publishing directory.

## Preview

From the repository root:

```bash
open docs/index.html
```

The included Plotly.js runtime is local, so charts can load offline and do not require an external CDN. CSV and figure downloads are stored in `docs/benchmark-data/`. The directory name intentionally avoids the existing `data/` ignore rule.

## Update the historical aggregate data

After regenerating the visualizations from the preserved benchmark reports:

```bash
python -m benchmarks.generate_figures
python -m benchmarks.publish_dashboard
open docs/index.html
```

The second command prepares only local aggregate assets, not a deployment. It retains the bundled Plotly runtime and license; a runtime upgrade should be reviewed separately.

## GitHub Pages

Review the local site and all public aggregate data before publishing. The existing `docs/architecture.md` is not modified by this dashboard.

Stage only the dashboard files:

```bash
git add docs/index.html docs/.nojekyll docs/assets docs/benchmark-data docs/dashboard-setup.md benchmarks/publish_dashboard.py
git diff --cached --check
git diff --cached --stat
```

Publish via your repository's Pages settings with `main` and `/docs` as the selected publishing source. Do not add raw benchmark reports, private keys or source input files. A Pages site is public.

## Evaluation scope

All displayed values come from the existing aggregate export. The development sets informed tuning; the frozen holdout is synthetic. Metrics, topology counts and controlled planted privacy checks do not establish complete de-identification or authorize release.

The dashboard modules and all twelve Plotly trace/layout specifications were validated before delivery. A live Chromium preview could not be completed in the build environment, so the first local browser check is part of the setup.
