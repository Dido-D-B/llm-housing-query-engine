# main.py
"""Main entry point for the NLP Query Engine.

This script:
- Loads extraction + formatting prompt versions from `config/models.yaml`
- Runs the pipeline on the extended test set
- Logs per-query outputs and aggregated metrics

The pipeline intentionally stops after **extraction + formatting + validation**.
"""

from __future__ import annotations

import logging
import warnings

from src.models.llm_ollama_client import LLMClient
from src.processing._0_query_processor import QueryProcessor
from src.processing._1_parameter_extractor import ParameterExtractor
from src.processing._2_json_formatter import JSONFormatter
from src.prompts.prompt_config import (
    get_extraction_prompt_name,
    get_formatting_prompt_name,
)
from src.utils.logger import get_logger, setup_logger
from src.validation.extended_test_set import evaluate_extended_test_set
from src.validation.schema_validator import SchemaValidator

warnings.filterwarnings("ignore")

# Logging
# Configure root logging 
setup_logger(
    name="nlp_query_engine",
    level=logging.INFO,
    log_to_file=True,
    log_dir="logs",
)

logger = get_logger(__name__)

# Reduce noisy third-party logs (keep our own modules visible)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("ollama").setLevel(logging.WARNING)


def setup_pipeline(*, extraction_prompt_name: str, formatting_prompt_name: str) -> QueryProcessor:
    """Create QueryProcessor configured to match notebook combo."""

    # LLM clients from YAML config (config/models.yaml)
    extraction_client = LLMClient.from_config("extraction")
    formatting_client = LLMClient.from_config("formatting")
    extractor = ParameterExtractor(extraction_client, extraction_prompt_name)
    formatter = JSONFormatter(formatting_client, formatting_prompt_name)
    processor = QueryProcessor(extractor=extractor, formatter=formatter)

    logger.info("Pipeline configured")
    logger.info("  Extraction: %s | model=%s | temp=%s", extraction_prompt_name, extraction_client.model, extraction_client.temperature)
    logger.info("  Formatting: %s | model=%s | temp=%s", formatting_prompt_name, formatting_client.model, formatting_client.temperature)

    return processor


def main() -> None:
    processor = setup_pipeline(
        extraction_prompt_name=get_extraction_prompt_name(),
        formatting_prompt_name=get_formatting_prompt_name(),
    )
    validator = SchemaValidator()
    evaluate_extended_test_set(processor, validator)

if __name__ == "__main__":
    main()