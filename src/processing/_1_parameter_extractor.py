# src/processing/_1_parameter_extractor.py
"""
Parameter Extractor - Step 1 of the two-step pipeline.
Extracts housing parameters from natural language queries with schema validation.
Uses src.prompts.prompt_loader.get_prompt(...).build_messages(...) for prompt construction,
and parses extraction output as notebook-style `key: value` lines.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from src.models.llm_ollama_client import LLMClient, LLMClientError
from src.prompts.prompt_loader import get_prompt
from config.schema import SCHEMA
from src.utils.logger import get_logger

logger = get_logger(__name__)


def _allowed_parameters_set() -> set[str]:
    """All non-internal schema parameters (fast membership checks)."""
    return {
        name
        for name, meta in SCHEMA.items()
        if not meta.get("internal_only", False)
    }


def _allowed_parameters() -> List[str]:
    """All non-internal schema parameters (stable ordering)."""
    return sorted(_allowed_parameters_set())


class ParameterExtractor:
    """
    Handles extraction of parameters from user queries with schema validation.
    Ensures all extracted parameters comply with schema.json definitions.
    """
    
    def __init__(
        self,
        llm_client: LLMClient,
        prompt_version: str = "extraction_v1_default",
        listing_type: Optional[str] = None,
    ):
        """
        Initialize the parameter extractor.
        
        Args:
            llm_client: LLM client for making model calls
            prompt_version: Prompt version for extraction (used with prompt_loader)
            listing_type: Optional listing type filter ("long_term", "short_term", or None for both)
        """
        self.llm_client = llm_client
        self.prompt_version = prompt_version
        self.listing_type = listing_type
        
        # Validate listing_type against schema
        if listing_type and listing_type not in ["long_term", "short_term"]:
            logger.warning(f"Invalid listing_type '{listing_type}', using None")
            self.listing_type = None
        
        logger.info(
            "Initialized ParameterExtractor with model '%s', prompt_version='%s', listing_type=%s",
            getattr(llm_client, "model", None),
            prompt_version,
            listing_type or "auto-detect",
        )
    
    def extract(self, query: str, listing_type: Optional[str] = None) -> Dict[str, Any]:
        """
        Extract parameters from a single user query with schema validation.
        
        Args:
            query: Natural language housing query
            listing_type: Optional override for listing type (overrides instance setting)
        
        Returns:
            Dictionary containing:
                - query: original user query
                - listing_type: determined listing type (if any)
                - raw_output: raw text from extraction model
                - parsed: list of {parameter, raw_value} dicts (schema-validated)
                - skipped: list of skipped parameters with reasons
                - error: error message if extraction failed (None if successful)
        """
        if not query or not query.strip():
            logger.warning("Received empty query")
            return {
                "query": query,
                "listing_type": listing_type or self.listing_type,
                "raw_output": "",
                "parsed": [],
                "skipped": [],
                "error": "Empty query provided"
            }
        
        # Use provided listing_type or fall back to instance setting
        active_listing_type = listing_type or self.listing_type

        # Prompt scoping vs validation scoping
        prompt_listing_type = active_listing_type
        if active_listing_type == "short_term":
            prompt_listing_type = None

        logger.info(
            f"Extracting parameters from query: '{query[:100]}...' "
            f"(listing_type={active_listing_type or 'auto'}, prompt_scope={prompt_listing_type or 'none'})"
        )
        
        try:
            # Build prompt messages via prompt_loader (notebook behavior)
            prompt = get_prompt("extraction", self.prompt_version)
            messages = prompt.build_messages(query=query, listing_type=prompt_listing_type)

            # Call LLM (prefer multi-message if supported)
            if hasattr(self.llm_client, "chat_messages"):
                raw_output = self.llm_client.chat_messages(messages)  # type: ignore[attr-defined]
            else:
                # Backward-compatible fallback: collapse into system+user
                system_prompt = "\n\n".join(
                    m.get("content", "") for m in messages if m.get("role") == "system"
                ).strip()
                user_content = "\n\n".join(
                    m.get("content", "") for m in messages if m.get("role") != "system"
                ).strip()
                raw_output = self.llm_client.chat(system_prompt=system_prompt, user_content=user_content)

            # Clean and parse output with schema validation
            cleaned_output = raw_output.strip()

            # Notebook-aligned parsing first (key: value lines)
            parsed, skipped = self._parse_kv_lines(cleaned_output)

            # Apply scope validation (long_term vs short_term) on parsed/skipped
            parsed, scope_skipped = self._validate_parameters(parsed, active_listing_type, source="KV")
            skipped.extend(scope_skipped)

            # If nothing parsed, fall back to the more permissive legacy parser
            if not parsed and cleaned_output:
                legacy_parsed, legacy_skipped = self._parse_output(cleaned_output, active_listing_type)
                parsed = legacy_parsed
                skipped.extend(legacy_skipped)
            
            logger.info(
                f"Successfully extracted {len(parsed)} parameters "
                f"(skipped {len(skipped)} invalid/out-of-scope)"
            )

            logger.debug(f"Extracted parameters: {[p['parameter'] for p in parsed]}")
            if skipped:
                logger.debug(f"Skipped parameters: {[(s['parameter'], s['reason']) for s in skipped]}")

            # Tighten property_type extraction (only strong types)
            cleaned_parsed: List[Dict[str, str]] = []
            for param_dict in parsed:
                 param = param_dict.get("parameter")
                 raw_value = param_dict.get("raw_value", "").lower()

                 if param == "property_type":
                      # Only accept strong explicit property types
                      explicit_types = {
                           "studio",
                           "wg",
                           "wg room",
                           "private room",
                           "entire apartment",
                           "entire place",
                           "holiday home",
                           "house",
                      }

                      # Tokenize raw_value for words and hyphenated tokens
                      tokens = re.findall(r"\b[\w-]+\b", raw_value)

                      # If there’s no strong explicit type token, skip this one
                      if not any(t in explicit_types for t in tokens):
                           logger.debug(
                                f"Dropping weak property_type extraction (no explicit type) for raw_value: '{raw_value}'"
                           )
                           skipped.append({
                                "parameter": "property_type",
                                "raw_value": raw_value,
                                "reason": "weak property_type (non-explicit)",
                           })
                           continue

                 cleaned_parsed.append(param_dict)

            parsed = cleaned_parsed 
            
            return {
                "query": query,
                "listing_type": active_listing_type,
                "raw_output": cleaned_output,
                "parsed": parsed,
                "skipped": skipped,
                "error": None
            }
            
        except LLMClientError as e:
            logger.error(f"LLM client error during extraction: {e}")
            return {
                "query": query,
                "listing_type": active_listing_type,
                "raw_output": "",
                "parsed": [],
                "skipped": [],
                "error": f"LLM error: {str(e)}"
            }
            
        except Exception as e:
            logger.error(f"Unexpected error during extraction: {type(e).__name__}: {e}")
            return {
                "query": query,
                "listing_type": active_listing_type,
                "raw_output": "",
                "parsed": [],
                "skipped": [],
                "error": f"Extraction error: {str(e)}"
            }

    def _parse_kv_lines(self, raw_output: str) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
        """Parse notebook-style `key: value` lines.

        Returns (parsed, skipped) where skipped contains unknown/internal params.
        """
        if not raw_output or raw_output.strip().lower() in {"none", "no parameters", "no relevant parameters"}:
            return [], []

        parsed: List[Dict[str, str]] = []
        skipped: List[Dict[str, str]] = []

        for line in raw_output.splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            key = key.strip()
            value = value.strip()
            if not key:
                continue

            # Skip internal-only and unknown parameters
            if key not in SCHEMA:
                skipped.append({"parameter": key, "raw_value": value, "reason": "not in schema"})
                continue
            if SCHEMA.get(key, {}).get("internal_only", False):
                skipped.append({"parameter": key, "raw_value": value, "reason": "internal_only"})
                continue

            parsed.append({"parameter": key, "raw_value": value})

        return parsed, skipped
    
    def _strip_markdown_code_blocks(self, text: str) -> str:
        """
        Remove markdown code blocks (```json, ```, etc.) from output.
        
        Args:
            text: Raw output text
            
        Returns:
            Text with markdown code blocks removed
        """
        # Remove code blocks (```json ... ``` or ``` ... ```)
        text = re.sub(r'```(?:json)?\s*\n?', '', text)
        text = re.sub(r'```\s*$', '', text)
        return text.strip()
    
    def _try_parse_json_line(self, line: str) -> Optional[Dict[str, str]]:
        """
        Try to parse a line as JSON object with parameter/raw_value structure.
        
        Args:
            line: Single line that might be JSON
            
        Returns:
            Dict with 'parameter' and 'raw_value' if successful, None otherwise
        """
        line = line.strip()
        
        # Remove trailing commas
        if line.endswith(','):
            line = line[:-1].strip()
        
        # Try parsing as JSON object
        try:
            # Look for JSON object pattern
            if line.startswith('{') and line.endswith('}'):
                obj = json.loads(line)
                param = obj.get("parameter") or obj.get("param")
                raw_value = obj.get("raw_value") or obj.get("value")
                
                if param and raw_value is not None:
                    return {
                        "parameter": str(param).strip(),
                        "raw_value": str(raw_value).strip()
                    }
        except (json.JSONDecodeError, AttributeError, TypeError):
            pass
        
        return None
    
    def _try_parse_json_output(self, output: str) -> Optional[List[Dict[str, str]]]:
        """
        Try to parse entire output as JSON (array or single object).
        
        Args:
            output: Raw output text
            
        Returns:
            List of parameter dicts if successful, None otherwise
        """
        output = output.strip()
        
        # Try parsing as JSON array
        try:
            if output.startswith('[') and output.endswith(']'):
                data = json.loads(output)
                if isinstance(data, list):
                    result = []
                    for item in data:
                        if isinstance(item, dict):
                            param = item.get("parameter") or item.get("param")
                            raw_value = item.get("raw_value") or item.get("value")
                            if param and raw_value is not None:
                                result.append({
                                    "parameter": str(param).strip(),
                                    "raw_value": str(raw_value).strip()
                                })
                    if result:
                        logger.debug("Successfully parsed output as JSON array")
                        return result
        except (json.JSONDecodeError, AttributeError, TypeError):
            pass
        
        # Try parsing as single JSON object
        try:
            if output.startswith('{') and output.endswith('}'):
                obj = json.loads(output)
                param = obj.get("parameter") or obj.get("param")
                raw_value = obj.get("raw_value") or obj.get("value")
                if param and raw_value is not None:
                    logger.debug("Successfully parsed output as single JSON object")
                    return [{
                        "parameter": str(param).strip(),
                        "raw_value": str(raw_value).strip()
                    }]
        except (json.JSONDecodeError, AttributeError, TypeError):
            pass
        
        return None
    
    def _parse_output(
        self, 
        output: str, 
        listing_type: Optional[str] = None
    ) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
        """
        Parse extraction text into validated parameter list.
        Validates against schema.json for allowed parameters, internal_only, and scope.
        
        Handles multiple formats:
        - Line format: "rooms: 2 rooms"
        - JSON format: {"parameter": "rooms", "raw_value": "2 rooms"}
        - JSON array: [{"parameter": "rooms", "raw_value": "2 rooms"}, ...]
        - Markdown-wrapped: ```json ... ```
        
        Args:
            output: Raw text output from extraction model
            listing_type: Optional listing type for scope validation
        
        Returns:
            Tuple of (parsed_list, skipped_list)
            - parsed_list: Valid parameters [{parameter, raw_value}, ...]
            - skipped_list: Skipped parameters [{parameter, raw_value, reason}, ...]
        """
        try:
            # Step 1: Strip markdown code blocks
            cleaned_output = self._strip_markdown_code_blocks(output)
            
            # Step 2: Handle empty or "none" response
            if not cleaned_output or cleaned_output.lower().strip() in ["none", "no parameters", "no relevant parameters"]:
                logger.debug("Model returned 'none' - no parameters extracted")
                return [], []
            
            # Step 3: Try parsing as JSON first (entire output)
            json_parsed = self._try_parse_json_output(cleaned_output)
            if json_parsed:
                # Validate JSON-parsed parameters
                return self._validate_parameters(json_parsed, listing_type, source="JSON")
            
            # Step 4: Parse line-by-line (fallback to original method)
            lines = [l.strip() for l in cleaned_output.splitlines() if l.strip()]
            
            parsed: List[Dict[str, str]] = []
            skipped: List[Dict[str, str]] = []

            allowed = _allowed_parameters_set()
            
            for line_num, line in enumerate(lines, 1):
                param_dict = None
                
                # Try parsing as JSON line first
                json_line = self._try_parse_json_line(line)
                if json_line:
                    param_dict = json_line
                    logger.debug(f"Line {line_num}: Parsed as JSON: {line[:50]}...")
                elif ":" in line:
                    # Try standard line format: "parameter: value"
                    try:
                        param, value = line.split(":", 1)
                        param = param.strip()
                        value = value.strip()
                        
                        # Skip if param is empty or looks like a JSON key
                        if param.lower() in ["parameter", "param", "raw_value", "value"]:
                            # This might be part of JSON structure, try JSON parsing
                            json_line = self._try_parse_json_line(line)
                            if json_line:
                                param_dict = json_line
                            else:
                                logger.debug(f"Line {line_num}: Skipping line with JSON key name '{param}'")
                                continue
                        else:
                            param_dict = {
                                "parameter": param,
                                "raw_value": value
                            }
                    except ValueError:
                        logger.debug(f"Line {line_num}: Failed to split on colon: '{line[:50]}...'")
                        # Try JSON parsing as last resort
                        json_line = self._try_parse_json_line(line)
                        if json_line:
                            param_dict = json_line
                        else:
                            continue
                else:
                    # No colon, might be JSON without quotes or malformed
                    json_line = self._try_parse_json_line(line)
                    if json_line:
                        param_dict = json_line
                    else:
                        logger.debug(f"Line {line_num}: Skipping line (no colon, not JSON): '{line[:50]}...'")
                        continue
                
                # Validate the parsed parameter
                if param_dict:
                    param = param_dict["parameter"]
                    value = param_dict["raw_value"]
                    
                    # Schema Validation 1: Must be in allowed parameters
                    if param not in allowed:
                        reason = f"not in schema (allowed: {len(allowed)} params)"
                        logger.warning(f"Line {line_num}: Skipping invalid parameter '{param}' - {reason}")
                        skipped.append({
                            "parameter": param,
                            "raw_value": value,
                            "reason": reason
                        })
                        continue
                    
                    # Schema Validation 2: Skip internal_only parameters
                    if SCHEMA.get(param, {}).get("internal_only", False):
                        reason = "internal_only parameter (system-controlled)"
                        logger.debug(f"Line {line_num}: Skipping '{param}' - {reason}")
                        skipped.append({
                            "parameter": param,
                            "raw_value": value,
                            "reason": reason
                        })
                        continue
                    
                    # Schema Validation 3: Check scope compatibility
                    if listing_type:
                        param_scope = SCHEMA.get(param, {}).get("scope", "shared")
                        
                        # Parameter must be either "shared" or match the listing_type
                        if param_scope not in ["shared", listing_type]:
                            reason = f"scope mismatch (param={param_scope}, need {listing_type} or shared)"
                            logger.warning(f"Line {line_num}: Skipping '{param}' - {reason}")
                            skipped.append({
                                "parameter": param,
                                "raw_value": value,
                                "reason": reason
                            })
                            continue
                    
                    # All validations passed - add to parsed list
                    parsed.append({
                        "parameter": param,
                        "raw_value": value
                    })
            
            return parsed, skipped
            
        except Exception as e:
            logger.error(f"Error parsing extraction output: {e}")
            logger.debug(f"Raw output that failed: {output[:200]}...")
            return [], []
    
    def _validate_parameters(
        self,
        param_list: List[Dict[str, str]],
        listing_type: Optional[str] = None,
        source: str = "unknown"
    ) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
        """
        Validate a list of parameters against schema.
        
        Args:
            param_list: List of {parameter, raw_value} dicts
            listing_type: Optional listing type for scope validation
            source: Source of parameters (for logging)
        
        Returns:
            Tuple of (parsed_list, skipped_list)
        """
        parsed: List[Dict[str, str]] = []
        skipped: List[Dict[str, str]] = []
        allowed = _allowed_parameters_set()
        for param_dict in param_list:
            param = param_dict.get("parameter", "").strip()
            value = param_dict.get("raw_value", "").strip()
            
            if not param:
                continue
            
            # Schema Validation 1: Must be in allowed parameters
            if param not in allowed:
                reason = f"not in schema (allowed: {len(allowed)} params)"
                logger.warning(f"From {source}: Skipping invalid parameter '{param}' - {reason}")
                skipped.append({
                    "parameter": param,
                    "raw_value": value,
                    "reason": reason
                })
                continue
            
            # Schema Validation 2: Skip internal_only parameters
            if SCHEMA.get(param, {}).get("internal_only", False):
                reason = "internal_only parameter (system-controlled)"
                logger.debug(f"From {source}: Skipping '{param}' - {reason}")
                skipped.append({
                    "parameter": param,
                    "raw_value": value,
                    "reason": reason
                })
                continue
            
            # Schema Validation 3: Check scope compatibility
            if listing_type:
                param_scope = SCHEMA.get(param, {}).get("scope", "shared")
                
                # Parameter must be either "shared" or match the listing_type
                if param_scope not in ["shared", listing_type]:
                    reason = f"scope mismatch (param={param_scope}, need {listing_type} or shared)"
                    logger.warning(f"From {source}: Skipping '{param}' - {reason}")
                    skipped.append({
                        "parameter": param,
                        "raw_value": value,
                        "reason": reason
                    })
                    continue
            
            # All validations passed - add to parsed list
            parsed.append({
                "parameter": param,
                "raw_value": value
            })
        
        return parsed, skipped
    
    def extract_batch(
        self, 
        queries: List[str], 
        listing_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Extract parameters from multiple queries with schema validation.
        
        Args:
            queries: List of natural language queries
            listing_type: Optional listing type for all queries
        
        Returns:
            List of extraction results
        """
        logger.info(
            f"Starting batch extraction for {len(queries)} queries "
            f"(listing_type={listing_type or self.listing_type or 'auto'})"
        )
        
        results = []
        success_count = 0
        total_extracted = 0
        total_skipped = 0
        
        for i, query in enumerate(queries, 1):
            logger.debug(f"Processing query {i}/{len(queries)}")
            result = self.extract(query, listing_type)
            results.append(result)
            
            if result.get("error") is None:
                success_count += 1
                total_extracted += len(result.get("parsed", []))
                total_skipped += len(result.get("skipped", []))
        
        logger.info(
            f"Batch extraction complete: {success_count}/{len(queries)} successful, "
            f"{total_extracted} params extracted, {total_skipped} skipped"
        )
        
        return results
    
    def set_listing_type(self, listing_type: Optional[str]):
        """
        Set or change the default listing type filter.
        
        Args:
            listing_type: "long_term", "short_term", or None for auto-detect
        """
        if listing_type and listing_type not in ["long_term", "short_term"]:
            logger.warning(f"Invalid listing_type '{listing_type}', using None")
            listing_type = None
        
        old_type = self.listing_type
        self.listing_type = listing_type
        logger.info(f"Updated listing_type: {old_type} → {listing_type or 'auto-detect'}")
    
    def get_config(self) -> Dict[str, Any]:
        """
        Get current extractor configuration.
        
        Returns:
            Dictionary with model, prompt, and schema info
        """
        return {
            "llm_config": {
                "model": getattr(self.llm_client, "model", None),
                "temperature": getattr(self.llm_client, "temperature", None),
                },
            "prompt_version": self.prompt_version,
            "listing_type": self.listing_type,
            "schema_info": {
                "total_parameters": len(_allowed_parameters_set()),
                "long_term_only": len([
                    p for p, meta in SCHEMA.items()
                    if meta.get("scope") == "long_term" and not meta.get("internal_only", False)
                ]),
                "short_term_only": len([
                    p for p, meta in SCHEMA.items()
                    if meta.get("scope") == "short_term" and not meta.get("internal_only", False)
                ]),
                "shared": len([
                    p for p, meta in SCHEMA.items()
                    if meta.get("scope") == "shared" and not meta.get("internal_only", False)
                ]),
                "internal_only": len([
                    p for p, meta in SCHEMA.items() 
                    if meta.get("internal_only", False)
                ])
            }
        }
    
    def get_allowed_parameters(self, listing_type: Optional[str] = None) -> List[str]:
        """
        Get list of allowed parameters for a given listing type.
        
        Args:
            listing_type: "long_term", "short_term", or None for all
        
        Returns:
            List of parameter names allowed for this listing type
        """
        active_type = listing_type or self.listing_type
        
        if not active_type:
            return _allowed_parameters()
        
        # Return parameters matching scope
        allowed = []
        for param, meta in SCHEMA.items():
            if meta.get("internal_only", False):
                continue
            
            param_scope = meta.get("scope", "shared")
            if param_scope in ["shared", active_type]:
                allowed.append(param)
        
        return sorted(allowed)
    
    def __repr__(self) -> str:
        return (
            f"ParameterExtractor("
            f"model='{self.llm_client.model}', "
            f"prompt_version='{self.prompt_version}', "
            f"listing_type={self.listing_type or 'auto'})"
        )