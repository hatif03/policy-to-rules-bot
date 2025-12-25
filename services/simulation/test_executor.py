"""
Test executor for running test suites against rules.
"""

import time
from typing import Any

from config import get_logger
from models.dmn import DMNModel
from models.drools import DRLFile
from models.simulation import (
    TestCase,
    TestCaseResult,
    TestCaseStatus,
    TestSuiteResult,
)
from services.simulation.runner import SimulationRunner

logger = get_logger(__name__)


class TestExecutor:
    """
    Executes test cases against DMN or Drools rules.
    
    Supports:
    - Test case execution with input/output validation
    - Multiple comparison modes (equals, contains, etc.)
    - Test suite execution with aggregated results
    - Coverage reporting
    """

    def __init__(self) -> None:
        """Initialize the test executor."""
        self._runner = SimulationRunner()

    async def execute_dmn_tests(
        self,
        model: DMNModel,
        test_cases: list[TestCase],
    ) -> TestSuiteResult:
        """
        Execute test cases against a DMN model.

        Args:
            model: DMN model to test
            test_cases: List of test cases

        Returns:
            Test suite result
        """
        start_time = time.perf_counter()
        results: list[TestCaseResult] = []

        for test_case in test_cases:
            result = await self._execute_dmn_test(model, test_case)
            results.append(result)

        execution_time = (time.perf_counter() - start_time) * 1000

        # Calculate statistics
        passed = sum(1 for r in results if r.status == TestCaseStatus.PASSED)
        failed = sum(1 for r in results if r.status == TestCaseStatus.FAILED)
        errors = sum(1 for r in results if r.status == TestCaseStatus.ERROR)
        skipped = sum(1 for r in results if r.status == TestCaseStatus.SKIPPED)

        # Calculate coverage
        all_rules = []
        for decision in model.decisions:
            if decision.decision_logic:
                for i, _ in enumerate(decision.decision_logic.rules):
                    all_rules.append(f"{decision.name}_rule_{i}")

        coverage = self._runner.calculate_coverage(all_rules)

        return TestSuiteResult(
            total=len(test_cases),
            passed=passed,
            failed=failed,
            errors=errors,
            skipped=skipped,
            execution_time_ms=round(execution_time, 3),
            results=results,
            coverage=coverage.model_dump(),
        )

    async def _execute_dmn_test(
        self,
        model: DMNModel,
        test_case: TestCase,
    ) -> TestCaseResult:
        """Execute a single DMN test case."""
        start_time = time.perf_counter()

        try:
            # Build inputs
            inputs = {inp.name: inp.value for inp in test_case.inputs}

            # Run simulation
            sim_result = self._runner.run_dmn_simulation(model, inputs)

            # Check outputs
            all_match = True
            messages: list[str] = []
            expected_dict: dict[str, Any] = {}
            actual_dict: dict[str, Any] = {}

            for expected in test_case.expected_outputs:
                expected_dict[expected.name] = expected.expected_value
                actual_value = sim_result.outputs.get(expected.name)
                actual_dict[expected.name] = actual_value

                match = self._compare_values(
                    actual_value,
                    expected.expected_value,
                    expected.comparison,
                )

                if not match:
                    all_match = False
                    messages.append(
                        f"{expected.name}: expected {expected.expected_value}, "
                        f"got {actual_value}"
                    )

            execution_time = (time.perf_counter() - start_time) * 1000

            return TestCaseResult(
                test_case_id=test_case.id,
                test_case_name=test_case.name,
                status=TestCaseStatus.PASSED if all_match else TestCaseStatus.FAILED,
                actual_outputs=actual_dict,
                expected_outputs=expected_dict,
                message="; ".join(messages) if messages else None,
                execution_time_ms=round(execution_time, 3),
            )

        except Exception as e:
            execution_time = (time.perf_counter() - start_time) * 1000
            logger.exception(
                "Test case execution failed",
                test_case_id=test_case.id,
                error=str(e),
            )
            return TestCaseResult(
                test_case_id=test_case.id,
                test_case_name=test_case.name,
                status=TestCaseStatus.ERROR,
                execution_time_ms=round(execution_time, 3),
                error=str(e),
            )

    async def execute_drools_tests(
        self,
        drl: DRLFile,
        test_cases: list[TestCase],
    ) -> TestSuiteResult:
        """
        Execute test cases against a Drools DRL file.

        Args:
            drl: DRL file to test
            test_cases: List of test cases

        Returns:
            Test suite result
        """
        start_time = time.perf_counter()
        results: list[TestCaseResult] = []

        for test_case in test_cases:
            result = await self._execute_drools_test(drl, test_case)
            results.append(result)

        execution_time = (time.perf_counter() - start_time) * 1000

        # Calculate statistics
        passed = sum(1 for r in results if r.status == TestCaseStatus.PASSED)
        failed = sum(1 for r in results if r.status == TestCaseStatus.FAILED)
        errors = sum(1 for r in results if r.status == TestCaseStatus.ERROR)
        skipped = sum(1 for r in results if r.status == TestCaseStatus.SKIPPED)

        # Calculate coverage
        all_rules = [rule.name for rule in drl.rules]
        coverage = self._runner.calculate_coverage(all_rules)

        return TestSuiteResult(
            total=len(test_cases),
            passed=passed,
            failed=failed,
            errors=errors,
            skipped=skipped,
            execution_time_ms=round(execution_time, 3),
            results=results,
            coverage=coverage.model_dump(),
        )

    async def _execute_drools_test(
        self,
        drl: DRLFile,
        test_case: TestCase,
    ) -> TestCaseResult:
        """Execute a single Drools test case."""
        start_time = time.perf_counter()

        try:
            # Build inputs
            inputs = {inp.name: inp.value for inp in test_case.inputs}

            # Run simulation
            sim_result = self._runner.run_drools_simulation(drl, inputs)

            # Check outputs
            all_match = True
            messages: list[str] = []
            expected_dict: dict[str, Any] = {}
            actual_dict: dict[str, Any] = {}

            for expected in test_case.expected_outputs:
                expected_dict[expected.name] = expected.expected_value
                actual_value = sim_result.outputs.get(expected.name)
                actual_dict[expected.name] = actual_value

                match = self._compare_values(
                    actual_value,
                    expected.expected_value,
                    expected.comparison,
                )

                if not match:
                    all_match = False
                    messages.append(
                        f"{expected.name}: expected {expected.expected_value}, "
                        f"got {actual_value}"
                    )

            execution_time = (time.perf_counter() - start_time) * 1000

            return TestCaseResult(
                test_case_id=test_case.id,
                test_case_name=test_case.name,
                status=TestCaseStatus.PASSED if all_match else TestCaseStatus.FAILED,
                actual_outputs=actual_dict,
                expected_outputs=expected_dict,
                message="; ".join(messages) if messages else None,
                execution_time_ms=round(execution_time, 3),
            )

        except Exception as e:
            execution_time = (time.perf_counter() - start_time) * 1000
            logger.exception(
                "Test case execution failed",
                test_case_id=test_case.id,
                error=str(e),
            )
            return TestCaseResult(
                test_case_id=test_case.id,
                test_case_name=test_case.name,
                status=TestCaseStatus.ERROR,
                execution_time_ms=round(execution_time, 3),
                error=str(e),
            )

    def _compare_values(
        self,
        actual: Any,
        expected: Any,
        comparison: str,
    ) -> bool:
        """Compare actual and expected values."""
        if comparison == "equals":
            return actual == expected

        if comparison == "not_equals":
            return actual != expected

        if comparison == "contains":
            if isinstance(actual, str):
                return expected in actual
            if isinstance(actual, (list, tuple)):
                return expected in actual
            return False

        if comparison == "greater_than":
            return actual is not None and actual > expected

        if comparison == "greater_than_or_equal":
            return actual is not None and actual >= expected

        if comparison == "less_than":
            return actual is not None and actual < expected

        if comparison == "less_than_or_equal":
            return actual is not None and actual <= expected

        if comparison == "is_null":
            return actual is None

        if comparison == "is_not_null":
            return actual is not None

        if comparison == "type_of":
            return type(actual).__name__ == expected

        # Default to equality
        return actual == expected


def generate_test_cases_from_rules(
    rules: list[Any],
    inputs_spec: dict[str, list[Any]],
) -> list[TestCase]:
    """
    Generate test cases from rules and input specifications.

    Args:
        rules: List of extracted rules
        inputs_spec: Dictionary mapping input names to lists of test values

    Returns:
        Generated test cases
    """
    test_cases: list[TestCase] = []
    case_id = 0

    # Generate combinations of input values
    from itertools import product

    input_names = list(inputs_spec.keys())
    value_combinations = list(product(*inputs_spec.values()))

    for combo in value_combinations:
        case_id += 1
        inputs = []

        for name, value in zip(input_names, combo):
            inputs.append(
                {"name": name, "value": value}
            )

        test_cases.append(
            TestCase(
                id=f"tc_{case_id}",
                name=f"Generated Test {case_id}",
                description=f"Auto-generated test with inputs: {dict(zip(input_names, combo))}",
                inputs=[
                    {"name": n, "value": v, "data_type": None}
                    for n, v in zip(input_names, combo)
                ],
                expected_outputs=[],  # To be filled by simulation
            )
        )

    return test_cases

