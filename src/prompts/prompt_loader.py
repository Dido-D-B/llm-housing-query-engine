# src/prompts/prompt_loader.py

"""
This module loads all extraction and formatting prompt definitions from
`src/prompts/extraction/` and `src/prompts/formatting/`. 

It validates the prompt metadata, attaches few‑shot example groups, and
provides a simple API (`get_prompt`, `list_prompts`) for the rest of the
LLM query engine.

Each prompt is stored as a JSON file with metadata, system instructions,
a user template, and a reference to a few‑shot example group.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Union
from config.schema import ALLOWED_PARAMETERS

# Global golden examples shared across all prompts of a given task
GOLDEN_EXTRACTION = {
    "query": "2-room apartment in Neukölln near a park, max 1200 euros",
    "expected_output": (
        "rooms: 2-room\n"
        "district: Neukölln\n"
        "near_park: near a park\n"
        "price_euro: max 1200 euros"
    ),
}

GOLDEN_FORMATTING = {
    "extracted": [
        {"parameter": "rooms", "raw_value": "2-room"},
        {"parameter": "district", "raw_value": "Neukölln"},
        {"parameter": "near_park", "raw_value": "near a park"},
        {"parameter": "price_euro", "raw_value": "max 1200 euros"},
    ],
    "expected_json": [
        {"parameter": "rooms", "operator": "=", "value": 2},
        {"parameter": "district", "operator": "=", "value": "Neukölln"},
        {"parameter": "near_park", "operator": "=", "value": True},
        {"parameter": "price_euro", "operator": "<=", "value": 1200},
    ],
}

# Types & paths
PromptTask = Literal["extraction", "formatting"]

PROMPTS_DIR = Path(__file__).resolve().parent
EXTRACTION_PROMPT_DIR = PROMPTS_DIR / "extraction"
FORMATTING_PROMPT_DIR = PROMPTS_DIR / "formatting"
PROJECT_ROOT = PROMPTS_DIR.parents[2]
FEWSHOT_BASE_DIR = PROJECT_ROOT / "data" / "training" / "few_shot"
EXTRACTION_FEWSHOT_DIR = FEWSHOT_BASE_DIR / "extraction"
FORMATTING_FEWSHOT_DIR = FEWSHOT_BASE_DIR / "formatting"

# Prompt class
class Prompt:
    """
    Container for a single prompt variant.

    It wraps:
    - metadata (name, version, description, example_queries, notes)
    - actual prompt text (system_prompt + user_template)
    - optional link to a few-shot example group (few_shot_group)

    `build_messages(...)` returns a list of {role, content} dicts 
    ready to send to a chat-style LLM.
    """

    def __init__(self, raw: Dict[str, Any]) -> None:
        self.raw = raw

        # metadata
        self.name: str = raw["name"]
        self.task_type: PromptTask = raw["task_type"]  # "extraction" or "formatting"
        self.version: str = raw.get("version", "v1")
        self.description: str = raw.get("description", "")
        self.example_queries: List[str] = raw.get("example_queries", [])
        self.notes: str = raw.get("notes", "")

        # actual prompt text
        self.system_prompt_template: str = raw["system_prompt"]
        self.user_template: str = raw["user_template"]

        # link to few-shot examples (can be a single group name or a list of group names)
        self.few_shot_group: Optional[Union[str, List[str]]] = raw.get("few_shot_group")

    def _load_few_shot_examples(self) -> List[Dict[str, Any]]:
        """Load few-shot examples for this prompt.

        `few_shot_group` can be:
        - None  -> no few-shot examples
        - a string (e.g. "basic_v1") -> load a single JSON file
        - a list of strings (e.g. ["example_heavy_v3", "edge_cases"]) ->
          load and concatenate multiple JSON files.
        """
        groups = self.few_shot_group

        if not groups:
            return []

        # Normalize to list of group names
        if isinstance(groups, str):
            groups = [groups]

        examples: List[Dict[str, Any]] = []

        # Pick base directory depending on task type
        base_dir = EXTRACTION_FEWSHOT_DIR if self.task_type == "extraction" else FORMATTING_FEWSHOT_DIR

        for group in groups:
            path = base_dir / f"{group}.json"
            if not path.exists():
                # Missing group file: skip silently (keeps previous behavior of returning [])
                continue

            data = json.loads(path.read_text(encoding="utf-8"))
            file_examples = data.get("examples", [])

            # Sanity check: task_type alignment, if present in the file
            task_type = data.get("task_type")
            if task_type is not None and task_type != self.task_type:
                continue

            examples.extend(file_examples)

        return examples

    def _golden_messages(self) -> List[Dict[str, str]]:
        """Return a shared golden example as a list of messages.

        This ensures all prompts of the same task_type see the same
        canonical behavior example, on top of any prompt-specific
        few-shot examples loaded from JSON.
        """
        msgs: List[Dict[str, str]] = []

        if self.task_type == "extraction":
            ge = GOLDEN_EXTRACTION
            msgs.append({"role": "user", "content": ge["query"]})
            msgs.append({"role": "assistant", "content": ge["expected_output"]})
        else:  # formatting
            ge = GOLDEN_FORMATTING
            user_content = self.user_template.format(
                extracted=json.dumps(ge["extracted"])
            )
            msgs.append({"role": "user", "content": user_content})
            msgs.append({"role": "assistant", "content": json.dumps(ge["expected_json"])})
        return msgs

    # Message builder
    def build_messages(
        self,
        *,
        query: str | None = None,
        extracted_parameters: list[dict] | None = None,
        listing_type: str | None = None,
    ) -> list[dict]:
        """
        Build chat messages for this prompt.

        - For task_type == "extraction":
            expects `query` (string), optional `listing_type`.
        - For task_type == "formatting":
            expects `extracted_parameters` (list[dict]), optional `listing_type`.
        """

        # ------------------------------------------------------------------
        # 1) Build system prompt with allowed-parameters list
        # ------------------------------------------------------------------

        allowed_params = sorted(ALLOWED_PARAMETERS)

        allowed_params_block = "\n".join(f"- {name}" for name in sorted(allowed_params))

        # IMPORTANT: use .replace instead of .format to avoid KeyError
        # from JSON braces like {"parameter": "..."} in the template.
        system_prompt = self.system_prompt_template.replace(
            "{allowed_parameters_list}", allowed_params_block
        )

        messages: list[dict] = [
            {"role": "system", "content": system_prompt}
        ]

        # Optional extra system hint for listing_type (keep if you like)
        if listing_type:
            messages.append(
                {
                    "role": "system",
                    "content": f"Listing type for this query: {listing_type}.",
                }
            )

        # ------------------------------------------------------------------
        # 2) Add global golden examples
        # ------------------------------------------------------------------
        messages.extend(self._golden_messages())

        # ------------------------------------------------------------------
        # 3) Add few-shot examples for this prompt
        # ------------------------------------------------------------------
        import json

        for ex in self._load_few_shot_examples():
            # user turn
            messages.append(
                {
                    "role": "user",
                    "content": ex["query"],
                }
            )

            # assistant turn
            if self.task_type == "extraction":
                answer_content = ex.get("expected_output")
                if answer_content is None:
                    answer_content = json.dumps(ex.get("extracted_parameters", []))
            else:  # formatting
                answer_content = json.dumps(ex.get("formatted_json", []))

            messages.append(
                {
                    "role": "assistant",
                    "content": answer_content,
                }
            )

        # ------------------------------------------------------------------
        # 4) Actual user message
        # ------------------------------------------------------------------
        if self.task_type == "extraction":
            if query is None:
                raise ValueError("Extraction prompt requires `query` argument.")
            user_content = self.user_template.format(query=query)

        else:  # formatting
            if extracted_parameters is None:
                raise ValueError(
                    "Formatting prompt requires `extracted_parameters` argument."
                )
            user_content = self.user_template.format(
                extracted=json.dumps(extracted_parameters, ensure_ascii=False)
            )

        messages.append({"role": "user", "content": user_content})
        return messages

# Internal registry loading
def _load_prompt_files(path: Path, task_type: PromptTask) -> Dict[str, Prompt]:
    """
    Load all *.json prompt files from the given directory and return
    a dict mapping prompt.name -> Prompt instance.
    """
    registry: Dict[str, Prompt] = {}

    if not path.exists():
        return registry

    for file in path.glob("*.json"):
        raw = json.loads(file.read_text(encoding="utf-8"))

        if raw.get("task_type") != task_type:
            raise ValueError(
                f"Prompt file {file} has task_type={raw.get('task_type')} "
                f"but is stored under {task_type}."
            )

        prompt = Prompt(raw)
        registry[prompt.name] = prompt

    return registry

EXTRACTION_PROMPTS: Dict[str, Prompt] = _load_prompt_files(
    EXTRACTION_PROMPT_DIR, "extraction"
)
FORMATTING_PROMPTS: Dict[str, Prompt] = _load_prompt_files(
    FORMATTING_PROMPT_DIR, "formatting"
)

# Public API
def get_prompt(task: PromptTask, name: str) -> Prompt:
    """
    Fetch a prompt by task type and name.

    Example:
        p = get_prompt("extraction", "extraction_v1_default")
        messages = p.build_messages(query="Looking for a flat...")

    Raises ValueError if the prompt name is unknown.
    """
    registry = EXTRACTION_PROMPTS if task == "extraction" else FORMATTING_PROMPTS

    try:
        return registry[name]
    except KeyError as exc:
        available = ", ".join(sorted(registry.keys())) or "<none>"
        raise ValueError(
            f"Unknown {task} prompt: {name}. Available: {available}"
        ) from exc

def list_prompts(task: PromptTask) -> List[str]:
    """
    Helper to list all prompt names for a given task.

    Example:
        list_prompts("extraction")
    """
    registry = EXTRACTION_PROMPTS if task == "extraction" else FORMATTING_PROMPTS
    return sorted(registry.keys())