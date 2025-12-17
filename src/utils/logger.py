"""src/utils/logger.py

Central logging helpers for the project.

Goals:
- Consistent console + optional file logging
- Idempotent setup (safe to call from many modules)
- Avoid wiping handlers that might be configured by the host environment

This module configures the *root* logger, then returns named loggers via
`get_logger()`.
"""

from __future__ import annotations

import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

_LOGGING_CONFIGURED: bool = False
_HANDLER_TAG_ATTR = "_nlp_engine_handler"

# -------------------------------------------------------------------
# Block Style Settings
# -------------------------------------------------------------------
BLOCK_WIDTH: int = 80
SEPARATOR_CHAR: str = "="


def _make_separator(char: str = SEPARATOR_CHAR, width: int = BLOCK_WIDTH) -> str:
    """Return a repeated separator line."""
    return char * width


def log_block_header(logger: logging.Logger, title: str) -> None:
    """
    Print a clear header block around a major section.

    Example:
        log_block_header(logger, "EVALUATION: EXTENDED_TEST_SET")
    """
    logger.info(_make_separator())
    logger.info(f"{title.center(BLOCK_WIDTH)}")
    logger.info(_make_separator())


def log_separator(logger: logging.Logger, char: str = "-") -> None:
    """Log a single separator line for minor section breaks."""
    logger.info(char * BLOCK_WIDTH)


def _remove_our_handlers(root: logging.Logger) -> None:
    """Remove handlers previously added by this module (and only those)."""
    to_remove = []
    for h in list(root.handlers):
        if getattr(h, _HANDLER_TAG_ATTR, False):
            to_remove.append(h)

    for h in to_remove:
        root.removeHandler(h)
        try:
            h.close()
        except Exception:
            # best-effort cleanup
            pass


def setup_logger(
    name: str = "housing_search",
    level: int = logging.INFO,
    log_to_file: bool = True,
    log_dir: str | Path = "logs",
    console: bool = True,
    force_reconfigure: bool = False,
) -> logging.Logger:
    """Configure root logging once and return a named logger."""

    global _LOGGING_CONFIGURED
    root = logging.getLogger()

    if _LOGGING_CONFIGURED and root.handlers and not force_reconfigure:
        return logging.getLogger(name)

    # Capture all; handlers decide what to emit.
    root.setLevel(logging.DEBUG)

    # Remove only handlers previously added by this module.
    _remove_our_handlers(root)

    # Simplified, consistent formatter
    console_formatter = logging.Formatter(
        "%(levelname)-8s | %(name)-30s | %(message)s"
    )

    file_formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)-30s | %(funcName)-20s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Console handler
    if console:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_handler.setFormatter(console_formatter)
        setattr(console_handler, _HANDLER_TAG_ATTR, True)
        root.addHandler(console_handler)

    # File handler
    if log_to_file:
        log_path = Path(log_dir)
        log_path.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_file = log_path / f"housing_search_{timestamp}.log"

        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(file_formatter)
        setattr(file_handler, _HANDLER_TAG_ATTR, True)
        root.addHandler(file_handler)

        # Log after handlers are attached so the message appears in both outputs.
        logging.getLogger(name).info(f"Logging to file: {log_file}")

    _LOGGING_CONFIGURED = True
    return logging.getLogger(name)


def get_logger(name: str, *, force_reconfigure: bool = False) -> logging.Logger:
    """Return a module logger and ensure root logging is configured."""
    global _LOGGING_CONFIGURED

    if not _LOGGING_CONFIGURED or not logging.getLogger().handlers:
        setup_logger(force_reconfigure=force_reconfigure)

    return logging.getLogger(name)