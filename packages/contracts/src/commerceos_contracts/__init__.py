"""CommerceOS shared contracts package."""

from importlib.resources import files
import json

def load_schema(name: str) -> dict:
    """Load a JSON schema by filename (without .schema.json suffix)."""
    resource = files("commerceos_contracts.schemas").joinpath(f"{name}.schema.json")
    return json.loads(resource.read_text())

__all__ = ["load_schema"]
