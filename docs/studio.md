# Machina CAD De-ID Studio (local prototype)

Studio adds a local Streamlit interface to the existing `src.main.process_folder` pipeline. It does not change the detector, audit logic, geometry validation, benchmark outputs or official challenge status.

## Setup on the existing development branch

Use Python 3.12 and the separate `.venv-app` environment. Do not replace the original benchmark `.venv`.

```bash
source .venv-app/bin/activate
python -m pip install -r requirements-app.txt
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
- Failures and unsupported inputs are counted separately. A partial or zero-output run is not success. Downloads require acknowledging review-only status. This is not a certification mechanism.
- PDF and image previews render selected processed outputs locally. CAD and ZIP previews, assembly comparison, and an original-versus-cleaned visual comparison are not implemented in this first version. Inspect those files manually in trusted local tools.
- Stored benchmark evidence is separate from the live processing results and is read from `docs/benchmark-data/benchmark_summary.json`. The app never reruns or edits historical reports.

## Validation

The adapter tests use a simulated pipeline for batch validation, privacy-oriented report filtering and cleanup. A separate test exercises the actual PDF pipeline with synthetic content, and a Streamlit AppTest verifies the initial interface. FreeCAD and Tesseract remain external runtime dependencies for the appropriate formats. For an actual end-to-end local smoke test, upload `data/input/sample.pdf`, `sample.dxf`, `sample_image.png` and `real_box.step` only if those files are still your synthetic fixtures. Inspect both the privacy statuses and geometry result, download a private review bundle, then clear the session. No raw data/key/output should be staged in Git.
