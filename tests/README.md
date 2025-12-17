# Tests

This folder contains **manual smoke / contract test scripts** for the LLM Two‑Step Query Engine.

These tests are **not part of the production pipeline** and are **not executed by `main.py`**. They are intended to be run manually to validate system behavior after changes to prompts, schema, or core pipeline code.

Because the system relies on live LLM calls (via Ollama), these tests intentionally avoid brittle, deterministic assertions and instead validate **contracts** and **system invariants**.

## Test Suite Overview

| **File** | **Purpose** |
|----------|-------------|
| `test_extractor.py` | Smoke tests for Step 1: parameter extraction (schema‑bounded output, no crashes) |
| `test_formatter.py` | Smoke tests for Step 2: JSON formatting & normalization (parseable output, schema compliance) |
| `test_integration.py` | End‑to‑end pipeline checks (extraction → formatting → validation) |

## Running the Tests

Run tests manually from the **repository root**:

```bash
python tests/test_extractor.py
python tests/test_formatter.py
python tests/test_integration.py
```

To run all tests sequentially:

```bash
python tests/test_extractor.py && \
python tests/test_formatter.py && \
python tests/test_integration.py
```

---

## Test Data

All tests rely on **held‑out evaluation data** located in:

- `data/test/test_set.json`

- `data/test/extended_test_set.json`

These datasets are **never** used for few‑shot training. Few‑shot prompt examples live separately in `data/train/`.

Maintaining strict separation between ° and testing data is intentional and required.

## Important Notes

- Tests call **live LLMs**, so outputs may vary slightly between runs

- Assertions focus on:

  - output shape and structure

  - JSON parseability

  - schema compliance

  - pipeline stability (no crashes)

- Exact value matching is intentionally avoided

These tests answer the question: *“Did I break the system?”*

not: *“Did the LLM produce exactly the same output?”*

## When to Run These Tests

Run the test scripts after:

- modifying extraction or formatting prompts

- changing the parameter schema

- refactoring pipeline code in `src/`

- updating model configuration (`config/models.yaml`)

They provide fast feedback that the system remains functional and schema‑aligned.