# src/models/llm_client.py
"""src/models/llm_client.py

LLM client for interacting with Ollama models.

This module encapsulates all Ollama API calls with:
- retry + error handling
- structured logging
- strict YAML configuration (config/models.yaml)

Design note on temperature:
This project optimizes for structured, schema-constrained outputs (extraction + JSON formatting).
A low temperature (e.g. 0.1) reduces randomness and improves consistency.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import ollama
import yaml

from src.utils.logger import get_logger

logger = get_logger(__name__)

# Path to configuration file
CONFIG_PATH = Path(__file__).parents[2] / "config" / "models.yaml"


class LLMClientError(Exception):
    """Custom exception for LLM client and configuration errors."""


def load_model_config() -> Dict[str, Any]:
    """Load model configuration from config/models.yaml.

    This repo is intentionally configuration-driven.

    Raises:
        LLMClientError: if the config file is missing or invalid.
    """

    if not CONFIG_PATH.exists():
        raise LLMClientError(
            f"Missing config file: {CONFIG_PATH}. Please create config/models.yaml."
        )

    try:
        with CONFIG_PATH.open("r", encoding="utf-8") as f:
            config = yaml.safe_load(f) or {}

        # Validate required structure
        for step in ("extraction", "formatting"):
            if step not in config:
                raise LLMClientError(f"Invalid config: missing top-level key '{step}'")
            if "model" not in config[step]:
                raise LLMClientError(f"Invalid config: '{step}.model' is required")
            if "temperature" not in config[step]:
                raise LLMClientError(
                    f"Invalid config: '{step}.temperature' is required"
                )

        logger.info("Successfully loaded configuration from %s", CONFIG_PATH)
        logger.info(
            "📦 Extraction model: %s (temp=%s)",
            config["extraction"]["model"],
            config["extraction"]["temperature"],
        )
        logger.info(
            "📦 Formatting model: %s (temp=%s)",
            config["formatting"]["model"],
            config["formatting"]["temperature"],
        )

        return config

    except yaml.YAMLError as e:
        raise LLMClientError(f"Failed to parse YAML config: {e}") from e


def get_step_settings(step: str) -> Dict[str, Any]:
    """Return the config dict for a given step.

    Supports optional keys like `prompt_name`.

    Example models.yaml:

    extraction:
      model: qwen2.5:3b
      temperature: 0.1
      prompt_name: extraction_v1_default

    formatting:
      model: llama3.2:3b
      temperature: 0.1
      prompt_name: formatting_v4_hybrid
    """

    if step not in {"extraction", "formatting"}:
        raise LLMClientError(f"Step must be 'extraction' or 'formatting', got '{step}'")

    config = load_model_config()
    return config[step]


class LLMClient:
    """Client for making calls to Ollama LLM models."""

    def __init__(self, model: str, temperature: float = 0.1):
        self.model = model
        self.temperature = temperature
        logger.info(
            "Initialized LLMClient with model='%s', temperature=%s", model, temperature
        )

    @classmethod
    def from_config(cls, step: str) -> "LLMClient":
        """Create LLMClient from YAML configuration."""

        step_config = get_step_settings(step)
        logger.info("Creating LLMClient for %s step from config", step)

        return cls(
            model=step_config["model"],
            temperature=step_config["temperature"],
        )

    def chat(
        self,
        system_prompt: str,
        user_content: str,
        temperature: Optional[float] = None,
        max_retries: int = 3,
    ) -> str:
        """Send a chat request with system+user messages."""

        temp = temperature if temperature is not None else self.temperature
        logger.debug("Calling model '%s' with temperature=%s", self.model, temp)

        for attempt in range(1, max_retries + 1):
            try:
                response = ollama.chat(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_content},
                    ],
                    options={"temperature": temp},
                )

                content = response["message"]["content"]
                logger.debug(
                    "Successfully received response from model (length: %s chars)",
                    len(content),
                )
                return content

            except ollama.ResponseError as e:
                logger.error(
                    "Ollama API error on attempt %s/%s: %s", attempt, max_retries, e
                )
                if attempt == max_retries:
                    raise LLMClientError(f"Failed after {max_retries} attempts: {e}") from e
                logger.warning("Retrying... (attempt %s/%s)", attempt + 1, max_retries)

            except KeyError as e:
                logger.error("Unexpected response format from Ollama: %s", e)
                raise LLMClientError(
                    f"Invalid response structure: missing key {e}"
                ) from e

            except Exception as e:
                logger.error(
                    "Unexpected error during LLM call: %s: %s", type(e).__name__, e
                )
                if attempt == max_retries:
                    raise LLMClientError(f"Unexpected error: {e}") from e
                logger.warning("Retrying... (attempt %s/%s)", attempt + 1, max_retries)

        raise LLMClientError("Failed to get response from model")

    def chat_messages(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_retries: int = 3,
    ) -> str:
        """Send a chat request using a full Ollama messages list (few-shot supported)."""

        temp = temperature if temperature is not None else self.temperature

        if not isinstance(messages, list) or not messages:
            raise LLMClientError("messages must be a non-empty list")

        logger.debug(
            "Calling model '%s' with temperature=%s using %s messages",
            self.model,
            temp,
            len(messages),
        )

        for attempt in range(1, max_retries + 1):
            try:
                response = ollama.chat(
                    model=self.model,
                    messages=messages,
                    options={"temperature": temp},
                )

                content = response["message"]["content"]
                logger.debug(
                    "Successfully received response from model (length: %s chars)",
                    len(content),
                )
                return content

            except ollama.ResponseError as e:
                logger.error(
                    "Ollama API error on attempt %s/%s: %s", attempt, max_retries, e
                )
                if attempt == max_retries:
                    raise LLMClientError(f"Failed after {max_retries} attempts: {e}") from e
                logger.warning("Retrying... (attempt %s/%s)", attempt + 1, max_retries)

            except KeyError as e:
                logger.error("Unexpected response format from Ollama: %s", e)
                raise LLMClientError(
                    f"Invalid response structure: missing key {e}"
                ) from e

            except Exception as e:
                logger.error(
                    "Unexpected error during LLM call: %s: %s", type(e).__name__, e
                )
                if attempt == max_retries:
                    raise LLMClientError(f"Unexpected error: {e}") from e
                logger.warning("Retrying... (attempt %s/%s)", attempt + 1, max_retries)

        raise LLMClientError("Failed to get response from model")

    def __repr__(self) -> str:
        return f"LLMClient(model='{self.model}', temperature={self.temperature})"


# --- main.py patch ---

# In main.py:

# A) Import get_step_settings
# Replace:
# from src.models.llm_client import LLMClient
# With:
# from src.models.llm_client import LLMClient, get_step_settings

# B) Change setup_pipeline signature defaults to None
# Replace:
# def setup_pipeline(
#     *,
#     extraction_prompt_name: str = "extraction_v1_default",
#     formatting_prompt_name: str = "formatting_v4_hybrid",
# ) -> QueryProcessor:
# With:
# def setup_pipeline(
#     *,
#     extraction_prompt_name: str | None = None,
#     formatting_prompt_name: str | None = None,
# ) -> QueryProcessor:

# C) Inside setup_pipeline, after creating clients, insert prompt defaults from config
# Find:
#     extraction_client = LLMClient.from_config("extraction")
#     formatting_client = LLMClient.from_config("formatting")
# Insert after:
#     # Prompt defaults can be configured in config/models.yaml (optional)
#     extraction_settings = get_step_settings("extraction")
#     formatting_settings = get_step_settings("formatting")
#
#     extraction_prompt_name = extraction_prompt_name or extraction_settings.get(
#         "prompt_name", "extraction_v1_default"
#     )
#     formatting_prompt_name = formatting_prompt_name or formatting_settings.get(
#         "prompt_name", "formatting_v4_hybrid"
#     )

# D) Remove hard-coded prompt args in main()
# Replace:
#     processor = setup_pipeline(
#         extraction_prompt_name="extraction_v1_default",
#         formatting_prompt_name="formatting_v4_hybrid",
#     )
# With:
#     processor = setup_pipeline()