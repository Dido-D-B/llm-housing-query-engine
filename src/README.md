# Source Code (`src/`)

This directory contains the **entire executable logic** of the NLP Query Engine.

The codebase is intentionally structured around **clear separation of concerns**, making the system easy to reason about, evaluate, and extend.

## Architectural Principles

The `src/` package follows a few core principles:

- **Single responsibility per module** – each folder owns one concern
- **LLM isolation** – LLMs are used only where necessary
- **Deterministic validation** – no LLM output is trusted blindly
- **Evaluation-first design** – every change can be measured against a golden test set

This ensures the system remains debuggable, testable, and production-ready.

## Folder Overview

### `models/`

**LLM clients and model abstractions**

- Handles interaction with language models (e.g. via Ollama)
- Loads model configuration from `config/models.yaml`
- Keeps model-specific logic out of pipeline code

Typical contents:
- `llm_client.py`

### `processing/`

**The core pipeline steps**

Each file represents one stage in the query interpretation pipeline:

1. **Parameter Extraction**  \
   Convert natural language into raw parameter mentions
2. **JSON Formatting**  \
   Normalize extracted values into schema-compliant JSON

The pipeline is orchestrated by `QueryProcessor`, which wires these steps together.

> ⚠️ Portfolio scope note  \
> This repository intentionally stops after **extraction + formatting**.

### `prompts/`

**Prompt definitions and prompt infrastructure**

- Extraction and formatting prompts stored as JSON
- Versioned prompt files (`v1`, `v2`, ...)
- Optional few-shot example groups

This structure enables:
- reproducible prompt experiments
- controlled A/B testing
- prompt benchmarking against the golden test set

### `validation/`
**Schema validation and evaluation logic**

This folder contains all logic related to correctness and quality control:

- Schema validation against allowed parameters
- Evaluation against the extended golden test set
- Precision / recall / F1 computation
- Equivalence-aware matching (e.g. district vs neighborhood)

Key files:
- `schema_validator.py`
- `extended_test_set.py`

### `utils/`

**Pure helper utilities (no business logic)**

Utility modules contain *stateless*, reusable helpers such as:

- evaluation metrics
- equivalence logic
- logging helpers
- pretty-printing for logs

These functions are intentionally kept free of side effects and domain coupling.

## How the Pieces Work Together

At runtime, the system flows as follows:

```
main.py
  ↓
QueryProcessor
  ↓
ParameterExtractor (LLM)
  ↓
JSONFormatter (LLM)
  ↓
SchemaValidator
```

Evaluation logic in `validation/` can run this pipeline end-to-end on a golden test set and report detailed extraction and formatting metrics.

## Evaluation Philosophy

The code in `src/` is designed to support **continuous evaluation**:

- Any prompt or model change can be measured
- Regressions are visible immediately
- Improvements are backed by metrics, not intuition

This makes the repository suitable for both research and production experimentation.

## Navigation Tips

If you are new to the codebase:

1. Start with `processing/_0_query_processor.py` to see the pipeline entry point
2. Explore `prompts/` to understand how LLM behavior is controlled
3. Look at `validation/extended_test_set.py` to see how outputs are evaluated