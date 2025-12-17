"""src/validation/schema_validator.py

Schema validator for formatted filter conditions.

This validates that:
- parameters exist in the schema (excluding internal-only fields)
- operators are globally allowed and (optionally) allowed per parameter
- values match the expected type and basic constraints

Supported input formats:
- Golden (preferred): list[dict] where each dict has: parameter, operator, value
- Legacy: dict[str, dict] keyed by arbitrary ids (kept for backwards compatibility)
"""

from __future__ import annotations

from typing import Any

from config.schema import SCHEMA, ALLOWED_OPERATORS, RAW_SCHEMA


def _allowed_parameters(schema: dict[str, Any]) -> list[str]:
    """Return all non-internal schema parameters (notebook behavior)."""
    return [
        name for name, meta in schema.items()
        if not meta.get("internal_only", False)
    ]


class SchemaValidator:
    """
    Validates JSON filter objects against the parameter schema.
    """
    
    def __init__(
        self,
        schema: dict[str, Any] | None = None,
        raw_schema: dict[str, Any] | None = None,
    ):
        """
        Initialize the schema validator.
        
        Args:
            schema: Parameter schema (uses global SCHEMA if not provided)
            raw_schema: Raw schema from schema.json (uses global RAW_SCHEMA if not provided)
                       Needed for allowed_values and distance_defaults validation
        """
        self.schema = schema if schema is not None else SCHEMA
        self.raw_schema = raw_schema if raw_schema is not None else RAW_SCHEMA
        self.allowed_parameters = _allowed_parameters(self.schema)
        self.allowed_operators = ALLOWED_OPERATORS
    
    def validate(self, json_obj: dict | list) -> dict[str, Any]:
        """
        Validate a JSON filter object against the schema.
        
        Args:
            json_obj: JSON object with filters to validate
                      Supported formats:
                      - New (golden standard): [ {"parameter": ..., "operator": ..., "value": ...}, ... ]
                      - Legacy: {"1": {"parameter": ..., "operator": ..., "value": ...}, ...}
        
        Returns:
            Dictionary with:
                - schema_ok: bool indicating if validation passed
                - issues: list of issue descriptions
        """
        issues = []
        
        # Normalize to list-of-conditions
        conditions: list[dict[str, Any]] = []

        if isinstance(json_obj, list):
            # New golden format
            conditions = [c for c in json_obj if isinstance(c, dict)]
            if not conditions and len(json_obj) > 0:
                return {"schema_ok": False, "issues": ["Output list contains no condition objects"]}
        elif isinstance(json_obj, dict):
            # Legacy format: {"1": {...}, ...}
            for key, condition in json_obj.items():
                if isinstance(condition, dict):
                    # keep a stable key for diagnostics
                    cond = dict(condition)
                    cond.setdefault("_key", str(key))
                    conditions.append(cond)
                else:
                    issues.append(f"{key}: condition is not an object")
        else:
            return {"schema_ok": False, "issues": ["Output is not a JSON object or list"]}

        allowed_params = set(self.allowed_parameters)

        # Validate each condition
        for i, condition in enumerate(conditions):
            key = condition.get("_key", str(i))
            
            param = condition.get("parameter")
            op = condition.get("operator")
            value = condition.get("value", None)
            
            # Validate parameter
            if param not in allowed_params:
                issues.append(f"{key}: invalid parameter '{param}'")
                continue  # Skip further checks for this condition
            
            schema_info = self.schema[param]
            raw_schema_info = self.raw_schema.get(param, {})
            if not isinstance(schema_info, dict):
                issues.append(f"{key}: schema entry for '{param}' is invalid")
                continue
            expected_type = schema_info["type"]
            
            # Validate operator
            if op not in self.allowed_operators:
                issues.append(f"{key}: invalid operator '{op}' (global) for parameter '{param}'")
            else:
                # Check if operator is allowed for this parameter
                allowed_ops = schema_info.get("common_operators")
                if allowed_ops and op not in allowed_ops:
                    issues.append(
                        f"{key}: operator '{op}' not in allowed operators "
                        f"{allowed_ops} for '{param}'"
                    )
            
            # Validate value type and constraints
            if expected_type == "number":
                if not isinstance(value, (int, float)):
                    issues.append(
                        f"{key}: value '{value}' should be a number for '{param}'"
                    )
            
            elif expected_type == "string":
                if not isinstance(value, str):
                    issues.append(
                        f"{key}: value '{value}' should be a string for '{param}'"
                    )
            
            elif expected_type == "boolean":
                if not isinstance(value, bool):
                    issues.append(
                        f"{key}: value '{value}' should be a boolean for '{param}'"
                    )
            
            elif expected_type == "category":
                # Category must be a string
                if not isinstance(value, str):
                    issues.append(
                        f"{key}: value '{value}' should be a string for category parameter '{param}'"
                    )
                else:
                    # Check against allowed_values if specified in raw schema (case-insensitive)
                    allowed_values = raw_schema_info.get("allowed_values")
                    if allowed_values and value not in allowed_values:
                        # Try case-insensitive canonicalization
                        match = next(
                            (
                                v for v in allowed_values
                                if isinstance(v, str) and v.casefold() == value.casefold()
                            ),
                            None,
                        )
                        if match is not None:
                            # Normalize value to canonical schema casing
                            condition["value"] = match
                        else:
                            issues.append(
                                f"{key}: value '{value}' not in allowed values {allowed_values} "
                                f"for category parameter '{param}'"
                            )
            
            elif expected_type == "proximity":
                # Proximity can be either:
                # 1. A number (distance in km) with operator "<=" or "<"
                # 2. A boolean (true/false) with operator "="
                if isinstance(value, bool):
                    # Boolean proximity: must use "=" operator
                    if op != "=":
                        issues.append(
                            f"{key}: proximity parameter '{param}' with boolean value must use "
                            f"operator '=', got '{op}'"
                        )
                elif isinstance(value, (int, float)):
                    # Numeric proximity: should use distance operators
                    if op not in ["<=", "<"]:
                        issues.append(
                            f"{key}: proximity parameter '{param}' with numeric value should use "
                            f"operator '<=' or '<', got '{op}'"
                        )
                    # Check if value is reasonable (distance in km, typically 0.1 to 5.0)
                    if value < 0:
                        issues.append(
                            f"{key}: proximity distance '{value}' cannot be negative for '{param}'"
                        )
                    elif value > 10.0:  # 10km seems like a reasonable max
                        issues.append(
                            f"{key}: proximity distance '{value}' seems unusually large (>10km) "
                            f"for '{param}'"
                        )
                else:
                    issues.append(
                        f"{key}: value '{value}' should be a number (distance in km) or boolean "
                        f"for proximity parameter '{param}'"
                    )
            
            else:
                # Unknown type: treat as a validation issue to surface schema/config mismatches.
                issues.append(f"{key}: unknown parameter type '{expected_type}' for '{param}'")
        
        return {
            "schema_ok": len(issues) == 0,
            "issues": issues
        }
    
    def validate_batch(self, json_objects: list[dict | list]) -> list[dict[str, Any]]:
        """
        Validate multiple JSON objects.
        
        Args:
            json_objects: List of JSON filter objects
        
        Returns:
            List of validation results
        """
        return [self.validate(obj) for obj in json_objects]
    
    def get_parameter_info(self, parameter: str) -> dict[str, Any] | None:
        """
        Get schema information for a specific parameter.
        
        Args:
            parameter: Parameter name
        
        Returns:
            Schema information dictionary or None if not found
        """
        return self.schema.get(parameter)
    
    def list_parameters(self) -> list[str]:
        """
        List all allowed parameters.
        
        Returns:
            List of parameter names
        """
        return sorted(self.allowed_parameters)
    
    def list_operators(self) -> list[str]:
        """
        List all allowed operators.
        
        Returns:
            List of operator symbols
        """
        return list(self.allowed_operators)
    
    def __repr__(self) -> str:
        return f"SchemaValidator(parameters={len(self.allowed_parameters)})"