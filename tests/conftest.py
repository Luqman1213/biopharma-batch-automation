import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DATA = ROOT / "data"

EQUIPMENT = {
    "BR2001": ["CHARGE", "STERILISE", "INOCULATE", "GROWTH", "FEED", "HARVEST"],
    "CF3010": ["CLARIFY", "TRANSFER"],
}
REFERENCE = ["B2026-101", "B2026-102", "B2026-103", "B2026-104", "B2026-105"]


@pytest.fixture(scope="session", autouse=True)
def data():
    subprocess.run([sys.executable, str(ROOT / "tools" / "generate_data.py")],
                   check=True, capture_output=True)
    return DATA


@pytest.fixture(scope="session")
def recipe():
    from batchlab.s88 import load_recipe
    return load_recipe(DATA / "recipe_mab_2000L.yaml")


@pytest.fixture(scope="session")
def golden():
    from batchlab.golden import build
    from batchlab.historian import load_batch
    return build([load_batch(DATA / "batches" / f"{b}.csv") for b in REFERENCE])


@pytest.fixture
def batch():
    from batchlab.historian import load_batch
    return lambda bid: load_batch(DATA / "batches" / f"{bid}.csv")
