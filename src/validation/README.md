# Validation

This folder contains **schema validation and evaluation logic** for the NLP Query Engine.

Its responsibility is to ensure that the structured JSON produced by the
**extraction + formatting pipeline** is:

- syntactically valid

- schema-compliant

- consistent across different prompt/model combinations

⚠️ **Scope note**

This portfolio version intentionally validates **only extraction and formatting outputs**. Mapping to database fields or query backends is out of scope and has been removed.

## Responsibilities

The validation layer focuses on three main tasks:

1. **Schema validation**  
   Ensure formatted JSON conditions match the allowed parameters, operators,
   and value types defined in the schema.

2. **Evaluation & metrics**  
   Measure extraction and formatting quality using precision, recall, and F1.

3. **Regression testing**  
   Run a fixed extended test set to detect prompt or model regressions.

## Files in This Folder

### `schema_validator.py`

**Schema validation**

- Validates formatted filter conditions against `config/schema.py`

- Checks:

  - allowed parameters

  - allowed operators

  - value types and basic constraints

- Supports both:

  - the current *golden* list-of-dicts format

  - a legacy dict-based format (kept for backward compatibility)

This module is intentionally deterministic and does **not** use LLMs.

### `extended_test_set.py`

**Evaluation on a fixed test set**

- Runs the full extraction + formatting pipeline on a curated test set

- Computes:

  - per-query precision / recall / F1

  - aggregate metrics across all queries

- Logs readable per-query outputs for inspection

The test set is loaded from:
```
data/test/extended_test_set.json
```

## Design Principles

- **Separation from processing**: validation never modifies outputs

- **Deterministic logic**: no heuristics or LLM calls

- **Early failure**: schema issues are surfaced explicitly

- **Portfolio clarity**: no backend- or database-specific assumptions

## What Is *Not* Here

- ❌ Mapping logic

- ❌ Database or Elasticsearch validation

- ❌ Business rules

Those concerns are intentionally excluded from this portfolio version.

The validation layer provides **confidence and measurability** for the NLP Query Engine, ensuring that structured outputs are correct, comparable, and reproducible.
