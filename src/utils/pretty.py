"""src/utils/pretty.py

Pretty-print helpers for logging extraction and formatting results.

Scope:
- Extraction (raw parameter + value)
- Formatting (parameter + operator + value)

Note:
- Mapping / database-layer rendering has been intentionally removed from this
  portfolio version of the project.
"""

import logging
from typing import Any, List

logger = logging.getLogger(__name__)
def _pretty_extracted(extracted: Any) -> List[str]:
    """Render extraction parsed list as lines: `- param: raw_value`."""
    if not extracted or not isinstance(extracted, list):
        return ["  - (none)"]
    out: List[str] = []
    for it in extracted:
        if not isinstance(it, dict):
            continue
        p = it.get("parameter")
        rv = it.get("raw_value")
        if not p:
            continue
        out.append(f"  - {p}: {rv}")
    return out or ["  - (none)"]


def _pretty_formatted(formatted: Any) -> List[str]:
    """Render formatter list as lines: `- param op value`."""
    if not formatted or not isinstance(formatted, list):
        return ["  - (none)"]
    out: List[str] = []
    for it in formatted:
        if not isinstance(it, dict):
            continue
        p = it.get("parameter")
        op = it.get("operator")
        v = it.get("value")
        if not p:
            continue
        out.append(f"  - {p} {op} {v}")
    return out or ["  - (none)"]


def _log_section(title: str) -> None:
    """Log a section title."""
    logger.info("%s", title)


def _log_lines(lines: List[str]) -> None:
    """Log pre-rendered lines (one per call)."""
    for ln in lines:
        logger.info("%s", ln)
