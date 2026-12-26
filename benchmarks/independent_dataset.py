
"""Separate synthetic evaluation dataset for Machina CAD De-ID."""

DATASET_VERSION = "independent-synthetic-v1"


def build_dataset():
    dataset = []

    def add(*segments):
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
            "text": text,
            "expected": expected,
        })

    # EMAIL: different formats and document contexts.
    emails = [
        "mechanical.design@example.org",
        "quality+inspection@example.net",
        "RND@example.com",
        "a.b-c@example.org",
        "supplier_2027@example.net",
        "engineering@lab.example.com",
        "service99@example.org",
        "CAD-team@example.net",
        "inspection.report@example.com",
        "procurement+parts@example.org",
    ]

    for value in emails:
        add("Technical contact: ", ("EMAIL", value))

    # PHONE: domestic and international formats.
    phones = [
        "+212 6 00 00 00 00",
        "+49 30 12345678",
        "+81 3 1234 5678",
        "+61 2 5550 0100",
        "+91 90000 00000",
        "+44 (20) 7946 0950",
        "+1 (202) 555-0100",
        "202-555-0142",
        "(312) 555-0153",
        "415.555.0164",
        "2025550175",
        "020 7946 0951",
        "202-555-0186",
        "+33 1 99 00 12 35",
        "+34 600 000 000",
    ]

    for value in phones:
        add("Supplier telephone: ", ("PHONE", value))

    # WEBSITE: punctuation, paths and query parameters.
    websites = [
        "https://example.com/cad/models",
        "https://example.org:8443/api",
        "http://example.net/files/model.step",
        "www.example.org/download",
        "https://example.com/search?q=steel",
        "https://example.org/page#section2",
        "https://example.net/model%20data",
        "https://example.com/wiki/Part_(CAD)",
        "https://example.org/?a=1&b=2",
        "HTTPS://EXAMPLE.NET/FILES",
        "https://example.com/a,b",
        "https://example.org/path;version=2",
    ]

    for value in websites:
        add("Reference: (", ("WEBSITE", value), ").")

    # PROJECT identifiers.
    projects = [
        "PROJ-ORION",
        "PROJECT_ATLAS",
        "PRJ-OMEGA-2027",
        "project-beta-55",
        "PROJECT 98765",
        "PROJ-X7-Z9",
        "PRJ_DELTA",
        "PROJECT-APOLLO-V2",
        "PROJECT: NEPTUNE",
        "Project ID: AURORA-2028",
        "PRJ-TEST-001",
        "PROJECT_GAMMA_45",
    ]

    for value in projects:
        add("Internal reference: ", ("PROJECT_ID", value))

    # ACCOUNT identifiers.
    accounts = [
        "ACCT-987654321",
        "ACCOUNT-ZX98765",
        "Account: 654321",
        "ACCT#ABC12345",
        "ACCOUNT 123456789",
        "account-xy123456",
        "ACCOUNT-12345AB",
        "ACCT-AB12CD34",
        "ACCOUNT: 9876543210123456",
        "ACCT-00001",
        "ACCOUNT-AB-123456",
        "ACCOUNT_ID_987654",
    ]

    for value in accounts:
        add("Billing reference: ", ("ACCOUNT", value))

    # Engineering content that should remain unchanged.
    engineering = [
        "Material: Aluminum 7075-T6",
        "Material: Stainless Steel 316L",
        "Material: Inconel 718",
        "Dimension: 250.75 mm",
        "Tolerance: ±0.005 mm",
        "Diameter: 12.7 mm",
        "Pressure: 3.5 MPa",
        "Temperature: -40 C",
        "Mass: 8.75 kg",
        "Volume: 9876543210 mm3",
        "Surface area: 1234567890 mm2",
        "Torque: 125 Nm",
        "Voltage: 480 V",
        "Current: 15.5 A",
        "Frequency: 50 Hz",
        "Density: 7850 kg/m3",
        "Thread: M16 x 2.0",
        "Standard: ISO 2768",
        "Standard: ASTM A572",
        "Bearing: 6308-2RS",
        "Part number: 9876543210",
        "Serial number: 1234567890",
        "Component ID: 2468013579",
        "Drawing number: 1357924680",
        "Coordinate: -9876543210",
        "Numeric property: +1234567890",
        "Mesh elements: 2500000",
        "Young modulus: 210000 MPa",
        "Poisson ratio: 0.29",
        "Surface finish: Ra 0.8",
        "Revision: 1234567890",
        "Scale: 1:50",
        "Drawing sheet: A1",
        "Project management procedure",
        "Account reconciliation procedure",
        "Project-based manufacturing workflow",
        "Engineering serial: 2468013579",
        "Batch number: 1234567890",
        "Order quantity: 1234567890",
        "Coordinate X=100.25 Y=200.50 Z=-50.0",
    ]

    for text in engineering:
        add(text)

    # Mixed engineering and sensitive content.
    add(
        "Material: Steel 4140; Contact: ",
        ("EMAIL", "metallurgy@example.org"),
        "; Project: ",
        ("PROJECT_ID", "PRJ-STEEL-2028"),
    )

    add(
        "Part number: 9876543210; Phone: ",
        ("PHONE", "202-555-0191"),
    )

    add(
        "Diameter: 50 mm; Website: ",
        ("WEBSITE", "https://example.net/specification"),
        "; Tolerance: ±0.02 mm",
    )

    add(
        "Supplier: ",
        ("EMAIL", "supplier@example.com"),
        "; Billing: ",
        ("ACCOUNT", "ACCT-XZ123456"),
    )

    # Repeated identifiers must have separate spans.
    add(
        "Primary: ",
        ("EMAIL", "team@example.org"),
        "; Backup: ",
        ("EMAIL", "team@example.org"),
    )

    add(
        "Project: ",
        ("PROJECT_ID", "PROJ-DELTA-2028"),
        "; Reference: ",
        ("PROJECT_ID", "PROJ-DELTA-2028"),
    )

    # Multiline engineering document.
    add(
        "DRAWING SPECIFICATION\n"
        "Material: Aluminum 7075\n"
        "Thickness: 15 mm\n"
        "Engineer contact: ",
        ("EMAIL", "designer@example.net"),
        "\nTelephone: ",
        ("PHONE", "+44 20 7946 0952"),
        "\nInternal project: ",
        ("PROJECT_ID", "PROJECT-NOVA"),
        "\nRevision: B",
    )

    # Adjacent identifiers and punctuation.
    add(
        "[",
        ("EMAIL", "inspection@example.org"),
        "], (",
        ("WEBSITE", "https://example.com/inspection"),
        ").",
    )

    add(
        "Account: ",
        ("ACCOUNT", "ACCT-QA123456"),
        "; Phone: ",
        ("PHONE", "312-555-0192"),
        "; Mass: 25 kg",
    )

    add(
        "Confidential: ",
        ("PROJECT_ID", "PROJECT-EAGLE"),
        " | ",
        ("EMAIL", "research@example.net"),
        " | ",
        ("WEBSITE", "https://example.org/research"),
    )

    return dataset


if __name__ == "__main__":
    dataset = build_dataset()

    total_identifiers = sum(
        len(sample["expected"])
        for sample in dataset
    )

    print("MACHINA CAD DE-ID")
    print("INDEPENDENT SYNTHETIC DATASET")
    print("=" * 60)
    print("Dataset version:", DATASET_VERSION)
    print("Total cases:", len(dataset))
    print("Expected identifiers:", total_identifiers)
