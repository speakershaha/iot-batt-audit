import json
from pathlib import Path

import pytest

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def example(name):
    return json.loads((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture
def soil():
    return example("soil")


@pytest.fixture
def pair():
    return example("pair")


@pytest.fixture
def ideal(soil):
    soil.pop("ranges")
    soil["battery"].update(usable_fraction=1, cutoff_v=2.6, resistance_ohm=0,
                           self_discharge_per_year=0)
    soil["other_ma"] = 0
    soil["converter"].update(output_v=3.6, light_efficiency=1, curve=[[1, 1]], iq_ua=0)
    soil["radio"].update(adr_airtime_factor=1, confirmed_fraction=0)
    return soil
