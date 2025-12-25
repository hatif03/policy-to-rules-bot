"""
Unit tests for simulation and testing services.
"""

import pytest

from models.dmn import (
    BuiltinType,
    DMNDecision,
    DMNDecisionTable,
    DMNInputClause,
    DMNInputData,
    DMNModel,
    DMNOutputClause,
    DMNRule,
    HitPolicy,
)
from models.drools import (
    DRLFile,
    DroolsAction,
    DroolsCondition,
    DroolsRule,
    DroolsTypeDeclaration,
)
from models.simulation import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestCaseStatus,
)
from services.simulation.runner import SimulationRunner
from services.simulation.test_executor import TestExecutor


class TestSimulationRunner:
    """Tests for SimulationRunner."""

    @pytest.fixture
    def runner(self) -> SimulationRunner:
        """Create a simulation runner."""
        return SimulationRunner()

    @pytest.fixture
    def simple_dmn_model(self) -> DMNModel:
        """Create a simple DMN model for testing."""
        return DMNModel(
            id="_model",
            name="TestModel",
            input_data=[
                DMNInputData(id="_input_age", name="age", type_ref=BuiltinType.NUMBER),
            ],
            decisions=[
                DMNDecision(
                    id="_dec_eligible",
                    name="eligible",
                    decision_logic=DMNDecisionTable(
                        id="_dt_eligible",
                        name="EligibilityTable",
                        hit_policy=HitPolicy.FIRST,
                        input_clauses=[
                            DMNInputClause(
                                id="_ic_age",
                                label="Age",
                                name="age",
                                type_ref=BuiltinType.NUMBER,
                                input_expression="age",
                            ),
                        ],
                        output_clauses=[
                            DMNOutputClause(
                                id="_oc_eligible",
                                label="Eligible",
                                name="eligible",
                                type_ref=BuiltinType.BOOLEAN,
                            ),
                        ],
                        rules=[
                            DMNRule(
                                id="_rule_0",
                                input_entries=[">= 18"],
                                output_entries=["true"],
                            ),
                            DMNRule(
                                id="_rule_1",
                                input_entries=["< 18"],
                                output_entries=["false"],
                            ),
                        ],
                    ),
                ),
            ],
        )

    @pytest.fixture
    def simple_drl(self) -> DRLFile:
        """Create a simple DRL file for testing."""
        return DRLFile(
            package_name="test.rules",
            type_declarations=[
                DroolsTypeDeclaration(
                    name="Fact",
                    fields={"age": "Integer", "eligible": "Boolean"},
                ),
            ],
            rules=[
                DroolsRule(
                    name="AgeEligibility",
                    conditions=[
                        DroolsCondition(
                            pattern_type="Fact",
                            binding="$fact",
                            constraints=["age >= 18"],
                        ),
                    ],
                    actions=[
                        DroolsAction(
                            action_type="modify",
                            target="$fact",
                            code="eligible = true",
                        ),
                    ],
                ),
            ],
        )

    def test_dmn_simulation_eligible(
        self,
        runner: SimulationRunner,
        simple_dmn_model: DMNModel,
    ) -> None:
        """Test DMN simulation with eligible age."""
        result = runner.run_dmn_simulation(simple_dmn_model, {"age": 25})

        assert result.outputs.get("eligible") is True
        assert len(result.rules_fired) > 0

    def test_dmn_simulation_not_eligible(
        self,
        runner: SimulationRunner,
        simple_dmn_model: DMNModel,
    ) -> None:
        """Test DMN simulation with ineligible age."""
        result = runner.run_dmn_simulation(simple_dmn_model, {"age": 15})

        assert result.outputs.get("eligible") is False

    def test_dmn_simulation_boundary(
        self,
        runner: SimulationRunner,
        simple_dmn_model: DMNModel,
    ) -> None:
        """Test DMN simulation at boundary age."""
        result = runner.run_dmn_simulation(simple_dmn_model, {"age": 18})

        assert result.outputs.get("eligible") is True

    def test_drools_simulation_eligible(
        self,
        runner: SimulationRunner,
        simple_drl: DRLFile,
    ) -> None:
        """Test Drools simulation with eligible age."""
        result = runner.run_drools_simulation(simple_drl, {"age": 25, "eligible": False})

        assert result.outputs.get("eligible") is True
        assert "AgeEligibility" in result.rules_fired

    def test_drools_simulation_not_eligible(
        self,
        runner: SimulationRunner,
        simple_drl: DRLFile,
    ) -> None:
        """Test Drools simulation with ineligible age."""
        result = runner.run_drools_simulation(simple_drl, {"age": 15, "eligible": False})

        # Rule should not fire, eligible stays false
        assert result.outputs.get("eligible") is False
        assert "AgeEligibility" not in result.rules_fired

    def test_coverage_calculation(self, runner: SimulationRunner) -> None:
        """Test coverage calculation."""
        runner._rules_executed = ["rule1", "rule2"]

        coverage = runner.calculate_coverage(["rule1", "rule2", "rule3"])

        assert coverage.total_rules == 3
        assert coverage.rules_executed == 2
        assert coverage.coverage_percentage == pytest.approx(66.67, rel=0.01)
        assert "rule3" in coverage.uncovered_rules

    def test_feel_condition_equality(self, runner: SimulationRunner) -> None:
        """Test FEEL condition evaluation - equality."""
        assert runner._evaluate_feel_condition('"active"', "active")
        assert not runner._evaluate_feel_condition('"inactive"', "active")

    def test_feel_condition_numeric(self, runner: SimulationRunner) -> None:
        """Test FEEL condition evaluation - numeric."""
        assert runner._evaluate_feel_condition(">= 18", 25)
        assert not runner._evaluate_feel_condition(">= 18", 15)
        assert runner._evaluate_feel_condition(">= 18", 18)

    def test_feel_condition_range(self, runner: SimulationRunner) -> None:
        """Test FEEL condition evaluation - range."""
        assert runner._evaluate_feel_condition("[0..100]", 50)
        assert runner._evaluate_feel_condition("[0..100]", 0)
        assert runner._evaluate_feel_condition("[0..100]", 100)
        assert not runner._evaluate_feel_condition("[0..100]", 101)

    def test_feel_condition_null(self, runner: SimulationRunner) -> None:
        """Test FEEL condition evaluation - null."""
        assert runner._evaluate_feel_condition("null", None)
        assert runner._evaluate_feel_condition("not(null)", "value")
        assert not runner._evaluate_feel_condition("not(null)", None)


class TestTestExecutor:
    """Tests for TestExecutor."""

    @pytest.fixture
    def executor(self) -> TestExecutor:
        """Create a test executor."""
        return TestExecutor()

    @pytest.fixture
    def dmn_model(self) -> DMNModel:
        """Create a DMN model for testing."""
        return DMNModel(
            id="_model",
            name="TestModel",
            input_data=[
                DMNInputData(id="_input_age", name="age", type_ref=BuiltinType.NUMBER),
            ],
            decisions=[
                DMNDecision(
                    id="_dec",
                    name="eligible",
                    decision_logic=DMNDecisionTable(
                        id="_dt",
                        name="Table",
                        hit_policy=HitPolicy.FIRST,
                        input_clauses=[
                            DMNInputClause(
                                id="_ic",
                                label="Age",
                                name="age",
                                input_expression="age",
                            ),
                        ],
                        output_clauses=[
                            DMNOutputClause(
                                id="_oc",
                                label="Eligible",
                                name="eligible",
                            ),
                        ],
                        rules=[
                            DMNRule(
                                id="_r1",
                                input_entries=[">= 18"],
                                output_entries=["true"],
                            ),
                            DMNRule(
                                id="_r2",
                                input_entries=["< 18"],
                                output_entries=["false"],
                            ),
                        ],
                    ),
                ),
            ],
        )

    @pytest.fixture
    def test_cases(self) -> list[TestCase]:
        """Create test cases."""
        return [
            TestCase(
                id="tc1",
                name="Adult eligible",
                inputs=[TestCaseInput(name="age", value=25)],
                expected_outputs=[
                    TestCaseExpectedOutput(name="eligible", expected_value=True)
                ],
            ),
            TestCase(
                id="tc2",
                name="Minor not eligible",
                inputs=[TestCaseInput(name="age", value=15)],
                expected_outputs=[
                    TestCaseExpectedOutput(name="eligible", expected_value=False)
                ],
            ),
        ]

    @pytest.mark.asyncio
    async def test_execute_dmn_tests_all_pass(
        self,
        executor: TestExecutor,
        dmn_model: DMNModel,
        test_cases: list[TestCase],
    ) -> None:
        """Test executing DMN tests with all passing."""
        result = await executor.execute_dmn_tests(dmn_model, test_cases)

        assert result.total == 2
        assert result.passed == 2
        assert result.failed == 0
        assert result.errors == 0

    @pytest.mark.asyncio
    async def test_execute_dmn_tests_with_failure(
        self,
        executor: TestExecutor,
        dmn_model: DMNModel,
    ) -> None:
        """Test executing DMN tests with a failure."""
        test_cases = [
            TestCase(
                id="tc1",
                name="Wrong expectation",
                inputs=[TestCaseInput(name="age", value=25)],
                expected_outputs=[
                    TestCaseExpectedOutput(
                        name="eligible",
                        expected_value=False,  # Wrong expectation
                    )
                ],
            ),
        ]

        result = await executor.execute_dmn_tests(dmn_model, test_cases)

        assert result.total == 1
        assert result.passed == 0
        assert result.failed == 1

    @pytest.mark.asyncio
    async def test_execute_drools_tests(self, executor: TestExecutor) -> None:
        """Test executing Drools tests."""
        drl = DRLFile(
            package_name="test",
            rules=[
                DroolsRule(
                    name="Test",
                    conditions=[
                        DroolsCondition(
                            pattern_type="Fact",
                            binding="$f",
                            constraints=["age >= 18"],
                        ),
                    ],
                    actions=[
                        DroolsAction(
                            action_type="modify",
                            target="$f",
                            code="eligible = true",
                        ),
                    ],
                ),
            ],
        )

        test_cases = [
            TestCase(
                id="tc1",
                name="Adult",
                inputs=[
                    TestCaseInput(name="age", value=25),
                    TestCaseInput(name="eligible", value=False),
                ],
                expected_outputs=[
                    TestCaseExpectedOutput(name="eligible", expected_value=True)
                ],
            ),
        ]

        result = await executor.execute_drools_tests(drl, test_cases)

        assert result.total == 1
        assert result.passed == 1

    def test_compare_values_equals(self, executor: TestExecutor) -> None:
        """Test value comparison - equals."""
        assert executor._compare_values(10, 10, "equals")
        assert not executor._compare_values(10, 20, "equals")
        assert executor._compare_values("test", "test", "equals")

    def test_compare_values_contains(self, executor: TestExecutor) -> None:
        """Test value comparison - contains."""
        assert executor._compare_values("hello world", "world", "contains")
        assert executor._compare_values([1, 2, 3], 2, "contains")
        assert not executor._compare_values("hello", "world", "contains")

    def test_compare_values_numeric(self, executor: TestExecutor) -> None:
        """Test value comparison - numeric."""
        assert executor._compare_values(10, 5, "greater_than")
        assert not executor._compare_values(5, 10, "greater_than")
        assert executor._compare_values(10, 10, "greater_than_or_equal")
        assert executor._compare_values(5, 10, "less_than")

    def test_compare_values_null(self, executor: TestExecutor) -> None:
        """Test value comparison - null."""
        assert executor._compare_values(None, None, "is_null")
        assert executor._compare_values("value", None, "is_not_null")
        assert not executor._compare_values("value", None, "is_null")


class TestTestCase:
    """Tests for TestCase model."""

    def test_test_case_creation(self) -> None:
        """Test creating a test case."""
        tc = TestCase(
            id="tc1",
            name="Test",
            inputs=[
                TestCaseInput(name="x", value=10),
            ],
            expected_outputs=[
                TestCaseExpectedOutput(name="y", expected_value=20),
            ],
        )

        assert tc.id == "tc1"
        assert len(tc.inputs) == 1
        assert len(tc.expected_outputs) == 1

    def test_test_case_with_tags(self) -> None:
        """Test test case with tags."""
        tc = TestCase(
            id="tc1",
            name="Tagged Test",
            inputs=[],
            expected_outputs=[],
            tags=["smoke", "regression"],
            priority=1,
        )

        assert "smoke" in tc.tags
        assert tc.priority == 1

