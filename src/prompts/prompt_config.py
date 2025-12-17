# src/prompts/prompt_config.py
"""
Configuration helper for prompt version selection.

This module reads prompt *names* (versions) from `config/models.yaml` and validates
that they exist in `src/prompts/prompt_loader.py`.

Note: actual prompt content and few-shot examples are loaded by `prompt_loader.py`.
This module should NOT return raw prompt strings; downstream code should either:
- pass the prompt name (e.g. "extraction_v1_default") into components, or
- request the full Prompt object via `get_*_prompt_object()`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal, Optional

import yaml

from src.prompts.prompt_loader import get_prompt, list_prompts
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Cache for config
_config_cache: Optional[dict[str, Any]] = None

# Keep this aligned with the PromptTask type used in prompt_loader.py
PromptTask = Literal["extraction", "formatting"]


def _repo_root() -> Path:
    """Return the repository root (directory containing the `config/` folder)."""
    return Path(__file__).parents[2]


def _models_config_path() -> Path:
    """Path to `config/models.yaml` (single source of truth for prompt selection)."""
    return _repo_root() / "config" / "models.yaml"


def load_config() -> dict[str, Any]:
    """Load configuration from `config/models.yaml`.

    This repo treats `config/models.yaml` as the single source of truth.
    If the file is missing or invalid, we raise an error rather than silently
    falling back to defaults (important for reproducibility).

    Returns:
        Parsed config dict.

    Raises:
        FileNotFoundError: if `config/models.yaml` is missing.
        ValueError: if YAML is empty or not a mapping.
        yaml.YAMLError: if YAML cannot be parsed.
    """
    global _config_cache

    if _config_cache is not None:
        return _config_cache

    config_path = _models_config_path()

    if not config_path.exists():
        msg = (
            f"Missing required config file: {config_path}. "
            "Create `config/models.yaml` (see repo README) to select prompt versions."
        )
        logger.error(msg)
        raise FileNotFoundError(msg)

    with open(config_path, "r") as f:
        config = yaml.safe_load(f)

    if not isinstance(config, dict):
        msg = f"Invalid config in {config_path}: expected a YAML mapping (dict), got {type(config).__name__}."
        logger.error(msg)
        raise ValueError(msg)

    _config_cache = config
    logger.info(f"Loaded configuration from {config_path}")
    return config


def _get_prompt_name(task_type: PromptTask) -> str:
    """Return the configured prompt name for a task and validate it exists."""
    config = load_config()

    task_cfg = config.get(task_type)
    if not isinstance(task_cfg, dict):
        msg = (
            f"Invalid config: '{task_type}' section must be a mapping with a 'prompt' key. "
            f"Got: {task_cfg!r}"
        )
        logger.error(msg)
        raise ValueError(msg)

    prompt_name = task_cfg.get("prompt")
    if not isinstance(prompt_name, str) or not prompt_name.strip():
        msg = f"Invalid config: '{task_type}.prompt' must be a non-empty string. Got: {prompt_name!r}"
        logger.error(msg)
        raise ValueError(msg)

    available = list_prompts(task_type)
    if prompt_name not in available:
        msg = (
            f"Configured {task_type} prompt '{prompt_name}' not found. "
            f"Available: {available}"
        )
        logger.error(msg)
        raise ValueError(msg)

    return prompt_name


def get_extraction_prompt_name() -> str:
    """
    Get the extraction prompt name from config.

    Returns:
        Prompt name (e.g., "extraction_v1_default")
    """
    return _get_prompt_name("extraction")


def get_formatting_prompt_name() -> str:
    """
    Get the formatting prompt name from config.

    Returns:
        Prompt name (e.g., "formatting_v4_hybrid")
    """
    return _get_prompt_name("formatting")


def get_extraction_prompt():
    """Backward-compatible helper (returns the prompt name, not a raw prompt string).

    Historically this returned a system prompt string, but the pipeline now uses
    full chat messages via `Prompt.build_messages()`. Returning a raw system string
    would silently drop few-shot examples.

    Returns:
        Prompt name (e.g. "extraction_v1_default")
    """
    prompt_name = get_extraction_prompt_name()
    logger.info(f"Using extraction prompt: {prompt_name}")
    return prompt_name


def get_formatting_prompt():
    """Backward-compatible helper (returns the prompt name, not a raw prompt string).

    Historically this returned a system prompt string, but the pipeline now uses
    full chat messages via `Prompt.build_messages()`. Returning a raw system string
    would silently drop few-shot examples.

    Returns:
        Prompt name (e.g. "formatting_v4_hybrid")
    """
    prompt_name = get_formatting_prompt_name()
    logger.info(f"Using formatting prompt: {prompt_name}")
    return prompt_name


def get_extraction_prompt_object():
    """
    Get the full extraction prompt object (not just the string).
    Use this if you need the full Prompt object with build_messages() (includes golden + few-shot examples).

    Returns:
        Prompt object
    """
    prompt_name = get_extraction_prompt_name()
    return get_prompt("extraction", prompt_name)


def get_formatting_prompt_object():
    """
    Get the full formatting prompt object (not just the string).
    Use this if you need the full Prompt object with build_messages() (includes golden + few-shot examples).

    Returns:
        Prompt object
    """
    prompt_name = get_formatting_prompt_name()
    return get_prompt("formatting", prompt_name)


def reset_config_cache():
    """
    Reset the config cache. Useful for testing or when config file changes.
    """
    global _config_cache
    _config_cache = None
    logger.debug("Config cache reset")
