# tests/test_formatter.py
"""tests/test_formatter.py

Smoke/contract tests for the JSONFormatter (Step 2: formatting/normalization).

Notes:
- These tests call a live LLM (via Ollama), so outputs are probabilistic.
- We validate contracts (parseable JSON, schema compliance, no crashes)
  rather than exact values.
- Not executed by `main.py`; run manually.
"""

import sys
from pathlib import Path
import yaml
import logging

# Resolve project root and add it to sys.path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from models.llm_ollama_client import LLMClient
from src.processing._2_json_formatter import JSONFormatter
from src.validation.schema_validator import SchemaValidator
from src.utils.logger import setup_logger, get_logger

# Set up test logger
setup_logger(
    name="test_formatter",
    level=logging.INFO,
    log_to_file=True,
    log_dir=str(ROOT / "logs" / "tests"),
)

test_logger = get_logger("test_formatter")

def load_test_config():
    """Load model configuration for testing."""
    config_path = ROOT / "config" / "models.yaml"
    if config_path.exists():
        with open(config_path, "r") as f:
            config = yaml.safe_load(f)
            return config["formatting"]["model"], config["formatting"]["temperature"]
    # Fallback
    return "llama3.2:3b", 0.1

class TestJSONFormatter:
    """Test suite for JSONFormatter class."""
    
    @classmethod
    def setup_class(cls):
        """Set up test fixtures - runs once before all tests."""
        test_logger.info("="*80)
        test_logger.info("Setting up JSONFormatter test suite")
        test_logger.info("="*80)
        
        try:
            model, temperature = load_test_config()
            test_logger.info(f"Using model: {model} with temperature: {temperature}")
            
            cls.llm_client = LLMClient(model=model, temperature=temperature)
            cls.prompt_name = "formatting_v4_hybrid"
            cls.formatter = JSONFormatter(
                llm_client=cls.llm_client,
                prompt_version=cls.prompt_name,
            )
            cls.validator = SchemaValidator()
            test_logger.info("Test setup complete")
        except Exception as e:
            test_logger.error(f"Test setup failed: {e}")
            raise

    def _assert_format_contract(self, result: dict) -> None:
        """Validate formatter output contract."""
        assert isinstance(result, dict)
        assert "parse_ok" in result
        assert "json_obj" in result

        # If parse_ok is True, json_obj must be dict or list (depending on formatter version)
        if result.get("parse_ok") is True:
            assert result["json_obj"] is not None
            assert isinstance(result["json_obj"], (dict, list))

    def _assert_schema_ok_if_parse_ok(self, result: dict) -> None:
        """If parsing succeeded, schema validation should succeed."""
        if result.get("parse_ok") is True:
            validation = self.validator.validate(result["json_obj"])
            assert validation["schema_ok"] is True
    
    def test_simple_price_formatting(self):
        """Test formatting of simple price parameter."""
        test_logger.info("\n▶️  Running test_simple_price_formatting")
        
        extraction_result = {
            "query": "cheap apartment",
            "raw_output": "price_euro: cheap",
            "parsed": [
                {"parameter": "price_euro", "raw_value": "cheap"}
            ],
            "error": None
        }
        
        try:
            result = self.formatter.format(extraction_result)
            
            self._assert_format_contract(result)
            assert result.get("parse_ok") is True
            self._assert_schema_ok_if_parse_ok(result)
            
            test_logger.info("✅ test_simple_price_formatting passed")
            print("✅ test_simple_price_formatting passed")
        except AssertionError as e:
            test_logger.error(f"❌ test_simple_price_formatting failed: {e}")
            raise
        except Exception as e:
            test_logger.error(f"💥 test_simple_price_formatting error: {e}")
            raise
    
    def test_rooms_normalization(self):
        """Test that room descriptions are normalized to numbers."""
        test_logger.info("\n▶️  Running test_rooms_normalization")
        
        extraction_result = {
            "query": "studio apartment",
            "raw_output": "rooms: studio",
            "parsed": [
                {"parameter": "rooms", "raw_value": "studio"}
            ],
            "error": None
        }
        
        try:
            result = self.formatter.format(extraction_result)
            
            self._assert_format_contract(result)
            assert result.get("parse_ok") is True
            self._assert_schema_ok_if_parse_ok(result)
            
            test_logger.info("✅ test_rooms_normalization passed")
            print("✅ test_rooms_normalization passed")
        except AssertionError as e:
            test_logger.error(f"❌ test_rooms_normalization failed: {e}")
            raise
        except Exception as e:
            test_logger.error(f"💥 test_rooms_normalization error: {e}")
            raise
    
    def test_error_handling_extraction_failure(self):
        """Test formatter handles extraction errors gracefully."""
        test_logger.info("\n▶️  Running test_error_handling_extraction_failure")
        
        extraction_result = {
            "query": "test query",
            "raw_output": "",
            "parsed": [],
            "error": "Extraction failed"
        }
        
        try:
            result = self.formatter.format(extraction_result)
            
            assert isinstance(result, dict)
            assert "error" in result or "parse_ok" in result
            # If extraction failed, formatter should not crash; parse_ok may be False
            
            test_logger.info("Extraction error handled correctly")
            
            test_logger.info("✅ test_error_handling_extraction_failure passed")
            print("✅ test_error_handling_extraction_failure passed")
        except Exception as e:
            test_logger.error(f"💥 test_error_handling_extraction_failure error: {e}")
            raise
    
    def test_empty_extraction(self):
        """Test handling of empty extraction."""
        test_logger.info("\n▶️  Running test_empty_extraction")
        
        extraction_result = {
            "query": "hello",
            "raw_output": "none",
            "parsed": [],
            "error": None
        }
        
        try:
            result = self.formatter.format(extraction_result)
            
            self._assert_format_contract(result)
            assert result.get("parse_ok") is True
            assert result["json_obj"] in ([], {})
            
            test_logger.info("✅ test_empty_extraction passed")
            print("✅ test_empty_extraction passed")
        except Exception as e:
            test_logger.error(f"💥 test_empty_extraction error: {e}")
            raise
    
    def test_district_preservation(self):
        """Test that district names are preserved exactly."""
        test_logger.info("\n▶️  Running test_district_preservation")
        
        extraction_result = {
            "query": "apartment in Neukölln",
            "raw_output": "district: Neukölln",
            "parsed": [
                {"parameter": "district", "raw_value": "Neukölln"}
            ],
            "error": None
        }
        
        try:
            result = self.formatter.format(extraction_result)
            
            if result.get("error"):
                test_logger.error(f"Formatting error: {result['error']}")
            
            self._assert_format_contract(result)
            assert result.get("parse_ok") is True
            self._assert_schema_ok_if_parse_ok(result)
            
            test_logger.info("✅ test_district_preservation passed")
            print("✅ test_district_preservation passed")
        except AssertionError as e:
            test_logger.error(f"❌ test_district_preservation failed: {e}")
            raise
        except Exception as e:
            test_logger.error(f"💥 test_district_preservation error: {e}")
            raise
    
    def test_schema_compliance(self):
        """Test that formatted output complies with schema."""
        test_logger.info("\n▶️  Running test_schema_compliance")
        
        extraction_result = {
            "query": "3BR with balcony under 2000",
            "raw_output": "rooms: 3BR\nbalcony: with balcony\nprice_euro: under 2000",
            "parsed": [
                {"parameter": "rooms", "raw_value": "3BR"},
                {"parameter": "balcony", "raw_value": "with balcony"},
                {"parameter": "price_euro", "raw_value": "under 2000"}
            ],
            "error": None
        }
        
        try:
            result = self.formatter.format(extraction_result)
            
            if result.get("error"):
                test_logger.warning(f"Formatting error: {result['error']}")
            
            self._assert_format_contract(result)
            assert result.get("parse_ok") is True

            validation = self.validator.validate(result["json_obj"])
            if not validation["schema_ok"]:
                test_logger.warning(f"Schema issues: {validation['issues']}")
                print(f"   Schema issues: {validation['issues']}")

            assert validation["schema_ok"] is True
            
            test_logger.info("✅ test_schema_compliance passed")
            print("✅ test_schema_compliance passed")
        except AssertionError as e:
            test_logger.error(f"❌ test_schema_compliance failed: {e}")
            raise
        except Exception as e:
            test_logger.error(f"💥 test_schema_compliance error: {e}")
            raise
    
    def test_batch_formatting(self):
        """Test batch formatting."""
        test_logger.info("\n▶️  Running test_batch_formatting")
        
        extractions = [
            {
                "query": "cheap apartment",
                "raw_output": "price_euro: cheap",
                "parsed": [{"parameter": "price_euro", "raw_value": "cheap"}],
                "error": None
            },
            {
                "query": "2 rooms",
                "raw_output": "rooms: 2 rooms",
                "parsed": [{"parameter": "rooms", "raw_value": "2 rooms"}],
                "error": None
            }
        ]
        
        try:
            results = self.formatter.format_batch(extractions)
            
            assert len(results) == len(extractions)
            for r in results:
                self._assert_format_contract(r)
            
            # Count successes
            successes = sum(1 for r in results if r.get("parse_ok"))
            test_logger.info(f"Batch formatting: {successes}/{len(extractions)} successful")
            
            test_logger.info("✅ test_batch_formatting passed")
            print("✅ test_batch_formatting passed")
        except Exception as e:
            test_logger.error(f"💥 test_batch_formatting error: {e}")
            raise

def run_tests():
    """Run all tests."""
    test_logger.info("="*80)
    test_logger.info("🧪 RUNNING JSON FORMATTER TESTS")
    test_logger.info("="*80)
    print("="*80)
    print("🧪 RUNNING JSON FORMATTER TESTS")
    print("="*80)
    
    test_suite = TestJSONFormatter()
    test_suite.setup_class()
    
    # Run all test methods
    test_methods = [
        method for method in dir(test_suite)
        if method.startswith('test_') and callable(getattr(test_suite, method))
    ]
    
    passed = 0
    failed = 0
    
    for method_name in test_methods:
        try:
            print(f"\n▶️  Running {method_name}...")
            getattr(test_suite, method_name)()
            passed += 1
        except AssertionError as e:
            test_logger.error(f"❌ {method_name} failed: {e}")
            print(f"❌ {method_name} failed: {e}")
            failed += 1
        except Exception as e:
            test_logger.error(f"💥 {method_name} error: {e}")
            print(f"💥 {method_name} error: {e}")
            failed += 1
    
    test_logger.info("\n" + "="*80)
    test_logger.info(f"📊 TEST RESULTS: {passed} passed, {failed} failed")
    test_logger.info("="*80)
    print("\n" + "="*80)
    print(f"📊 TEST RESULTS: {passed} passed, {failed} failed")
    print("="*80)
    
    return failed == 0


if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)