
import stat
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from pathlib import PurePosixPath


import argparse
import json
import re
from pathlib import Path

import fitz
import pytesseract
from PIL import Image


class PrivacyAuditor:
    """Independent pattern-based privacy verification."""

    TEXT_EXTENSIONS = {
        ".txt",
        ".step",
        ".stp",
        ".dxf",
        ".json",
    }

    IMAGE_EXTENSIONS = {
        ".png",
        ".jpg",
        ".jpeg",
        ".bmp",
        ".tif",
        ".tiff",
    }

    VERSION = "2.0"

    PATTERNS = {
        "EMAIL": re.compile(
            r"\b[A-Za-z0-9._%+-]+@"
            r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
        ),

        "PHONE": re.compile(
            r"\bPHONE_[a-f0-9]{16}\b"
            r"|(?<![\w+])\+[1-9][0-9]{0,2}"
            r"(?:[ .-]?(?:\([0-9]{1,5}\)|[0-9])){5,14}"
            r"(?!\w)"
            r"|(?<!\w)0[0-9]{2,4}[ .-]"
            r"[0-9]{3,4}[ .-][0-9]{3,4}(?!\w)"
            r"|(?<!\w)(?:\+?1[ .-]?)?"
            r"\(?[0-9]{3}\)?[ .-]?"
            r"[0-9]{3}[ .-]?[0-9]{4}(?!\w)",
            re.IGNORECASE,
        ),

        "PROJECT_ID": re.compile(
            r"\b(?:PROJ|PROJECT|PRJ)"
            r"(?:"
            r"[-_]+[A-Z0-9]+(?:[-_][A-Z0-9]+)*"
            r"|(?:[ ]+ID)?[ ]*:[ ]*"
            r"[A-Z0-9]+(?:[-_][A-Z0-9]+)*"
            r"|[ ]+(?=[A-Z0-9_-]*[0-9])"
            r"[A-Z0-9_-]+"
            r")\b",
            re.IGNORECASE,
        ),

        "ACCOUNT": re.compile(
            r"\bACCOUNT_[a-f0-9]{16}\b"
            r"|\b(?:ACCOUNT|ACCT)"
            r"(?:[ _-]+ID)?"
            r"[ \t:#_-]*"
            r"(?=[A-Z0-9_-]{0,24}[0-9])"
            r"[A-Z0-9]+(?:[-_][A-Z0-9]+)*\b",
            re.IGNORECASE,
        ),

        "WEBSITE": re.compile(
            r"\b(?:https?://|www\.)"
            r"[^\s<>\"']+",
            re.IGNORECASE,
        ),
    }

    LIMITATIONS = (
        "Pattern-based privacy audit only. "
        "Does not establish complete de-identification. "
        "OCR may miss text. "
        "Embedded objects, unsupported encodings, "
        "hidden content and identifying geometry "
        "may require additional manual review."
    )

    def __init__(self, provenance=None):
        self.provenance = provenance

    def classify_match(self, category, value):
        if (
            self.provenance is not None
            and self.provenance.contains(category, value)
        ):
            return "REGISTERED_PSEUDONYM"

        return "UNVERIFIED"

    @staticmethod
    def _normalize_match(category, value, start):
        """Adjust boundaries without modifying source content."""

        if category == "WEBSITE":
            value = value.rstrip(".,;:!?")

            brackets = {
                ")": "(",
                "]": "[",
                "}": "{",
            }

            while value and value[-1] in brackets:
                closing = value[-1]
                opening = brackets[closing]

                if value.count(closing) <= value.count(opening):
                    break

                value = value[:-1].rstrip(".,;:!?")

        elif category in {"PROJECT_ID", "ACCOUNT"}:
            if category == "PROJECT_ID":
                prefixes = r"(?:PROJECT|PROJ|PRJ)"
            else:
                prefixes = r"(?:ACCOUNT|ACCT)"

            nested = re.match(
                r"^" + prefixes
                + r"(?:[ ]+ID)?[ ]*:[ ]*"
                + r"(?=" + prefixes + r"[-_])",
                value,
                re.IGNORECASE,
            )

            if nested:
                start += nested.end()
                value = value[nested.end():]

        return value, start, start + len(value)

    def audit_text(self, text):
        findings = []
        seen = set()

        for category, pattern in self.PATTERNS.items():
            for match in pattern.finditer(text):
                value, start, end = self._normalize_match(
                    category,
                    match.group(0),
                    match.start(),
                )

                if not value:
                    continue

                identity = (category, start, end)

                if identity in seen:
                    continue

                seen.add(identity)

                findings.append({
                    "category": category,
                    "classification": self.classify_match(
                        category,
                        value,
                    ),
                    "start": start,
                    "end": end,
                })

        findings.sort(
            key=lambda item: item["start"]
        )

        return {
            "status": (
                "REVIEW_REQUIRED"
                if findings
                else "NO_PATTERN_MATCHES"
            ),
            "finding_count": len(findings),
            "findings": findings,
        }

    @staticmethod
    def _read_text(path):
        raw = path.read_bytes()

        if raw.startswith(
            (b"\xff\xfe", b"\xfe\xff")
        ):
            return raw.decode("utf-16")

        try:
            return raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            return raw.decode("latin-1")


    def _audit_dxf(self, path):
        """Audit ASCII DXF while excluding typed integer data."""

        content = self._read_text(path)
        lines = content.splitlines()

        if len(lines) % 2:
            raise ValueError("Incomplete DXF tag structure.")

        filtered = []

        for index in range(0, len(lines), 2):
            try:
                code = int(lines[index].strip())
            except ValueError:
                raise ValueError("Invalid DXF group code.")

            value = lines[index + 1]

            if (
                code in {91, 93, 94}
                and re.fullmatch(
                    r"[+-]?[0-9]+",
                    value.strip(),
                )
            ):
                filtered.append("")
                continue

            filtered.append(value)

        return self.audit_text("\n".join(filtered))


    def _audit_zip(self, path):
        """Independently audit supported ZIP members."""

        findings = []

        supported = {
            ".pdf", ".dxf", ".png",
            ".jpg", ".jpeg",
        }

        max_members = 10000
        max_total_size = 2 * 1024**3
        max_member_size = 256 * 1024**2

        with ZipFile(path, "r") as archive:
            members = archive.infolist()

            if len(members) > max_members:
                raise ValueError("ZIP member limit exceeded.")

            if sum(m.file_size for m in members) > max_total_size:
                raise ValueError("ZIP expanded size limit exceeded.")

            if archive.comment:
                findings.append({
                    "category": "ZIP_ARCHIVE_COMMENT"
                })

            seen = set()

            for member in members:
                name = member.filename
                member_path = PurePosixPath(name)

                if (
                    not name
                    or member_path.is_absolute()
                    or ".." in member_path.parts
                    or chr(92) in name
                    or chr(0) in member.orig_filename
                    or (
                        member_path.parts
                        and ":" in member_path.parts[0]
                    )
                ):
                    raise ValueError("Unsafe ZIP entry.")

                normalized = member_path.as_posix()

                if normalized in seen:
                    raise ValueError("Duplicate ZIP entry.")

                seen.add(normalized)

                if stat.S_ISLNK(member.external_attr >> 16):
                    raise ValueError("ZIP symlink detected.")

                if member.flag_bits & 1:
                    raise ValueError("Encrypted ZIP entry.")

                if member.is_dir():
                    raise ValueError("Unexpected ZIP directory.")

                if member.file_size > max_member_size:
                    raise ValueError("ZIP member size exceeded.")

                if member_path.suffix.lower() not in supported:
                    raise ValueError("Unsupported ZIP member.")

            with TemporaryDirectory(
                prefix="machina_zip_audit_"
            ) as temporary:

                for index, member in enumerate(members):
                    extension = PurePosixPath(
                        member.filename
                    ).suffix.lower()

                    metadata_checks = {
                        "ZIP_FILENAME_REVIEW": not re.fullmatch(
                            r"FILE_[a-f0-9]{24}"
                            + re.escape(extension),
                            member.filename,
                        ),
                        "ZIP_MEMBER_COMMENT": bool(member.comment),
                        "ZIP_EXTRA_METADATA": bool(member.extra),
                        "ZIP_TIMESTAMP": member.date_time != (
                            1980, 1, 1, 0, 0, 0
                        ),
                    }

                    for category, detected in metadata_checks.items():
                        if detected:
                            findings.append({
                                "category": category,
                                "member_index": index,
                            })

                    local = (
                        Path(temporary)
                        / f"member_{index}{extension}"
                    )

                    written = 0

                    with archive.open(member) as stream:
                        with local.open("wb") as target:
                            while True:
                                chunk = stream.read(1024 * 1024)

                                if not chunk:
                                    break

                                written += len(chunk)

                                if written > max_member_size:
                                    raise ValueError(
                                        "ZIP extraction limit exceeded."
                                    )

                                target.write(chunk)

                    if written != member.file_size:
                        raise ValueError("ZIP member size mismatch.")

                    report = self.audit_file(local)

                    for finding in report["findings"]:
                        findings.append({
                            "category": finding["category"],
                            "classification": finding.get(
                                "classification",
                                "UNVERIFIED",
                            ),
                            "member_index": index,
                        })

                    local.unlink()

        return {
            "status": (
                "REVIEW_REQUIRED"
                if findings
                else "NO_PATTERN_MATCHES"
            ),
            "finding_count": len(findings),
            "findings": findings,
        }

    def _audit_pdf(self, path):
        sections = []
        extra_findings = []

        with fitz.open(path) as document:
            if document.needs_pass:
                raise ValueError(
                    "Encrypted PDF requires manual review."
                )

            for page in document:
                sections.append(page.get_text())

                if page.get_images(full=True):
                    extra_findings.append({
                        "category": "PDF_IMAGE_REVIEW",
                    })

                if page.first_annot is not None:
                    extra_findings.append({
                        "category": "PDF_ANNOTATION",
                    })

                if page.first_widget is not None:
                    extra_findings.append({
                        "category": "PDF_FORM",
                    })

            metadata = document.metadata or {}

            for value in metadata.values():
                if isinstance(value, str):
                    sections.append(value)

            if document.embfile_count():
                extra_findings.append({
                    "category": "PDF_EMBEDDED_FILE",
                })

            if document.get_xml_metadata():
                extra_findings.append({
                    "category": "PDF_XML_METADATA",
                })

        report = self.audit_text(
            "\n".join(sections)
        )

        return self._add_findings(
            report,
            extra_findings,
        )

    def _audit_image(self, path):
        extra_findings = []

        with Image.open(path) as image:
            if getattr(image, "n_frames", 1) != 1:
                raise ValueError(
                    "Multi-frame image requires review."
                )

            image.load()

            if image.getexif():
                extra_findings.append({
                    "category": "IMAGE_EXIF_METADATA",
                })

            if getattr(image, "text", {}):
                extra_findings.append({
                    "category": "IMAGE_TEXT_METADATA",
                })

            sensitive_keys = {
                "exif",
                "gps",
                "comment",
                "description",
                "author",
                "artist",
                "copyright",
                "software",
                "xmp",
                "xml:com.adobe.xmp",
                "icc_profile",
            }

            if any(
                str(key).lower() in sensitive_keys
                for key in image.info
            ):
                extra_findings.append({
                    "category": "IMAGE_EMBEDDED_METADATA",
                })

            text = pytesseract.image_to_string(
                image.convert("RGB"),
                config="--psm 6",
            )

        report = self.audit_text(text)

        return self._add_findings(
            report,
            extra_findings,
        )

    @staticmethod
    def _add_findings(report, findings):
        report["findings"].extend(findings)

        report["finding_count"] = len(
            report["findings"]
        )

        report["status"] = (
            "REVIEW_REQUIRED"
            if report["finding_count"]
            else "NO_PATTERN_MATCHES"
        )

        return report

    def audit_file(self, path):
        path = Path(path)

        if not path.is_file():
            raise FileNotFoundError(path)

        extension = path.suffix.lower()

        if extension == ".zip":
            report = self._audit_zip(path)

        elif extension == ".dxf":
            report = self._audit_dxf(path)

        elif extension in self.TEXT_EXTENSIONS:
            report = self.audit_text(
                self._read_text(path)
            )

        elif extension == ".pdf":
            report = self._audit_pdf(path)

        elif extension in self.IMAGE_EXTENSIONS:
            report = self._audit_image(path)

        else:
            raise ValueError(
                "Unsupported file type for privacy audit."
            )

        # Do not expose the original filename.
        report["filename"] = "REDACTED"
        report["extension"] = extension
        report["limitations"] = self.LIMITATIONS

        return report


def main():
    parser = argparse.ArgumentParser(
        description="Machina CAD De-ID privacy auditor"
    )

    parser.add_argument("path")
    parser.add_argument("--report")

    args = parser.parse_args()

    source = Path(args.path)

    if args.report:
        destination = Path(args.report)

        if source.resolve() == destination.resolve():
            raise SystemExit(
                "Report must not overwrite input."
            )

        if destination.exists():
            raise SystemExit(
                "Report destination already exists."
            )

    report = PrivacyAuditor().audit_file(source)

    output = json.dumps(
        report,
        indent=2,
    )

    print(output)

    if args.report:
        destination.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with destination.open(
            "x",
            encoding="utf-8",
        ) as stream:
            stream.write(output)


if __name__ == "__main__":
    main()
