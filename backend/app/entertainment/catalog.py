import json
from functools import lru_cache
from pathlib import Path

RESOURCES = Path(__file__).parent / "resources"


@lru_cache
def catalog(name: str):
    return json.loads((RESOURCES / f"{name}.json").read_text(encoding="utf-8"))
