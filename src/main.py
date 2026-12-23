
from pathlib import Path
from collections import Counter
import csv
import json

# Project directories
BASE_DIR = Path(__file__).resolve().parent.parent
INPUT_DIR = BASE_DIR / "data" / "input"
OUTPUT_DIR = BASE_DIR / "data" / "output"

# Supported engineering file categories
FILE_TYPES = {
    ".pdf": "PDF Document",
    ".dxf": "CAD Drawing",
    ".dwg": "AutoCAD Drawing",
    ".step": "STEP 3D Model",
    ".stp": "STEP 3D Model",
    ".iges": "IGES 3D Model",
    ".igs": "IGES 3D Model",
    ".sldprt": "SolidWorks Part",
    ".sldasm": "SolidWorks Assembly",
    ".slddrw": "SolidWorks Drawing",
    ".ipt": "Inventor Part",
    ".iam": "Inventor Assembly",
    ".idw": "Inventor Drawing",
    ".png": "Image",
    ".jpg": "Image",
    ".jpeg": "Image",
    ".tif": "Image",
    ".tiff": "Image",
    ".zip": "Archive",
    ".7z": "Archive",
    ".rar": "Archive",
}


def identify_file(path):
    return FILE_TYPES.get(path.suffix.lower(), "Other")


def scan_files():
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    records = []
    categories = Counter()
    total_bytes = 0

    print("\nMACHINA CAD DE-ID — FILE SCANNER")
    print("-" * 45)

    for path in INPUT_DIR.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue

        category = identify_file(path)
        size = path.stat().st_size
        relative_path = path.relative_to(INPUT_DIR).as_posix()

        records.append({
            "path": relative_path,
            "extension": path.suffix.lower(),
            "category": category,
            "size_bytes": size,
        })

        categories[category] += 1
        total_bytes += size

    records.sort(key=lambda item: item["path"])

    report = {
        "total_files": len(records),
        "total_size_mb": round(total_bytes / (1024 ** 2), 2),
        "file_categories": dict(sorted(categories.items())),
        "files": records,
    }

    json_path = OUTPUT_DIR / "scan_report.json"
    csv_path = OUTPUT_DIR / "file_inventory.csv"

    with json_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["path", "extension", "category", "size_bytes"]
        )
        writer.writeheader()
        writer.writerows(records)

    print(f"Total files: {len(records)}")
    print(f"Total size: {report['total_size_mb']} MB")

    for category, count in sorted(categories.items()):
        print(f"  {category}: {count}")

    print(f"\nJSON report: {json_path}")
    print(f"CSV inventory: {csv_path}")

    if not records:
        print("\nNo files found. Add sample files to data/input/.")


if __name__ == "__main__":
    scan_files()
