import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "strategies", ROOT / "strategies" / "worldquant-101-alphas", ROOT / "bots", ROOT / "tests"):
    sys.path.insert(0, str(p))


def load(rel):
    """Import a script from a folder whose name is not a valid module name."""
    spec = importlib.util.spec_from_file_location(rel.replace("/", "_").replace("-", "_").replace(".py", ""), ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def script():
    return load
