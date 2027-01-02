# Machina CAD De-ID Studio (local prototype)

Studio adds a local Streamlit interface to the existing `src.main.process_folder` pipeline. It does not change the detector, audit logic, geometry validation, benchmark outputs or official challenge status.

## Setup on the existing development branch

Use Python 3.12 and the separate `.venv-app` environment. Do not replace the original benchmark `.venv`.

```bash
source .venv-app/bin/activate
python -m pip install -r requirements-app.txt
python -m pip install -r requirements-visualization.txt
python -m pip check
python -m pytest tests/ -q --disable-warnings
python -m streamlit run app.py --server.address 127.0.0.1
```

Open `http://127.0.0.1:8501` if it does not open automatically. Stop the server with Control+C. The Streamlit configuration binds to localhost and disables Streamlit usage statistics. Do not expose this unauthenticated prototype to the Internet or a shared network.

## Working with files

- Test with synthetic data first. Upload only files you have permission to process, from trusted sources.
- The upload allowlist covers PDF, DXF, PNG, JPG/JPEG, ZIP and STEP/STP; it does not add new native CAD file support.
- Studio intentionally caps a batch at 20 files, 64 MiB per file, 128 MiB total input, 128 MiB retained review outputs, 1,000 ZIP members and 256 MiB expanded size per ZIP. The underlying pipeline retains its existing ZIP restrictions. These limits are not an operating-system resource sandbox or guarantees about intermediate disk space.
- The existing `data/private/key.txt` is read on demand, or a fresh cryptographically random key may be generated for a single synthetic run. The latter cannot maintain pseudonyms across separate runs. Keys are never included in downloads. Do not use the example/test keys for real data.
- Each submission is staged in an isolated temporary directory, then passed to `process_folder`. Normal return or exception removes the temporary folder. The operating system may retain temporary files if the process is forcibly terminated; there is no secure-erasure guarantee. Streamlit temporarily holds incoming file bytes in session memory; clearing the session discards Studio's retained review results and resets the uploader, but does not guarantee memory overwrite. Downloaded copies must be managed by the user.
- Only report-listed, pseudonymously named, non-symlink review files are included in downloads. The adapter rejects inconsistent report counts or unexpected approval statuses and omits unreported files. The private ZIP includes the sanitized report, review notice and produced outputs only. Input filenames, key contents and exception messages are not included by the adapter. The existing pipeline may still produce terminal logs; keep terminal output and temporary data private.
- Failures and unsupported inputs are counted separately. A partial or zero-output run is not success. Artifact downloads require acknowledging review-only status. This is not a certification mechanism.
- PDF, image, STEP and supported DXF previews are available locally. STEP models support interactive 3D visualization. ZIP previews and unsupported CAD content require manual inspection.
- Stored benchmark evidence is separate from the live processing results and is read from `docs/benchmark-data/benchmark_summary.json`. The app never reruns or edits historical reports.

## Studio workspace

The redesigned interface contains six dedicated sections:

| Section | Purpose |
| --- | --- |
| Overview | Project introduction and historical benchmark evidence |
| Process files | Authorized uploads and processing settings |
| Review results | Processing outcomes, audit findings and downloads |
| CAD inspection | Interactive visualization and geometry measurements |
| Benchmark evidence | Historical synthetic evaluation results |
| Guide | Usage instructions and review boundaries |

## CAD inspection

1. Process an authorized synthetic engineering file.
2. Open Review results and inspect the recorded statuses.
3. Navigate to CAD inspection.
4. Acknowledge the private review requirement.
5. Open the before-and-after comparison.
6. Select the processed artifact and its corresponding original.
7. Explicitly authorize local display of the original.
8. Render the comparison.

STEP models support interactive rotation and zoom.
Original models are displayed in silver-blue and
processed models in teal.

DXF previews show supported drawing entities and
report eligible and excluded entity counts.

STEP geometry validation compares:

- Solid count and validity.
- Volume in cubic millimeters.
- Surface area in square millimeters.
- Bounding-box dimensions along X, Y and Z.

Measurements are calculated from imported FreeCAD solids,
not tessellated visualization meshes.

Original and processed file pairing is selected manually.
Visual comparisons and matching numerical measurements
do not prove complete geometry equivalence or privacy.

Remove the original from the comparison uploader after
reviewing and clear the session when finished.

## Validation

The adapter tests use a simulated pipeline for batch validation, privacy-oriented report filtering and cleanup. A separate test exercises the actual PDF pipeline with synthetic content, and a Streamlit AppTest verifies the initial interface. FreeCAD and Tesseract remain external runtime dependencies for the appropriate formats. For an actual end-to-end local smoke test, upload `data/input/sample.pdf`, `sample.dxf`, `sample_image.png` and `real_box.step` only if those files are still your synthetic fixtures. Inspect both the privacy statuses and geometry result, download a private review bundle, then clear the session. No raw data/key/output should be staged in Git.


### Updated validation record

Recorded on January 1, 2027:

| Check | Result |
| --- | --- |
| Python environment | 3.12.16 |
| Streamlit | 1.69.0 |
| Automated tests | 291 passed, 85 warnings |
| Synthetic STEP processing and visualization | 6/6 passed |
| Deliberate geometry mismatch checks | 2/2 passed |
| Dependency compatibility | No broken requirements |

The additional STEP checks cover six synthetic model
types and two intentionally modified geometry pairs.
They do not establish industrial generalization or
automatic release approval.

### Reproduce the synthetic geometry checks

From the repository root, set up and activate the Python environment described in the README and make FreeCAD's command-line executable available. Then run:

```sh
python -m benchmarks.geometry_benchmark
```

The benchmark generates synthetic fixtures in a temporary directory, processes each model and compares geometry. It writes a timestamped JSON result in `benchmarks/results/`. The six models are box, cylinder, sphere, drilled block, bracket and multiple solids. A successful run reports `MATCH` for metrics and topology and `PASS` for each model.

The two negative controls change box dimensions and remove a solid. They should report `FAILED` and `Correctly rejected: True`; an error or an unavailable FreeCAD runtime does not demonstrate a successful rejection. The command checks geometry processing, not the Studio's visual comparison. Matching metrics or a rendered comparison does not prove complete geometry equivalence or privacy; STEP artifacts still require review.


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
