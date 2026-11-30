"""Regenerate the API contracts from the services (make contracts). CI checks they are committed up to date."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OPENAPI = """
import yaml
from app.main import app
spec = app.openapi()
header = (f"# {spec['info']['title']} - OpenAPI contract. Served live at {app.openapi_url} (through the gateway).\\n"
          "# Regenerate with: make contracts   (tests/test_contract.py fails when this file drifts from the code)\\n")
open("contracts/openapi.yaml", "w").write(header + yaml.safe_dump(spec, sort_keys=False, allow_unicode=True))
"""
GRAPHQL = """
from app.schemas.graphql import schema
head = ("# Catalog service contract (served at POST /v1/graphql through the gateway).\\n"
        "# Regenerate: python -c 'from app.schemas.graphql import schema; print(schema.as_str())'\\n"
        "# Mutations require role catalog_manager or admin; errors carry extensions.code (same codes as REST).\\n\\n")
open("contracts/schema.graphql", "w").write(head + schema.as_str() + "\\n")
"""
env = {**os.environ, "JWT_SECRET": os.getenv("JWT_SECRET", "contract-export")}
for service in ("auth", "orders", "inventory", "payments", "catalog"):
    code = GRAPHQL if service == "catalog" else OPENAPI
    subprocess.run([sys.executable, "-c", code], cwd=ROOT / "services" / service, env=env, check=True)
    print("exported", service)
