"""Contract-first guard: the committed OpenAPI file must describe exactly what the code serves."""
from pathlib import Path

import yaml

from app.main import app


def test_openapi_contract_is_up_to_date():
    contract = yaml.safe_load((Path(__file__).parents[1] / "contracts" / "openapi.yaml").read_text())
    assert contract == app.openapi(), "contracts/openapi.yaml is out of date: run `make contracts`"
