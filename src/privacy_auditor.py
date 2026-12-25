
import json
import re
from pathlib import Path


class PrivacyAuditor:
    PATTERNS = {
        "EMAIL": re.compile(
            r"\b[A-Za-z0-9._%+-]+@"
            r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
        ),
        "PHONE": re.compile(
            r"(?<!\w)(?:\+?1[\s.-]?)?"
            r"\(?\d{3}\)?[\s.-]?"
            r"\d{3}[\s.-]?\d{4}(?!\w)"
        ),
        "PROJECT_ID": re.compile(
            r"\b(?:PROJ|PROJECT)[-_]"
            r"[A-Za-z0-9_-]+\b",
            re.IGNORECASE,
        ),
        "ACCOUNT": re.compile(
            r"\b(?:ACCOUNT|ACCT)[\s:#-]*"
            r"\d{5,16}\b",
            re.IGNORECASE,
        ),
    }

    def audit_text(self, text):
        findings = []

        for category, pattern in self.PATTERNS.items():
            for match in pattern.finditer(text):
                findings.append({
                    "category": category,
                    "start": match.start(),
                    "end": match.end(),
                })

        findings.sort(key=lambda item: item["start"])

        return {
            "status": (
                "REVIEW_REQUIRED"
                if findings
                else "NO_PATTERN_MATCHES"
            ),
            "finding_count": len(findings),
            "findings": findings,
        }

    def audit_file(self, path):
        path = Path(path)

        if not path.is_file():
            raise FileNotFoundError(path)

        if path.suffix.lower() not in {
            ".txt", ".step", ".stp", ".dxf", ".json"
        }:
            raise ValueError(
                "Unsupported file type for text audit."
            )

        content = path.read_text(
            encoding="latin-1"
        )

        report = self.audit_text(content)
        report["filename"] = path.name

        # The scanner does not establish that every
        # sensitive field has been removed.
        report["limitations"] = (
            "Pattern-based text audit only. "
            "Does not verify complete de-identification, "
            "all embedded metadata, CAD geometry, "
            "images, PDFs, or archived files."
        )

        return report


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("path")
    parser.add_argument("--report")

    args = parser.parse_args()

    report = PrivacyAuditor().audit_file(
        args.path
    )

    output = json.dumps(report, indent=2)
    print(output)

    if args.report:
        destination = Path(args.report)
        destination.parent.mkdir(
            parents=True,
            exist_ok=True,
        )
        destination.write_text(
            output,
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
