import os

import hashlib
import hmac
import shutil
import stat

from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from src.pdf_processor import PDFProcessor
from src.image_processor import ImageProcessor
from src.cad_processor import CADProcessor


class ArchiveProcessor:
    """
    Process supported files inside ZIP archives.

    Protects against unsafe paths and anonymizes
    internal filenames and common ZIP metadata.
    """

    SUPPORTED = {
        ".pdf",
        ".dxf",
        ".png",
        ".jpg",
        ".jpeg",
    }

    MAX_MEMBERS = 10000
    MAX_EXPANDED_SIZE = 2 * 1024**3

    def __init__(self, secret_key: str):
        if not secret_key:
            raise ValueError("A secret key is required.")

        self.secret_key = secret_key
        self.pdf = PDFProcessor(secret_key)
        self.image = ImageProcessor(secret_key)
        self.cad = CADProcessor(secret_key)

    def anonymize_member_name(self, name):
        """
        Produce a stable pseudonymous internal filename.

        Hash the full original archive path to avoid
        collisions between equally named files
        in different folders.
        """
        path = PurePosixPath(name)

        digest = hmac.new(
            self.secret_key.encode("utf-8"),
            name.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()[:24]

        return f"FILE_{digest}{path.suffix.lower()}"


    def _validate_members(self, members):
        """Validate all ZIP entries before processing content."""

        if len(members) > self.MAX_MEMBERS:
            raise ValueError("Too many ZIP members.")

        total_size = sum(
            member.file_size for member in members
        )

        if total_size > self.MAX_EXPANDED_SIZE:
            raise ValueError(
                "ZIP expands beyond configured size limit."
            )

        seen = set()

        for member in members:
            name = member.filename
            path = PurePosixPath(name)

            if (
                not name
                or path.is_absolute()
                or ".." in path.parts
                or "\\" in name
                or "\x00" in member.orig_filename
                or (
                    path.parts
                    and ":" in path.parts[0]
                )
            ):
                raise ValueError("Unsafe ZIP entry path.")

            normalized_name = path.as_posix()

            if normalized_name in seen:
                raise ValueError("Duplicate ZIP entry.")

            seen.add(normalized_name)

            mode = member.external_attr >> 16

            if stat.S_ISLNK(mode):
                raise ValueError(
                    "ZIP symlinks unsupported."
                )

            if member.flag_bits & 0x1:
                raise ValueError(
                    "Encrypted ZIP entries unsupported."
                )

            if member.is_dir():
                continue

            if path.suffix.lower() not in self.SUPPORTED:
                raise ValueError(
                    "Unsupported ZIP member: "
                    + path.suffix.lower()
                )

    def process(self, input_path, output_path):
        input_path = Path(input_path)
        output_path = Path(output_path)

        if input_path.resolve() == output_path.resolve():
            raise ValueError(
                "Input and output must differ."
            )

        if not input_path.is_file():
            raise FileNotFoundError(input_path)

        if input_path.suffix.lower() != ".zip":
            raise ValueError(
                "Only ZIP archives are supported."
            )

        total_replacements = 0

        with TemporaryDirectory(
            prefix="machina_archive_"
        ) as temporary:

            temp_dir = Path(temporary)
            staged = temp_dir / "cleaned"
            staged.mkdir()

            with ZipFile(input_path, "r") as source:
                members = source.infolist()
                self._validate_members(members)

                if len(members) > self.MAX_MEMBERS:
                    raise ValueError(
                        "Too many ZIP members."
                    )

                total_size = sum(
                    item.file_size
                    for item in members
                )

                if total_size > self.MAX_EXPANDED_SIZE:
                    raise ValueError(
                        "ZIP expands beyond 2 GiB limit."
                    )

                seen_original = set()
                seen_cleaned = set()

                for member in members:
                    raw_name = member.filename
                    path = PurePosixPath(raw_name)

                    if (
                        not raw_name
                        or path.is_absolute()
                        or ".." in path.parts
                        or "\\" in raw_name
                        or "\x00" in raw_name
                    ):
                        raise ValueError(
                            "Unsafe ZIP entry path."
                        )

                    mode = member.external_attr >> 16

                    if stat.S_ISLNK(mode):
                        raise ValueError(
                            "ZIP symlinks unsupported."
                        )

                    if member.is_dir():
                        continue

                    if raw_name in seen_original:
                        raise ValueError(
                            "Duplicate ZIP entry."
                        )

                    seen_original.add(raw_name)

                    extension = path.suffix.lower()

                    if extension not in self.SUPPORTED:
                        raise ValueError(
                            "Unsupported ZIP member: "
                            + extension
                        )

                    if member.flag_bits & 0x1:
                        raise ValueError(
                            "Encrypted ZIP entries unsupported."
                        )

                    cleaned_name = (
                        self.anonymize_member_name(raw_name)
                    )

                    if cleaned_name in seen_cleaned:
                        raise ValueError(
                            "Anonymized ZIP filename collision."
                        )

                    seen_cleaned.add(cleaned_name)

                    local_input = (
                        temp_dir
                        / "source"
                        / cleaned_name
                    )

                    local_output = (
                        staged
                        / cleaned_name
                    )

                    local_input.parent.mkdir(
                        parents=True,
                        exist_ok=True,
                    )

                    with source.open(member) as stream:
                        with local_input.open("wb") as target:
                            shutil.copyfileobj(
                                stream,
                                target,
                                length=1024 * 1024,
                            )

                    if extension == ".pdf":
                        count = self.pdf.process(
                            local_input,
                            local_output,
                        )

                    elif extension == ".dxf":
                        count = self.cad.process(
                            local_input,
                            local_output,
                        )

                    else:
                        count = self.image.process(
                            local_input,
                            local_output,
                        )

                    total_replacements += count

            # Create a fresh archive rather than
            # copying the original ZIP metadata.
            temporary_zip = temp_dir / "result.zip"

            with ZipFile(
                temporary_zip,
                "w",
                compression=ZIP_DEFLATED,
            ) as result:

                for file in sorted(staged.iterdir()):
                    if not file.is_file():
                        continue

                    # Fixed timestamp avoids exposing
                    # original file modification times.
                    info = ZipInfo(
                        filename=file.name,
                        date_time=(1980, 1, 1, 0, 0, 0),
                    )

                    info.compress_type = ZIP_DEFLATED
                    info.comment = b""
                    info.extra = b""
                    info.external_attr = 0o600 << 16

                    result.writestr(
                        info,
                        file.read_bytes(),
                    )

                result.comment = b""

            output_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            if output_path.exists():
                raise FileExistsError(
                    "Archive output already exists."
                )

            with TemporaryDirectory(
                prefix=".machina_publish_",
                dir=output_path.parent,
            ) as publish_dir:

                pending = Path(publish_dir) / "result.zip"

                shutil.copyfile(
                    temporary_zip,
                    pending,
                )

                with ZipFile(pending, "r") as verified:
                    if verified.testzip() is not None:
                        raise ValueError(
                            "ZIP integrity validation failed."
                        )

                os.link(pending, output_path)

        return total_replacements


def main():
    root = Path(__file__).resolve().parent.parent

    source = root / "data/input/sample_archive.zip"
    output = root / "data/output/sample_archive_clean.zip"
    key_file = root / "data/private/key.txt"

    if not source.is_file():
        raise SystemExit(
            "Create sample_archive.zip first."
        )

    secret_key = key_file.read_text(
        encoding="utf-8"
    ).strip()

    processor = ArchiveProcessor(secret_key)

    count = processor.process(
        source,
        output,
    )

    print("Archive processing completed.")
    print("Replacements attempted:", count)
    print("Output:", output)


if __name__ == "__main__":
    main()
