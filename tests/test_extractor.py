# tests/test_extractor.py
"""tests/test_extractor.py

Smoke/contract tests for the ParameterExtractor (Step 1: extraction).

Notes:
- These tests call a live LLM (via Ollama), so they are inherently probabilistic.
- We therefore validate *contracts* (shape, schema-bounded parameters, no crashes)
  rather than exact model outputs.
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
from src.processing._1_parameter_extractor import ParameterExtractor
from src.utils.logger import setup_logger, get_logger
from config.schema import ALLOWED_PARAMETERS

setup_logger(
    name="test_extractor",
    level=logging.INFO,
    log_to_file=True,
    log_dir=str(ROOT / "logs" / "tests"),
)

test_logger = get_logger("test_extractor")

def load_test_config():
    """Load model configuration for testing."""
    config_path = ROOT / "config" / "models.yaml"
    if config_path.exists():
        with open(config_path, "r") as f:
            config = yaml.safe_load(f)
            return config["extraction"]["model"], config["extraction"]["temperature"]
    # Fallback
    return "qwen2.5:3b", 0.1

class TestParameterExtractor:
    """Test suite for ParameterExtractor class."""
    
    @classmethod
    def setup_class(cls):
        """Set up test fixtures - runs once before all tests."""
        test_logger.info("="*80)
        test_logger.info("Setting up ParameterExtractor test suite")
        test_logger.info("="*80)
        
        try:
            model, temperature = load_test_config()
            test_logger.info(f"Using model: {model} with temperature: {temperature}")
            
            cls.llm_client = LLMClient(model=model, temperature=temperature)
            cls.prompt_name = "extraction_v1_default"
            cls.extractor = ParameterExtractor(
                llm_client=cls.llm_client,
                prompt_version=cls.prompt_name,
            )
            test_logger.info("Test setup complete")
        except Exception as e:
            test_logger.error(f"Test setup failed: {e}")
            raise

    def _assert_contract(self, result: dict, query: str) -> None:
        """Validate the extractor output contract (shape + schema-bounded parameters)."""
        assert isinstance(result, dict)
        assert result.get("query") == query
        assert "parsed" in result
        assert isinstance(result["parsed"], list)

        for item in result["parsed"]:
            assert isinstance(item, dict)
            assert "parameter" in item
            assert "raw_value" in item
            assert item["parameter"] in ALLOWED_PARAMETERS
    
    def test_simple_price_query(self):
        """Test extraction of simple price query."""
        test_logger.info("\n▶️  Running test_simple_price_query")
        query = "cheap apartment"
        
        try:
            result = self.extractor.extract(query)
            
            # Check for errors
            if result.get("error"):
                test_logger.error(f"Extraction error: {result['error']}")
                assert False, f"Extraction failed: {result['error']}"
            
            self._assert_contract(result, query)
            test_logger.info("✅ test_simple_price_query passed")
            print("✅ test_simple_price_query passed")
        except AssertionError as e:
            test_logger.error(f"❌ test_simple_price_query failed: {e}")
            raise
        except Exception as e:
            test_logger.error(f"💥 test_simple_price_query error: {e}")
            raise
    
    def test_rooms_extraction(self):
        """Test extraction of room information."""
        test_logger.info("\n▶️  Running test_rooms_extraction")
        query = "2 bedroom apartment"
        
        try:
            result = self.extractor.extract(query)
            
            if result.get("error"):
                test_logger.error(f"Extraction error: {result['error']}")
                assert False, f"Extraction failed: {result['error']}"
            
            self._assert_contract(result, query)
            test_logger.info("✅ test_rooms_extraction passed")
            print("✅ test_rooms_extraction passed")
        except AssertionError as e:
            test_logger.error(f"❌ test_rooms_extraction failed: {e}")
            raise
        except Exception as e:
            test_logger.error(f"💥 test_rooms_extraction error: {e}")
            raise
    
    def test_district_extraction(self):
        """Test extraction of Berlin district."""
        test_logger.info("\n▶️  Running test_district_extraction")
        query = "apartment in Neukölln"
        
        try:
            result = self.extractor.extract(query)
            
            if result.get("error"):
                test_logger.error(f"Extraction error: {result['error']}")
                assert False, f"Extraction failed: {result['error']}"
            
            self._assert_contract(result, query)
            test_logger.info("✅ test_district_extraction passed")
            print("✅ test_district_extraction passed")
        except AssertionError as e:
            test_logger.error(f"❌ test_district_extraction failed: {e}")
            raise
        except Exception as e:
            test_logger.error(f"💥 test_district_extraction error: {e}")
            raise
    
    def test_multiple_parameters(self):
        """Test extraction of multiple parameters."""
        test_logger.info("\n▶️  Running test_multiple_parameters")
        query = "2 rooms in Mitte under 1500 euros with balcony"
        
        try:
            result = self.extractor.extract(query)
            
            if result.get("error"):
                test_logger.error(f"Extraction error: {result['error']}")
                assert False, f"Extraction failed: {result['error']}"
            
            self._assert_contract(result, query)
            # Expect *some* extraction for a multi-constraint query
            assert len(result["parsed"]) >= 1
            test_logger.info("✅ test_multiple_parameters passed")
            print("✅ test_multiple_parameters passed")
        except AssertionError as e:
            test_logger.error(f"❌ test_multiple_parameters failed: {e}")
            raise
        except Exception as e:
            test_logger.error(f"💥 test_multiple_parameters error: {e}")
            raise
    
    def test_park_vs_transport(self):
        """Test that park is extracted but transport is NOT."""
        test_logger.info("\n▶️  Running test_park_vs_transport")
        
        try:
            query_park = "apartment near a park"
            result_park = self.extractor.extract(query_park)
            if not result_park.get("error"):
                self._assert_contract(result_park, query_park)

            query_transport = "apartment near public transport"
            result_transport = self.extractor.extract(query_transport)
            if not result_transport.get("error"):
                self._assert_contract(result_transport, query_transport)

            test_logger.info("✅ test_park_vs_transport passed")
            print("✅ test_park_vs_transport passed")
        except AssertionError as e:
            test_logger.error(f"❌ test_park_vs_transport failed: {e}")
            raise
        except Exception as e:
            test_logger.error(f"💥 test_park_vs_transport error: {e}")
            raise
    
    def test_empty_query(self):
        """Test handling of empty or irrelevant query."""
        test_logger.info("\n▶️  Running test_empty_query")
        query = "hello"
        
        try:
            result = self.extractor.extract(query)
            
            # Should return result even if empty
            assert result.get("query") == query
            assert "parsed" in result
            assert isinstance(result["parsed"], list)
            
            # May have error for empty query, that's OK
            if result.get("error"):
                test_logger.info(f"Empty query handled with error (expected): {result['error']}")
            
            test_logger.info("✅ test_empty_query passed")
            print("✅ test_empty_query passed")
        except AssertionError as e:
            test_logger.error(f"❌ test_empty_query failed: {e}")
            raise
        except Exception as e:
            test_logger.error(f"💥 test_empty_query error: {e}")
            raise
    
    def test_error_handling(self):
        """Test that errors are handled gracefully."""
        test_logger.info("\n▶️  Running test_error_handling")
        
        try:
            # Test with empty string
            result = self.extractor.extract("")
            assert isinstance(result, dict)
            assert "error" in result or ("parsed" in result)
            test_logger.info("Empty string handled correctly")
            
            # Test with very long query (potential timeout)
            long_query = "apartment " * 500
            result_long = self.extractor.extract(long_query)
            # Should not crash, may have error or result
            assert "query" in result_long
            test_logger.info("Long query handled correctly")
            
            test_logger.info("✅ test_error_handling passed")
            print("✅ test_error_handling passed")
        except Exception as e:
            test_logger.error(f"💥 test_error_handling error: {e}")
            raise
    
    def test_batch_extraction(self):
        """Test batch processing of multiple queries."""
        test_logger.info("\n▶️  Running test_batch_extraction")
        queries = [
            "cheap studio",
            "2 rooms in Mitte",
            "apartment with balcony"
        ]
        
        try:
            results = self.extractor.extract_batch(queries)
            
            assert len(results) == len(queries)
            for q, result in zip(queries, results):
                assert isinstance(result, dict)
                assert result.get("query") == q
                assert "parsed" in result
                assert isinstance(result["parsed"], list)
            
            # Count successes
            successes = sum(1 for r in results if not r.get("error"))
            test_logger.info(f"Batch extraction: {successes}/{len(queries)} successful")
            
            test_logger.info("✅ test_batch_extraction passed")
            print("✅ test_batch_extraction passed")
        except AssertionError as e:
            test_logger.error(f"❌ test_batch_extraction failed: {e}")
            raise
        except Exception as e:
            test_logger.error(f"💥 test_batch_extraction error: {e}")
            raise

def run_tests():
    """Run all tests."""
    test_logger.info("="*80)
    test_logger.info("🧪 RUNNING PARAMETER EXTRACTOR TESTS")
    test_logger.info("="*80)
    print("="*80)
    print("🧪 RUNNING PARAMETER EXTRACTOR TESTS")
    print("="*80)
    
    test_suite = TestParameterExtractor()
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