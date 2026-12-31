"""Studio adapter tests; the real pipeline smoke test runs inside the repository."""
import importlib.util
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from studio_backend import (
    MAX_FILES, Upload, StudioError, load_project_key,
    new_run_key, run_batch,
)

REGULAR = "FILE_" + "a" * 24 + ".pdf"
STEP = "review_required/FILE_" + "b" * 24 + "_" + "c" * 16 + ".step"


def entry(path=REGULAR, kind="pdf", step=False):
    item = {"output" if step else "file": path, "type": kind,
            "replacements": 1, "privacy_status": "REVIEW_REQUIRED",
            "privacy_findings": 1, "registered_pseudonyms": 1,
            "unverified_findings": 0, "privacy_categories": {"EMAIL": 1},
            "release_status": "REVIEW_REQUIRED"}
    if step:
        item.update(geometry_validation="MATCHED_METRICS", status="REVIEW_REQUIRED")
    return item


def report(processed=None, review=None, failed=None):
    return {"processed": processed or [], "review_required": review or [],
            "failed": failed or [], "unsupported": []}


def write_output(output, path, blob=b"cleaned test content"):
    dest = output / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(blob)


class StudioAdapterTests(unittest.TestCase):
    def test_batch_isolated_and_review_only(self):
        recorded = {}
        def fake(inputs, outputs, key, freecad_cmd=None):
            recorded['root'] = inputs.parent
            self.assertEqual(key, "test-key")
            self.assertEqual((inputs / "Private-name.pdf").read_bytes(), b"fake pdf")
            self.assertEqual(freecad_cmd, "/test/freecadcmd")
            write_output(outputs, REGULAR)
            # An unreported file must never be included in download.
            write_output(outputs, "unexpected.txt", b"private data")
            r = report([entry()])
            r['raw_values'] = ['secret@example.test']
            return r
        result = run_batch([Upload("Private-name.pdf", b"fake pdf")], "test-key", "/test/freecadcmd", pipeline=fake)
        self.assertEqual(result.input_count, 1)
        self.assertEqual(result.not_processed, 0)
        self.assertFalse(recorded['root'].exists())
        self.assertNotIn(b"Private-name", result.report_bytes)
        self.assertNotIn(b"secret@example.test", result.report_bytes)
        self.assertNotIn(b"test-key", result.report_bytes)
        with zipfile.ZipFile(io.BytesIO(result.bundle_bytes)) as z:
            self.assertEqual(set(z.namelist()), {REGULAR, "processing_report.json", "REVIEW_REQUIRED.txt"})
            data = json.loads(z.read("processing_report.json"))
            self.assertEqual(data["processed"][0]["release_status"], "REVIEW_REQUIRED")

    def test_no_pattern_matches_still_requires_review(self):
        def fake(inputs, outputs, key, freecad_cmd=None):
            row = entry()
            row.update(privacy_status="NO_PATTERN_MATCHES", privacy_findings=0,
                       registered_pseudonyms=0, unverified_findings=0, privacy_categories={})
            write_output(outputs, REGULAR)
            return report([row])
        result = run_batch([Upload("a.pdf", b"fictional input")], "test-key", pipeline=fake)
        self.assertEqual(result.report["processed"][0]["release_status"], "REVIEW_REQUIRED")

    def test_all_failed_has_no_review_artifacts(self):
        result = run_batch([Upload("a.pdf", b"fictional input")], "test-key",
                           pipeline=lambda *a, **kw: report(failed=[{"type": "pdf", "error": "ValueError"}]))
        self.assertEqual(result.not_processed, 1)
        self.assertFalse(result.artifacts)

    def test_step_review_path(self):
        def fake(inputs, outputs, key, freecad_cmd=None):
            write_output(outputs, STEP)
            return report(review=[entry(STEP, "step", True)])
        result = run_batch([Upload("sample.step", b"placeholder")], "test-key", pipeline=fake)
        self.assertEqual(result.artifacts[0].path, STEP)
        self.assertEqual(result.report["review_required"][0]["geometry_validation"], "MATCHED_METRICS")

    def test_partial_batch_never_includes_failed_input(self):
        def fake(inputs, outputs, key, freecad_cmd=None):
            write_output(outputs, REGULAR)
            return report([entry()], failed=[{"type": "pdf", "error": "ValueError"}])
        result = run_batch([Upload("first.pdf", b"fake"), Upload("failed.pdf", b"raw")], "test-key", pipeline=fake)
        self.assertEqual(result.not_processed, 1)
        self.assertEqual(len(result.artifacts), 1)
        self.assertNotIn(b"failed.pdf", result.report_bytes)

    def test_no_files_and_empty_files_rejected(self):
        for batch in ([], [Upload("a.pdf", b"")]):
            with self.assertRaises(StudioError):
                run_batch(batch, "test-key", pipeline=lambda *a, **kw: None)

    def test_unsafe_names_rejected(self):
        for name in ("../secret.pdf", "/secret.pdf", "a\\secret.pdf", "C:secret.pdf", "\x00.pdf", "a\n.pdf"):
            with self.subTest(name=name), self.assertRaises(StudioError):
                run_batch([Upload(name, b"x")], "test-key", pipeline=lambda *a, **kw: None)

    def test_case_and_unicode_collision(self):
        for names in (("a.pdf", "A.PDF"), ("é.pdf", "e\u0301.pdf")):
            with self.subTest(names=names), self.assertRaises(StudioError):
                run_batch([Upload(n, b"x") for n in names], "test-key", pipeline=lambda *a, **kw: None)

    def test_unsupported_file_rejected(self):
        with self.assertRaises(StudioError):
            run_batch([Upload("design.sldprt", b"x")], "test-key", pipeline=lambda *a, **kw: None)

    def test_count_limit(self):
        with self.assertRaises(StudioError):
            run_batch([Upload(f"{i}.pdf", b"x") for i in range(MAX_FILES + 1)], "test-key", pipeline=lambda *a, **kw: None)

    def test_size_limit_without_allocating_large_bytes(self):
        from unittest.mock import patch
        with patch("studio_backend.MAX_FILE_BYTES", 2), self.assertRaises(StudioError):
            run_batch([Upload("a.pdf", b"abc")], "test-key", pipeline=lambda *a, **kw: None)
        with patch("studio_backend.MAX_TOTAL_BYTES", 3), self.assertRaises(StudioError):
            run_batch([Upload("a.pdf", b"ab"), Upload("b.pdf", b"cd")], "test-key", pipeline=lambda *a, **kw: None)

    def test_invalid_zip_rejected(self):
        with self.assertRaises(StudioError):
            run_batch([Upload("a.zip", b"invalid")], "test-key", pipeline=lambda *a, **kw: None)

    def test_zip_expansion_limit(self):
        from unittest.mock import patch
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("test.pdf", b"x" * 20)
        with patch("studio_backend.MAX_ZIP_EXPANDED_BYTES", 10), self.assertRaises(StudioError):
            run_batch([Upload("a.zip", buffer.getvalue())], "test-key", pipeline=lambda *a, **kw: None)

    def test_traversal_report_path_rejected(self):
        def fake(inputs, outputs, key, freecad_cmd=None):
            return report([entry("../input/secret.pdf")])
        with self.assertRaises(StudioError):
            run_batch([Upload("secret.pdf", b"raw")], "test-key", pipeline=fake)

    def test_automatic_release_rejected(self):
        def fake(inputs, outputs, key, freecad_cmd=None):
            row = entry()
            row["release_status"] = "APPROVED"
            write_output(outputs, REGULAR)
            return report([row])
        with self.assertRaises(StudioError):
            run_batch([Upload("a.pdf", b"x")], "test-key", pipeline=fake)

    def test_report_counts_must_account_for_batch(self):
        with self.assertRaises(StudioError):
            run_batch([Upload("a.pdf", b"x")], "test-key", pipeline=lambda *a, **kw: report())

    def test_symlink_output_rejected(self):
        def fake(inputs, outputs, key, freecad_cmd=None):
            (outputs / REGULAR).symlink_to(inputs / "secret.pdf")
            return report([entry()])
        with self.assertRaises(StudioError):
            run_batch([Upload("secret.pdf", b"raw")], "test-key", pipeline=fake)

    def test_failure_sanitizes_message_and_removes_inputs(self):
        roots = []
        def fake(inputs, outputs, key, freecad_cmd=None):
            roots.append(inputs.parent)
            raise RuntimeError("private@example.com")
        with self.assertRaises(StudioError) as ctx:
            run_batch([Upload("private.pdf", b"raw")], "test-key", pipeline=fake)
        self.assertNotIn("private@example.com", str(ctx.exception))
        self.assertFalse(roots[0].exists())

    def test_private_key_read_and_random_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            key_file = Path(tmp) / "key.txt"
            key_file.write_text("  sample-key\n")
            self.assertEqual(load_project_key(key_file), "sample-key")
            key_file.write_text("")
            with self.assertRaises(StudioError):
                load_project_key(key_file)
        self.assertEqual(len(new_run_key()), 64)
        self.assertNotEqual(new_run_key(), new_run_key())

    def test_output_size_limit(self):
        from unittest.mock import patch
        def fake(inputs, outputs, key, freecad_cmd=None):
            write_output(outputs, REGULAR, b"123456")
            return report([entry()])
        with patch("studio_backend.MAX_OUTPUT_BYTES", 4), self.assertRaises(StudioError):
            run_batch([Upload("a.pdf", b"x")], "test-key", pipeline=fake)


@unittest.skipUnless(importlib.util.find_spec("src") is not None, "Requires the existing Machina source tree")
class StudioPipelineSmokeTest(unittest.TestCase):
    def test_real_synthetic_pdf_pipeline(self):
        import fitz
        with fitz.open() as document:
            page = document.new_page()
            page.insert_text((60, 80), "Email: john.smith@example.com", fontsize=12)
            page.insert_text((60, 120), "Material: Aluminum 6061", fontsize=12)
            original = document.tobytes()
        result = run_batch([Upload("private_test.pdf", original)], "synthetic-studio-test-key")
        self.assertEqual(len(result.artifacts), 1)
        self.assertEqual(result.report["processed"][0]["release_status"], "REVIEW_REQUIRED")
        self.assertGreaterEqual(result.report["processed"][0]["replacements"], 1)
        with fitz.open(stream=result.artifacts[0].content, filetype="pdf") as cleaned:
            text = "\n".join(page.get_text() for page in cleaned)
        self.assertNotIn("john.smith@example.com", text)
        self.assertIn("Aluminum 6061", text)


if __name__ == "__main__":
    unittest.main()
