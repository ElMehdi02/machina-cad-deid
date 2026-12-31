"""Local Studio adapter for the existing Machina folder-processing pipeline.

No Streamlit dependency: unit tests can inject a pipeline. Raw inputs and
intermediate files are confined to one private temporary directory per run.
"""
from __future__ import annotations

import io
import json
import re
import secrets
import shutil
import tempfile
import time
import unicodedata
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

MIB = 1024 * 1024
MAX_FILES = 20
MAX_FILE_BYTES = 64 * MIB
MAX_TOTAL_BYTES = 128 * MIB
MAX_OUTPUT_BYTES = 128 * MIB
MAX_ZIP_MEMBERS = 1000
MAX_ZIP_EXPANDED_BYTES = 256 * MIB
EXTENSIONS = {
    ".pdf": "pdf", ".dxf": "cad", ".png": "image", ".jpg": "image",
    ".jpeg": "image", ".zip": "archive", ".step": "step", ".stp": "step",
}
SAFE_REGULAR = re.compile(r"FILE_[0-9a-f]{24}\.(?:pdf|dxf|png|jpg|jpeg|zip)\Z")
SAFE_STEP = re.compile(r"review_required/FILE_[0-9a-f]{24}_[0-9a-f]{16}\.(?:step|stp)\Z")
TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,79}\Z")
STATUS = re.compile(r"[A-Z][A-Z0-9_]{0,79}\Z")


class StudioError(Exception):
    """A deliberately sanitized, user-facing operational error."""


@dataclass(frozen=True)
class Upload:
    name: str
    content: bytes


@dataclass(frozen=True)
class ReviewArtifact:
    path: str
    content: bytes


@dataclass(frozen=True)
class RunResult:
    run_id: str
    created_utc: str
    input_count: int
    input_bytes: int
    elapsed_seconds: float
    report: dict
    artifacts: tuple[ReviewArtifact, ...]
    report_bytes: bytes
    bundle_bytes: bytes

    @property
    def output_bytes(self) -> int:
        return sum(len(item.content) for item in self.artifacts)

    @property
    def not_processed(self) -> int:
        return len(self.report["failed"]) + len(self.report["unsupported"])


def load_project_key(path: Path) -> str:
    try:
        with path.open("rb") as f:
            raw = f.read(8193)
        if len(raw) > 8192:
            raise StudioError("The project key is unexpectedly large.")
        value = raw.decode("utf-8").strip()
    except (OSError, UnicodeError):
        raise StudioError("The existing private project key could not be read.") from None
    if not value:
        raise StudioError("The private project key is empty.")
    return value


def new_run_key() -> str:
    return secrets.token_hex(32)


def find_freecad() -> str | None:
    mac_path = Path("/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd")
    if mac_path.is_file():
        return str(mac_path)
    return shutil.which("freecadcmd") or shutil.which("FreeCADCmd")


def _validate_uploads(uploads: tuple[Upload, ...]) -> int:
    if not uploads:
        raise StudioError("Choose at least one supported file.")
    if len(uploads) > MAX_FILES:
        raise StudioError(f"Select no more than {MAX_FILES} files per run.")
    seen = set()
    total = 0
    for index, item in enumerate(uploads, 1):
        name = item.name
        if (not isinstance(name, str) or not name or name != name.strip()
                or name in {".", ".."} or "/" in name or "\\" in name or ":" in name
                or any(unicodedata.category(c).startswith("C") for c in name)):
            raise StudioError(f"File {index} has an unsafe filename. Rename it locally and retry.")
        try:
            name_bytes = name.encode("utf-8")
        except UnicodeError:
            raise StudioError(f"File {index} has an unsupported filename.") from None
        if len(name_bytes) > 240:
            raise StudioError(f"File {index} has a filename that is too long.")
        collision_key = unicodedata.normalize("NFC", name).casefold()
        if collision_key in seen:
            raise StudioError("Two selected files have colliding filenames. Rename one locally and retry.")
        seen.add(collision_key)
        suffix = Path(name).suffix.lower()
        if suffix not in EXTENSIONS:
            raise StudioError(f"File {index} has an unsupported extension.")
        size = len(item.content)
        if not size:
            raise StudioError(f"File {index} is empty.")
        if size > MAX_FILE_BYTES:
            raise StudioError(f"File {index} exceeds the 64 MiB Studio upload limit.")
        total += size
        if total > MAX_TOTAL_BYTES:
            raise StudioError("The batch exceeds the 128 MiB Studio input limit.")
        if suffix == ".zip":
            try:
                with zipfile.ZipFile(io.BytesIO(item.content)) as archive:
                    members = archive.infolist()
                    if len(members) > MAX_ZIP_MEMBERS:
                        raise StudioError("A ZIP exceeds the Studio member-count limit.")
                    if sum(member.file_size for member in members) > MAX_ZIP_EXPANDED_BYTES:
                        raise StudioError("A ZIP exceeds the Studio expanded-size limit.")
                    if any(member.flag_bits & 1 for member in members):
                        raise StudioError("Encrypted ZIP files are not supported.")
            except (zipfile.BadZipFile, OSError, ValueError, UnicodeError):
                raise StudioError(f"File {index} is not a readable ZIP archive.") from None
    return total


def _count(value) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise StudioError("The pipeline returned an invalid count. No bundle was retained.")
    return value


def _token(value, pattern=TOKEN) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise StudioError("The pipeline returned an unexpected status. No bundle was retained.")
    return value


def _validated_report(raw: dict, upload_count: int) -> dict:
    """Whitelist the current pipeline's review schema; never copy extra fields."""
    groups = ("processed", "review_required", "unsupported", "failed")
    if not isinstance(raw, dict) or any(not isinstance(raw.get(k), list) for k in groups):
        raise StudioError("The pipeline returned an unexpected report structure.")
    if sum(len(raw[k]) for k in groups) != upload_count:
        raise StudioError("The pipeline report does not account for every selected file.")
    report = {k: [] for k in groups}
    paths = set()
    for group in ("processed", "review_required"):
        for item in raw[group]:
            if not isinstance(item, dict):
                raise StudioError("The pipeline returned an invalid report entry.")
            is_step = group == "review_required"
            path_key = "output" if is_step else "file"
            path = _token(item.get(path_key), SAFE_STEP if is_step else SAFE_REGULAR)
            if path in paths:
                raise StudioError("Duplicate output identifiers in the pipeline report.")
            paths.add(path)
            kind = item.get("type")
            if kind != EXTENSIONS.get(Path(path).suffix):
                raise StudioError("The output extension does not match the pipeline report.")
            if item.get("release_status") != "REVIEW_REQUIRED":
                raise StudioError("Unexpected release status. Studio never approves automatic release.")
            privacy_status = item.get("privacy_status")
            if privacy_status not in {"NO_PATTERN_MATCHES", "REVIEW_REQUIRED"}:
                raise StudioError("Unexpected privacy audit status.")
            findings = _count(item.get("privacy_findings"))
            registered = _count(item.get("registered_pseudonyms"))
            unverified = _count(item.get("unverified_findings"))
            if registered + unverified != findings:
                raise StudioError("Inconsistent audit classification counts.")
            raw_categories = item.get("privacy_categories")
            if not isinstance(raw_categories, dict):
                raise StudioError("Invalid audit category summary.")
            categories = {_token(k, STATUS): _count(v) for k, v in raw_categories.items()}
            if sum(categories.values()) != findings:
                raise StudioError("Inconsistent audit category counts.")
            if (privacy_status == "NO_PATTERN_MATCHES") != (findings == 0):
                raise StudioError("Inconsistent audit status and count.")
            entry = {path_key: path, "type": kind, "replacements": _count(item.get("replacements")),
                     "privacy_status": privacy_status, "privacy_findings": findings,
                     "registered_pseudonyms": registered, "unverified_findings": unverified,
                     "privacy_categories": categories, "release_status": "REVIEW_REQUIRED"}
            if is_step:
                if item.get("status") != "REVIEW_REQUIRED":
                    raise StudioError("Unexpected STEP release status.")
                entry.update(geometry_validation=_token(item.get("geometry_validation"), STATUS),
                             status="REVIEW_REQUIRED")
            report[group].append(entry)
    for item in raw["failed"]:
        if not isinstance(item, dict) or item.get("type") not in set(EXTENSIONS.values()):
            raise StudioError("Unexpected failed-file report entry.")
        report["failed"].append({"type": item["type"], "error": _token(item.get("error"))})
    for item in raw["unsupported"]:
        if not isinstance(item, dict):
            raise StudioError("Unexpected unsupported-file report entry.")
        # Studio's allowlist should prevent this; keep only an opaque category.
        report["unsupported"].append({"type": "unsupported"})
    return report


def _collect_artifacts(output: Path, report: dict) -> tuple[ReviewArtifact, ...]:
    collected = []
    total = 0
    for key, field in (("processed", "file"), ("review_required", "output")):
        for row in report[key]:
            relative = row[field]
            path = output / relative
            if (path.is_symlink() or path.parent.is_symlink() or not path.is_file()
                    or not path.resolve().is_relative_to(output.resolve())):
                raise StudioError("A reported output is missing or unsafe. No bundle was retained.")
            remaining = MAX_OUTPUT_BYTES - total
            if path.stat().st_size > remaining:
                raise StudioError("Review output exceeds the 128 MiB limit. Try a smaller batch.")
            with path.open("rb") as handle:
                content = handle.read(remaining + 1)
            if not content or len(content) > remaining:
                raise StudioError("A review output is empty or exceeds the Studio output limit.")
            total += len(content)
            collected.append(ReviewArtifact(relative, content))
    return tuple(collected)


REVIEW_NOTICE = """MACHINA CAD DE-ID STUDIO — PRIVATE REVIEW ARTIFACTS

Every included output requires manual review. A completed processing run,
no pattern matches, registered pseudonyms, or matching geometry metrics
do not establish complete de-identification or authorize external release.
Review hidden content, native format usability, references, OCR gaps and
identifying geometry separately. Consult processing_report.json for failures
and unsupported files. The bundle does not include raw input, the key, or
unprocessed copies of failed inputs. Keep this bundle private.
"""


def run_batch(uploads, secret_key: str, freecad_cmd: str | None = None,
              pipeline: Callable | None = None) -> RunResult:
    """Stage input, invoke the existing pipeline, validate and package review outputs."""
    items = tuple(uploads)
    total = _validate_uploads(items)
    if not isinstance(secret_key, str) or not secret_key.strip():
        raise StudioError("A non-empty private key is required.")
    if pipeline is None:
        from src.main import process_folder
        pipeline = process_folder
    start = time.perf_counter()
    run_id = uuid.uuid4().hex[:12]
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        with tempfile.TemporaryDirectory(prefix="machina_studio_") as folder:
            root = Path(folder)
            inputs, outputs = root / "input", root / "output"
            inputs.mkdir(mode=0o700)
            outputs.mkdir(mode=0o700)
            for item in items:
                target = inputs / item.name
                with target.open("xb") as f:
                    f.write(item.content)
                target.chmod(0o600)
            raw = pipeline(inputs, outputs, secret_key, freecad_cmd=freecad_cmd)
            report = _validated_report(raw, len(items))
            artifacts = _collect_artifacts(outputs, report)
            report_bytes = json.dumps(report, indent=2, ensure_ascii=True).encode("utf-8")
            bundle = io.BytesIO()
            with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
                archive.writestr("REVIEW_REQUIRED.txt", REVIEW_NOTICE.encode("utf-8"))
                archive.writestr("processing_report.json", report_bytes)
                for item in artifacts:
                    archive.writestr(item.path, item.content)
            return RunResult(run_id, created, len(items), total, time.perf_counter() - start,
                             report, artifacts, report_bytes, bundle.getvalue())
    except StudioError:
        raise
    except Exception:
        # Do not propagate exception strings, paths, identifiers, or secret values to the UI.
        raise StudioError("Processing could not complete. No new review bundle was retained.") from None
