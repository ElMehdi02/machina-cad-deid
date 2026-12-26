
import os
import tempfile
from pathlib import Path

import pytesseract
from PIL import Image, ImageDraw, ImageFont, ImageOps
from pytesseract import Output

from src.pseudonymizer import (
    Pseudonymizer,
    ensure_provenance_scope,
)


SUPPORTED_FORMATS = {
    ".png": "PNG",
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".bmp": "BMP",
    ".tif": "TIFF",
    ".tiff": "TIFF",
}

FONT_PATHS = (
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "Arial.ttf",
    "DejaVuSans.ttf",
)


class OCRValidationError(RuntimeError):
    """Unverified sensitive text detected after processing."""


class ImageProcessor:
    """OCR-based image de-identification processor."""

    MIN_FONT_SIZE = 12

    def __init__(self, secret_key: str):
        self.anonymizer = Pseudonymizer(secret_key)

    @staticmethod
    def _load_font(size):
        for path in FONT_PATHS:
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue

        return ImageFont.load_default()

    @staticmethod
    def _fresh_image(source):
        """Create a new image without inherited metadata."""

        if getattr(source, "n_frames", 1) != 1:
            raise ValueError(
                "Multi-frame images require manual review."
            )

        oriented = ImageOps.exif_transpose(source)

        rgba = oriented.convert("RGBA")

        background = Image.new(
            "RGBA",
            rgba.size,
            "white",
        )

        background.alpha_composite(rgba)

        rgb = background.convert("RGB")

        clean = Image.new("RGB", rgb.size)
        clean.paste(rgb)

        return clean

    def _extract_lines(self, image):
        """Group OCR words into individual text lines."""

        data = pytesseract.image_to_data(
            image,
            output_type=Output.DICT,
            config="--psm 6",
        )

        lines = {}

        for index, word in enumerate(data["text"]):
            if not word.strip():
                continue

            key = (
                data["block_num"][index],
                data["par_num"][index],
                data["line_num"][index],
            )

            lines.setdefault(key, []).append(
                {
                    "text": word,
                    "left": data["left"][index],
                    "top": data["top"][index],
                    "width": data["width"][index],
                    "height": data["height"][index],
                }
            )

        return lines

    def _find_replacements(self, image):
        """Identify sensitive OCR text and its location."""

        replacements = []

        for words in self._extract_lines(image).values():
            line_text = ""
            positions = []

            for word in words:
                if line_text:
                    line_text += " "

                start = len(line_text)
                line_text += word["text"]
                end = len(line_text)

                positions.append((start, end, word))

            detections = self.anonymizer.detector.detect(
                line_text
            )

            for detection in detections:
                matching = [
                    word
                    for start, end, word in positions
                    if start < detection.end
                    and end > detection.start
                ]

                if not matching:
                    continue

                left = max(
                    0,
                    min(w["left"] for w in matching) - 2,
                )

                top = max(
                    0,
                    min(w["top"] for w in matching) - 2,
                )

                right = min(
                    image.width,
                    max(
                        w["left"] + w["width"]
                        for w in matching
                    ) + 2,
                )

                bottom = min(
                    image.height,
                    max(
                        w["top"] + w["height"]
                        for w in matching
                    ) + 2,
                )

                replacement = (
                    self.anonymizer.replace_identifier(
                        detection.type,
                        detection.value,
                    )
                )

                self._image_pseudonyms.add(
                    (detection.type, replacement)
                )

                replacements.append(
                    (
                        (left, top, right, bottom),
                        replacement,
                    )
                )

        return replacements

    @staticmethod
    def _mask_region(image, box):
        """Permanently overwrite a detected sensitive region."""

        left, top, right, bottom = box

        width = right - left
        height = bottom - top

        if width <= 0 or height <= 0:
            raise RuntimeError(
                "Invalid OCR replacement region."
            )

        tile = Image.new(
            "RGB",
            (width, height),
            "black",
        )

        image.paste(tile, (left, top))

    def _draw_replacement(self, image, box, replacement):
        """Render readable pseudonyms or securely mask the region."""

        left, top, right, bottom = box

        width = right - left
        height = bottom - top

        if width <= 0 or height <= 0:
            raise RuntimeError(
                "Invalid OCR replacement region."
            )

        tile = Image.new(
            "RGB",
            (width, height),
            "white",
        )

        draw = ImageDraw.Draw(tile)

        minimum_size = max(
            self.MIN_FONT_SIZE,
            int(height * 0.55),
        )

        for size in range(
            height,
            minimum_size - 1,
            -1,
        ):
            font = self._load_font(size)

            bounds = draw.textbbox(
                (0, 0),
                replacement,
                font=font,
            )

            text_width = bounds[2] - bounds[0]
            text_height = bounds[3] - bounds[1]

            if (
                text_width <= width - 4
                and text_height <= height - 2
            ):
                draw.text(
                    (
                        2 - bounds[0],
                        (height - text_height) // 2
                        - bounds[1],
                    ),
                    replacement,
                    fill="black",
                    font=font,
                )

                image.paste(tile, (left, top))
                return True

        self._mask_region(image, box)
        return False

    @staticmethod
    def _validate_metadata(path, expected_size):
        """Verify the saved image and selected metadata."""

        with Image.open(path) as cleaned:
            cleaned.load()

            if cleaned.size != expected_size:
                raise RuntimeError(
                    "Unexpected output image dimensions."
                )

            if cleaned.getexif():
                raise RuntimeError(
                    "EXIF metadata remains."
                )

            forbidden_keys = {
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

            for key in cleaned.info:
                if str(key).lower() in forbidden_keys:
                    raise RuntimeError(
                        "Sensitive image metadata remains."
                    )

            if cleaned.format == "PNG":
                if getattr(cleaned, "text", {}):
                    raise RuntimeError(
                        "PNG text metadata remains."
                    )

    def _validate_ocr(self, path):
        """Reject detectable identifiers without local provenance."""

        with Image.open(path) as cleaned:
            text = pytesseract.image_to_string(
                cleaned,
                config="--psm 6",
            )

        detections = self.anonymizer.detector.detect(text)

        allowed = getattr(
            self,
            "_image_pseudonyms",
            frozenset(),
        )

        for detection in detections:
            record = (
                detection.type,
                detection.value,
            )

            if record not in allowed:
                raise OCRValidationError(
                    "Possible sensitive text remains. "
                    "Manual review is required."
                )

    def process(self, input_path, output_path):
        """Process an image with operation-local validation."""

        with ensure_provenance_scope():
            self._image_pseudonyms = set()

            try:
                return self._process_image(
                    input_path,
                    output_path,
                )
            finally:
                self._image_pseudonyms = frozenset()

    def _process_image(self, input_path, output_path):
        input_path = Path(input_path)
        output_path = Path(output_path)

        if not input_path.is_file():
            raise FileNotFoundError(input_path)

        if input_path.resolve() == output_path.resolve():
            raise ValueError(
                "Output must differ from input."
            )

        if input_path.suffix.lower() not in SUPPORTED_FORMATS:
            raise ValueError(
                "Unsupported input image format."
            )

        output_format = SUPPORTED_FORMATS.get(
            output_path.suffix.lower()
        )

        if output_format is None:
            raise ValueError(
                "Unsupported output image format."
            )

        with Image.open(input_path) as source:
            if source.format != SUPPORTED_FORMATS[
                input_path.suffix.lower()
            ]:
                raise ValueError(
                    "Image extension and format do not match."
                )

            image = self._fresh_image(source)

        replacements = self._find_replacements(image)

        # Cover every detected region before drawing pseudonyms.
        draw = ImageDraw.Draw(image)

        for box, replacement in replacements:
            left, top, right, bottom = box

            draw.rectangle(
                (left, top, right - 1, bottom - 1),
                fill="white",
            )

        rendered_pseudonyms = set()

        for box, replacement in replacements:
            rendered = self._draw_replacement(
                image,
                box,
                replacement,
            )

            if rendered:
                rendered_pseudonyms.add(replacement)

        self._image_pseudonyms = {
            (category, value)
            for category, value in self._image_pseudonyms
            if value in rendered_pseudonyms
        }

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with tempfile.TemporaryDirectory(
            prefix="machina_image_",
            dir=output_path.parent,
        ) as temporary:

            temporary_path = (
                Path(temporary) / output_path.name
            )

            options = {}

            if output_format == "JPEG":
                options = {
                    "quality": 95,
                    "subsampling": 0,
                }

            image.save(
                temporary_path,
                format=output_format,
                **options,
            )

            self._validate_metadata(
                temporary_path,
                image.size,
            )

            try:
                self._validate_ocr(temporary_path)

            except OCRValidationError:
                # Retry using irreversible pixel masking.
                # Do not allow generated pseudonyms in this attempt.
                self._image_pseudonyms.clear()

                for box, replacement in replacements:
                    self._mask_region(image, box)

                image.save(
                    temporary_path,
                    format=output_format,
                    **options,
                )

                self._validate_metadata(
                    temporary_path,
                    image.size,
                )

                # Reject the output if validation still fails.
                self._validate_ocr(temporary_path)

            os.replace(
                temporary_path,
                output_path,
            )

        return len(replacements)


def main():
    root = Path(__file__).resolve().parent.parent

    source = root / "data/input/sample_image.png"

    destination = (
        root / "data/output/sample_image_clean.png"
    )

    key_path = root / "data/private/key.txt"

    if not source.is_file():
        raise SystemExit("Sample image not found.")

    secret_key = key_path.read_text(
        encoding="utf-8"
    ).strip()

    processor = ImageProcessor(secret_key)

    count = processor.process(
        source,
        destination,
    )

    print("Image processing completed.")
    print(f"Replacements attempted: {count}")
    print(f"Output: {destination}")
    print("Manual privacy review is required.")


if __name__ == "__main__":
    main()
