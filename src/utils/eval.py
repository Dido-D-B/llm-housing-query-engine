"""src/utils/eval.py

Small, shared evaluation helpers used by notebooks/scripts.

This module focuses on:
- extracting parameter name sets from various list-of-dict outputs
- computing precision/recall/F1
- comparing parameter sets with simple equivalence rules

All functions are intentionally dependency-free so they can be reused in
experiments and CLI scripts.
"""

from typing import Any, Iterable, Mapping

OPTIONAL_PARAMS: set[str] = {"listing_type", "property_type"}

# Parameters in the same set are considered interchangeable for evaluation.
EQUIVALENT_GROUPS: list[set[str]] = [
    {"district", "neighborhood"},
]

def _equivalent_param_match(p: str, expected: set[str]) -> bool:
    """Return True if `p` matches `expected` directly or via an equivalence group."""
    if p in expected:
        return True
    for group in EQUIVALENT_GROUPS:
        if p in group and (group & expected):
            return True
    return False


def _equivalence_aware_diff(
    expected: set[str],
    parsed: set[str],
) -> tuple[list[str], list[str]]:
    """
    Compute missing and unexpected parameters using equivalence groups.
    Returns (missing, unexpected) lists.
    """
    missing: list[str] = []
    unexpected: list[str] = []

    # Missing: expected params that have no equivalent in parsed
    for e in expected:
        if not any(_equivalent_param_match(p, {e}) for p in parsed):
            missing.append(e)

    # Unexpected: parsed params that have no equivalent in expected
    for p in parsed:
        if not any(_equivalent_param_match(p, {e}) for e in expected):
            unexpected.append(p)

    return sorted(missing), sorted(unexpected)


def _params_from_list_of_dicts(items: Any) -> set[str]:
    """Extract a set of `parameter` names from a list of dicts.

    Expected shapes (loosely):
      - [{"parameter": "district", "raw_value": "Neukölln"}, ...]
      - [{"parameter": "price_euro", "operator": "<=", "value": 1500}, ...]

    Non-list inputs return an empty set.
    """
    if not items or not isinstance(items, list):
        return set()

    out: set[str] = set()
    for it in items:
        if isinstance(it, Mapping):
            name = it.get("parameter")
            if name is not None and str(name).strip():
                out.add(str(name).strip())
    return out


def _params_from_extraction_list(items: Any) -> set[str]:
    """Extract parameter-name set from expected_extraction-style list."""
    return _params_from_list_of_dicts(items)


def _params_from_formatted_list(items: Any) -> set[str]:
    """Extract parameter-name set from formatting output list."""
    return _params_from_list_of_dicts(items)


def _compute_prf(n_correct: int, n_parsed: int, n_expected: int) -> tuple[float, float, float]:
    """Compute precision/recall/F1 from counts."""
    precision = (
        n_correct / n_parsed if n_parsed > 0 else (1.0 if n_expected == 0 else 0.0)
    )
    recall = n_correct / n_expected if n_expected > 0 else 1.0
    f1 = (
        (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    )
    return precision, recall, f1


def _status_icon(schema_ok: bool, ex_f1: float, fmt_f1: float) -> str:
    if schema_ok and ex_f1 >= 0.999 and fmt_f1 >= 0.999:
        return "✅"
    if ex_f1 > 0.0 or fmt_f1 > 0.0:
        return "⚠️"
    return "❌"
