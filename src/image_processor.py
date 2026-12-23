
from pathlib import Path

import pytesseract
from PIL import Image, ImageDraw, ImageFont
from pytesseract import Output

from src.pseudonymizer import Pseudonymizer


class ImageProcessor:
    def __init__(self, secret_key: str):
        self.anonymizer = Pseudonymizer(secret_key)

    def process(self, input_path, output_path):
        input_path = Path(input_path)
        output_path = Path(output_path)

        if not input_path.is_file():
            raise FileNotFoundError(input_path)

        if input_path.resolve() == output_path.resolve():
            raise ValueError("Output must differ from input")

        output_path.parent.mkdir(
            parents=True, exist_ok=True
        )

        with Image.open(input_path) as source:
            image = source.convert("RGB")

        data = pytesseract.image_to_data(
            image,
            output_type=Output.DICT,
            config="--psm 6",
        )

        # Combine OCR words into individual lines.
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

        draw = ImageDraw.Draw(image)
        count = 0

        for words in lines.values():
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

                left = min(w["left"] for w in matching)
                top = min(w["top"] for w in matching)

                right = max(
                    w["left"] + w["width"]
                    for w in matching
                )

                bottom = max(
                    w["top"] + w["height"]
                    for w in matching
                )

                # Cover the detected text area.
                draw.rectangle(
                    (left, top, right, bottom),
                    fill="white",
                )

                replacement = (
                    self.anonymizer.replace_identifier(
                        detection.type,
                        detection.value,
                    )
                )

                # Prototype: draw replacement at the same
                # starting position using a small font.
                font_size = max(8, bottom - top)

                try:
                    font = ImageFont.truetype(
                        "Arial.ttf", font_size
                    )
                except OSError:
                    font = ImageFont.load_default()

                draw.text(
                    (left, top),
                    replacement,
                    fill="black",
                    font=font,
                )

                count += 1

        # Save pixels into a fresh image file.
        # Do not preserve original EXIF metadata.
        image.save(output_path)

        return count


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
