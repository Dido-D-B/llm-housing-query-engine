# Processing

This folder contains the **core processing pipeline** for the NLP Query Engine.

The responsibility of this layer is to transform a raw natural‑language housing query into a **validated, structured JSON representation** that can later be used by downstream systems (e.g. search, ranking, or analytics).

⚠️ **Important scope note**  

This portfolio version intentionally stops after **extraction + formatting**. Mapping to database fields or Elasticsearch queries has been removed by design.

## Pipeline Overview

```
User Query (text)
   ↓
QueryProcessor
   ↓
Parameter Extraction (LLM)
   ↓
JSON Formatting (LLM)
   ↓
Structured Filters (JSON)
```

Each step is implemented as a **small, testable module**.

## Files in This Folder

### `_0_query_processor.py`

**Pipeline orchestrator**

- Entry point for processing a single user query

- Calls the extraction and formatting steps in sequence

- Handles logging, errors, and intermediate outputs

This class is what most scripts and evaluations interact with.

### `_1_parameter_extractor.py`

**LLM‑based parameter extraction**

- Takes a raw text query

- Uses a configured extraction prompt + LLM

- Outputs a list of extracted parameters with raw user values

Example output:
```json
[
  {"parameter": "district", "raw_value": "Neukölln"},
  {"parameter": "price_euro", "raw_value": "under 1500 euros"}
]
```
### `_2_json_formatter.py`

**LLM‑based formatting step**

- Converts extracted parameters into normalized JSON conditions

- Applies operators, ranges, and numeric parsing

- Output format is schema‑aware and machine‑readable

Example output:
```json
[
  {"parameter": "price_euro", "operator": "<=", "value": 1500}
]
```
## Design Principles

- **Separation of concerns**: extraction and formatting are independent steps

- **Prompt‑driven logic**: behavior is controlled via prompt definitions

- **Schema‑aware output**: formatting aligns with `config/schema.py`

- **No silent fallbacks**: invalid outputs are surfaced early

## Why No Mapping Step?

In earlier iterations, this pipeline included a mapping layer that converted formatted parameters into database‑specific filters.

For this portfolio project, that step was **intentionally removed** to:

- keep the focus on LLM reasoning and structured output
- avoid coupling to a specific storage or search backend

## Related Modules

- `src/prompts/` — extraction & formatting prompt definitions

- `src/validation/` — schema validation and evaluation logic

- `config/schema.py` — parameter definitions and constraints

This folder represents the **core logic** of the NLP Query Engine.
