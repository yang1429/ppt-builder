from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture()
def quarterly() -> dict:
    return load_fixture("quarterly-review")


@pytest.fixture()
def proposal() -> dict:
    return load_fixture("project-proposal")


@pytest.fixture()
def course() -> dict:
    return load_fixture("course-defense")