# config/schema.py
"""config.schema
To support extraction/formatting + validation, we only need **semantic** schema
information (types, allowed operators, scopes, hints). Any DB/Elasticsearch
mapping is intentionally out of scope for this portfolio implementation.

The canonical schema lives in `config/schema.json`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

SCHEMA_JSON_PATH = Path(__file__).with_name("schema.json")

def _load_raw_schema() -> Dict[str, Any]:
    with SCHEMA_JSON_PATH.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("schema.json must contain a top-level JSON object")
    return data

def _build_llm_schema(raw_schema: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Build the LLM-facing schema from `schema.json`.

    Expected (recommended) per-parameter fields in schema.json:
      - type: "number" | "string" | "boolean" | "category" | "proximity" | ...
      - description: str (optional)
      - example_values: list (optional)
      - natural_language_hints: list (optional)
      - allowed_operators: list[str] (optional)
      - scope: "shared" | "long_term" | "short_term" (optional)
      - internal_only: bool (optional)

    Backwards compatibility:
      - If schema.json still contains DB-centric keys, we ignore them.
      - If `common_operators` exists, we treat it as a synonym for allowed_operators.

    Returns a normalized dict used by extraction/formatting/validation.
    """

    llm_schema: Dict[str, Dict[str, Any]] = {}

    for name, meta in raw_schema.items():
        if not isinstance(meta, dict):
            # Skip invalid entries rather than crashing; validator can report later.
            llm_schema[name] = {
                "type": "string",
                "description": "",
                "example_values": [],
                "natural_language_hints": [],
                "allowed_operators": [],
                "scope": "shared",
                "internal_only": False,
            }
            continue

        allowed_ops = meta.get("allowed_operators")
        if allowed_ops is None:
            allowed_ops = meta.get("common_operators")  # legacy synonym
        if allowed_ops is None:
            allowed_ops = []

        llm_schema[name] = {
            "type": meta.get("type", "string"),
            "description": meta.get("description", ""),
            "example_values": meta.get("example_values", []),
            "natural_language_hints": meta.get("natural_language_hints", []),
            # Normalize to a single key used everywhere in the codebase
            "allowed_operators": allowed_ops,
            "scope": meta.get("scope", "shared"),
            "internal_only": bool(meta.get("internal_only", False)),
        }

    return llm_schema

RAW_SCHEMA = _load_raw_schema()
SCHEMA = _build_llm_schema(RAW_SCHEMA)

# Constants used by extraction/validation
ALLOWED_PARAMETERS = set(SCHEMA.keys())

# Global set of operators the system understands; individual parameters may support only a subset.
ALLOWED_OPERATORS = {"<", "<=", ">", ">=", "="}

def get_allowed_operators_for_parameter(param: str) -> set[str]:
    """Return the operator set allowed for a given parameter.

    If the parameter does not specify allowed_operators, we fall back to the global set.
    """
    meta = SCHEMA.get(param, {})
    ops = meta.get("allowed_operators") or []
    ops_set = set(ops) if isinstance(ops, list) else set()
    return ops_set or set(ALLOWED_OPERATORS)