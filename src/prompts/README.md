# Prompt System Overview

This folder contains **all LLM prompt versions** used by the NLP Query Engine. Prompts are separated into two tasks:

- **extraction** → parse housing parameters from raw user text
- **formatting** → convert extracted parameters into normalized JSON

## How prompts are loaded

All prompts are discovered automatically by:

```
src/prompts/prompt_loader.py
```

At import time it:
- scans `extraction/` and `formatting/` for `*.json` files
- validates `task_type`
- loads metadata (`version`, `description`, etc.)
- attaches global **golden example**
- attaches optional few‑shot example groups
- provides public API:
  ```python
  get_prompt(task, name)
  list_prompts(task)
  ```

## How the project chooses prompt versions

Prompt *definitions* live in this folder, but the **selected default versions** are configured in:

```
config/models.yaml
```

The configuration is read and validated by:
```
src/prompts/prompt_config.py
```

This keeps experiments reproducible and avoids silent fallbacks.

## How to use a prompt

Example: extraction
```python
from src.prompts.prompt_loader import get_prompt
p = get_prompt("extraction", "extraction_v4_hybrid")
messages = p.build_messages(query="Looking for a studio in Neukölln under 1200€")
```

Example: formatting
```python
from src.prompts.prompt_loader import get_prompt
p = get_prompt("formatting", "formatting_v4_hybrid")
messages = p.build_messages(extracted=[...])
```

ℹ️ Internally, the pipeline usually passes **prompt names** (e.g. `extraction_v4_hybrid`) rather than raw strings. The full prompt object (including golden and few‑shot examples) is only constructed when calling `get_prompt(...).build_messages()`.

### Backward‑compatibility helpers

For historical reasons, `prompt_config.py` still exposes helper functions like
`get_extraction_prompt()` and `get_formatting_prompt()`.

These return the **prompt name**, not a raw system prompt string.
This prevents accidentally dropping few‑shot examples in newer pipeline versions.

## Recommended combination

For this portfolio version (extraction → formatting → validation), the recommended default pairing is:

- **Extraction:** `extraction_v4_hybrid`  
- **Formatting:** `formatting_v4_hybrid`

Why:
- combines clear rule-following with few-shot robustness
- handles ranges and operator phrasing reliably
- supports both long-term and short-term phrasing (st_* only when intent is explicit)

If you need a strict, compact baseline (useful for small models):
- **Extraction:** `extraction_v2_strict`
- **Formatting:** `formatting_v2_strict`

> Note: The actual defaults used by the pipeline are read from `config/models.yaml`.

## Adding a new prompt version

1. Duplicate an existing JSON file under `extraction/` or `formatting/`
2. Update metadata (name, version, description)
3. Write your new `system_prompt` + `user_template`
4. (Optional) Set `few_shot_group`
5. Save
6. Verify:
   ```python
   from src.prompts.prompt_loader import list_prompts
   list_prompts("extraction")
   ```

## Few‑Shot Examples

Few‑shot examples are stored separately under:
```
data/training/few_shot/extraction/*.json
data/training/few_shot/formatting/*.json
```

A prompt JSON can specify one or multiple groups:
```json
"few_shot_group": ["basic_v1", "edge_cases"]
```

They are appended **after** the global “golden example”.

`few_shot_group` can be a single group name (string) or multiple group names (list), depending on the prompt.