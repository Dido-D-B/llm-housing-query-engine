
# Utils

This folder contains **small, reusable helper utilities** that support the NLP Query Engine.

They are shared across processing, validation, evaluation, and scripts.

⚠️ **Scope note**

This portfolio version of the project focuses on **extraction + formatting only**. All mapping- or database-related utilities have been intentionally removed.

## Contents

### `logger.py`

**Central logging configuration**

- Configures consistent console and file logging

- Safe to call from multiple modules (idempotent setup)

- Avoids wiping external or notebook-defined log handlers

- Provides helper functions for section headers and separators

Used across nearly all layers of the project.

### `eval.py`

**Evaluation helpers**

- Computes precision, recall, and F1 scores

- Extracts parameter sets from extraction and formatting outputs

- Supports equivalence rules (e.g. `district` ≈ `neighborhood`)

These helpers are used in evaluation scripts and notebooks.

### `listing_type.py`

**Listing-type inference heuristic**

- Infers `short_term` vs `long_term` from free-text queries

- Uses keyword-based hints (fallback logic only)

- Intended for experiments and evaluation

This is a heuristic helper, not a classifier.

### `pretty.py`

**Pretty-print helpers for logs**

- Formats extraction results for readable logging

- Formats formatting results for readable logging

- Keeps INFO-level logs compact and human-friendly

No database or mapping rendering is included.

## Design Principles

- **No pipeline logic**: utils never orchestrate steps

- **No side effects**: helpers are safe to reuse

- **Clear scope**: each utility has a single, well-defined responsibility

- **Portfolio clarity**: dead or legacy helpers are removed

## What Is *Not* Here

- ❌ Mapping helpers

- ❌ Database or Elasticsearch adapters

- ❌ Business logic

Those concerns are intentionally excluded from this portfolio version.

The `utils/` folder exists to keep the rest of the codebase **clean, readable, and focused**.