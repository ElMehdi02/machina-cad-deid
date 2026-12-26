
"""Frozen synthetic holdout dataset for Machina CAD De-ID."""

import random


DATASET_VERSION = "holdout-synthetic-v1"

SEED = 20261226

CATEGORIES = (
    "EMAIL",
    "PHONE",
    "WEBSITE",
    "PROJECT_ID",
    "ACCOUNT",
)


def build_dataset():
    rng = random.Random(SEED)

    dataset = []

    def add(group, *segments):
        text = ""
        expected = []

        for segment in segments:
            if isinstance(segment, tuple):
                category, value = segment

                start = len(text)
                text += value

                expected.append({
                    "category": category,
                    "start": start,
                    "end": len(text),
                })

            else:
                text += segment

        dataset.append({
            "id": f"H{len(dataset) + 1:04d}",
            "group": group,
            "text": text,
            "expected": expected,
        })

    def email(i):
        variants = [
            f"qa.engineer{i}@example.org",
            f"design+revision{i}@example.com",
            f"CAD_TEAM_{i}@example.net",
            f"r-and-d{i}@lab.example.org",
            f"inspection{i}.lead@example.co.uk",
            f"e{i}@example.org",
            f"review.{i}@sub.example.com",
            f"quality_{i}+cad@example.net",
            f"mechanical-{i}@example.org",
            f"USER{i}@EXAMPLE.COM",
        ]

        return variants[i % len(variants)]

    def phone(i):
        n = 100 + i % 100

        variants = [
            f"+1 (202) 555-0{n}",
            f"202-555-0{n}",
            f"(202) 555-0{n}",
            f"202.555.0{n}",
            f"+44 7700 900{n}",
            f"+33 6 00 00 {i % 100:02d} 01",
            f"+212 600 000 {n}",
            f"+49 151 0000 {n:04d}",
            f"+61 400 000 {n}",
            f"07700 900{n}",
        ]

        return variants[i % len(variants)]

    def website(i):
        variants = [
            f"https://example.org/cad/{i}",
            f"http://example.net/revision/{i}",
            f"www.example.com/design/{i}",
            f"https://sub.example.org/model?id={i}",
            f"https://example.net:8443/cad/{i}",
            f"https://example.com/a-b/{i}",
            f"https://example.org/files/{i}.step",
            f"https://example.net/search?q=part{i}",
            f"https://example.com/model/{i}#details",
            f"https://example.org/a%20b/{i}",
        ]

        return variants[i % len(variants)]

    def project(i):
        variants = [
            f"PROJ-DELTA-{i:04d}",
            f"PRJ_{i:05d}",
            f"PROJECT-OMEGA-{i:03d}",
            f"Project ID: MX{i:04d}",
            f"Project: NX{i:04d}",
            f"PRJ-{i:06d}",
            f"PROJECT_{i:05d}",
            f"Project R{i:04d}",
            f"PROJ-A{i:04d}-B",
            f"PRJ-REV-{i:04d}",
        ]

        return variants[i % len(variants)]

    def account(i):
        variants = [
            f"ACCT-{900000 + i}",
            f"ACCOUNT_{800000 + i}",
            f"Account: {700000 + i}",
            f"Account ID: AX{i:05d}",
            f"ACCT#{600000 + i}",
            f"Account {500000 + i}",
            f"ACCT-ID-{400000 + i}",
            f"ACCOUNT: R{i:05d}",
            f"ACCT_{300000 + i}",
            f"ACCOUNT-ID-{200000 + i}",
        ]

        return variants[i % len(variants)]

    generators = {
        "EMAIL": email,
        "PHONE": phone,
        "WEBSITE": website,
        "PROJECT_ID": project,
        "ACCOUNT": account,
    }

    contexts = [
        ("Engineering contact: ", "."),
        ("Confidential reference [", "]"),
        ("Revision record: ", "; approved."),
        ("Supplier documentation: ", ""),
        ("Inspection record (", ")"),
        ("Internal reference = ", ""),
        ("Drawing notes: ", ", verified."),
        ("Quality assurance: ", "\nEnd of record."),
        ("Design review | ", " | complete"),
        ("Technical record: ", "; revision B"),
    ]

    # 250 single-identifier cases.
    for category in CATEGORIES:
        generator = generators[category]

        for i in range(50):
            prefix, suffix = contexts[
                (i // 10 + i % 10) % len(contexts)
            ]

            if category == "PHONE":
                prefix = "Phone: " + prefix

            add(
                category,
                prefix,
                (category, generator(i + 100)),
                suffix,
            )

    # 150 engineering-only negative cases.
    for i in range(150):
        number = 1000000 + i * 137

        variants = [
            f"Volume: {number} mm3",
            f"Surface area: {number} mm2",
            f"Mass: {number / 1000:.3f} kg",
            f"Batch quantity: {number}",
            f"Order quantity: {number}",
            f"Dimension: {i + 10}.025 mm",
            f"Tolerance: +/- 0.005 mm",
            f"Material: Aluminum 6061-T6",
            f"Steel grade: ASTM A36",
            f"Pressure: {i + 200} kPa",
            f"Part number: MCH-{i:06d}",
            f"Revision: REV-{i:04d}",
            f"ISO 9001:2015 compliance",
            f"Coordinate: X={i}.125 Y=25.5 Z=10.0",
            f"Project-based engineering analysis",
            f"Account for thermal expansion",
            f"Drawing scale: 1:{i + 10}",
            f"Temperature: {i + 20} degrees C",
            f"Stress: {i + 100}.25 MPa",
            f"Torque: {i + 50} Nm",
        ]

        add(
            "ENGINEERING_NEGATIVE",
            f"Inspection item {i + 1}: ",
            variants[i % len(variants)],
        )

    # 100 mixed cases, each with two identifiers.
    for i in range(100):
        first, second = rng.sample(
            list(CATEGORIES),
            2,
        )

        first_value = generators[first](
            i + 1000
        )

        second_value = generators[second](
            i + 2000
        )

        add(
            "MIXED",
            "Material: Aluminum 7075-T6\n",
            "Dimension: 125.50 mm\n",
            "Contact: ",
            (first, first_value),
            "\nTolerance: 0.02 mm\n",
            "Reference: ",
            (second, second_value),
            "\nMass: 15.25 kg",
        )

    rng.shuffle(dataset)

    assert len(dataset) == 500

    assert sum(
        len(case["expected"])
        for case in dataset
    ) == 450

    assert sum(
        case["group"] == "ENGINEERING_NEGATIVE"
        for case in dataset
    ) == 150

    return dataset


if __name__ == "__main__":
    cases = build_dataset()

    print("Dataset version:", DATASET_VERSION)
    print("Total cases:", len(cases))

    print(
        "Expected identifiers:",
        sum(
            len(case["expected"])
            for case in cases
        ),
    )
