from pathlib import Path

ROOT = Path(__file__).resolve().parent / "demo_fixtures"

DEMO_MODELS = {'Box': 'box.step', 'Cylinder': 'cylinder.step', 'Sphere': 'sphere.step', 'Drilled block': 'drilled_block.step', 'Bracket': 'bracket.step', 'Multiple solids': 'multiple_solids.step'}


def load_demo_model(label):
    if not isinstance(label, str) or label not in DEMO_MODELS:
        raise ValueError("Unknown synthetic model.")

    filename = DEMO_MODELS[label]
    data = (ROOT / filename).read_bytes()

    if not data or len(data) > 65536:
        raise ValueError("Invalid bundled fixture size.")

    return filename, data
