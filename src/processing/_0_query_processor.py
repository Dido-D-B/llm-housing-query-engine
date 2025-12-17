# src/processing/_0_query_processor.py
"""
src/processing/_0_query_processor.py

QueryProcessor: high-level orchestrator for the two-step LLM pipeline.

Pipeline:
- Step 1: Parameter extraction (schema-bounded)
- Step 2: JSON formatting (normalization into schema-compliant filter JSON)

Notes:
- Listing type can be auto-inferred from the query when not provided.
- This portfolio version intentionally does **not** include a parameter-mapper step.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from src.processing._1_parameter_extractor import ParameterExtractor
from src.processing._2_json_formatter import JSONFormatter
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Listing type inference (aligned with notebook heuristic)
SHORT_TERM_HINTS = [
    "per night",
    "nightly",
    "nights",
    "airbnb",
    "vacation rental",
    "holiday stay",
    "ferienwohnung",
    "few nights",
    "weekend stay",
    "weekend trip",
]

LONG_TERM_HINTS = [
    "per month",
    "monthly",
    "monatlich",
    "kaltmiete",
    "warmmiete",
    "long-term",
    "yearly",
    "jahresmiete",
]


def infer_listing_type(query: str) -> str:
    """Infer listing type from the query.

    Defaults to long_term.
    """
    q = (query or "").lower()
    if any(h in q for h in SHORT_TERM_HINTS):
        return "short_term"
    if any(h in q for h in LONG_TERM_HINTS):
        return "long_term"
    return "long_term"

def normalize_filters(json_obj: Any) -> Dict[str, Dict[str, Any]]:
    """Normalize formatter output into the canonical filter JSON shape.

    Canonical shape (used by schema validation and downstream search backends):

    {
      "1": {"parameter": "district", "operator": "=", "value": "Mitte"},
      "2": {"parameter": "price_euro", "operator": "<=", "value": 1500}
    }

    Accepts:
      - dict with numeric-string keys (already canonical)
      - list[dict] of filter objects (legacy)
      - single dict filter object (legacy)

    Returns:
      - dict[str, dict]
    """

    if json_obj is None:
        return {}

    # Already canonical (dict of filters)
    if isinstance(json_obj, dict):
        # If it looks like a single filter dict, wrap it.
        if "parameter" in json_obj and "operator" in json_obj:
            return {"1": json_obj}

        # Otherwise assume it is a mapping of keys -> filter dicts
        out: Dict[str, Dict[str, Any]] = {}
        for k, v in json_obj.items():
            if isinstance(v, dict) and "parameter" in v and "operator" in v:
                out[str(k)] = v
        return out

    # Legacy list shape
    if isinstance(json_obj, list):
        out: Dict[str, Dict[str, Any]] = {}
        idx = 1
        for item in json_obj:
            if isinstance(item, dict) and "parameter" in item and "operator" in item:
                out[str(idx)] = item
                idx += 1
        return out

    return {}

class QueryProcessor:
    """
    High-level orchestration of extraction and JSON formatting.
    Provides a simple interface for processing housing queries with schema support.
    """
    
    def __init__(
        self,
        extractor: ParameterExtractor,
        formatter: JSONFormatter,
        listing_type: Optional[str] = None
    ):
        """
        Initialize the query processor.
        
        Args:
            extractor: ParameterExtractor instance
            formatter: JSONFormatter instance
            listing_type: Optional default listing type ("long_term", "short_term", or None)
        """
        self.extractor = extractor
        self.formatter = formatter
        self.listing_type = listing_type
        
        logger.info(
            f"Initialized QueryProcessor (listing_type={listing_type or 'auto-detect'})"
        )
    
    def process(
        self, 
        query: str,
        listing_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Process a single housing query through the complete pipeline with error handling.
        
        Args:
            query: Natural language housing query
            listing_type: Optional listing type override (overrides instance default)
        
        Returns:
            Dictionary containing:
                - query: original query
                - listing_type: active listing type used
                - extraction: output from parameter extraction
                - formatting: output from JSON formatting
                - final_json: final structured JSON object
                - success: whether the full pipeline succeeded
                - errors: list of error messages (empty if successful)
                - skipped_parameters: parameters filtered during extraction
                - validation_warnings: schema validation warnings from formatting
                - has_warnings: whether any parameters were skipped or validation warnings occurred
        """
        # Use provided listing_type or fall back to instance default or infer
        active_listing_type = listing_type or self.listing_type or infer_listing_type(query)
        
        logger.info(
            f"Processing query: '{query[:100]}...' "
            f"(listing_type={active_listing_type or 'auto'})"
        )
        
        errors = []
        
        try:
            # Step 1: Extract parameters with listing_type
            extraction_result = self.extractor.extract(query, active_listing_type)
            
            if extraction_result.get("error"):
                errors.append(f"Extraction: {extraction_result['error']}")
                logger.warning(f"Extraction failed: {extraction_result['error']}")
            
            # Step 2: Format to JSON (reads listing_type from extraction_result)
            formatting_result = self.formatter.format(extraction_result)
            
            if formatting_result.get("error"):
                errors.append(f"Formatting: {formatting_result['error']}")
                logger.warning(f"Formatting failed: {formatting_result['error']}")
            
            # Extract validation info
            skipped_params = extraction_result.get("skipped", [])
            validation_warnings = formatting_result.get("validation_errors", [])
            has_warnings = len(skipped_params) > 0 or len(validation_warnings) > 0
            # Normalize formatter output into canonical schema format (dict with numbered keys)
            json_obj_raw = formatting_result.get("json_obj")
            final_json = normalize_filters(json_obj_raw)
            formatting_result["json_obj"] = final_json

            success = formatting_result.get("parse_ok", False) and len(errors) == 0

            if success:
                filter_count = len(final_json)
                logger.info(
                    f"Successfully processed query: {filter_count} filters, "
                    f"{len(skipped_params)} skipped, {len(validation_warnings)} warnings"
                )
            else:
                logger.warning(f"Processing completed with errors: {errors}")

            return {
                "query": query,
                "listing_type": active_listing_type,
                "extraction": extraction_result,
                "formatting": formatting_result,
                "final_json": formatting_result.get("json_obj"),
                "success": success,
                "errors": errors,
                "skipped_parameters": skipped_params,
                "validation_warnings": validation_warnings,
                "has_warnings": has_warnings
            }

        except Exception as e:
            logger.error(f"Unexpected error in query processing: {type(e).__name__}: {e}")
            return {
                "query": query,
                "listing_type": active_listing_type,
                "extraction": {
                    "query": query,
                    "listing_type": active_listing_type,
                    "raw_output": "",
                    "parsed": [],
                    "skipped": [],
                    "error": str(e)
                },
                "formatting": {
                    "json_obj": {},
                    "parse_ok": False,
                    "validation_errors": [],
                    "error": str(e)
                },
                "final_json": {},
                "success": False,
                "errors": [f"Pipeline error: {str(e)}"],
                "skipped_parameters": [],
                "validation_warnings": [],
                "has_warnings": False
            }
    
    def process_batch(
        self, 
        queries: List[str],
        listing_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Process multiple queries in batch with error handling.
        
        Args:
            queries: List of natural language queries
            listing_type: Optional listing type for all queries
        
        Returns:
            List of processing results
        """
        active_listing_type = listing_type or self.listing_type
        
        logger.info(
            f"Starting batch processing of {len(queries)} queries "
            f"(listing_type={active_listing_type or 'auto'})"
        )
        
        results = []
        success_count = 0
        total_skipped = 0
        total_warnings = 0
        
        for i, query in enumerate(queries, 1):
            logger.debug(f"Processing query {i}/{len(queries)}")
            
            try:
                result = self.process(query, active_listing_type)
                results.append(result)
                
                if result.get("success"):
                    success_count += 1
                
                total_skipped += len(result.get("skipped_parameters", []))
                total_warnings += len(result.get("validation_warnings", []))
                    
            except Exception as e:
                logger.error(f"Failed to process query {i}: {e}")
                results.append({
                    "query": query,
                    "listing_type": active_listing_type,
                    "extraction": {
                        "query": query,
                        "listing_type": active_listing_type,
                        "raw_output": "",
                        "parsed": [],
                        "skipped": [],
                        "error": str(e)
                    },
                    "formatting": {
                        "json_obj": {},
                        "parse_ok": False,
                        "validation_errors": [],
                        "error": str(e)
                    },
                    "final_json": {},
                    "success": False,
                    "errors": [f"Processing error: {str(e)}"],
                    "skipped_parameters": [],
                    "validation_warnings": [],
                    "has_warnings": False
                })
        
        logger.info(
            f"Batch processing complete: {success_count}/{len(queries)} successful, "
            f"{total_skipped} params skipped, {total_warnings} validation warnings"
        )
        
        return results
    
    def extract_only(
        self, 
        query: str,
        listing_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Run only the extraction step (useful for debugging).
        
        Args:
            query: Natural language housing query
            listing_type: Optional listing type override
        
        Returns:
            Extraction result
        """
        active_listing_type = listing_type or self.listing_type
        
        logger.info(
            f"Running extraction only for: '{query[:100]}...' "
            f"(listing_type={active_listing_type or 'auto'})"
        )
        
        try:
            return self.extractor.extract(query, active_listing_type)
        except Exception as e:
            logger.error(f"Extract-only failed: {e}")
            return {
                "query": query,
                "listing_type": active_listing_type,
                "raw_output": "",
                "parsed": [],
                "skipped": [],
                "error": str(e)
            }
    
    def format_only(self, extraction_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Run only the formatting step (useful for debugging).
        
        Args:
            extraction_result: Output from parameter extraction
        
        Returns:
            Formatting result
        """
        query = extraction_result.get("query", "")
        logger.info(f"Running formatting only for: '{query[:100]}...'")
        
        try:
            return self.formatter.format(extraction_result)
        except Exception as e:
            logger.error(f"Format-only failed: {e}")
            return {
                "query": query,
                "json_obj": None,
                "parse_ok": False,
                "validation_errors": [],
                "error": str(e)
            }
    
    def set_listing_type(self, listing_type: Optional[str]):
        """
        Set or change the default listing type for the processor.
        Also updates the extractor's listing type if available.
        
        Args:
            listing_type: "long_term", "short_term", or None for auto-detect
        """
        old_type = self.listing_type
        self.listing_type = listing_type
        if hasattr(self.extractor, "set_listing_type"):
            self.extractor.set_listing_type(listing_type)
        
        logger.info(
            f"Updated processor listing_type: {old_type or 'auto'} → "
            f"{listing_type or 'auto'}"
        )
    
    def get_config(self) -> Dict[str, Any]:
        """
        Get configuration for all components.
        
        Returns:
            Dictionary with extractor, formatter configs, and processor settings
        """
        return {
            "processor": {
                "listing_type": self.listing_type
            },
            "extractor": self.extractor.get_config(),
            "formatter": self.formatter.get_config()
        }
    
    def __repr__(self) -> str:
        return (
            f"QueryProcessor(\n"
            f"  listing_type={self.listing_type or 'auto'},\n"
            f"  extractor={self.extractor},\n"
            f"  formatter={self.formatter}\n"
            f")"
        )