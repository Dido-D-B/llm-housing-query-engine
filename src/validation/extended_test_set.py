from __future__ import annotations

import json
import logging
from collections import Counter
from pathlib import Path
from typing import Sequence

from src.processing._0_query_processor import QueryProcessor
from src.validation.schema_validator import SchemaValidator

from src.utils.eval import (
    OPTIONAL_PARAMS,
    _equivalent_param_match,
    _equivalence_aware_diff,
    _params_from_extraction_list,
    _params_from_formatted_list,
    _compute_prf,
    _status_icon,
)
from src.utils.listing_type import infer_listing_type
from src.utils.pretty import (
    _pretty_extracted,
    _pretty_formatted,
    _log_section,
    _log_lines,
)
from src.utils.logger import log_block_header, log_separator

def _repo_root() -> Path:
    """Return repository root (directory containing `data/`)."""
    return Path(__file__).parents[2]


def _load_extended_test_set_schema() -> list[dict]:
    """Load the extended test set from `data/test/extended_test_set.json`."""
    path = _repo_root() / "data" / "test" / "extended_test_set.json"
    if not path.exists():
        raise FileNotFoundError(f"Missing extended test set file: {path}")

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, list):
        raise ValueError(
            f"Invalid extended test set format in {path}: expected a list, got {type(data).__name__}"
        )

    return data


EXTENDED_TEST_SET_SCHEMA = _load_extended_test_set_schema()

logger = logging.getLogger(__name__)
# Evaluation on EXTENDED_TEST_SET_SCHEMA (loaded from data/test/extended_test_set.json)
def evaluate_extended_test_set(
    processor: QueryProcessor,
    validator: SchemaValidator | None = None,
) -> None:
    total = len(EXTENDED_TEST_SET_SCHEMA)
    log_block_header(logger, f"EVALUATION: EXTENDED_TEST_SET_SCHEMA ({total} queries)")
    # Aggregates
    extraction_f1s: list[float] = []
    formatting_f1s: list[float] = []

    missing_extract_all: list[str] = []
    unexpected_extract_all: list[str] = []

    missing_format_all: list[str] = []
    unexpected_format_all: list[str] = []

    schema_ok_count = 0
    success_count = 0

    for i, test_case in enumerate(EXTENDED_TEST_SET_SCHEMA, start=1):
        query = test_case["query"]
        expected_extraction = test_case.get("expected_extraction", [])

        listing_type = infer_listing_type(query)

        # Clear per-query header BEFORE running pipeline
        log_separator(logger, char="=")
        logger.info("QUERY %02d/%02d | lt=%s", i, total, listing_type)
        logger.info("🗣️: \"%s\"", query)
        icon = _status_icon(schema_ok=False, ex_f1=0.0, fmt_f1=0.0)  # temp, will update later

        # Temporarily reduce noise from internal pipeline logs (keep warnings)
        noisy_loggers = [
            "src.processing._0_query_processor",
            "src.processing._1_parameter_extractor",
            "src.processing._2_json_formatter",
        ]
        _prev_levels: dict[str, int] = {}
        for _lname in noisy_loggers:
            _lg = logging.getLogger(_lname)
            _prev_levels[_lname] = _lg.level
            _lg.setLevel(logging.WARNING)

        try:
            result = processor.process(query, listing_type=listing_type)
        finally:
            for _lname in noisy_loggers:
                logging.getLogger(_lname).setLevel(_prev_levels.get(_lname, logging.NOTSET))

        extraction_parsed = result.get("extraction", {}).get("parsed", [])
        formatted_list = result.get("formatting", {}).get("json_list", None)

        # Fallbacks for older formatter return shapes
        if formatted_list is None:
            formatted_list = result.get("final_json")
        if isinstance(formatted_list, dict):
            # if numeric-key dict, convert to list
            formatted_list = list(formatted_list.values())

        # Extraction evaluation
        expected_params = _params_from_extraction_list(expected_extraction) - OPTIONAL_PARAMS
        parsed_params = _params_from_extraction_list(extraction_parsed) - OPTIONAL_PARAMS

        n_expected = len(expected_params)
        n_parsed = len(parsed_params)

        n_correct = sum(_equivalent_param_match(p, expected_params) for p in parsed_params)
        ex_precision, ex_recall, ex_f1 = _compute_prf(n_correct, n_parsed, n_expected)
        extraction_f1s.append(ex_f1)

        missing_extract, unexpected_extract = _equivalence_aware_diff(
            expected_params, parsed_params
        )
        missing_extract_all.extend(missing_extract)
        unexpected_extract_all.extend(unexpected_extract)

        # Formatting evaluation
        formatted_params = _params_from_formatted_list(formatted_list) - OPTIONAL_PARAMS
        n_fmt_expected = len(expected_params)
        n_fmt = len(formatted_params)
        n_fmt_correct = sum(_equivalent_param_match(p, expected_params) for p in formatted_params)
        fmt_precision, fmt_recall, fmt_f1 = _compute_prf(n_fmt_correct, n_fmt, n_fmt_expected)
        formatting_f1s.append(fmt_f1)

        missing_format, unexpected_format = _equivalence_aware_diff(
            expected_params, formatted_params
        )
        missing_format_all.extend(missing_format)
        unexpected_format_all.extend(unexpected_format)

        # Schema validation 
        schema_ok = False
        if validator is not None and formatted_list:
            try:
                v = validator.validate(formatted_list)
                schema_ok = bool(v.get("schema_ok", False))

                if not schema_ok:
                    logger.info("Schema issues: %s", v.get("issues"))
                    logger.info(
                        "Formatted JSON: %s",
                        json.dumps(formatted_list, ensure_ascii=False),
                        )

            except Exception:
                schema_ok = False
        if schema_ok:
            schema_ok_count += 1

        # Overall success
        if result.get("success"):
            success_count += 1

        # Update icon now that we have real values
        icon = _status_icon(schema_ok=schema_ok, ex_f1=ex_f1, fmt_f1=fmt_f1)
        schema_flag = "YES" if schema_ok else "NO"

        logger.info(
            "[%02d/%02d] %s lt=%s | schema_ok=%s | EX F1=%.2f (%d/%d) | FMT F1=%.2f (%d/%d)",
            i,
            total,
            icon,
            listing_type,
            schema_flag,
            ex_f1,
            n_correct,
            n_expected,
            fmt_f1,
            n_fmt_correct,
            n_fmt_expected,
        )

        _log_section("EXTRACTED")
        _log_lines(_pretty_extracted(extraction_parsed))

        _log_section("FORMATTED")
        _log_lines(_pretty_formatted(formatted_list))

        # Note: mapping/DB query building is intentionally omitted in this portfolio version.

        # Issues (equivalence-aware) in one compact line
        parts: list[str] = []
        if missing_extract:
            parts.append(f"missing_extract={missing_extract}")
        if unexpected_extract:
            parts.append(f"unexpected_extract={unexpected_extract}")
        if missing_format:
            parts.append(f"missing_format={missing_format}")
        if unexpected_format:
            parts.append(f"unexpected_format={unexpected_format}")
        if parts:
            logger.info("Issues: %s", " | ".join(parts))

    # Aggregated summary
    def _mean(xs: Sequence[float]) -> float:
        return sum(xs) / len(xs) if xs else 0.0

    ex_f1_mean = _mean(extraction_f1s)
    fmt_f1_mean = _mean(formatting_f1s)

    missing_extract_counter = Counter(missing_extract_all)
    unexpected_extract_counter = Counter(unexpected_extract_all)
    missing_format_counter = Counter(missing_format_all)
    unexpected_format_counter = Counter(unexpected_format_all)

    log_block_header(logger, "SUMMARY")
    logger.info("Pipeline success: %d/%d", success_count, total)
    if validator is not None:
        logger.info("Schema OK:        %d/%d", schema_ok_count, total)
    logger.info("Extraction mean F1: %.3f", ex_f1_mean)
    logger.info("Formatting mean F1: %.3f", fmt_f1_mean)

    if missing_extract_counter:
        logger.info("Top missing extraction params: %s", missing_extract_counter.most_common(5))
    if unexpected_extract_counter:
        logger.info("Top unexpected extraction params: %s", unexpected_extract_counter.most_common(5))
    if missing_format_counter:
        logger.info("Top missing formatting params: %s", missing_format_counter.most_common(5))
    if unexpected_format_counter:
        logger.info("Top unexpected formatting params: %s", unexpected_format_counter.most_common(5))
