
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
import stat

from src.pdf_processor import PDFProcessor
from src.image_processor import ImageProcessor
from src.cad_processor import CADProcessor


class ArchiveProcessor:
    """Safely process supported files inside ZIP archives."""

    SUPPORTED = {".pdf", ".dxf", ".png", ".jpg", ".jpeg"}

    def __init__(self, secret_key: str):
        self.pdf = PDFProcessor(secret_key)
        self.image = ImageProcessor(secret_key)
        self.cad = CADProcessor(secret_key)

    def process(self, input_path, output_path):
        input_path = Path(input_path)
        output_path = Path(output_path)

        if input_path.resolve() == output_path.resolve():
            raise ValueError("Input and output must differ.")

        if not input_path.is_file():
            raise FileNotFoundError(input_path)

        if input_path.suffix.lower() != ".zip":
            raise ValueError("Only ZIP archives are supported.")

        output_path.parent.mkdir(parents=True, exist_ok=True)

        total = 0

        with TemporaryDirectory() as temp:
            temp_dir = Path(temp)
            staged = temp_dir / "cleaned"
            staged.mkdir()

            with ZipFile(input_path, "r") as source:
                members = source.infolist()
                seen = set()

                if len(members) > 10000:
                    raise ValueError("Too many ZIP members.")

                total_size = sum(
                    item.file_size for item in members
                )

                if total_size > 2 * 1024**3:
                    raise ValueError(
                        "ZIP expands beyond 2 GiB limit."
                    )

                for member in members:
                    raw_name = member.filename
                    path = PurePosixPath(raw_name)

                    if (
                        path.is_absolute()
                        or ".." in path.parts
                        or "\\" in raw_name
                        or not raw_name
                    ):
                        raise ValueError("Unsafe ZIP entry path.")

                    mode = member.external_attr >> 16

                    if stat.S_ISLNK(mode):
                        raise ValueError("ZIP symlinks unsupported.")

                    if member.is_dir():
                        continue

                    if raw_name in seen:
                        raise ValueError("Duplicate ZIP entry.")

                    seen.add(raw_name)

                    extension = path.suffix.lower()

                    if extension not in self.SUPPORTED:
                        raise ValueError(
                            f"Unsupported ZIP member: {extension}"
                        )

                    local_input = temp_dir / "source" / raw_name
                    local_output = staged / raw_name

                    local_input.parent.mkdir(
                        parents=True, exist_ok=True
                    )
                    local_output.parent.mkdir(
                        parents=True, exist_ok=True
                    )

                    with source.open(member) as stream:
                        with local_input.open("wb") as target:
                            while True:
                                chunk = stream.read(1024 * 1024)
                                if not chunk:
                                    break
                                target.write(chunk)

                    if extension == ".pdf":
                        count = self.pdf.process(
                            local_input, local_output
                        )
                    elif extension == ".dxf":
                        count = self.cad.process(
                            local_input, local_output
                        )
                    else:
                        count = self.image.process(
                            local_input, local_output
                        )

                    total += count

            # Only publish an archive after all processing succeeds.
            temporary_zip = temp_dir / "result.zip"

            with ZipFile(
                temporary_zip, "w", ZIP_DEFLATED
            ) as result:
                for file in sorted(staged.rglob("*")):
                    if file.is_file():
                        result.write(
                            file,
                            file.relative_to(staged).as_posix()
                        )

            # Replace the output only after successful creation.
            from shutil import copyfile
            copyfile(temporary_zip, output_path)

        return total


def main():
    root = Path(__file__).resolve().parent.parent

    source = root / "data/input/sample_archive.zip"
    output = root / "data/output/sample_archive_clean.zip"
    key_file = root / "data/private/key.txt"

    if not source.exists():
        raise SystemExit("Create sample_archive.zip first.")

    secret_key = key_file.read_text(
        encoding="utf-8"
    ).strip()

    processor = ArchiveProcessor(secret_key)
    count = processor.process(source, output)

    print("Archive processing completed.")
    print(f"Replacements attempted: {count}")
    print(f"Output: {output}")


if __name__ == "__main__":
    main()
