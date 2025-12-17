# NLP Query Engine 🤖

This repository contains an **evaluation-driven NLP query engine** designed to transform **natural-language housing search queries** into **structured, schema-validated parameters**.

The project focuses on **robust prompt engineering**, **schema-aware validation**, and **transparent evaluation** rather than end-user UI. It serves as a research and engineering foundation for LLM-powered search and recommendation systems.

## Project Goal

Enable reliable transformation of free-text housing queries such as:

> "2-room apartment in Neukölln near a park, max 1200 euros"

into **clean, machine-readable filter parameters** that can be used downstream in:
- search engines (e.g. Elasticsearch)
- database filtering
- recommendation systems
- analytics pipelines

The system is designed to be:
- **modular** (clear separation of responsibilities)
- **testable** (golden test sets + metrics)
- **model-agnostic** (swap LLMs easily)
- **schema-aligned** (strict parameter validation)

## High-Level Architecture

The pipeline follows a **layered, two-step LLM approach**:

```
User Query
   ↓
Parameter Extraction (LLM)
   ↓
JSON Formatting (LLM)
   ↓
Schema Validation
   ↓
Structured Parameters
```

Each step is isolated, testable, and replaceable. The portfolio version intentionally stops after schema validation.

## Core Concepts

### 1. Two-Step LLM Processing

Instead of asking a single model to "do everything", the system splits responsibility:

- **Extraction step**: identify *what* parameters are mentioned (free-form, recall-focused)
- **Formatting step**: normalize values into strict, schema-compatible JSON (precision-focused)

This improves controllability, debuggability, and evaluation.

### 2. Unified Parameter Schema

All extracted parameters must align with a predefined schema:

- allowed parameter names
- expected value types
- normalization rules

This ensures compatibility with downstream systems and prevents hallucinated fields.

### 3. Evaluation-First Development

The project is built around an **extended golden test set** of realistic housing queries.

For each query, the system evaluates:

- precision / recall / F1
- exact vs. equivalent matches
- invalid or missing parameters

Evaluation logic lives separately from the main pipeline to keep concerns clean.

The validated outputs are intentionally backend-agnostic and can be consumed by search, analytics, or recommendation systems.

## Prompt Engineering

The system relies on **versioned, task-specific prompts** that are explicitly designed around known LLM failure modes (hallucination, over-normalization, schema drift).

Two prompt categories are used:

- **Extraction prompts** – optimized for *recall*
  - Identify which parameters are mentioned in the query
  - Preserve the user’s original wording verbatim
  - Avoid premature normalization

- **Formatting prompts** – optimized for *precision*
  - Convert raw extracted values into schema-compliant JSON
  - Apply normalization rules (ranges, booleans, enums)
  - Enforce strict output structure

Each prompt is:
- versioned (`v1`, `v2`, …)
- stored as JSON
- evaluated independently against the golden test set

This enables controlled experimentation and reproducible prompt comparisons.

## Example

**QUERY 01/26 | lt=long_term**

> 🗣️ *"I'm looking for a place in Neukölln, close to a park, under 1500 euros"*

**Evaluation Result**
- ✅ Schema valid
- ✅ Extraction F1: **1.00** (3 / 3)
- ✅ Formatting F1: **1.00** (3 / 3)

➡️ EXTRACTED 

   - district: Neukölln
   - near_park: close to a park
   - price_euro: under 1500 euros

➡️ FORMATTED

   - district = Neukölln
   - near_park = True
   - price_euro < 1500

## Evaluation Summary

Results on the extended golden test set:

- **Pipeline success:** 26 / 26 queries
- **Schema valid:** 23 / 26 queries
- **Mean Extraction F1:** 0.948
- **Mean Formatting F1:** 0.966

Most common error patterns:

- Missing extraction parameters: `st_property_type`, `maximum_nights`, `rooms`
- Missing formatting parameters: `rooms`, `surface_m2`, `balcony`

## Repository Structure

```
layered-da-llm-query-engine/
├── main.py                     # Pipeline orchestration entry point
├── README.md                   # Project-level documentation (this file)
│
├── src/
│   ├── models/                 # LLM clients and model abstractions
│   ├── processing/             # Pipeline steps (extract → format)
│   ├── prompts/                # Prompt definitions + few-shot examples
│   ├── training/               # Few-shot examples and evaluation assets
│   ├── utils/                  # Pure helper utilities (metrics, logging, pretty-printing)
│   ├── validation/             # Schema validation and evaluation logic
│
├── data/
│   └── test_queries.py         # Golden evaluation queries and expected outputs
│
├── config/
│   └── models.yaml             # Model configuration (names, temperatures, roles)
│
├── logs/                       # Execution logs (auto-generated)
├── tests/                      #
└── research/                   # Notebooks and experiments
```

## Running the Project

1. Create and activate a virtual environment
2. Install dependencies
3. Ensure required LLMs are available (e.g. via Ollama)
4. Run:

```bash
python main.py
```


This will:
- run the extraction + formatting pipeline on the extended test set
- validate outputs against the schema
- log detailed per-query results
- output summary extraction and formatting metrics

## Streamlit App (Interactive Playground)

![alt text](query_engine_ui.png)

A lightweight UI is included under the `app/` directory. It allows you to experiment with the full pipeline in real-time:

- enter free‑text housing queries
- generate random examples from the extended test set
- view extraction + formatting + validation results side‑by‑side
- inspect prompt versions and full system prompts
- enable debug mode to see intermediate structures

### Run the app

From the repository root:

```bash
streamlit run app/Home.py
```

This UI is intentionally minimal and developer‑focused. It serves as an interactive evaluation and debugging surface—not a production frontend.

## Next Steps

Optional future extensions (not part of this portfolio scope) include:
- Elasticsearch integration
- prompt version benchmarking dashboards
- automated regression tests
- multilingual query support
- confidence scoring per parameter