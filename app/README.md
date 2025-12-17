# NLP Query Engine – Streamlit App

This folder contains the **interactive demo UI** for the NLP Query Engine project.  

The Streamlit app allows users to:

- enter free‑text housing queries,

- run the extraction + formatting + validation pipeline,

- view intermediate model outputs,

- inspect schema validation results,

- generate test cases from the extended test set,

- explore available prompt versions and inspect their full system prompts.

## File structure

```
app/
│
├── Home.py                           # main UI logic + pipeline execution
├── pages/
│   ├── 1_About_the_Query_Engine.py   # documentation + schema + prompt viewer
│   └── ...                           # future pages can be added here
│
├── README.md                         # this file
```

## Running the app

From the repo root:

```bash
streamlit run app/Home.py
```

Expected sidebar controls include:

- extraction + formatting prompt selectors

- text input for user query

- random test query generator

- debug mode toggle

## What the app shows

For every query processed:

1. **Extraction step**

   - raw extracted key‑value strings

   - parsed parameter list

2. **Formatting step**

   - raw JSON string

   - parsed JSON object

3. **Validation step**

   - schema compliance checks

   - operator/type constraints

   - error summaries when invalid

4. **Debug section**

   - full trace of all intermediate values

## About prompts

Prompts are loaded dynamically from:

```
src/prompts/extraction/*.json
src/prompts/formatting/*.json
```

The *About* page allows:

- selecting prompt versions

- viewing prompt metadata

- expanding the full system prompt text

- viewing user templates

## Test sets

The UI supports optional loading of curated queries from:

```
data/test/test_set.json
data/test/extended_test_set.json
```

These allow evaluation of edge cases and reproducibility.