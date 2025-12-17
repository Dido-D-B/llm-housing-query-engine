# Data Directory

This folder contains all datasets used for training, validating, and testing the LLM-based query pipeline.

The structure is intentionally explicit and JSON-based, to make the data:

- easy to inspect and version-control

- consistent across training and evaluation

- reusable across notebooks, scripts, and future pipelines

## Folder Structure
```
data/
├── train/
│   ├── extraction/
│   ├── formatting/
│   └── metadata.json
│
├── test/
│   ├── test_set.json
│   └── extended_test_set.json
│
└── README.md
```

## train — Few-Shot Training Data

The `train` folder contains few-shot example groups used to guide the LLM during:

1.	Extraction (NL → structured parameters)
2.	Formatting / Normalization (parameters → schema-aligned JSON filters)

➡️ `train/extraction/`

Few-shot examples for the extraction step.

Each file contains:

- a group of user queries

- the expected extracted parameters

- raw natural-language values (no normalization yet)

Example files:

- basic_v1.json

- edge_cases.json

- example_heavy_v3.json

- strict_v2.json

These examples teach the model which parameters to extract, how to stay within the schema, and when not to hallucinate parameters.

➡️ `train/formatting/`

Few-shot examples for the formatting / normalization step.

These examples convert extracted parameters into:

- schema-valid operators

- numeric values

- booleans

- ranges (e.g. between, at least, under)

- canonical categorical values

Example files:

- basic_v1.json

- normalization.json

- operator_focused.json

Formatting examples must fully comply with config/schema.json.

`train/metadata.json`

Central index of all training groups.

This file:

- lists every extraction and formatting group

- describes their purpose and difficulty

- links prompt versions to example groups

It allows the pipeline to:

- dynamically load training data

- swap or combine example groups

- keep training configuration declarative

## test — Evaluation Data

The test folder contains held-out evaluation queries.

These queries are not used in few-shot prompting and exist solely to measure:

- extraction accuracy

- formatting correctness

- schema compliance

- operator and type consistency

`test/test_set.json`

A compact canonical test set covering:

- common Berlin rental queries

- studio, WG, and family cases

- price, surface, room, and proximity constraints

Used for:

- quick regression testing

- notebook demonstrations

- sanity checks after schema or prompt changes

`test/extended_test_set.json`

A larger, more challenging evaluation set, including:

- compound constraints

- proximity-heavy queries

- edge cases

- short-term rental scenarios

Used for:

- deeper validation

- error analysis

- comparing prompt or model variants

## Design Principles

- JSON only: No Python lists or hardcoded test cases. This keeps data portable and reviewable.

- Schema-first: All expected outputs must conform to config/schema.json. No hidden inference

- If a constraint appears in formatted output, it must be justified by extraction or explicit rules.

- Separation of concerns

  - train/ teaches the model

  - test/ evaluates the system

## Notes

This repository intentionally stops at structured query generation.

In a production system, the output of the formatting step would be passed to:

- SQL query builders, or

- Elasticsearch / OpenSearch filters

Those final retrieval steps are out of scope for this portfolio project, but documented elsewhere in the repository.