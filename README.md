# Machina CAD De-ID

**Privacy-aware de-identification of CAD files and engineering documents, with independent privacy auditing and geometry-preservation evaluation.**

Machina CAD De-ID is a local Python research prototype that reduces the exposure of sensitive identifiers in engineering files while retaining useful technical information. It combines rule-based detection, deterministic keyed pseudonymization, format-aware processing, independent privacy checks, and a dedicated STEP geometry-validation workflow.

[Interactive benchmark explorer](https://elmehdi02.github.io/machina-cad-deid/) · [Architecture documentation](docs/architecture.md) · [Benchmark data](docs/benchmark-data/benchmark_summary.json) · [Installation](#installation) · [License](LICENSE)

| Frozen holdout F1 | Observable identifiers removed | STEP geometry checks | Successful processing operations |
| :---: | :---: | :---: | :---: |
| **98.54%** | **30 / 30** | **6 / 6 models** | **3,180** |

**Evaluation scope:** These results come from controlled synthetic experiments with different denominators. Processing operations include repeated files rather than distinct designs. This is a research prototype, not a certification of anonymity, geometric equivalence, security, regulatory compliance, or suitability for release. Every successful output requires manual release review.

## Contents

- [Problem and objectives](#problem-and-objectives)
- [Supported formats](#supported-formats)
- [System architecture](#system-architecture)
- [Local CAD De-ID Studio](#local-cad-de-id-studio)
- [Installation](#installation)
- [Usage and output interpretation](#usage-and-output-interpretation)
- [Technical methodology](#technical-methodology)
- [Experimental evaluation](#experimental-evaluation)
- [Interactive results and downloads](#interactive-results-and-downloads)
- [Reproducing the experiments](#reproducing-the-experiments)
- [Repository structure](#repository-structure)
- [Privacy boundaries and limitations](#privacy-boundaries-and-limitations)
- [Future research](#future-research)
- [License](#license)

## Problem and objectives

CAD models, technical drawings, specifications, and engineering document archives can contain contact details, internal project numbers, account identifiers, identifying filenames, and metadata. Removing those identifiers manually is time-consuming. Unselective redaction can also remove dimensions, material specifications, or other technical information needed for legitimate analysis.

Machina CAD De-ID investigates how to:

1. Detect selected sensitive identifiers across heterogeneous engineering formats.
2. Replace identifiers consistently when text replacement is supported, or mask sensitive pixels in images.
3. Retain useful engineering text and avoid unintended changes to geometry.
4. Separate independent privacy verification from the initial detection and processing logic.
5. Produce pseudonymous output filenames and structured reports without recording matched sensitive values in the folder-level summary.
6. Measure detection accuracy, privacy effectiveness, engineering preservation, processing time, throughput, and memory usage.
7. Keep release authorization outside the automated processing decision.

The system is designed for local processing. The public benchmark website presents synthetic evaluation evidence; it is not an upload service or a public interface for confidential CAD processing.

## Supported formats

| Format | Extensions | Processing approach |
| --- | --- | --- |
| PDF | `.pdf` | Text detection and transformation, redaction of selected identifiers, supported metadata sanitization |
| DXF | `.dxf` | Sanitize supported drawing text entities and selected metadata |
| Images | `.png`, `.jpg`, `.jpeg` | OCR-based detection and sensitive-region masking |
| ZIP | `.zip` | Archive safety validation, supported-member processing, pseudonymous member names, and rebuilt archive audit |
| STEP | `.step`, `.stp` | Header and product-text sanitization, structural inspection, independent privacy audit, and FreeCAD metric comparison |

Standalone extension support does not imply that every variant, embedded object, or nested archive member is supported. Native SolidWorks, Inventor, DWG and other unlisted formats are unsupported by the top-level CLI. Particularly complex drawings, scanned or embedded PDF content, CAD assemblies, and external references may require additional handling or be rejected.

## System architecture

![Machina CAD De-ID processing architecture](docs/diagrams/01_system_architecture.svg)

The main entry point, [`src/main.py`](src/main.py), coordinates format routing, temporary staging, privacy auditing, pseudonymous output naming, STEP validation, and JSON reporting.

Non-STEP processors stage an output before auditing it. The orchestrator publishes the staged copy only after the audit completes, using hard-link creation that refuses an existing destination. STEP processing uses a separate temporary workflow and copies its cleaned file into a review directory after its inspection, audit, and FreeCAD validator return successfully.

Every successful artifact remains subject to review, including `NO_PATTERN_MATCHES` outputs and STEP models with `MATCHED_METRICS`.

Read the [complete architecture documentation](docs/architecture.md) for all eight diagrams, implementation details and editable sources:

| Architecture diagram | View |
| --- | --- |
| System architecture | [SVG](docs/diagrams/01_system_architecture.svg) |
| Folder processing workflow | [SVG](docs/diagrams/02_processing_workflow.svg) |
| Detection and pseudonymization | [SVG](docs/diagrams/03_pseudonymization.svg) |
| Independent privacy audit | [SVG](docs/diagrams/04_privacy_audit.svg) |
| STEP geometry validation | [SVG](docs/diagrams/05_step_validation.svg) |
| ZIP archive processing | [SVG](docs/diagrams/06_archive_security.svg) |
| Benchmark framework | [SVG](docs/diagrams/07_benchmark_framework.svg) |
| Manual review and release boundary | [SVG](docs/diagrams/08_manual_review.svg) |

## Installation

### Prerequisites

The recorded evaluation environment used Python 3.9.6 on an ARM64 macOS machine. Other Python versions and operating systems have not been established as equivalent by the reported experiments.

- Python and a virtual environment.
- Tesseract OCR executable for the image pipeline and OCR-related tests.
- FreeCAD command-line executable for actual STEP geometry validation and the CAD geometry benchmarks.
- Dependencies pinned in [`requirements.txt`](requirements.txt).
- Optional plotting dependencies in [`requirements-visualization.txt`](requirements-visualization.txt).

Install the appropriate Tesseract and FreeCAD applications for your operating system before running their respective workflows. The Python package `pytesseract` wraps the separately installed OCR executable; installing it alone does not install Tesseract.

### 1. Clone and install

```bash
git clone https://github.com/ElMehdi02/machina-cad-deid.git
cd machina-cad-deid

python3 -m venv .venv
source .venv/bin/activate

python -m pip install -r requirements.txt
```

For regenerating visualizations and the benchmark explorer:

```bash
python -m pip install -r requirements-visualization.txt
```

Verify external executables separately. On the evaluated Mac, the FreeCAD executable used for the pipeline was:

```bash
tesseract --version
test -x "/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd"
```

Adjust this FreeCAD path for your installation.

### 2. Create local working directories and a private key

```bash
mkdir -p data/input data/output data/private
```

If you do not already have a private key, generate a cryptographically random one locally. The following command uses exclusive creation so it will not replace an existing key:

```bash
python - <<'PY'
import os
import secrets

path = "data/private/key.txt"
try:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
except FileExistsError:
    print("Existing key retained.")
else:
    with os.fdopen(fd, "w", encoding="utf-8") as key_file:
        key_file.write(secrets.token_hex(32) + "\n")
    print("Private key created.")
PY
```

Do not display, share, or commit the key. The same key is necessary when consistent deterministic pseudonyms are required; using different keys separates the corresponding pseudonym namespaces. Use synthetic documents and a separate test key during evaluation, not a production secret.

### 3. Verify the installation

```bash
python -m pytest tests/ -q --disable-warnings
```

Earlier full-suite result on 2026-12-31:

```text
180 passed, 67 warnings in 1.96s
```

Updated validation on January 1, 2027 (Python 3.12.16):

```text
291 passed, 85 warnings in 3.98s
No broken requirements found.
```

The test suite covers detection, pseudonymization, filename handling, document and archive processing, independent privacy auditing, STEP inspection and sanitization, FreeCAD-related validation and integration. The warnings were non-failing in the recorded run and have not all been resolved. Run the suite in your own environment to verify the current result.

## Local CAD De-ID Studio

Machina CAD De-ID Studio is a local engineering review
workspace built with Streamlit, Plotly and FreeCAD.

See the [Studio guide](docs/studio.md) for setup, usage, and validation.

### Studio screenshots

The following views show a synthetic review workflow.

![Studio overview](docs/screenshots/01_overview.png)

![Process files](docs/screenshots/02_processing.png)

![Review results](docs/screenshots/03_review_results.png)

![STEP comparison](docs/screenshots/04_step_comparison.png)

![Geometry validation](docs/screenshots/05_geometry_validation.png)

![DXF comparison](docs/screenshots/06_dxf_comparison.png)


### Workspace

| Section | Function |
| --- | --- |
| Overview | Project introduction and benchmark evidence |
| Process files | Local file processing |
| Review results | Privacy audit and private downloads |
| CAD inspection | Interactive CAD comparison |
| Benchmark evidence | Historical evaluation results |
| Guide | Usage and review instructions |

### Launch the Studio

The updated Studio was tested on macOS ARM64 with
Python 3.12.16 and Streamlit 1.69.0.

```bash
python3.12 -m venv .venv-app
source .venv-app/bin/activate
python -m pip install -r requirements-app.txt
python -m pip install -r requirements-visualization.txt
python -m pip check
python -m streamlit run app.py --server.address 127.0.0.1
```

Open http://127.0.0.1:8501 in your browser.
FreeCAD and Tesseract are separate runtime dependencies.

### Visualization features

- Interactive 3D STEP models with rotation and zoom.
- DXF engineering drawing previews.
- Original and de-identified side-by-side comparisons.
- Volume, surface area and solid count measurements.
- Bounding-box dimensional comparison.
- Independent privacy auditing.
- Private review downloads.

STEP previews use tessellated meshes. Geometry metrics
are independently measured from imported FreeCAD solids.

Original files are explicitly selected for comparison.
Pairing is not automatically verified.

### Review workflow

1. Upload authorized engineering files.
2. Select a pseudonymization key policy.
3. Run local de-identification.
4. Inspect processing and privacy results.
5. Open CAD inspection.
6. Select the corresponding original file.
7. Render the comparison and inspect available metrics.
8. Download private review artifacts when needed.
9. Clear the session.

### Studio validation

Recorded on January 1, 2027:

| Validation | Result |
| --- | ---: |
| Automated tests | 291/291 passed |
| STEP processing and figure construction | 6/6 passed |
| Modified geometry comparisons | 2/2 correctly rejected |
| Dependency compatibility | No broken requirements |

The six synthetic model types were box, bracket,
cylinder, drilled block, sphere and multiple solids.

Negative controls tested an altered box and a model
with a removed solid. Both were correctly rejected.

These additional synthetic checks are separate from
the automated pytest count and historical benchmarks.

Matching geometry measurements do not prove complete
geometric equivalence or privacy. Manual review remains
mandatory for every produced artifact.

## Usage and output interpretation

Place authorized local input files in `data/input/`.

### Process a folder

```bash
python -m src.main \
  --input data/input \
  --output data/output/full_run \
  --key-file data/private/key.txt
```

To explicitly select the FreeCAD executable for STEP validation on macOS:

```bash
python -m src.main \
  --input data/input \
  --output data/output/full_run \
  --key-file data/private/key.txt \
  --freecad-cmd "/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd"
```

The CLI selects a new sibling run directory when the requested output directory is already populated. The output directory must not be equal to or inside the input directory.

Illustrative output structure, with schematic filenames:

```text
data/output/full_run/
├── FILE_<pseudonymous-id>.pdf
├── FILE_<pseudonymous-id>.dxf
├── FILE_<pseudonymous-id>.png
├── FILE_<pseudonymous-id>.zip
├── review_required/
│   └── FILE_<pseudonymous-step-id>.step
└── processing_report.json
```

### Interpret the report

| Report collection | Meaning |
| --- | --- |
| `processed` | Non-STEP artifact processed, audited, and saved |
| `review_required` | STEP review artifact and recorded geometry status |
| `failed` | Processing did not complete; type and exception class recorded |
| `unsupported` | Extension is not handled by the top-level processor |

Important fields include:

- `replacements`: processor-reported replacement count.
- `privacy_status`: independent audit status, either `NO_PATTERN_MATCHES` or `REVIEW_REQUIRED`.
- `privacy_findings`: number of pattern findings.
- `registered_pseudonyms`: findings recognized by the scoped provenance registry.
- `unverified_findings`: findings not confirmed as registered pseudonyms.
- `privacy_categories`: finding counts by category.
- `geometry_validation`: returned FreeCAD geometry-validation status for successful STEP review artifacts.
- `release_status`: always `REVIEW_REQUIRED` for successful outputs.

A registered pseudonym is a known replacement, not automatically an original identifier leak. Conversely, no pattern matches do not imply that every identifier has been removed. A completed audit with findings does not necessarily prevent saving an artifact for review. Audit or processing exceptions prevent the normal publication path for that artifact.

The STEP-specific `review_required` collection is not a count of every artifact requiring release review; the successful non-STEP files in `processed` also require it.

## Technical methodology

### Identifier detection

The [sensitive-information detector](src/detector.py) uses regular expressions and contextual rules for five categories:

| Category | Example of a synthetic input |
| --- | --- |
| Email | `engineer@example.com` |
| Phone | `412-555-0198` |
| Website | `https://example.org/manual` |
| Project ID | `PROJECT-DEMO-2028` |
| Account | `ACCT-12345678` |

The detector returns category and exact character spans. Development focused on international phone formats, engineering numeric false positives, project/account identifier formats, URL boundaries and overlapping labels. The detector version used for frozen evaluation is **3.1**.

### Pseudonymization and filename privacy

The [pseudonymizer](src/pseudonymizer.py) uses HMAC-SHA256 with a secret key to generate deterministic category-specific text replacements. Supported identifiers can therefore retain consistent pseudonymous references across files without publishing their original values. Image masking is a separate operation, not textual pseudonymization.

The folder orchestrator derives non-STEP filenames from the HMAC-SHA256 of each relative source path, using the first 24 hexadecimal characters and retaining the lowercase extension. STEP filenames also incorporate an additional path digest, helping distinguish equal original basenames in different folders.

Deterministic replacements remain linkable when the same key is reused. Key compromise, inference from retained context, and digest collisions remain relevant risks.

### Independent privacy auditing

The [privacy auditor](src/privacy_auditor.py) inspects saved intermediate artifacts separately from the initial detector. Format-specific inspection, including treatment of selected typed numeric DXF values, reduces some engineering-related false alarms.

Scoped pseudonym provenance distinguishes matches recognized as generated replacements from unverified findings. The folder-level summary exposes counts, categories and classifications rather than matched sensitive text.

The auditor is independent in its processing role; it is not an independent external certification or a guarantee that its failure modes do not overlap with the detector's.

### Archive safety

The [archive processor](src/archive_processor.py) supports validation of input paths, duplicate members, symbolic links, unsupported members, member counts and expanded size. Approved member formats are processed individually, and the reconstructed ZIP is independently audited before the normal staged publication operation.

See the source for exact allowlists and limits. The top-level supported-format table does not establish support for nested archives or all possible ZIP member formats.

### STEP geometry workflow

![STEP sanitization and geometry validation](docs/diagrams/05_step_validation.svg)

The dedicated STEP workflow inspects the original file, sanitizes the header and supported product data into temporary files, re-inspects the cleaned STEP, performs an independent privacy audit, and invokes the FreeCAD validation runner against the original and cleaned models.

The returned geometry status is recorded. A successful validator call does not authorize release, even if the reported metrics match. The current orchestrator saves such outputs for manual review regardless of the returned geometry status.

The controlled geometry benchmark additionally evaluates shape validity and topology counts. Matching these measurements does not prove geometric identity or identical topological connectivity.

## Experimental evaluation

The historical benchmark suite separates detection development, a frozen synthetic holdout, file-level privacy checks, geometry preservation, general throughput and STEP scalability. Each result below is from the archived evaluation on 2026-12-26, rather than an estimate or a new run.

### 1. Detector development

Two development datasets informed the refinement of the rules:

- **Development A:** `synthetic-v1`, 98 cases, 60 expected identifiers.
- **Development B:** `independent-synthetic-v1`, 111 cases, 81 expected identifiers. Despite its original dataset name, it subsequently informed tuning and is treated here as a development dataset.

| Dataset | Detector version | Precision | Recall | F1 | Exact-case accuracy |
| --- | --- | ---: | ---: | ---: | ---: |
| A | 1.0 | 91.53% | 90.00% | 90.76% | 90.82% |
| A | 2.0 | 100.00% | 100.00% | 100.00% | 100.00% |
| A | 3.0 | 98.33% | 98.33% | 98.33% | 98.98% |
| A | 3.1 | 100.00% | 100.00% | 100.00% | 100.00% |
| B | 2.0 | 91.25% | 90.12% | 90.68% | 88.29% |
| B | 3.0 | 95.06% | 95.06% | 95.06% | 96.40% |
| B | 3.1 | 100.00% | 100.00% | 100.00% | 100.00% |

The final development scores measure fit to the development cases, not performance on unseen industrial files. Version 3.0 temporarily regressed on Development A while improving the second dataset; version 3.1 corrected the observed nested-label span errors.

Data: [Detector improvement CSV](docs/benchmark-data/csv/01_detector_improvement.csv) · [Error comparison CSV](docs/benchmark-data/csv/04_detection_errors.csv).

### 2. Frozen synthetic holdout evaluation

The final detector was evaluated without changing its source during the frozen holdout run.

| Evaluation characteristic | Value |
| --- | ---: |
| Dataset | `holdout-synthetic-v1` |
| Detector version | 3.1 |
| Random seed | 20261226 |
| Total cases | 500 |
| Expected identifiers | 450 |
| True positives | 439 |
| False positives | 2 |
| False negatives | 11 |
| **Precision** | **99.55%** |
| **Recall** | **97.56%** |
| **F1 score** | **98.54%** |
| Exact-case accuracy | 489/500 (97.80%) |
| Engineering-negative cases preserved | 150/150 (100%) |
| Mean detector-only time | 11.22 microseconds per case |

A true positive requires the correct category and exact start/end span. Precision is TP/(TP + FP), recall is TP/(TP + FN), and F1 is their harmonic mean. A case is exact when its entire expected detection set matches.

#### Category-level results

| Identifier | Expected | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Email | 93 | 93 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| Phone | 91 | 80 | 2 | 11 | 97.56% | 87.91% | 92.49% |
| Website | 85 | 85 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| Project ID | 87 | 87 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| Account | 94 | 94 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| **Total** | **450** | **439** | **2** | **11** | **99.55%** | **97.56%** | **98.54%** |

All remaining identifier-level errors in this evaluation involved phone numbers. The frozen case set is synthetic, template generated, and not statistically independent. Its author knew the detector's categories and development history. No external real-world validation has been established.

The 150 negative cases measure false detections in selected engineering text, not full-document or CAD geometry integrity. The 11.22 microseconds is text detection time, excluding file processing, OCR and geometry checking.

Data: [Overall holdout CSV](docs/benchmark-data/csv/02_holdout_overall.csv) · [Per-category CSV](docs/benchmark-data/csv/03_holdout_by_category.csv).

### 3. File-level privacy effectiveness

Four synthetic top-level inputs (PDF, DXF, PNG and ZIP) were evaluated, representing six document occurrences because the ZIP repeats standalone documents. Identifier and engineering-text markers were planted before processing and then checked in observable source and cleaned output content.

| Measurement | Successful / evaluated |
| --- | ---: |
| Top-level file evaluations | 4/4 |
| Removal of observable planted identifier occurrences | 30/30 |
| Preservation of planted engineering text occurrences | 30/30 |
| Observable planted metadata checks | 7/7 |
| Eligible expected text pseudonyms found | 20/20 |
| Original top-level files unchanged | 4/4 |

The recorded processing time was **1.145 seconds**, with **1.690 seconds** total benchmark time. These checks cover the planted, observable content only; they do not establish complete de-identification, absence of hidden content or general file-level effectiveness. OCR can miss identifiers and image masking is not pseudonymization.

Data: [Privacy effectiveness CSV](docs/benchmark-data/csv/05_privacy_effectiveness.csv).

### 4. STEP geometry preservation

Six synthetic FreeCAD models were generated and evaluated: a box, cylinder, sphere, drilled block, bracket and multiple-solid model. Two additional negative controls deliberately changed dimensions or removed a solid.

| Measurement | Result |
| --- | ---: |
| Models passing benchmark | 6/6 |
| Selected geometry metric matches | 6/6 |
| Topology-count / validity checks | 6/6 |
| Original models unchanged | 6/6 |
| Altered negative controls correctly rejected | 2/2 |
| Maximum observed volume error | 0.0 mm³ |
| Maximum observed surface-area error | 0.0 mm² |
| Maximum observed bounding-box dimensional error | 0.0 mm |

The reported maximum errors apply to successful comparisons. The geometry benchmark uses absolute tolerance of 10⁻⁶ mm³ for volume, 10⁻⁶ mm² for area, 10⁻⁶ mm for bounding-box dimensions, a volume/area relative tolerance of 10⁻⁹, and exact topology-count comparisons.

These findings demonstrate preservation of the measured features for the tested synthetic models, not mathematical identity of arbitrary CAD shapes. Complex assemblies, external references and real-world design diversity remain outside the demonstrated evaluation scope.

Data: [Geometry preservation CSV](docs/benchmark-data/csv/06_geometry_preservation.csv).

### 5. General performance and scalability

The general workload uses repeated synthetic PDF, DXF, PNG and ZIP files, including mixed and per-format batches. STEP is excluded from this benchmark and evaluated separately.

**30/30 experiments passed; 2,853/2,853 measured top-level file operations succeeded and their sources remained unchanged.**

Mixed workloads were run three times at each size:

| Files per batch | Median time (s) | Median files/s | Maximum sampled RSS (MiB) |
| ---: | ---: | ---: | ---: |
| 1 | 0.010 | 99.07 | 133.06 |
| 10 | 2.195 | 4.56 | 210.78 |
| 50 | 13.128 | 3.81 | 214.03 |
| 100 | 27.863 | 3.59 | 214.67 |
| 250 | 68.759 | 3.64 | 210.89 |
| 500 | 139.902 | 3.57 | 211.47 |

The single-file mixed batch contained one PDF, so it is not directly comparable to the larger mixed-format batches.

Per-format workloads consisted of ten top-level files, repeated three times:

| Format | Median processing time (s) | Median files/s |
| --- | ---: | ---: |
| PDF | 0.087 | 114.52 |
| DXF | 0.123 | 81.13 |
| PNG | 5.391 | 1.86 |
| ZIP | 5.661 | 1.77 |

The OCR and archive workloads differ substantially from PDF and DXF. ZIP throughput counts top-level archives that can contain multiple member documents, not individual members.

Data: [Mixed scalability CSV](docs/benchmark-data/csv/07_processing_scalability.csv) · [Per-format throughput CSV](docs/benchmark-data/csv/08_throughput_by_format.csv) · [General memory CSV](docs/benchmark-data/csv/09_general_memory.csv).

### 6. STEP scalability

The sequential STEP pipeline plus FreeCAD metric validation was evaluated on repeated files drawn from six synthetic model types.

**15/15 experiments passed; 327/327 measured STEP operations succeeded, matched the production geometry metrics, and had unchanged source files.** All resulting artifacts remained in the manual-review workflow.

| STEP files per batch | Median time (s) | Median files/s | Maximum sampled RSS (MiB) |
| ---: | ---: | ---: | ---: |
| 1 | 0.146 | 6.87 | 151.53 |
| 6 | 0.810 | 7.40 | 158.38 |
| 12 | 1.606 | 7.47 | 157.42 |
| 30 | 4.002 | 7.50 | 158.61 |
| 60 | 8.000 | 7.50 | 158.94 |

Each batch size was repeated three times. Warm-up and workload preparation are excluded from the measured STEP processing time. These are metric-comparison successes; topology-count evaluation belongs to the separate six-model geometry benchmark.

Across the general and STEP scalability experiments there were **3,180 successful repeated top-level file operations** (2,853 + 327), not 3,180 unique designs, and not 3,180 proven de-identifications.

Data: [STEP scalability CSV](docs/benchmark-data/csv/10_step_scalability.csv) · [STEP throughput CSV](docs/benchmark-data/csv/11_step_throughput.csv) · [STEP memory CSV](docs/benchmark-data/csv/12_step_memory.csv).

### Benchmark environment and measurement limitations

| Item | Recorded configuration |
| --- | --- |
| Processor architecture | ARM64 / Apple M5 Pro |
| CPU count | 15 logical and 15 physical CPUs |
| Installed memory | 24 GiB |
| Operating system | macOS, ARM64 |
| Python | 3.9.6 |
| psutil | 7.2.2 |
| FreeCAD evaluation build | 26.3.0, Git build dated 2026-12-03 (as recorded by FreeCAD) |
| Timing repetitions | Three per general and STEP workload size |
| Memory sampling interval | 0.05 seconds |

Memory results use sampled resident set size (RSS), expressed in MiB. Sampling can miss short-lived peaks and summing process RSS may double-count shared memory. General experiments share a Python process; operating-system caching and hardware can influence measurements. The results characterize these controlled workloads on the recorded environment and should not be extrapolated to all file sizes or production systems.

## Interactive results and downloads

### [Open the Machina CAD De-ID Benchmark Explorer](https://elmehdi02.github.io/machina-cad-deid/)

The repository includes a static benchmark explorer for GitHub Pages with interactive Plotly charts, hoverable values, detailed results, downloadable tables, and methodology notes. The bundled Plotly runtime permits local viewing without a CDN.

If the public Pages deployment is unavailable, open the dashboard locally from the repository root (macOS):

```bash
open docs/index.html
```

On other operating systems, open `docs/index.html` in your browser.

| Resource | Link |
| --- | --- |
| Aggregate benchmark data and provenance hashes | [JSON](docs/benchmark-data/benchmark_summary.json) |
| Summary metrics | [CSV](docs/benchmark-data/summary_metrics.csv) |
| Twelve figures in PNG, SVG, and standalone interactive HTML | [Figures ZIP](docs/benchmark-data/figures.zip) |
| Individual chart datasets | [CSV directory](docs/benchmark-data/csv/) |
| Dashboard maintenance and deployment guide | [Setup documentation](docs/dashboard-setup.md) |

These public outputs are derived from archived synthetic reference reports, not raw confidential customer files.

## Reproducing the experiments

Install the dependencies and external executables described above. Run the commands below from the repository root. The datasets are generated or defined by the tracked benchmark code. Use synthetic test data and benchmark-specific keys only.

### Run individual evaluations

```bash
# Detection development evaluations
python -m benchmarks.detection_benchmark
python -m benchmarks.independent_benchmark

# Frozen synthetic holdout
python -m benchmarks.holdout_benchmark

# File-level privacy and geometry
python -m benchmarks.privacy_benchmark
python -m benchmarks.geometry_benchmark
```

The frozen evaluation protocol records hashes of the detector source and generated dataset. Do not tune the detector against the frozen holdout and continue reporting it as an untouched test. If refining the rules using holdout errors in future work, evaluate on a new independent holdout.

For scalability configuration, inspect the actual supported options first:

```bash
python -m benchmarks.performance_benchmark --help
python -m benchmarks.step_scalability_benchmark --help
```

To reproduce the reported workload configuration, use the documented arguments to select:

- General batches of 1, 10, 50, 100, 250 and 500 files; three repetitions; ten files per per-format batch; PDF, DXF, PNG and ZIP.
- STEP batches of 1, 6, 12, 30 and 60 files; three repetitions; the six synthetic model types.

The full general workload is substantially longer than a smoke test. Do not replace archived historical references when running new experiments. Fixed-filename development reports should be backed up outside the active result path before rerunning. The original historical V1, V2 and V3 reports are evidence from earlier detector versions; the current source cannot recreate those earlier versions' outputs merely by rerunning the present detector.

### Historical holdout provenance

| Artifact | SHA-256 |
| --- | --- |
| Detector source v3.1 | `7468cfd0364db8a17934a05b22766a62257e39b8ae944af55f93fba24b7c4376` |
| Generated holdout dataset | `2c92db510da1c74e2a7d010ef5972f64a7b167ed0b7991fbc74898899ec6f0d5` |

The frozen benchmark reported that the detector source did not change during evaluation. Additional reference-report hashes are present in the [published aggregate JSON](docs/benchmark-data/benchmark_summary.json).

### Consolidate existing historical reports and regenerate charts

The local archived benchmark reports are ignored by Git. A fresh clone contains benchmark code, the aggregate results and prebuilt visualizations, but does not contain the twelve original JSON report files needed for the historical consolidation.

With the archived reference reports available locally in `benchmarks/results/`:

```bash
python -m benchmarks.run_benchmarks --mode existing
python -m benchmarks.generate_figures
python -m benchmarks.publish_dashboard
```

The existing-mode runner consolidates the historical references without rerunning experiments. The plotting script can also accept an authorized saved reference export using `--input`. The publication script prepares static assets under `docs/`; it does not itself deploy them to a live server.

Review the public aggregate files before publishing. GitHub Pages uses the repository's `main` branch and `/docs` folder as its configured source.

## Repository structure

```text
machina-cad-deid/
├── app.py                          # Streamlit Studio
├── studio_backend.py               # Processing adapter
├── studio_mesh.py                  # STEP visualization
├── studio_dxf.py                   # DXF previews
├── studio_compare.py               # Visual comparison
├── studio_geometry.py              # Geometry dashboard
├── studio_theme.py                 # Workspace styling
├── studio_overview.py              # Benchmark overview
├── requirements-app.txt
├── src/
│   ├── main.py
│   ├── detector.py
│   ├── pseudonymizer.py
│   ├── filename_anonymizer.py
│   ├── privacy_auditor.py
│   ├── pdf_processor.py
│   ├── cad_processor.py
│   ├── image_processor.py
│   ├── archive_processor.py
│   ├── step_processor.py
│   ├── step_product_anonymizer.py
│   └── ...                          # STEP utilities and FreeCAD validation
├── tests/                           # Automated processor and integration tests
├── benchmarks/
│   ├── detection_benchmark.py
│   ├── independent_benchmark.py
│   ├── holdout_dataset.py
│   ├── holdout_benchmark.py
│   ├── privacy_benchmark.py
│   ├── geometry_benchmark.py
│   ├── performance_benchmark.py
│   ├── step_scalability_benchmark.py
│   ├── run_benchmarks.py
│   ├── export_results.py
│   ├── generate_figures.py
│   └── publish_dashboard.py
├── docs/
│   ├── index.html                   # Static interactive benchmark explorer
│   ├── architecture.md
│   ├── diagrams/                    # SVG, PNG, editable DOT
│   ├── assets/
│   └── benchmark-data/              # Published synthetic aggregate evidence
├── requirements.txt
├── requirements-visualization.txt
├── LICENSE
└── README.md
```

Local `data/`, `benchmarks/datasets/`, `benchmarks/results/`, and `benchmarks/plots/` directories are deliberately ignored. Do not force-add private inputs, keys, local outputs, or raw benchmark reports to version control.

## Privacy boundaries and limitations

The system implements useful safeguards, but automated detection and pseudonymization cannot establish complete anonymity.

- **Detector coverage:** Only selected identifier categories and patterns are targeted. Personal names, company names, addresses, logos, proprietary identifiers, and other context-specific confidential content may remain.
- **OCR:** Recognition failures, low-resolution images, unusual fonts, layout issues and occluded text can lead to missed or incorrectly masked identifiers.
- **Hidden content:** Unsupported encodings, embedded objects, binary payloads, hidden annotations, metadata, external references and unsupported CAD entities require additional investigation.
- **Geometry:** Even if engineering geometry is preserved, the shape itself may reveal a proprietary design or allow identification. Metric and topology-count matches are not proof of exact geometry.
- **Keyed linkage:** Deterministic pseudonyms may enable linkage across files or datasets. The privacy of pseudonyms depends on key protection and the threat model.
- **Output handling:** Non-STEP hard-link publication prevents overwriting an existing destination. STEP uses a separate existence check and copy operation, without the same concurrent-publication guarantee. The prototype is not hardened for all shared or adversarial filesystem deployments.
- **Evaluation:** The test datasets are controlled and synthetic. Repeated workloads, perfect development scores and planted-marker checks cannot establish industrial generalization.
- **Release:** An independent human or organizational decision is required. The software does not implement an automatic authorized-release mechanism.

Only process files that you possess or are authorized to handle. Keep review artifacts and their reports in a private, access-controlled environment until appropriate review has been completed. Never upload real confidential data to the public benchmark explorer.

## Future research

- Evaluate on authorized industrial CAD and engineering datasets with independently annotated identifiers and richer formats.
- Improve phone detection and measure the next detector version on a new frozen holdout.
- Extend context-aware detection for person and organization names, addresses, proprietary part identifiers, and engineering-specific confidential labels.
- Improve OCR robustness and examine layout and pixel-preservation metrics.
- Expand metadata and embedded-content handling, including more complex PDFs, CAD entities, assemblies and external references.
- Investigate stronger geometry-equivalence, topology-connectivity, annotation-preservation and shape re-identification checks.
- Strengthen concurrency handling, resource limits, key management and deployment security.
- Evaluate additional hardware, larger documents and representative real-world workload distributions.

The priority is evidence-driven extension without compromising the frozen v3.1 benchmark record.

## License

See [LICENSE](LICENSE) for repository licensing terms. The bundled Plotly.js runtime is accompanied by its [license](docs/assets/plotly-LICENSE.txt). Third-party dependencies retain their applicable licenses.


### Final local Studio validation — January 2, 2027

Validation performed on macOS using Python 3.12.16.

| Check | Result |
| --- | --- |
| Automated tests | 292 passed, 0 failed |
| Test execution time | 4.22 seconds |
| Warnings | 85 |
| Dependency compatibility | No broken requirements found |
| Synthetic CAD positive controls (previously recorded) | 6/6 passed |
| Synthetic CAD negative controls (previously recorded) | 2/2 expected rejections |

The final automated test run was performed on commit `acbac41`.

These results support the functionality of the research prototype.
They do not establish complete geometry equivalence, guaranteed
de-identification, industrial generalization, or security certification.

Historical benchmark results remain unchanged.

## Live interactive demo

[Launch Machina CAD De-ID Studio](https://machina-cad-deid-pvajdapp3qxz9syyswvgpjh.streamlit.app)

The public demo supports six bundled synthetic STEP models.
External uploads are disabled. Use the local Studio for your own files.

### Hosted demo validation

- 298 automated tests passed on macOS.
- Six bundled synthetic models passed processing and geometry checks on macOS.
- Cloud processing, drilled block visualization and geometry validation were verified.
- Public access was verified in a private browser session.

This is a research prototype, not a security-certified production application.

