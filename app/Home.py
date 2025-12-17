from __future__ import annotations

import sys
from pathlib import Path
import json

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import random
from typing import Any, Dict, List, Literal, Tuple, cast

import streamlit as st

from src.models.llm_ollama_client import LLMClient
from src.processing._0_query_processor import QueryProcessor
from src.processing._1_parameter_extractor import ParameterExtractor
from src.processing._2_json_formatter import JSONFormatter
from src.prompts.prompt_config import (
    get_extraction_prompt_name,
    get_formatting_prompt_name,
)
from src.prompts.prompt_loader import list_prompts
from src.validation.schema_validator import SchemaValidator


# Helpers
PromptTask = Literal["extraction", "formatting"]

def _safe_list_prompts(task: PromptTask) -> List[str]:
    """Return prompt names for a task, safely."""
    try:
        return sorted(list_prompts(task))
    except Exception:
        return []

def _load_test_queries() -> Tuple[List[Dict[str, Any]], str]:
    """Load the extended/baseline test set for use in the UI from JSON files.

    Priority:
    1) data/test/extended_test_set.json
    2) data/test/test_set.json

    Each item is expected to be a dict with at least a "query" field.
    """

    # 1) Extended test set (preferred)
    extended_path = _REPO_ROOT / "data" / "test" / "extended_test_set.json"
    try:
        if extended_path.exists():
            with extended_path.open("r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list) and data:
                return data, "data/test/extended_test_set.json"
    except Exception:
        # Swallow errors and fall back to baseline set
        pass

    # 2) Baseline test set fallback
    baseline_path = _REPO_ROOT / "data" / "test" / "test_set.json"
    try:
        if baseline_path.exists():
            with baseline_path.open("r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list) and data:
                return data, "data/test/test_set.json"
    except Exception:
        pass

    return [], "(no test set found)"

@st.cache_resource(show_spinner=False)
def _build_pipeline(extraction_prompt_name: str, formatting_prompt_name: str) -> QueryProcessor:
    """Create a QueryProcessor configured from YAML + selected prompts."""
    extraction_client = LLMClient.from_config("extraction")
    formatting_client = LLMClient.from_config("formatting")

    extractor = ParameterExtractor(extraction_client, extraction_prompt_name)
    formatter = JSONFormatter(formatting_client, formatting_prompt_name)
    return QueryProcessor(extractor=extractor, formatter=formatter)

@st.cache_resource(show_spinner=False)
def _get_validator() -> SchemaValidator:
    return SchemaValidator()

def _run_processor(processor: QueryProcessor, query: str) -> Dict[str, Any]:
    """Run the pipeline in a way that is robust to small API changes."""

    # Preferred: QueryProcessor.process(query) or .run(query)
    for method_name in ("process", "run", "__call__"):
        if hasattr(processor, method_name):
            method = getattr(processor, method_name)
            try:
                out = method(query)
                if isinstance(out, dict):
                    return out
                return {"result": out}
            except TypeError:
                # maybe requires kwargs; ignore and try other paths
                pass
            except Exception as e:
                return {"error": f"QueryProcessor.{method_name} failed: {e}"}

    # Fallback: manually run extractor + formatter
    out: Dict[str, Any] = {}

    # extraction
    extracted = None
    if hasattr(processor, "extractor"):
        extractor = getattr(processor, "extractor")
        for m in ("extract", "run", "__call__"):
            if hasattr(extractor, m):
                try:
                    extracted = getattr(extractor, m)(query)
                    break
                except Exception as e:
                    out["extraction_error"] = f"Extractor.{m} failed: {e}"
                    extracted = None
                    break
    out["extraction"] = extracted

    # formatting
    formatted = None
    if hasattr(processor, "formatter"):
        formatter = getattr(processor, "formatter")
        try:
            if extracted is not None:
                # JSONFormatter is expected to take the extraction result as input.
                formatted = formatter.format(extracted)  # type: ignore[attr-defined]
        except Exception as e:
            out["formatting_error"] = f"Formatter.format failed: {e}"
            formatted = None
    out["formatted"] = formatted

    return out

def _extract_best_effort_fields(run_out: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize various pipeline outputs into a UI-friendly shape."""

    normalized: Dict[str, Any] = {
        "extraction_raw": None,
        "extraction_parsed": None,
        "formatting_raw": None,
        "formatting_parsed": None,
        "errors": [],
    }

    if "error" in run_out:
        normalized["errors"].append(run_out["error"])

    # Special-case: current pipeline shape
    # - run_out["formatting"] contains raw + intermediate formatting info
    # - run_out["final_json"] holds the final validated JSON filters
    if "formatting" in run_out and normalized["formatting_raw"] is None:
        formatting_block = run_out["formatting"]
        # Prefer the JSON string if available, otherwise the full block
        if isinstance(formatting_block, dict) and "json_string" in formatting_block:
            normalized["formatting_raw"] = formatting_block.get("json_string")
        else:
            normalized["formatting_raw"] = formatting_block
    
    # Special-case: extraction block
    # - run_out["extraction"]["raw_output"] is the model's text output
    # - run_out["extraction"]["parsed"] is the list of parameter dicts
    if "extraction" in run_out and isinstance(run_out["extraction"], dict):
        extraction_block = run_out["extraction"]
        if normalized["extraction_raw"] is None and "raw_output" in extraction_block:
            normalized["extraction_raw"] = extraction_block.get("raw_output")
        if normalized["extraction_parsed"] is None and "parsed" in extraction_block:
            normalized["extraction_parsed"] = extraction_block.get("parsed")

    if "final_json" in run_out and normalized["formatting_parsed"] is None:
        normalized["formatting_parsed"] = run_out["final_json"]

    for key in ("extraction_raw", "extraction_output_raw", "raw_extraction"):
        if normalized["extraction_raw"] is None and key in run_out:
            normalized["extraction_raw"] = run_out[key]
            break

    for key in ("extracted_parameters", "extraction_parsed", "extraction", "extraction_output"):
        if normalized["extraction_parsed"] is None and key in run_out:
            normalized["extraction_parsed"] = run_out[key]
            break

    for key in ("formatting_raw", "formatting_output_raw", "raw_formatting"):
        if normalized["formatting_raw"] is None and key in run_out:
            normalized["formatting_raw"] = run_out[key]
            break

    for key in ("formatting_parsed", "json_filters", "filters", "formatted", "formatting_output"):
        if normalized["formatting_parsed"] is None and key in run_out:
            normalized["formatting_parsed"] = run_out[key]
            break

    # carry explicit error fields
    for err_key in ("extraction_error", "formatting_error"):
        if err_key in run_out and run_out[err_key]:
            normalized["errors"].append(str(run_out[err_key]))

    return normalized

def _validate_filters(validator: SchemaValidator, json_obj: Any) -> Dict[str, Any]:
    """Validate formatted JSON filters with best-effort access."""

    if json_obj is None:
        return {"json_ok": False, "schema_ok": False, "issues": ["No formatted JSON to validate"]}

    if hasattr(validator, "validate"):
        try:
            res = validator.validate(json_obj)
            if isinstance(res, dict):
                return res
            return {"schema_ok": bool(res), "issues": []}
        except Exception as e:
            return {"json_ok": False, "schema_ok": False, "issues": [f"Validator.validate failed: {e}"]}

    # fallback: older helper name (best-effort)
    validate_json_filters = cast(Any, getattr(validator, "validate_json_filters", None))
    if callable(validate_json_filters):
        try:
            res = validate_json_filters(json_obj)
            if isinstance(res, dict):
                return res
            return {"schema_ok": bool(res), "issues": []}
        except Exception as e:
            return {
                "json_ok": False,
                "schema_ok": False,
                "issues": [f"Validator.validate_json_filters failed: {e}"],
            }

    return {"json_ok": False, "schema_ok": False, "issues": ["No validator method available"]}


#
# Streamlit UI
st.set_page_config(
    page_title="NLP Query Engine · Prompt Playground",
    page_icon="🤖",
    layout="wide",
)

st.title("🤖 NLP Query Engine · Prompt Playground")
st.caption(
    "Enter a query and see: extraction → formatting → schema validation. "
    "This UI reads default models/prompts from `config/models.yaml` (same as `main.py`)."
)

# Load prompt options
extraction_prompt_options = _safe_list_prompts("extraction")
formatting_prompt_options = _safe_list_prompts("formatting")

# Defaults from config (prompt_config)
default_extraction_prompt = get_extraction_prompt_name()
default_formatting_prompt = get_formatting_prompt_name()

# Sidebar controls
with st.sidebar:
    st.header("Controls")

    st.subheader("Prompts")
    extraction_prompt = st.selectbox(
        "Extraction prompt",
        options=extraction_prompt_options or [default_extraction_prompt],
        index=(extraction_prompt_options.index(default_extraction_prompt) if default_extraction_prompt in extraction_prompt_options else 0),
        help="Extraction prompt name loaded from src/prompts/extraction/*.json",
    )
    formatting_prompt = st.selectbox(
        "Formatting prompt",
        options=formatting_prompt_options or [default_formatting_prompt],
        index=(formatting_prompt_options.index(default_formatting_prompt) if default_formatting_prompt in formatting_prompt_options else 0),
        help="Formatting prompt name loaded from src/prompts/formatting/*.json",
    )

    st.subheader("Test queries")
    test_queries, test_queries_source = _load_test_queries()
    st.caption(f"Source: {test_queries_source}")

    col_a, col_b = st.columns(2)
    with col_a:
        btn_random = st.button("Random query", use_container_width=True, disabled=not bool(test_queries))
    with col_b:
        btn_clear = st.button("Clear", use_container_width=True)

# Session state for query + selected test case
if "query_text" not in st.session_state:
    st.session_state.query_text = ""
if "selected_case" not in st.session_state:
    st.session_state.selected_case = None

if btn_clear:
    st.session_state.query_text = ""
    st.session_state.selected_case = None

if btn_random and test_queries:
    case = random.choice(test_queries)
    st.session_state.selected_case = case
    st.session_state.query_text = case.get("query", "") if isinstance(case, dict) else str(case)

# Main input
query = st.text_area(
    "User query",
    value=st.session_state.query_text,
    placeholder="e.g. 2-room apartment in Neukölln near a park, max 1500 euros",
    height=120,
)

run_col1, run_col2, run_col3 = st.columns([1, 1, 2])
with run_col1:
    run_now = st.button("▶️ Run", type="primary", use_container_width=True)
with run_col2:
    show_debug = st.toggle("Show debug", value=False)

# Model metadata (from config) — purely informational
try:
    ex_client_preview = LLMClient.from_config("extraction")
    fm_client_preview = LLMClient.from_config("formatting")
    model_info = {
        "extraction_model": getattr(ex_client_preview, "model", None),
        "extraction_temperature": getattr(ex_client_preview, "temperature", None),
        "formatting_model": getattr(fm_client_preview, "model", None),
        "formatting_temperature": getattr(fm_client_preview, "temperature", None),
    }
except Exception as e:
    model_info = {"error": f"Could not load model config: {e}"}

st.divider()

# Display selected test case expectations (if present)
case = st.session_state.selected_case
if isinstance(case, dict) and case:
    with st.expander("Selected test case (expected outputs)", expanded=False):
        st.write({k: v for k, v in case.items() if k != "query"})

# Run pipeline
if run_now:
    if not query.strip():
        st.warning("Please enter a query.")
    else:
        with st.spinner("Running extraction → formatting…") as status:
            processor = _build_pipeline(extraction_prompt, formatting_prompt)
            validator = _get_validator()

            run_out = _run_processor(processor, query)
            normalized = _extract_best_effort_fields(run_out)
            validation = _validate_filters(validator, normalized.get("formatting_parsed"))

        # Layout: 3 columns
        col1, col2 = st.columns(2)

        with col1:
            st.subheader("1) Extraction")

            if normalized["extraction_raw"] is not None:
                with st.expander("Raw output", expanded=False):
                    st.code(str(normalized["extraction_raw"]))

            st.markdown("**Parsed / extracted parameters**")
            if normalized["extraction_parsed"] is None:
                st.info("No extracted parameters found (or extraction parsing not available).")
            else:
                # Prefer JSON rendering when possible
                if isinstance(normalized["extraction_parsed"], (dict, list)):
                    st.json(normalized["extraction_parsed"])  # type: ignore[arg-type]
                else:
                    st.code(str(normalized["extraction_parsed"]))

        with col2:
            st.subheader("2) Formatting")

            if normalized["formatting_raw"] is not None:
                with st.expander("Raw output", expanded=False):
                    st.code(str(normalized["formatting_raw"]))

            st.markdown("**Parsed JSON filters**")
            if normalized["formatting_parsed"] is None:
                st.error("No JSON produced (or formatting parsing not available).")
            else:
                if isinstance(normalized["formatting_parsed"], (dict, list)):
                    st.json(normalized["formatting_parsed"])  # type: ignore[arg-type]
                else:
                    st.code(str(normalized["formatting_parsed"]))

        st.subheader("3) Validation")
        if isinstance(validation, dict):
            # Standardize fields to show
            schema_ok = bool(validation.get("schema_ok", False))
            json_ok = bool(validation.get("json_ok", schema_ok))
            issues = validation.get("issues", []) or []

            if schema_ok and json_ok:
                st.success("Schema validation passed ✅")
            else:
                st.warning("Schema validation failed ⚠️")

            st.write({"json_ok": json_ok, "schema_ok": schema_ok})
            if issues:
                st.markdown("**Issues**")
                st.write(issues)
        else:
            st.write(validation)

        if normalized["errors"]:
            st.subheader("Errors")
            st.error("\n".join([str(e) for e in normalized["errors"]]))

        if show_debug:
            st.subheader("Debug")
            st.write("**Model config (preview)**")
            st.json(model_info)
            st.write("**Raw run output**")
            st.json(run_out)

else:
    st.info("Set your prompts, enter a query, then click **Run**.")