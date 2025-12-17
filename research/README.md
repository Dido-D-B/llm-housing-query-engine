# `research/` – Exploratory Research & Experiments

This folder contains **exploratory notebooks and experiment outputs** used during the research and development of the LLM Two-Step Query Engine (Extraction → Formatting).

The contents of this directory document the **decision-making process** behind the final architecture, prompts, and evaluation strategy.

Nothing in this folder is required to *run* the system — it exists for **traceability, experimentation, and learning**.

## Purpose of This Folder

The `research/` directory is used to:

- explore model behavior
- test prompt variants
- validate design assumptions
- prototype pipeline ideas
- analyze evaluation results

It provides transparency into *why* certain architectural and prompt decisions were made.

## `notebooks/` – Research Notebooks

This subfolder contains Jupyter notebooks documenting the evolution of the system.

### Notebook Overview

| Notebook | Purpose |
|--------|--------|
| `1_llm_baseline_research.ipynb` | Baseline LLM behavior without schema constraints or multi-step prompting |
| `2_llm_two_step_pipeline.ipynb` | Core exploration of the two-step pipeline (parameter extraction → JSON formatting) |
| `3_system_prompt_version_exploration.ipynb` | Systematic comparison of extraction and formatting prompt versions |

### Notes on Research Scope

- These notebooks are exploratory and iterative by design
- Some code cells may be superseded by later notebooks
- Test/train separation is enforced in the *data* layer, not inside notebooks
- Evaluation results are always generated from held-out test sets

## `results/` – Experiment Outputs

This folder contains **saved outputs from experiments**, typically exported from notebooks for later analysis or comparison.

### Result Files

- `llm_baseline_results.csv` – Baseline single-step extraction results
- `llm_two_step_pipeline.csv` – End-to-end two-step pipeline results
- `extraction_prompt_version_results.csv` – Extraction prompt comparison metrics
- `formatting_prompt_version_results.csv` – Formatting prompt comparison metrics
- `wrong_extractions_all_prompts.csv` – Aggregated extraction failure cases
- `wrong_formatting_all_prompts.csv` – Aggregated formatting failure cases

These files support:
- prompt selection decisions
- error analysis
- regression tracking

## Relationship to the Main Pipeline

The research notebooks document *how* the final design decisions were reached.

- They do **not** define the production pipeline
- They do **not** contain reusable library code
- They may include duplicated logic for experimentation

The authoritative implementation lives in `src/`, and the canonical datasets live in `data/`.

## ⚠️ Important Notes

- Code in this folder is **not production-ready**
- Results reflect the state of the system *at the time of experimentation*
- Some notebooks may reference legacy experiments that were intentionally abandoned

The authoritative, maintained implementation lives in `src/`.

## How to Use This Folder

- Use notebooks to understand **why** the system looks the way it does
- Refer to results when iterating on prompts or evaluation logic
- Do not import research code into the main pipeline