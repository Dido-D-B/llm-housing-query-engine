import sys
import pandas as pd
import streamlit as st

from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from config.schema import SCHEMA as PARAMETER_DEFINITIONS
from src.prompts.prompt_loader import list_prompts, get_prompt
from src.prompts.prompt_config import get_extraction_prompt_name, get_formatting_prompt_name

def _get_prompt_field(prompt_obj, field: str):
    """Best-effort getter for Prompt objects or plain dicts."""
    if hasattr(prompt_obj, field):
        return getattr(prompt_obj, field)
    if isinstance(prompt_obj, dict) and field in prompt_obj:
        return prompt_obj.get(field)
    return None


def _get_system_prompt_from_messages(prompt_obj, task_type: str) -> str | None:
    """Try to reconstruct the system prompt by calling build_messages().

    We call build_messages with simple dummy arguments and return the
    content of the first `system` message, if available.
    """
    if not hasattr(prompt_obj, "build_messages"):
        return None

    build = getattr(prompt_obj, "build_messages")

    dummy_query = "Example housing query in Berlin."

    if task_type == "formatting":
        candidates = [
            {"query": dummy_query, "extracted_parameters": []},
            {"query": dummy_query, "extracted": []},
        ]
    else:  # extraction or other
        candidates = [
            {"query": dummy_query},
            {"query": dummy_query, "listing_type": "long_term"},
        ]

    for kwargs in candidates:
        try:
            messages = build(**kwargs)
        except TypeError:
            # Signature mismatch; try next candidate
            continue
        except Exception:
            # Any other runtime error; stop trying
            break

        if not isinstance(messages, (list, tuple)):
            continue

        for msg in messages:
            if isinstance(msg, dict) and msg.get("role") == "system":
                content = msg.get("content")
                if isinstance(content, str):
                    return content

    return None

st.set_page_config(
    page_title="About · NLP Query Engine", 
    page_icon="💡"
    )

st.title("💡 About the NLP Query Engine")

st.markdown(
    """
    This project converts **messy natural-language housing queries** into **structured JSON filters** that can be used to query a housing listings index (for example, an Elasticsearch index of Berlin listings).

    The goal is to bridge the gap between what a user *says* (“3-room flat in Kreuzberg with balcony, under 1500 euros”) and what the system *needs* (“`rooms >= 3`, `district = Kreuzberg`, `balcony = true`, `price_euro <= 1500`”).

    ### Pipeline overview

    1. **Extraction:** Qwen 2.5 (3B) identifies relevant parameters and their raw values directly from the user query.
    2. **Formatting:** Llama 3.2 (3B) turns those parameters into structured JSON filters that follow a strict schema.
    3. **Validation:** A Python schema validator checks types, operators, and ranges before the filters are sent to a search backend.
    """
)

st.header("Models")
st.markdown(
    """
    The query engine deliberately separates the LLM work into **two smaller, well-defined tasks**:

    - **Extraction step** – detect which parameters are mentioned in the query and keep their wording as close as possible to the user’s text.
    - **Formatting step** – convert those raw values into normalized, schema-compliant JSON filters.

    **Current model configuration** (loaded from `config/models.yaml`):

    - **Extraction model:** `qwen2.5:3b`  
    - **Formatting model:** `llama3.2:3b`  
    - **Temperature:** `0.1` for both models to keep the output stable and reproducible.

    | Step        | Model        | Example prompts                  |
    |------------|--------------|----------------------------------|
    | Extraction | qwen2.5:3b   | `extraction_v1_default`, …      |
    | Formatting | llama3.2:3b  | `formatting_v4_hybrid`, …       |

    These models were chosen because they:
    - follow instructions reliably even at small (3B) sizes,
    - are fast enough for interactive use on a developer machine,
    - are open-source and can be self-hosted.
    """
)

st.header("Parameter schema")
st.markdown(
    """
    The output JSON filters must conform to a **parameter schema** defined in `config/schema.py`.

    For each parameter (for example `rooms`, `price_euro`, or `near_park`) the schema specifies:

    - a **Python type** (`int`, `str`, `bool`, …),
    - a set of **allowed operators** (such as `=`, `>=`, `<=`, `in`),
    - an optional **description** that is used both in prompts and in documentation.

    The same schema is used in three places:

    1. For **prompt construction** – so the formatting prompt always knows the allowed parameters.
    2. For **post-processing validation** – to check types and operators.
    3. In this page – to generate the parameter overview table below.
    """
)
# toggle with parameters from schema
with st.expander("View parameter schema", expanded=False):
    param_rows = []
    for param, definition in PARAMETER_DEFINITIONS.items():
        # `definition` is expected to be a dict-like object, e.g.:
        # {"type": int, "operators": ["=", ">="], "description": "..."}
        dtype = definition.get("type")
        if isinstance(dtype, type):
            type_name = dtype.__name__
        else:
            type_name = str(dtype)

        operators = ", ".join(definition.get("operators", []))
        description = definition.get("description") or ""

        param_rows.append(
            {
                "Parameter": param,
                "Type": type_name,
                "Operators": operators,
                "Description": description,
            }
        )

    df_params = pd.DataFrame(param_rows)
    st.dataframe(df_params, use_container_width=True)

st.header("System prompts")
st.markdown(
    """
    The extraction and formatting prompts are defined as JSON files under:

    - `src/prompts/extraction/`
    - `src/prompts/formatting/`

    and are loaded through `src/prompts/prompt_loader.py`.

    Each prompt version contains:
    - metadata (name, description, task type),
    - a **system prompt** (high‑level instructions),
    - a **user template**,
    - and references to few‑shot example groups.
    """
)

# Load available prompt names
try:
    extraction_prompt_names = sorted(list_prompts("extraction"))
    formatting_prompt_names = sorted(list_prompts("formatting"))
except Exception:
    extraction_prompt_names, formatting_prompt_names = [], []

default_extraction = None
default_formatting = None
try:
    default_extraction = get_extraction_prompt_name()
except Exception:
    pass
try:
    default_formatting = get_formatting_prompt_name()
except Exception:
    pass

tab_extraction, tab_formatting = st.tabs(["Extraction prompts", "Formatting prompts"])

with tab_extraction:
    if not extraction_prompt_names:
        st.warning("No extraction prompts found. Check `src/prompts/extraction/`.")
    else:
        idx = 0
        if default_extraction and default_extraction in extraction_prompt_names:
            idx = extraction_prompt_names.index(default_extraction)

        selected = st.selectbox(
            "Select extraction prompt",
            extraction_prompt_names,
            index=idx,
            help="Prompt definitions loaded from src/prompts/extraction/*.json",
        )
        prompt_obj = get_prompt(task="extraction", name=selected)
        system_prompt = _get_prompt_field(prompt_obj, "system_prompt")
        if not system_prompt:
            system_prompt = _get_system_prompt_from_messages(prompt_obj, task_type="extraction")
        user_template = _get_prompt_field(prompt_obj, "user_template")
        description = _get_prompt_field(prompt_obj, "description")
        task_type = _get_prompt_field(prompt_obj, "task_type")

        if description:
            st.markdown(f"**Description:** {description}")
        if task_type:
            st.markdown(f"**Task type:** `{task_type}`")

        st.subheader("System prompt")
        with st.expander("View system prompt", expanded=False):
            st.code(system_prompt or "(No system prompt found)", language="markdown")

        if user_template:
            with st.expander("View user template", expanded=False):
                st.code(user_template, language="markdown")

with tab_formatting:
    if not formatting_prompt_names:
        st.warning("No formatting prompts found. Check `src/prompts/formatting/`.")
    else:
        idx = 0
        if default_formatting and default_formatting in formatting_prompt_names:
            idx = formatting_prompt_names.index(default_formatting)

        selected = st.selectbox(
            "Select formatting prompt",
            formatting_prompt_names,
            index=idx,
            help="Prompt definitions loaded from src/prompts/formatting/*.json",
        )
        prompt_obj = get_prompt(task="formatting", name=selected)
        system_prompt = _get_prompt_field(prompt_obj, "system_prompt")
        if not system_prompt:
            system_prompt = _get_system_prompt_from_messages(prompt_obj, task_type="formatting")
        user_template = _get_prompt_field(prompt_obj, "user_template")
        description = _get_prompt_field(prompt_obj, "description")
        task_type = _get_prompt_field(prompt_obj, "task_type")

        if description:
            st.markdown(f"**Description:** {description}")
        if task_type:
            st.markdown(f"**Task type:** `{task_type}`")

        st.subheader("System prompt")
        with st.expander("View system prompt", expanded=False):
            st.code(system_prompt or "(No system prompt found)", language="markdown")

        if user_template:
            with st.expander("View user template", expanded=False):
                st.code(user_template, language="markdown")

st.header("How to use this app")
st.markdown(
    """
    1. **Choose prompts** in the sidebar (extraction + formatting).  
    2. Either **type your own query** or click **“Random query”** to load an example from the extended test set.  
    3. Click **Run** to execute the pipeline.  
    4. Inspect:
       - the **Extraction** column to see which parameters were detected and how they were worded,
       - the **Formatting** column to see the final JSON filters,
       - the **Validation** section to check whether the filters pass the schema.
    """
)

st.header("Test sets")
st.markdown(
    """
    The playground uses JSON files under `data/test/`:

    - `extended_test_set.json` – a curated set of more complex, edge-case queries,
    - `test_set.json` – a smaller baseline test set.

    The **“Random query”** button in the sidebar draws from the extended test set when available, and falls back to the baseline set otherwise.  
    Each test case can include expected extraction and formatting outputs, which are used during offline evaluation in the notebooks.
    """
)

st.header("Evaluation")
st.markdown(
    """
    The pipeline is evaluated on an extended test set of ~100 diverse queries.
    Each query can have expected extraction and formatting outputs defined.

    The evaluation focuses on:

    - **Extraction F1:** How well the extracted parameters match the expected ones.
    - **Formatting F1:** How well the formatted JSON matches the expected structure and values.
    - **Schema validation rate:** The percentage of formatted outputs that pass schema validation.

    Detailed logs of mismatches and schema issues are generated for analysis and prompt iteration.
    """
)
