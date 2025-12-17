# Config

This folder contains all **configuration and schema definitions** used by the LLM-based Berlin housing query engine.

The goal of this layer is to clearly separate **what the system understands** (parameters, rules, models) from **how the system is implemented** (LLM calls, validation logic, notebooks).

## Overview

The `config/` folder currently contains three core files:

| File | Purpose |
|---|---|
| `models.yaml` | Defines which LLMs are used for each pipeline step and how they are configured |
| `schema.json` | Canonical, backend-agnostic parameter schema for housing search queries |
| `schema.py` | Python loader + normalizer that exposes the schema to extraction, formatting, and validation logic |

This portfolio version intentionally focuses on a **two-step LLM pipeline**:

1. **Extraction** – Natural language → `(parameter, raw_value)` pairs  

2. **Formatting** – Extracted pairs → structured, schema-validated JSON filters

Mapping these filters to SQL or Elasticsearch queries is considered a **future / production step** and is deliberately out of scope here.

## `models.yaml`

Defines the LLM setup for each pipeline stage.

Typical contents:

- Model name (e.g. `qwen2.5:3b`, `llama3.2:3b`)

- Temperature (kept low for deterministic behavior)

- Token limits

- Prompt version used for each step

Example (simplified):

```yaml
extraction:
  model: qwen2.5:3b
  temperature: 0.1
  max_tokens: 512
  prompt: extraction_v1_default

formatting:
  model: llama3.2:3b
  temperature: 0.1
  max_tokens: 700
  prompt: formatting_v4_hybrid
```

**Design choice:**

- A very low temperature is used to prioritize **consistency, rule-following, and reproducibility** over creativity.

## `schema.json`

The canonical **parameter schema** for the query engine.

This file defines:

- which parameters users can express (e.g. `price_euro`, `rooms`, `district`, `near_park`)

- the expected **data type** for each parameter

- allowed operators (e.g. `<`, `<=`, `>=`, `=`)

- parameter scope (`shared`, `long_term`, `short_term`)

- optional semantic hints for the LLM (examples, natural language cues)

Importantly, this schema is:

- **LLM-first**

- **backend-agnostic**

- **independent of SQL, Postgres, or Elasticsearch**

Example parameter:

```json
"rooms": {
  "type": "number",
  "allowed_operators": ["=", ">=", "<="],
  "scope": "long_term",
  "natural_language_hints": ["studio", "2BR", "bedrooms"],
  "example_values": [1, 2, 3, 4]
}
```

This schema acts as the **contract** between:

- the LLM (what it is allowed to produce)

- the validator (what is considered valid)

- future execution layers (SQL / Elasticsearch)

## `schema.py`

Python helper module that loads and normalizes `schema.json` for runtime use.

Responsibilities:

- Load the raw JSON schema

- Normalize operator definitions

- Expose:

  - `SCHEMA` – the LLM-facing parameter schema

  - `ALLOWED_PARAMETERS` – global set of valid parameters

  - `ALLOWED_OPERATORS` – global operator vocabulary

  - `get_allowed_operators_for_parameter()` – parameter-specific operator lookup

This module is used by:

- extraction prompts (to constrain allowed parameters)

- formatting prompts (to enforce valid operators)

- validation logic (to check schema compliance)

## Why this design

- Keeps configuration **explicit and inspectable**

- Makes the LLM pipeline easier to reason about and debug

- Allows validation to catch errors *before* any database query is executed

- Makes it straightforward to add a backend mapping layer later without changing the schema contract

In a production system, an additional mapping layer would translate validated JSON filters into SQL or Elasticsearch queries.

## Next steps (out of scope for this portfolio)

- Add backend-specific mappings (e.g. `elasticsearch.mapping.json`)

- Implement query builders for SQL / Elasticsearch

- Add numeric coercion or post-processing rules for edge cases

The current setup intentionally stops at **validated, structured filters**, which is the core focus of this project.