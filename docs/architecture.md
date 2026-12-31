# Machina CAD De-ID — System architecture

Machina CAD De-ID is a local, privacy-oriented processing prototype for CAD files and associated engineering documents. It detects selected sensitive identifiers, sanitizes supported content and metadata, produces pseudonymous filenames, and records privacy and geometry checks for human review. The objective is to reduce identifier exposure while preserving useful engineering information.

**Processing success is not release authorization.** Every successfully processed file remains subject to manual review, including files with no detected patterns and STEP files whose geometry metrics match.

[Benchmark explorer](index.html) · [Source code](../src/) · [Benchmark code](../benchmarks/) · [Tests](../tests/)

## Contents

1. [System architecture](#1-system-architecture)
2. [Folder processing workflow](#2-folder-processing-workflow)
3. [Detection and pseudonymization](#3-detection-and-pseudonymization)
4. [Independent privacy audit](#4-independent-privacy-audit)
5. [STEP sanitization and geometry validation](#5-step-sanitization-and-geometry-validation)
6. [ZIP archive processing](#6-zip-archive-processing)
7. [Benchmark framework](#7-benchmark-framework)
8. [Manual review and release boundary](#8-manual-review-and-release-boundary)
9. [Implementation map](#9-implementation-map)
10. [Limitations and verification](#10-limitations-and-verification)

## 1. System architecture

![System architecture: private inputs, format-specific processing, independent audit, STEP geometry checking and review outputs](diagrams/01_system_architecture.svg)

The orchestration entry point is [src/main.py](../src/main.py). The processing pipeline and benchmark publication pipeline are separate. Local source files and the private key are used during processing; the benchmark explorer is a separate static website containing controlled experimental evidence.

| Input | Processor | Principal processing objective |
| --- | --- | --- |
| PDF (`.pdf`) | `PDFProcessor` | Detect and redact or pseudonymize selected text; sanitize supported metadata |
| DXF (`.dxf`) | `CADProcessor` | Sanitize supported text entities and selected metadata while retaining engineering content |
| PNG / JPEG (`.png`, `.jpg`, `.jpeg`) | `ImageProcessor` | Detect visible identifiers with OCR and mask sensitive regions |
| ZIP (`.zip`) | `ArchiveProcessor` | Validate supported archive members, process them and rebuild the archive |
| STEP (`.step`, `.stp`) | STEP inspection, header and product anonymization | Sanitize selected STEP text/header/product data, inspect and compare geometry metrics |
| Other extensions | Unsupported | Record extension; do not dispatch to a processor |

File extension support at the top-level CLI is not a promise that every valid variant, embedded object or nested file format is supported. The implementation uses PyMuPDF, ezdxf, Pillow, Tesseract OCR and FreeCAD for relevant tasks. See the project's dependency files for installation requirements.

### Local execution

From the repository root, with the project's environment and prerequisites installed:

```bash
python -m src.main \
  --input data/input \
  --output data/output/full_run \
  --key-file data/private/key.txt
```

Supply `--freecad-cmd /path/to/freecadcmd` if an explicit FreeCAD command is needed for STEP validation. The key file must exist and contain a nonempty secret. Keep real key material and source documents outside public version control. Never use the example benchmark or test keys for confidential work.

## 2. Folder processing workflow

![Folder processing flow: validation, supported-extension routing, audited staging, STEP review and report outcomes](diagrams/02_processing_workflow.svg)

The CLI selects a new sibling run directory if the requested output directory already contains entries. The folder processor resolves both paths, rejects an output directory equal to or nested within the input directory, checks for an existing processing report, and enumerates files in sorted order while skipping symbolic-link files.

For non-STEP inputs:

1. Derive a deterministic pseudonymous destination name from the relative input path and secret key.
2. Process the source into a temporary staging directory within the output directory.
3. Run an independent privacy audit within the same provenance scope and summarize its findings.
4. Create the final output with a hard link to the staged file only after the audit completes; hard-link creation refuses an existing destination.
5. Record the result. Processor, audit or publication exceptions are handled as failures.

STEP files follow the separate workflow in [section 5](#5-step-sanitization-and-geometry-validation). The folder-level JSON report is written after traversal.

An illustrative run directory:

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

The report separates routing outcomes:

| Report field | Meaning |
| --- | --- |
| `processed` | Non-STEP artifact was successfully processed, audited and saved |
| `review_required` | STEP review artifact and its recorded validation status |
| `unsupported` | File extension is not routed to a processor |
| `failed` | Processing could not complete; the report records processor type and exception class |

The `processed` list is not a list of approved outputs. Its entries also contain `release_status: REVIEW_REQUIRED`. The number of entries in the STEP-specific `review_required` list does not represent the number of all artifacts requiring review.

## 3. Detection and pseudonymization

![Content and filename paths: supported text extraction, detector, pseudonymizer, provenance, image masking and keyed path identifiers](diagrams/03_pseudonymization.svg)

The rule-based [SensitiveInfoDetector](../src/detector.py) (version 3.1 in the frozen holdout experiment) identifies categories and text spans for emails, phone numbers, websites, project identifiers and account identifiers. Format-specific processors apply transformation to supported content; image processing instead handles sensitive pixels located through OCR.

The [Pseudonymizer](../src/pseudonymizer.py) uses keyed HMAC-SHA256 to generate consistent replacements. The earlier implementation uses a category and normalized identifier value as the HMAC message, permitting category-specific replacement formats. Pseudonym provenance is scoped during processing and can be consulted by the auditor. Deterministic pseudonyms permit linkage across outputs when the same key and normalized identifiers are reused; they must not be treated as irreversible anonymization.

Filename pseudonymization is a separate operation. In the current orchestration code:

- Non-STEP name: `FILE_` plus the first 24 hexadecimal characters of HMAC-SHA256 over the relative POSIX path, followed by the lowercase extension.
- STEP name: a basename from `FilenameAnonymizer`, followed by an additional 16-character HMAC path digest before the extension.

Including the relative path in name derivation helps distinguish equal basenames in different source directories. The output report records pseudonymous paths instead of the original input path. Truncated digests do not guarantee collision freedom; existing destinations are checked.

## 4. Independent privacy audit

![Independent privacy auditing: scan staged content, classify findings against scoped provenance, summarize without matched values, require review](diagrams/04_privacy_audit.svg)

[PrivacyAuditor](../src/privacy_auditor.py) performs separate pattern-based checks on processed artifacts. Format-aware inspection is necessary because engineering formats contain structured numeric data, metadata and visible or embedded text. For example, the ASCII DXF audit was refined to exclude integer data in selected typed group codes rather than treating every ten-digit numeric sequence as a telephone number.

The audit recognizes two statuses in the folder orchestrator:

| Field or value | Interpretation |
| --- | --- |
| `NO_PATTERN_MATCHES` | No patterns matched in the performed scan; undetected identifiers remain possible |
| `REVIEW_REQUIRED` | One or more findings were returned; the findings must be interpreted |
| `REGISTERED_PSEUDONYM` | A matched value is recognized in the supplied provenance registry |
| `UNVERIFIED` or another nonregistered classification | Finding is not confirmed as a generated replacement |

The orchestrator counts registered and unverified findings separately and stores a category breakdown. It accepts both recognized audit statuses and saves review artifacts if the remaining processing steps succeed. An audit exception or an unexpected status prevents the normal publication operation. An unverified finding does not by itself cause the current folder orchestrator to discard the artifact.

Illustrative report entry (schematic, not a new measured result):

```json
{
  "file": "FILE_example.pdf",
  "type": "pdf",
  "replacements": 3,
  "privacy_status": "REVIEW_REQUIRED",
  "privacy_findings": 3,
  "registered_pseudonyms": 3,
  "unverified_findings": 0,
  "privacy_categories": {
    "EMAIL": 1,
    "PHONE": 1,
    "PROJECT_ID": 1
  },
  "release_status": "REVIEW_REQUIRED"
}
```

The report is designed to avoid exposing matched identifier values. A registered pseudonym means that a match is known to the processing provenance, not that all confidential information has been removed. Pattern checks and OCR are limited.

## 5. STEP sanitization and geometry validation

![STEP workflow: original inspection, temporary header and product sanitization, independent audit, FreeCAD comparison and review output](diagrams/05_step_validation.svg)

The `process_step()` function in [src/main.py](../src/main.py) explicitly performs:

1. Inspect the original STEP file with `STEPProcessor().inspect()`.
2. Write an intermediate header-sanitized STEP file using `anonymize_step_header()`.
3. Run `STEPProductAnonymizer` within a provenance scope to produce a cleaned STEP file.
4. Inspect the cleaned file and audit it with `PrivacyAuditor`.
5. Validate the original against the cleaned file with `validate_with_freecad()`.
6. Copy the cleaned file into `review_required/` and record the returned geometry status.

The intermediate files are created in a temporary directory; the source is separate from those intermediate paths. A processing or validation exception is recorded as a failure. If the validator returns a status without raising an exception, the current caller copies the cleaned file to the review directory irrespective of whether that status establishes a metric match.

The geometry benchmark compares selected metrics (volume, surface area and bounding-box dimensions) and topology-count measurements on controlled synthetic solids. Metric equality or matched topology counts are evidence of measured preservation, not proof of identical solid geometry, equivalent assemblies, or absence of identifying shapes.

All successful STEP review artifacts have `status: REVIEW_REQUIRED` and `release_status: REVIEW_REQUIRED`. No STEP status automatically authorizes release.

## 6. ZIP archive processing

![ZIP archive processing: validation, supported-member processing, rebuild, independent archive audit and failure paths](diagrams/06_archive_security.svg)

ZIP files are delegated to [ArchiveProcessor](../src/archive_processor.py), then independently audited as staged artifacts by the folder orchestrator.

The archive safeguards demonstrated in prior implementation output and tests include:

- Rejection of unsafe member paths, duplicate entries and symbolic links.
- Limits on expanded size and member count.
- Rejection of unsupported members.
- Processing supported members through format-specific handlers.
- Rebuilding with pseudonymous member names and sanitized archive metadata.
- Independent auditing of supported output members.

This diagram describes the tested safeguards conceptually; consult the current archive processor and auditor for the exact member allowlist, limits and metadata policy. Support for a standalone file type does not establish support for that type inside an archive, or for nested ZIP archives.

An exception prevents the normal staged publication path and is recorded under `failed`. Successful archive processing still requires manual release review.

## 7. Benchmark framework

![Benchmark evidence flow: development and holdout detection, privacy, geometry, performance, historical reports, charts and public dashboard](diagrams/07_benchmark_framework.svg)

The evaluation framework uses separately identified controlled experiments. Benchmark results are preserved as historical evidence rather than overwritten by dashboard generation. The benchmark runner can consolidate existing references; export and visualization tools produce presentation-ready summaries derived from those references.

| Experiment | Main measured outcomes |
| --- | --- |
| Development and second synthetic detection datasets | Exact-span precision, recall, F1, category results and engineering negative cases |
| Frozen synthetic holdout | Exact-span detection on 500 cases; separate from earlier tuning datasets |
| Privacy effectiveness | Observable planted identifiers removed, engineering text retained, metadata checks, pseudonym consistency and source integrity |
| STEP geometry | Measured geometry and topology-count preservation, negative controls and source integrity |
| General performance | Repeated supported-format processing operations, timing, throughput and memory |
| STEP scalability | Repeated STEP workloads, timing, throughput and memory |

### Selected historical results

The following values are from the reported controlled experiments, not from a new evaluation performed for this document.

| Evidence | Observed result |
| --- | --- |
| Frozen holdout (detector v3.1, 500 synthetic cases, 450 expected identifiers) | **99.55% precision, 97.56% recall, 98.54% F1** |
| Holdout exact-span counts | 439 true positives, 2 false positives, 11 false negatives |
| Holdout exact-case accuracy | 489/500 cases (97.8%) |
| Holdout engineering-negative cases | 150/150 preserved |
| Privacy effectiveness | 30/30 observable planted identifier occurrences removed; 30/30 planted engineering text occurrences preserved |
| Privacy metadata and consistency | 7/7 observable metadata checks; 20/20 eligible expected pseudonyms found |
| STEP geometry | 6/6 synthetic models matched selected metrics and topology counts; 2/2 negative controls correctly rejected |
| Processing operations | 2,853 general + 327 STEP = 3,180 successful repeated operations |

The development datasets were used in detector refinement; their perfect final scores should not be presented as independent estimates of generalization. The frozen holdout provides a more informative synthetic evaluation, but it is not external real-world validation. In that holdout the remaining detection errors involved phone numbers. Repeated processing operations are not a count of distinct source documents.

### Reproducible visualization

The historical benchmark JSON reports remain local under `benchmarks/results/`. From the repository root, the visualization workflow can use existing reports:

```bash
python -m benchmarks.run_benchmarks --mode existing
python -m benchmarks.generate_figures
```

See [dashboard setup](dashboard-setup.md) for the publication workflow. The dashboard is served from `docs/index.html`, with bundled assets and public benchmark summaries under `docs/`. PNG, SVG and standalone HTML figures support presentations and interactive exploration. Public exports are intended to contain synthetic aggregate evidence, not original confidential files, private keys or raw processing data.

## 8. Manual review and release boundary

![Review boundary: processed non-STEP and STEP review artifacts, report, external human review, approval or withholding](diagrams/08_manual_review.svg)

The automated system ends at production of review artifacts and reporting. **External authorization is a separate human or organizational decision, not an implemented automatic approval function.**

A suggested manual review checklist:

- Inspect visible text, OCR-sensitive regions, filenames, layers, metadata and other relevant hidden or embedded content.
- Investigate unverified findings and confirm that registered replacements are appropriate.
- Check engineering document usability, dimensions, annotations and geometry relevant to the intended purpose.
- For archives, review the contents as well as the enclosing ZIP.
- Evaluate residual confidentiality risk, including potentially identifying geometry and cross-file linkage.
- Release only with the required independent authorization; otherwise withhold or remediate the artifact.

These are recommended review activities, not claims that a review UI or release-management subsystem exists.

## 9. Implementation map

| Layer | Tracked source modules |
| --- | --- |
| Orchestration and path handling | [main.py](../src/main.py), [filename_anonymizer.py](../src/filename_anonymizer.py) |
| Detection and replacement | [detector.py](../src/detector.py), [pseudonymizer.py](../src/pseudonymizer.py) |
| Format processors | [pdf_processor.py](../src/pdf_processor.py), [cad_processor.py](../src/cad_processor.py), [image_processor.py](../src/image_processor.py), [archive_processor.py](../src/archive_processor.py) |
| Independent auditing | [privacy_auditor.py](../src/privacy_auditor.py) |
| STEP inspection and sanitization | [step_processor.py](../src/step_processor.py), [step_product_anonymizer.py](../src/step_product_anonymizer.py) |
| FreeCAD validation | [freecad_validation_runner.py](../src/freecad_validation_runner.py), [freecad_geometry_worker.py](../src/freecad_geometry_worker.py), [step_geometry_validator.py](../src/step_geometry_validator.py) |
| Additional STEP/validation modules | [step_data_scanner.py](../src/step_data_scanner.py), [step_data_processor.py](../src/step_data_processor.py), [validator.py](../src/validator.py) |
| Benchmark evaluation | [detection_benchmark.py](../benchmarks/detection_benchmark.py), [independent_benchmark.py](../benchmarks/independent_benchmark.py), [holdout_benchmark.py](../benchmarks/holdout_benchmark.py), [privacy_benchmark.py](../benchmarks/privacy_benchmark.py), [geometry_benchmark.py](../benchmarks/geometry_benchmark.py), [performance_benchmark.py](../benchmarks/performance_benchmark.py), [step_scalability_benchmark.py](../benchmarks/step_scalability_benchmark.py) |
| Consolidation and visualization | [run_benchmarks.py](../benchmarks/run_benchmarks.py), [export_results.py](../benchmarks/export_results.py), [generate_figures.py](../benchmarks/generate_figures.py), [publish_dashboard.py](../benchmarks/publish_dashboard.py) |

Additional tracked modules are included in the map for navigation; their presence does not imply a direct call from the current CLI. The diagrams emphasize the supplied orchestration code, with format-specific behavior summarized from prior implementation and test evidence.

## 10. Limitations and verification

- The detector targets selected identifier classes and patterns, not every form of confidential information.
- OCR can miss or incorrectly recognize text. Embedded and unsupported content may require special handling.
- Pseudonymization does not establish complete anonymity, and preserved geometry may itself identify a design.
- Selected geometry metrics and topology counts cannot establish exact geometric equivalence.
- Hash truncation, deterministic linkage, local filesystem behavior, and key protection are relevant to the threat model.
- Non-STEP publication uses a hard link that refuses an existing target. STEP copying uses a separate existence check followed by `shutil.copyfile()`; it should not be assumed to have the same collision or atomicity guarantees under concurrent runs.
- The controlled synthetic benchmark results are limited to their datasets, observable features, workloads and runtime environment.

For current test verification, run:

```bash
python -m pytest tests/ -q --disable-warnings
```

The tracked test suite covers detection, pseudonymization, format processors, archive validation, privacy auditing, STEP and FreeCAD validation, and integration. The current test pass count is intentionally not stated here; it should be taken from a fresh run in the target environment.

### Diagram files

All eight figures are included in SVG for clean scalable display, PNG for convenient presentation use, and editable Graphviz DOT source for future maintenance. The filenames share the same numbering and descriptive stem.

| Figure | Raster | Editable source |
| --- | --- | --- |
| System architecture | [PNG](diagrams/01_system_architecture.png) | [DOT](diagrams/01_system_architecture.dot) |
| Processing workflow | [PNG](diagrams/02_processing_workflow.png) | [DOT](diagrams/02_processing_workflow.dot) |
| Pseudonymization | [PNG](diagrams/03_pseudonymization.png) | [DOT](diagrams/03_pseudonymization.dot) |
| Privacy audit | [PNG](diagrams/04_privacy_audit.png) | [DOT](diagrams/04_privacy_audit.dot) |
| STEP validation | [PNG](diagrams/05_step_validation.png) | [DOT](diagrams/05_step_validation.dot) |
| Archive processing | [PNG](diagrams/06_archive_security.png) | [DOT](diagrams/06_archive_security.dot) |
| Benchmark framework | [PNG](diagrams/07_benchmark_framework.png) | [DOT](diagrams/07_benchmark_framework.dot) |
| Manual review | [PNG](diagrams/08_manual_review.png) | [DOT](diagrams/08_manual_review.dot) |

With Graphviz installed, a figure can be regenerated from its source, for example:

```bash
dot -Tsvg docs/diagrams/01_system_architecture.dot \
  -o docs/diagrams/01_system_architecture.svg
dot -Tpng -Gdpi=180 docs/diagrams/01_system_architecture.dot \
  -o docs/diagrams/01_system_architecture.png
```

Update the diagrams when the relevant pipeline behavior changes.
