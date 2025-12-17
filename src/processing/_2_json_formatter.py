"""src/processing/_2_json_formatter.py

JSONFormatter - Step 2 of the two-step LLM pipeline.

- Uses `prompt_loader` formatting prompts (`formatting_v4_hybrid` recommended).
- Converts extracted parameters into normalized JSON filter objects.

Note:
The portfolio version is a two-step pipeline (extraction -> formatting). A separate mapper step is intentionally not included.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from typing import Any, Dict, List, Optional, Set, Tuple

from src.models.llm_ollama_client import LLMClient, LLMClientError
from src.prompts.prompt_loader import get_prompt
from config.schema import ALLOWED_OPERATORS, SCHEMA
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




class JSONFormatter:

    def _dedupe_numeric_defaults(
        self,
        filters: List[Dict[str, Any]],
        *,
        query: str,
        extracted: List[Dict[str, str]],
    ) -> Tuple[List[Dict[str, Any]], List[str]]:
        """Drop numeric default filters when explicit numeric constraints exist.

        Notebook-style behavior:
        - If a parameter has at least one extracted raw_value that contains a number (explicit),
          AND at least one raw_value without a number (qualitative default trigger like "cheap"),
          then remove filters whose numeric value is NOT mentioned explicitly.

        This prevents cases like:
        - extracted: "affordable maximum 900" -> formatter outputs <=1000 and <=900
          We keep <=900 and drop <=1000.
        """
        warnings: List[str] = []

        def _numbers_in_text(text: str) -> List[float]:
            if not text:
                return []
            nums = re.findall(r"\d+(?:[\.,]\d+)?", text)
            out: List[float] = []
            for n in nums:
                try:
                    out.append(float(n.replace(",", ".")))
                except Exception:
                    continue
            return out

        # Build per-parameter evidence from extraction raw values
        explicit_nums: defaultdict[str, Set[float]] = defaultdict(set)
        has_qualitative: defaultdict[str, bool] = defaultdict(bool)

        for it in extracted:
            p = it.get("parameter")
            rv = it.get("raw_value") or ""
            if not p:
                continue
            nums = _numbers_in_text(rv)
            if nums:
                for x in nums:
                    # x is already a float from _numbers_in_text
                    explicit_nums[p].add(x)
            else:
                # No digits: likely a qualitative trigger (cheap/affordable/expensive/etc.)
                has_qualitative[p] = True

        # Decide which filters to keep
        kept: List[Dict[str, Any]] = []
        dropped = 0

        for f in filters:
            p = f.get("parameter")
            op = f.get("operator")
            v = f.get("value")

            if not p or self._get_parameter_type(p) != "number" or not isinstance(v, (int, float)):
                kept.append(f)
                continue

            # If we have explicit numbers AND qualitative triggers, drop default-ish numbers
            if explicit_nums.get(p) and has_qualitative.get(p, False):
                v_f = float(v)

                # Keep bounds that match explicit numbers (within tiny tolerance)
                matches_explicit = any(abs(v_f - x) < 1e-9 for x in explicit_nums[p])

                # If it doesn't match an explicit number, treat it as a default and drop it.
                if not matches_explicit:
                    dropped += 1
                    logger.debug(
                        "Dropping numeric default filter for '%s' (%s %s) because explicit numeric values exist: %s",
                        p,
                        op,
                        v,
                        sorted(explicit_nums[p]),
                    )
                    continue

            kept.append(f)

        if dropped:
            warnings.append(
                f"Dropped {dropped} numeric default filter(s) where explicit numbers were present."
            )

        return kept, warnings


    def __init__(
        self,
        llm_client: LLMClient,
        prompt_version: str = "formatting_v4_hybrid",
    ):
        """
        Initialize the JSON formatter.
        
        Args:
            llm_client: LLM client for making model calls
            prompt_version: Formatting prompt version from prompt_loader
        """
        self.llm_client = llm_client
        self.prompt_version = prompt_version
        # Build proximity defaults from schema
        self.proximity_defaults = self._build_proximity_defaults()
        logger.info(
            "Initialized JSONFormatter with model '%s', prompt_version='%s', loaded %s proximity defaults from schema",
            getattr(llm_client, "model", None),
            prompt_version,
            len(self.proximity_defaults),
        )
    
    def _build_proximity_defaults(self) -> Dict[str, float]:
        """
        Build proximity parameter defaults from schema.json.
        Converts meters to kilometers.
        
        Returns:
            Dictionary mapping proximity parameter names to default distances in km
        """
        defaults = {}
        
        for param, meta in SCHEMA.items():
            if meta.get("type") == "proximity":
                distance_defaults = meta.get("distance_defaults", {})
                default_meters = distance_defaults.get("default", 800)
                default_km = default_meters / 1000
                defaults[param] = default_km
                logger.debug(f"Proximity default for '{param}': {default_km} km ({default_meters}m)")
        
        return defaults
    
    def format(self, extraction_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert extraction result to structured JSON format with error handling.
        
        Args:
            extraction_result: Output from ParameterExtractor.extract()
        
        Returns:
            Dictionary containing:
                - query: original query
                - listing_type: listing type from extraction
                - raw_extraction: raw extraction text
                - parsed_extraction: parsed parameter list
                - json_string: model's JSON output
                - json_obj: parsed JSON object or None
                - parse_ok: whether JSON parsing succeeded
                - validation_errors: list of validation issues
                - error: error message if any
        """
        query = extraction_result.get("query", "")
        listing_type = extraction_result.get("listing_type")
        raw_text = extraction_result.get("raw_output", "")
        parsed_list: List[Dict[str, str]] = extraction_result.get("parsed", [])
        extraction_error = extraction_result.get("error")
        
        logger.info(f"Formatting extraction result for query: '{query[:100]}...'")
        
        # Check if extraction failed
        if extraction_error:
            logger.warning(f"Extraction had errors: {extraction_error}")
            return {
                "query": query,
                "listing_type": listing_type,
                "raw_extraction": raw_text,
                "parsed_extraction": parsed_list,
                "json_string": "",
                "json_obj": None,
                "parse_ok": False,
                "validation_errors": [],
                "error": f"Extraction failed: {extraction_error}"
            }
        
        # Check if there are no parameters to format
        if not parsed_list:
            logger.info("No parameters to format - returning empty result")
            return {
                "query": query,
                "listing_type": listing_type,
                "raw_extraction": raw_text,
                "parsed_extraction": parsed_list,
                "json_string": "[]",
                "json_obj": [],
                "parse_ok": True,
                "validation_errors": [],
                "error": None
            }
        
        try:
            # Build messages via prompt_loader (notebook behavior)
            prompt = get_prompt("formatting", self.prompt_version)
            messages = prompt.build_messages(
                query=query,
                listing_type=listing_type,
                extracted_parameters=parsed_list,
            )

            # Call LLM (prefer multi-message if supported)
            if hasattr(self.llm_client, "chat_messages"):
                json_string = self.llm_client.chat_messages(messages).strip()  # type: ignore[attr-defined]
            else:
                # Backward-compatible fallback: collapse into system+user
                system_prompt = "\n\n".join(
                    m.get("content", "") for m in messages if m.get("role") == "system"
                ).strip()
                user_content = "\n\n".join(
                    m.get("content", "") for m in messages if m.get("role") != "system"
                ).strip()
                json_string = self.llm_client.chat(system_prompt=system_prompt, user_content=user_content).strip()

            logger.debug(f"Received JSON string (length: {len(json_string)} chars)")

            # Parse JSON
            json_obj = None
            parse_ok = False
            validation_errors = []
            error = None

            try:
                parsed_list_json = self._extract_json_from_output(json_string)
                json_obj, validation_errors = self._apply_post_processing(
                    parsed_list_json,
                    parsed_list,
                    query=query,
                    listing_type=listing_type,
                    )
                parse_ok = True
                logger.info(
                    f"Successfully formatted {len(json_obj)} filters "
                    f"({len(validation_errors)} validation warnings)"
                )

            except ValueError as e:
                error = f"JSON parsing error: {str(e)}"
                logger.error(error)
                logger.debug(f"Failed JSON string: {json_string[:200]}...")

            except Exception as e:
                error = f"Post-processing error: {str(e)}"
                logger.error(error)

            return {
                "query": query,
                "listing_type": listing_type,
                "raw_extraction": raw_text,
                "parsed_extraction": parsed_list,
                "json_string": json_string,
                "json_obj": json_obj,
                "parse_ok": parse_ok,
                "validation_errors": validation_errors,
                "error": error
            }

        except LLMClientError as e:
            logger.error(f"LLM client error during formatting: {e}")
            return {
                "query": query,
                "listing_type": listing_type,
                "raw_extraction": raw_text,
                "parsed_extraction": parsed_list,
                "json_string": "",
                "json_obj": None,
                "parse_ok": False,
                "validation_errors": [],
                "error": f"LLM error: {str(e)}"
            }

        except Exception as e:
            logger.error(f"Unexpected error during formatting: {type(e).__name__}: {e}")
            return {
                "query": query,
                "listing_type": listing_type,
                "raw_extraction": raw_text,
                "parsed_extraction": parsed_list,
                "json_string": "",
                "json_obj": None,
                "parse_ok": False,
                "validation_errors": [],
                "error": f"Formatting error: {str(e)}"
            }
    
    # _build_user_prompt removed (no longer used)
    
    def _extract_json_from_output(self, output: str) -> List[Dict[str, Any]]:
        """
        Extract JSON array from LLM output string with error handling.
        
        Args:
            output: Raw LLM output
        
        Returns:
            Parsed JSON list
        
        Raises:
            ValueError: If no valid JSON array found
        """
        if not isinstance(output, str):
            raise ValueError(f"Expected string output, got {type(output)}")
        
        start = output.find('[')
        end = output.rfind(']')
        
        if start == -1 or end == -1 or end <= start:
            logger.error("No JSON array markers found in output")
            raise ValueError("No JSON array found in formatter output")
        
        json_str = output[start:end + 1]
        
        try:
            parsed = json.loads(json_str)
            if not isinstance(parsed, list):
                raise ValueError(f"Expected JSON array, got {type(parsed)}")
            return parsed
        except json.JSONDecodeError as e:
            logger.error(f"JSON decode error: {e}")
            logger.debug(f"Failed JSON: {json_str[:200]}...")
            raise ValueError(f"Invalid JSON: {e}")
    
    def _get_parameter_type(self, param: str) -> str:
        """
        Get parameter type from schema.
        
        Args:
            param: Parameter name
        
        Returns:
            Type string ("number", "boolean", "category", "proximity", etc.)
        """
        return SCHEMA.get(param, {}).get("type", "string")
    
    def _get_allowed_operators(self, param: str) -> List[str]:
        """
        Get allowed operators for a parameter from schema.
        
        Args:
            param: Parameter name
        
        Returns:
            List of allowed operators for this parameter
        """
        return SCHEMA.get(param, {}).get("allowed_operators", list(ALLOWED_OPERATORS))
    
    def _normalize_room_value(self, value: Any) -> Optional[int]:
        """
        Normalize room values from strings to integers per schema.
        Handles: "2-room", "3BR", "2 bedroom", "studio", "WG"
        
        Args:
            value: Room value (string or number)
        
        Returns:
            Normalized integer value or None if cannot normalize
        """
        if isinstance(value, int):
            return value
        
        if isinstance(value, str):
            value_lower = value.lower().strip()
            
            # Special case: studio = 1 room (per schema property_type: "Studio")
            if "studio" in value_lower:
                logger.debug(f"Normalized '{value}' to 1 (studio)")
                return 1
            
            # Special case: WG room = 1 room (per schema property_type: "WG")
            if value_lower == "wg" or "wg" in value_lower:
                logger.debug(f"Normalized '{value}' to 1 (WG)")
                return 1
            
            # Extract first number from string
            match = re.search(r'(\d+)', value)
            if match:
                room_num = int(match.group(1))
                logger.debug(f"Normalized room string '{value}' to {room_num}")
                return room_num
        
        logger.warning(f"Could not normalize room value: {value}")
        return None


    def _normalize_operator(self, raw_value: str, current_op: str, param: str) -> str:
        """Normalize operator based on raw value context and schema constraints."""
        raw_lower = (raw_value or "").lower()

        allowed_ops = self._get_allowed_operators(param)
        mapped_op = current_op

        if "under" in raw_lower and "<" in allowed_ops:
            mapped_op = "<"
        elif ("at least" in raw_lower or "minimum" in raw_lower or "min " in raw_lower) and ">=" in allowed_ops:
            mapped_op = ">="
        elif ("more than" in raw_lower or "over " in raw_lower) and ">" in allowed_ops:
            mapped_op = ">"
        elif ("maximum" in raw_lower or "max " in raw_lower or raw_lower.strip() == "max") and "<=" in allowed_ops:
            mapped_op = "<="

        if mapped_op not in allowed_ops:
            fallback = "=" if "=" in allowed_ops else (allowed_ops[0] if allowed_ops else "=")
            logger.warning(
                f"Operator '{mapped_op}' not allowed for '{param}' (allowed: {allowed_ops}), using '{fallback}'"
            )
            return fallback

        if mapped_op != current_op:
            logger.debug(f"Corrected operator for '{param}' ('{raw_lower}'): {current_op} → {mapped_op}")

        return mapped_op

    def _fix_numeric_ranges(
        self,
        filters: List[Dict[str, Any]],
        *,
        query: str,
        extracted: List[Dict[str, str]],
    ) -> Tuple[List[Dict[str, Any]], List[str]]:
        """Fix and normalize numeric ranges across duplicate filters for the same parameter."""
        warnings: List[str] = []

        raw_lookup: Dict[str, List[str]] = defaultdict(list)
        for it in extracted:
            p = it.get("parameter")
            rv = it.get("raw_value")
            if p and isinstance(rv, str):
                raw_lookup[p].append(rv)

        q_lower = (query or "").lower()

        def _looks_like_range(text: str) -> bool:
            t = (text or "").lower()
            return bool(
                re.search(r"\bbetween\b", t)
                or re.search(r"\bfrom\b.*\bto\b", t)
                or re.search(r"\d+\s*[-–]\s*\d+", t)
            )

        idx_by_param: Dict[str, List[int]] = defaultdict(list)
        for i, f in enumerate(filters):
            p = f.get("parameter")
            if not p:
                continue
            if self._get_parameter_type(p) == "number":
                idx_by_param[p].append(i)

        new_filters = list(filters)

        def _as_int_if_possible(x: float) -> Any:
            return int(x) if float(x).is_integer() else x

        for param, indices in idx_by_param.items():
            if len(indices) < 2:
                continue

            items: List[Tuple[int, str, float]] = []
            for i in indices:
                op = new_filters[i].get("operator")
                val = new_filters[i].get("value")
                if isinstance(val, (int, float)) and isinstance(op, str):
                    items.append((i, op, float(val)))

            if len(items) < 2:
                continue

            raw_texts = " ".join(raw_lookup.get(param, []))
            is_range = _looks_like_range(q_lower) or _looks_like_range(raw_texts)

            mins = [(i, op, v) for (i, op, v) in items if op in {">=", ">"}]
            maxs = [(i, op, v) for (i, op, v) in items if op in {"<=", "<"}]

            # Case A: min+max exist, but may be inverted
            if mins and maxs:
                min_v = max(v for (_, _, v) in mins)
                max_v = min(v for (_, _, v) in maxs)

                if min_v > max_v:
                    warnings.append(
                        f"Range inversion detected for '{param}': min {min_v} > max {max_v}. Swapping bounds."
                    )
                    min_v, max_v = max_v, min_v

                keep_min_idx = mins[0][0]
                keep_max_idx = maxs[0][0]

                new_filters[keep_min_idx] = {"parameter": param, "operator": ">=", "value": _as_int_if_possible(min_v)}
                new_filters[keep_max_idx] = {"parameter": param, "operator": "<=", "value": _as_int_if_possible(max_v)}

                to_remove = [i for (i, _, _) in items if i not in {keep_min_idx, keep_max_idx}]
                for i in sorted(to_remove, reverse=True):
                    del new_filters[i]
                continue

            # Case B: only mins or only maxs
            vals = sorted(v for (_, _, v) in items)
            low, high = vals[0], vals[-1]

            if is_range and low != high:
                warnings.append(f"Range normalization for '{param}': enforcing >= {low} and <= {high}.")

                first_idx = items[0][0]
                second_idx = items[1][0]
                new_filters[first_idx] = {"parameter": param, "operator": ">=", "value": _as_int_if_possible(low)}
                new_filters[second_idx] = {"parameter": param, "operator": "<=", "value": _as_int_if_possible(high)}

                to_remove = [i for (i, _, _) in items[2:]]
                for i in sorted(to_remove, reverse=True):
                    del new_filters[i]
                continue

            # Not a range → collapse to strongest single constraint
            if mins:
                strongest = max(v for (_, _, v) in mins)
                keep_idx = mins[0][0]
                new_filters[keep_idx] = {"parameter": param, "operator": ">=", "value": _as_int_if_possible(strongest)}
                to_remove = [i for (i, _, _) in items if i != keep_idx]
                for i in sorted(to_remove, reverse=True):
                    del new_filters[i]
            elif maxs:
                strongest = min(v for (_, _, v) in maxs)
                keep_idx = maxs[0][0]
                new_filters[keep_idx] = {"parameter": param, "operator": "<=", "value": _as_int_if_possible(strongest)}
                to_remove = [i for (i, _, _) in items if i != keep_idx]
                for i in sorted(to_remove, reverse=True):
                    del new_filters[i]

        return new_filters, warnings

    def _fix_nights_filters(
        self,
        filters: List[Dict[str, Any]],
        *,
        query: str,
        extracted: List[Dict[str, str]],
        listing_type: Optional[str],
    ) -> Tuple[List[Dict[str, Any]], List[str]]:
        """Fix semantic parsing of nights constraints.

        Goals:
        - "5-7 nights" -> minimum_nights >= 5 AND maximum_nights <= 7
        - "up to/max X nights" -> maximum_nights <= X (not minimum_nights)
        - "at least/min X nights" -> minimum_nights >= X

        This is a post-processing guardrail that uses the raw query/extraction text.
        """
        warnings: List[str] = []
        q = (query or "").lower()

        # Collect relevant raw text evidence
        raw_text = []
        for it in extracted or []:
            p = it.get("parameter")
            rv = it.get("raw_value")
            if p in {"minimum_nights", "maximum_nights"} and isinstance(rv, str):
                raw_text.append(rv.lower())
        raw_joined = " ".join(raw_text)
        text = f"{q} {raw_joined}".strip()

        # Only apply if we are in a short-term context OR nights parameters appear
        if listing_type not in {"short_term", None} and ("night" not in text):
            return filters, warnings

        def _remove_param(fs: List[Dict[str, Any]], param: str) -> List[Dict[str, Any]]:
            return [f for f in fs if f.get("parameter") != param]

        # 1) Range pattern: 5-7 nights
        m_range = re.search(r"(\d+)\s*[-–]\s*(\d+)\s*(?:night|nights)\b", text)
        if m_range:
            a = int(m_range.group(1))
            b = int(m_range.group(2))
            lo, hi = (a, b) if a <= b else (b, a)

            out = _remove_param(filters, "minimum_nights")
            out = _remove_param(out, "maximum_nights")
            out.append({"parameter": "minimum_nights", "operator": ">=", "value": lo})
            out.append({"parameter": "maximum_nights", "operator": "<=", "value": hi})
            warnings.append(f"Nights range normalized: minimum_nights >= {lo}, maximum_nights <= {hi}.")
            return out, warnings

        # 2) Max-only nights: "up to 7 nights", "max 7 nights", "maximum 7 nights"
        m_max = re.search(r"(?:up to|max(?:imum)?|at most|no more than)\s*(\d+)\s*(?:night|nights)\b", text)
        if m_max:
            x = int(m_max.group(1))
            out = _remove_param(filters, "maximum_nights")
            # If we only have a max constraint, ensure we don't accidentally set minimum_nights >= x
            cleaned: List[Dict[str, Any]] = []
            for f in out:
                if f.get("parameter") == "minimum_nights" and f.get("operator") in {">=", ">"}:
                    v_any = f.get("value")
                    if isinstance(v_any, (int, float)) and float(v_any) >= x:
                        continue
                cleaned.append(f)
            out = cleaned
            out.append({"parameter": "maximum_nights", "operator": "<=", "value": x})
            warnings.append(f"Nights max normalized: maximum_nights <= {x}.")
            return out, warnings

        # 3) Min-only nights: "at least 2 nights", "min 2 nights", "minimum 2 nights"
        m_min = re.search(r"(?:at least|min(?:imum)?|no less than)\s*(\d+)\s*(?:night|nights)\b", text)
        if m_min:
            x = int(m_min.group(1))
            out = _remove_param(filters, "minimum_nights")
            out.append({"parameter": "minimum_nights", "operator": ">=", "value": x})
            warnings.append(f"Nights min normalized: minimum_nights >= {x}.")
            return out, warnings

        return filters, warnings
    
    def _apply_post_processing(
        self,
        parsed_list_json: List[Dict[str, Any]],
        extracted: List[Dict[str, str]],
        query: str,
        listing_type: Optional[str] = None,
    ) -> Tuple[List[Dict[str, Any]], List[str]]:
        """
        Apply post-processing rules to ensure schema compliance.
        Enhanced with schema-driven normalization and validation.
        
        Args:
            parsed_list_json: Parsed JSON from model
            extracted: Original extracted parameters
            listing_type: Optional listing type for additional validation
        
        Returns:
            Tuple of (final_dict, validation_errors)
            - final_dict: Schema-compliant formatted dictionary with string indices
            - validation_errors: List of validation warning messages
        """
        logger.debug("Applying schema-compliant post-processing rules")
        
        validation_errors = []
        
        try:
            # Create lookup for original raw values (preserving duplicates)
            raw_value_lookup: Dict[str, List[str]] = defaultdict(list)
            for item in extracted:
                p = item.get("parameter")
                rv = item.get("raw_value")
                if p and isinstance(rv, str):
                    raw_value_lookup[p].append(rv)

            # Rule 1: Normalize operators based on raw value context
            for item in parsed_list_json:
                param = item.get("parameter")
                op = item.get("operator")
                val = item.get("value")
                # Schema alignment: short-term property type key
                if listing_type == "short_term" and param == "property_type":
                    param = "st_property_type"
                    item["parameter"] = param
                if param and param in raw_value_lookup and raw_value_lookup[param]:
                    raw_val = raw_value_lookup[param][0]
                    original_op = item.get("operator", "=")
                    item["operator"] = self._normalize_operator(raw_val, original_op, param)

            # Keep q_lower for later guards (but DO NOT do query-wide operator flipping)
            q_lower = (query or "").lower()

            # Rule 2: Check for missing surface_m2 with "over 100" pattern
            present_params = {item.get("parameter") for item in parsed_list_json}
            if "surface_m2" not in present_params:
                for src in extracted:
                    if src.get("parameter") == "surface_m2":
                        raw = src.get("raw_value", "").lower()
                        if "over 100" in raw or "over100" in raw:
                            logger.debug("Adding missing surface_m2 filter from extraction")
                            parsed_list_json.append({
                                "parameter": "surface_m2",
                                "operator": ">",
                                "value": 100
                            })
                        break

            final: List[Dict[str, Any]] = []
            skipped = 0

            for item in parsed_list_json:
                param = item.get("parameter")
                op = item.get("operator")
                val = item.get("value")

                # Notebook behavior: drop filters with None / empty values entirely
                if val is None:
                    logger.debug(
                        "Dropping filter with None value: %s %s",
                        param,
                        op,
                    )
                    skipped += 1
                    continue

                if isinstance(val, str) and not val.strip():
                    logger.debug(
                        "Dropping filter with empty string value: %s %s",
                        param,
                        op,
                    )
                    skipped += 1
                    continue

                # Schema Validation 1: Must be in allowed parameters (notebook: exclude internal_only)
                if param not in _allowed_parameters_set():
                    msg = f"Skipping invalid parameter: '{param}' (not in schema)"
                    logger.warning(msg)
                    validation_errors.append(msg)
                    skipped += 1
                    continue

                # Schema Validation 2: Operator must be in ALLOWED_OPERATORS
                if op not in ALLOWED_OPERATORS:
                    msg = f"Invalid operator '{op}' for {param}, using '='"
                    logger.warning(msg)
                    validation_errors.append(msg)
                    op = "="

                # Schema Validation 3: Operator must be in parameter's allowed_operators
                param_allowed_ops = self._get_allowed_operators(param)
                if op not in param_allowed_ops:
                    fallback = "=" if "=" in param_allowed_ops else param_allowed_ops[0] if param_allowed_ops else "="
                    msg = f"Operator '{op}' not allowed for '{param}' (schema allows: {param_allowed_ops}), using '{fallback}'"
                    logger.warning(msg)
                    validation_errors.append(msg)
                    op = fallback

                # Schema Validation 4: Scope validation (if listing_type provided)
                if listing_type:
                    param_scope = SCHEMA.get(param, {}).get("scope", "shared")
                    if param_scope not in ["shared", listing_type]:
                        msg = f"Scope mismatch: '{param}' has scope={param_scope}, need {listing_type} or shared"
                        logger.warning(msg)
                        validation_errors.append(msg)
                        skipped += 1
                        continue

                # Type-specific normalization based on schema
                param_type = self._get_parameter_type(param)

                # NUMBER type: rooms, price_euro, surface_m2, floor, etc.
                if param_type == "number":
                    # Special handling for rooms
                    if param == "rooms":
                        normalized_val = self._normalize_room_value(val)
                        if normalized_val is not None:
                            val = normalized_val
                        else:
                            msg = f"Skipping room with non-normalizable value: {val}"
                            logger.warning(msg)
                            validation_errors.append(msg)
                            skipped += 1
                            continue
                    # General numeric normalization
                    elif isinstance(val, str):
                        match = re.search(r'(\d+)', val)
                        if match:
                            val = int(match.group(1))
                            logger.debug(f"Normalized numeric string for {param}: {item.get('value')} → {val}")
                        else:
                            msg = f"Skipping {param} with non-numeric value: {val}"
                            logger.warning(msg)
                            validation_errors.append(msg)
                            skipped += 1
                            continue

                    # Budget phrasing guardrail: "budget X" should behave like an upper bound (<= X)
                    # This is applied per-parameter using its extracted raw_value (stronger than query-wide heuristics)
                    if param in {"price_euro", "nightly_price"} and op == "=":
                        rv_text = " ".join(raw_value_lookup.get(param, [])).lower()
                        if "budget" in rv_text or "budget" in q_lower:
                            allowed = self._get_allowed_operators(param)
                            if "<=" in allowed:
                                op = "<="
                            elif "<" in allowed:
                                op = "<"

                    # Per-parameter operator direction guardrail (prevents semantic flips like "less than" -> ">=")
                    rv_text = " ".join(raw_value_lookup.get(param, [])).lower()

                    max_patterns = [
                        r"\bless than\b",
                        r"\bunder\b",
                        r"\bbelow\b",
                        r"\bup to\b",
                        r"\bmax(?:imum)?\b",
                        r"\bat most\b",
                        r"\bno more than\b",
                    ]
                    min_patterns = [
                        r"\bat least\b",
                        r"\bminimum\b",
                        r"\bmin\b",
                        r"\bmore than\b",
                        r"\bover\b",
                        r"\bno less than\b",
                    ]

                    def _has_any(patterns: List[str], text: str) -> bool:
                        return any(re.search(p, text) for p in patterns)

                    implies_max = _has_any(max_patterns, rv_text)
                    implies_min = _has_any(min_patterns, rv_text)

                    if implies_max and not implies_min:
                        if op == ">=":
                            op = "<="
                        elif op == ">":
                            op = "<"
                    elif implies_min and not implies_max:
                        if op == "<=":
                            op = ">="
                        elif op == "<":
                            op = ">"

                # BOOLEAN type: balcony, first_tenant
                elif param_type == "boolean":
                    if not isinstance(val, bool):
                        # Try to convert string to boolean
                        if isinstance(val, str):
                            val_lower = val.lower().strip()
                            # Positive patterns
                            if val_lower in ["true", "yes", "with", "1", "must have", "needs", "requires", "has", "have", "must", "need"]:
                                val = True
                            # Negative patterns
                            elif val_lower in ["false", "no", "without", "0", "doesn't have", "don't have", "does not have", "do not have", "lacks", "no need"]:
                                val = False
                            # Check for "with X" or "without X" patterns
                            elif "with " in val_lower or " has " in val_lower or " have " in val_lower:
                                val = True
                            elif "without " in val_lower or "no " in val_lower or "lacks " in val_lower:
                                val = False
                            else:
                                msg = f"Could not convert '{val}' to boolean for {param}, skipping"
                                logger.warning(msg)
                                validation_errors.append(msg)
                                skipped += 1
                                continue
                        # Handle boolean values passed as non-bool types
                        elif isinstance(val, (int, float)):
                            val = bool(val)
                        else:
                            msg = f"Expected boolean for {param}, got {type(val).__name__}: {val}"
                            logger.warning(msg)
                            validation_errors.append(msg)
                            skipped += 1
                            continue

                # PROXIMITY type: near_park, near_supermarket, etc.
                elif param_type == "proximity":
                    # Notebook behavior: proximity flags are boolean; mapper converts them to WITHIN distances.
                    if isinstance(val, bool):
                        pass
                    elif isinstance(val, (int, float)):
                        # Any numeric value is treated as requesting proximity.
                        val = True
                    elif isinstance(val, str):
                        v = val.strip().lower()
                        if v in {"false", "no", "0", "without"}:
                            val = False
                        else:
                            val = True
                    else:
                        val = True
                    op = "="

                # CATEGORY type: property_type, district, etc.
                elif param_type == "category":
                    # Ensure value is string
                    if not isinstance(val, str):
                        val = str(val)

                    # Check against allowed_values if present in schema
                    allowed_values = SCHEMA.get(param, {}).get("allowed_values", [])
                    if allowed_values and val not in allowed_values:
                        # Try case-insensitive match
                        matched = False
                        for allowed_val in allowed_values:
                            if val.lower() == allowed_val.lower():
                                val = allowed_val
                                matched = True
                                logger.debug(f"Normalized category value for {param}: '{item.get('value')}' → '{val}'")
                                break

                        if not matched:
                            msg = f"Value '{val}' not in allowed_values for {param} (allowed: {allowed_values})"
                            logger.warning(msg)
                            validation_errors.append(msg)
                            # Continue anyway - might be a valid custom value

                # Final filter entry
                final.append({
                    "parameter": param,
                    "operator": op,
                    "value": val,
                })

            # Split combined "park and pool" mentions into both flags
            def _has_pool_text(s: str) -> bool:
                s = (s or "").lower()
                return "pool" in s or "swimming pool" in s

            # Detect if near_park exists + its raw text mentions pool
            raw_near_park = ""
            for it in (extracted or []):
                if isinstance(it, dict) and it.get("parameter") == "near_park":
                    raw_near_park = str(it.get("raw_value") or "")
                    break

            has_near_park = any(isinstance(f, dict) and f.get("parameter") == "near_park" for f in final)
            has_near_pool = any(isinstance(f, dict) and f.get("parameter") == "near_pool" for f in final)

            # If near_park raw mentions pool, ensure near_pool=True (but keep near_park)
            if has_near_park and _has_pool_text(raw_near_park):
                if not has_near_pool:
                    final.append({"parameter": "near_pool", "operator": "=", "value": True})

            # ------------------------------------------------------------------
            # Fallback: Inject strong property type filter if none present
            # and the raw query contains an explicit type (non-generic)
            # and the raw query contains an explicit type (non-generic)
            key_prop_type = "st_property_type" if listing_type == "short_term" else "property_type"

            if not any(f.get("parameter") == key_prop_type for f in final):
                q_lower = (query or "").lower()
                strong_types = [
                    "studio",
                    "loft",
                    "wg room",
                    "wg",
                    "private room",
                    "entire apartment",
                    "entire place",
                    "holiday home",
                    "house",
                ]
                for st in strong_types:
                    if re.search(rf"\b{re.escape(st)}\b", q_lower):
                        logger.debug(f"Injecting fallback {key_prop_type} from query: '{st}'")
                        final.append({
                            "parameter": key_prop_type,
                            "operator": "=",
                            "value": st,
                        })
                        break

            # Nights semantic normalization (fixes range and max/min direction)
            final, nights_warnings = self._fix_nights_filters(
                final,
                query=query,
                extracted=extracted,
                listing_type=listing_type,
            )
            validation_errors.extend(nights_warnings)

            final, default_warnings = self._dedupe_numeric_defaults(
                final,
                query=query,
                extracted=extracted,
            )
            validation_errors.extend(default_warnings)

            # Range normalization across duplicate numeric filters (big correctness gain)
            final, range_warnings = self._fix_numeric_ranges(
                final,
                query=query,
                extracted=extracted,
            )
            validation_errors.extend(range_warnings)

            # If we removed filters, update the informational log
            if skipped > 0:
                logger.info(f"Post-processing: kept {len(final)} filters, skipped {skipped}")

            return final, validation_errors

        except Exception as e:
            logger.error(f"Error during post-processing: {e}")
            return [], [f"Post-processing error: {str(e)}"]

    def format_batch(self, extraction_results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Format multiple extraction results with error handling.
        
        Args:
            extraction_results: List of extraction outputs
        
        Returns:
            List of formatting results
        """
        logger.info(f"Starting batch formatting for {len(extraction_results)} results")
        
        results = []
        success_count = 0
        total_validation_errors = 0
        
        for i, extraction in enumerate(extraction_results, 1):
            logger.debug(f"Formatting result {i}/{len(extraction_results)}")
            result = self.format(extraction)
            results.append(result)
            
            if result.get("parse_ok"):
                success_count += 1
            
            total_validation_errors += len(result.get("validation_errors", []))
        
        logger.info(
            f"Batch formatting complete: {success_count}/{len(extraction_results)} successful, "
            f"{total_validation_errors} total validation warnings"
        )
        
        return results
    
    # update_prompt removed (no longer used)
    
    def get_config(self) -> Dict[str, Any]:
        """
        Get current formatter configuration including schema info.
        
        Returns:
            Dictionary with model, prompt, and schema info
        """
        return {
            "llm_config": {
                "model": getattr(self.llm_client, "model", None),
                "temperature": getattr(self.llm_client, "temperature", None),
            },
            "prompt_version": self.prompt_version,
            "schema_info": {
                "total_parameters": len(_allowed_parameters()),
                "proximity_parameters": len(self.proximity_defaults),
                "proximity_defaults": self.proximity_defaults
            }
        }
    
    def __repr__(self) -> str:
        return f"JSONFormatter(model='{self.llm_client.model}', prompt_version='{self.prompt_version}')"