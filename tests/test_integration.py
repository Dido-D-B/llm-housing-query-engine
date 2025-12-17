# tests/test_integration.py
"""tests/test_integration.py

Integration smoke/contract tests for the complete two-step pipeline:
  Step 1: Parameter extraction
  Step 2: JSON formatting/normalization

Notes:
- These tests call live LLMs (via Ollama), so outputs are probabilistic.
- We validate contracts (no crashes, parseable JSON, schema compliance)
  rather than exact JSON matches.
- Not executed by `main.py`; run manually.
"""

import sys
from pathlib import Path
import yaml
import logging
import json

# Resolve project root and add it to sys.path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from models.llm_ollama_client import LLMClient
from src.processing._1_parameter_extractor import ParameterExtractor
from src.processing._2_json_formatter import JSONFormatter
from src.processing._0_query_processor import QueryProcessor
from src.validation.schema_validator import SchemaValidator
from src.utils.logger import setup_logger, get_logger

# Set up test logger
setup_logger(
    name="test_integration",
    level=logging.INFO,
    log_to_file=True,
    log_dir=str(ROOT / "logs" / "tests"),
)

test_logger = get_logger("test_integration")

def load_test_config():
    """Load model configuration for testing."""
    config_path = ROOT / "config" / "models.yaml"
    if config_path.exists():
        try:
            with open(config_path, "r") as f:
                config = yaml.safe_load(f)
                test_logger.info(f"Loaded test config from {config_path}")
                return config
        except Exception as e:
            test_logger.error(f"Failed to load config: {e}")
    
    # Fallback
    test_logger.warning("Using fallback configuration")
    return {
        "extraction": {"model": "qwen2.5:3b", "temperature": 0.1},
        "formatting": {"model": "llama3.2:3b", "temperature": 0.1}
    }

def load_extended_test_queries(limit: int | None = None) -> list[dict]:
    """Load held-out evaluation queries from data/test/extended_test_set.json."""
    path = ROOT / "data" / "test" / "extended_test_set.json"
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    return data[:limit] if limit else data

class TestIntegration:
    """Integration test suite for the complete pipeline."""
    
    @classmethod
    def setup_class(cls):
        """Set up the complete pipeline."""
        test_logger.info("="*80)
        test_logger.info("Setting up Integration test suite")
        test_logger.info("="*80)
        
        try:
            config = load_test_config()
            
            extraction_model = config["extraction"]["model"]
            extraction_temp = config["extraction"]["temperature"]
            formatting_model = config["formatting"]["model"]
            formatting_temp = config["formatting"]["temperature"]
            
            test_logger.info(f"Extraction: {extraction_model} (temp={extraction_temp})")
            test_logger.info(f"Formatting: {formatting_model} (temp={formatting_temp})")
            
            cls.extraction_prompt = "extraction_v1_default"
            test_logger.info(f"Extraction prompt: {cls.extraction_prompt}")
            cls.formatting_prompt = "formatting_v4_hybrid"
            test_logger.info(f"Formatting prompt: {cls.formatting_prompt}")
            
            # Create LLM clients
            extraction_client = LLMClient(model=extraction_model, temperature=extraction_temp)
            formatting_client = LLMClient(model=formatting_model, temperature=formatting_temp)
            
            # Create extractor and formatter
            extractor = ParameterExtractor(
                llm_client=extraction_client,
                prompt_version=cls.extraction_prompt,
            )

            formatter = JSONFormatter(
                llm_client=formatting_client,
                prompt_version=cls.formatting_prompt,
            )
            
            # Create processor
            cls.processor = QueryProcessor(
                extractor=extractor,
                formatter=formatter
            )
            
            cls.validator = SchemaValidator()
            test_logger.info("Test setup complete")
        except Exception as e:
            test_logger.error(f"Test setup failed: {e}")
            raise
    
    def test_end_to_end_simple_query(self):
        """Test complete pipeline with a simple query."""
        test_logger.info("\n▶️  Running test_end_to_end_simple_query")
        query = load_extended_test_queries(limit=1)[0]["query"]
        
        try:
            result = self.processor.process(query)
            
            # Check extraction step
            assert "extraction" in result
            assert result["extraction"]["query"] == query
            
            # Check formatting step
            assert "formatting" in result
            
            # Check for errors
            if result.get("errors"):
                test_logger.warning(f"Processing had errors: {result['errors']}")
            
            # Check success (may fail if models have issues)
            if result["success"]:
                assert result["final_json"] is not None
                
                # Validate schema
                validation = self.validator.validate(result["final_json"])
                assert validation["schema_ok"] is True
            else:
                test_logger.warning(f"Query processing not successful: {result.get('errors')}")
            
            test_logger.info("✅ test_end_to_end_simple_query passed")
            print("✅ test_end_to_end_simple_query passed")
        except AssertionError as e:
            test_logger.error(f"❌ test_end_to_end_simple_query failed: {e}")
            raise
        except Exception as e:
            test_logger.error(f"💥 test_end_to_end_simple_query error: {e}")
            raise
    
    def test_error_recovery(self):
        """Test pipeline handles errors gracefully."""
        test_logger.info("\n▶️  Running test_error_recovery")
        
        try:
            # Empty query
            result1 = self.processor.process("")
            assert "errors" in result1 or result1["final_json"] is not None
            test_logger.info("Empty query handled")
            
            # Nonsense query
            result2 = self.processor.process("xyz abc 123")
            assert "extraction" in result2
            test_logger.info("Nonsense query handled")
            
            test_logger.info("✅ test_error_recovery passed")
            print("✅ test_error_recovery passed")
        except Exception as e:
            test_logger.error(f"💥 test_error_recovery error: {e}")
            raise
    
    def test_batch_processing(self):
        """Test batch processing of multiple queries."""
        test_logger.info("\n▶️  Running test_batch_processing")
        queries = [c["query"] for c in load_extended_test_queries(limit=3)]
        
        try:
            results = self.processor.process_batch(queries)
            
            assert len(results) == len(queries)
            
            for result in results:
                assert "query" in result
                assert "extraction" in result
                assert "formatting" in result
                assert "final_json" in result
            
            # Count successes
            successes = sum(1 for r in results if r["success"])
            test_logger.info(f"Batch processing: {successes}/{len(queries)} successful")
            
            # At least some should succeed
            assert successes > 0
            
            test_logger.info(f"✅ test_batch_processing passed ({successes}/{len(queries)} successful)")
            print(f"✅ test_batch_processing passed ({successes}/{len(queries)} successful)")
        except AssertionError as e:
            test_logger.error(f"❌ test_batch_processing failed: {e}")
            raise
        except Exception as e:
            test_logger.error(f"💥 test_batch_processing error: {e}")
            raise
    
    def test_extract_only_functionality(self):
        """Test using extract_only method."""
        test_logger.info("\n▶️  Running test_extract_only_functionality")
        query = "2 rooms in Mitte"
        
        try:
            extraction = self.processor.extract_only(query)
            
            assert "query" in extraction
            assert "parsed" in extraction
            assert extraction["query"] == query
            
            test_logger.info("✅ test_extract_only_functionality passed")
            print("✅ test_extract_only_functionality passed")
        except Exception as e:
            test_logger.error(f"💥 test_extract_only_functionality error: {e}")
            raise
    
    def test_format_only_functionality(self):
        """Test using format_only method."""
        test_logger.info("\n▶️  Running test_format_only_functionality")
        
        # Create a mock extraction result
        extraction_result = {
            "query": "cheap apartment",
            "raw_output": "price_euro: cheap",
            "parsed": [
                {"parameter": "price_euro", "raw_value": "cheap"}
            ],
            "error": None
        }
        
        try:
            formatting = self.processor.format_only(extraction_result)
            
            assert "json_obj" in formatting
            
            if formatting.get("error"):
                test_logger.warning(f"Formatting error: {formatting['error']}")
            else:
                assert formatting["parse_ok"] is True
            
            test_logger.info("✅ test_format_only_functionality passed")
            print("✅ test_format_only_functionality passed")
        except Exception as e:
            test_logger.error(f"💥 test_format_only_functionality error: {e}")
            raise
    
    def test_golden_standard_samples(self):
        """Test against golden standard samples from test set."""
        test_logger.info("\n▶️  Running test_golden_standard_samples")
        
        test_samples = load_extended_test_queries(limit=5)
        
        try:
            passed = 0
            for test_case in test_samples:
                query = test_case["query"]
                # We validate schema + parse success instead of exact JSON match here.
                
                result = self.processor.process(query)
                
                if result["success"]:
                    # Check schema validity
                    validation = self.validator.validate(result["final_json"])
                    if validation["schema_ok"]:
                        passed += 1
            
            # Should pass most of them (at least 60%)
            success_rate = passed / len(test_samples)
            test_logger.info(f"Golden standard match: {passed}/{len(test_samples)} ({success_rate*100:.1f}%)")
            
            assert success_rate >= 0.6  # At least 60% should pass
            
            test_logger.info(f"✅ test_golden_standard_samples passed ({passed}/{len(test_samples)} matched)")
            print(f"✅ test_golden_standard_samples passed ({passed}/{len(test_samples)} matched)")
        except AssertionError as e:
            test_logger.error(f"❌ test_golden_standard_samples failed: {e}")
            raise
        except Exception as e:
            test_logger.error(f"💥 test_golden_standard_samples error: {e}")
            raise
    
    def test_full_pipeline_metrics(self):
        """Test full pipeline on extended test set and calculate metrics."""
        test_logger.info("\n▶️  Running test_full_pipeline_metrics")
        test_logger.info("Running full evaluation on extended test set...")
        print("\n   📊 Running full evaluation on extended test set...")
        
        try:
            results = []
            for test_case in load_extended_test_queries():
                result = self.processor.process(test_case["query"])
                results.append(result)
            
            # Calculate metrics
            total = len(results)
            parse_success = sum(1 for r in results if r["success"])
            schema_valid = sum(
                1 for r in results 
                if r["success"] and self.validator.validate(r["final_json"])["schema_ok"]
            )
            
            parse_rate = parse_success / total * 100
            schema_rate = schema_valid / total * 100
            
            test_logger.info(f"Parse success: {parse_success}/{total} ({parse_rate:.1f}%)")
            test_logger.info(f"Schema valid: {schema_valid}/{total} ({schema_rate:.1f}%)")
            print(f"   Parse success: {parse_success}/{total} ({parse_rate:.1f}%)")
            print(f"   Schema valid: {schema_valid}/{total} ({schema_rate:.1f}%)")
            
            # Smoke thresholds: ensure the pipeline is broadly functional.
            assert parse_rate >= 50, f"Parse rate too low: {parse_rate}%"
            assert schema_rate >= 50, f"Schema validation rate too low: {schema_rate}%"
            
            test_logger.info("✅ test_full_pipeline_metrics passed")
            print("✅ test_full_pipeline_metrics passed")
        except AssertionError as e:
            test_logger.error(f"❌ test_full_pipeline_metrics failed: {e}")
            raise
        except Exception as e:
            test_logger.error(f"💥 test_full_pipeline_metrics error: {e}")
            raise

def run_tests():
    """Run all integration tests."""
    test_logger.info("="*80)
    test_logger.info("🧪 RUNNING INTEGRATION TESTS (END-TO-END PIPELINE)")
    test_logger.info("="*80)
    print("="*80)
    print("🧪 RUNNING INTEGRATION TESTS (END-TO-END PIPELINE)")
    print("="*80)
    
    test_suite = TestIntegration()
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