"""
Unit tests for Drools generation services.
"""

import pytest

from models.drools import (
    DRLFile,
    DroolsAction,
    DroolsCondition,
    DroolsDialect,
    DroolsImport,
    DroolsRule,
    DroolsTypeDeclaration,
    KJARConfig,
    KJARModule,
)
from models.rule import (
    Condition,
    ConditionOperator,
    DataType,
    ExtractedRuleBase,
    RuleInput,
    RuleOutput,
    SourceAnchorSchema,
)
from services.generation.drools.generator import DroolsGenerator
from services.generation.drools.validator import DroolsValidator


class TestDroolsGenerator:
    """Tests for Drools DRL generation."""

    @pytest.fixture
    def generator(self) -> DroolsGenerator:
        """Create a Drools generator."""
        return DroolsGenerator()

    @pytest.fixture
    def sample_rules(self) -> list[ExtractedRuleBase]:
        """Create sample rules."""
        return [
            ExtractedRuleBase(
                name="Age Eligibility Rule",
                description="Check if customer is eligible based on age",
                inputs=[
                    RuleInput(name="age", description="Customer age", data_type=DataType.NUMBER),
                ],
                outputs=[
                    RuleOutput(
                        name="eligible",
                        description="Is eligible",
                        data_type=DataType.BOOLEAN,
                        possible_values=["true", "false"],
                    ),
                ],
                conditions=[
                    Condition(
                        variable="age",
                        operator=ConditionOperator.GREATER_THAN_OR_EQUAL,
                        value=18,
                    ),
                ],
                source_anchor=SourceAnchorSchema(document_id="test"),
            ),
            ExtractedRuleBase(
                name="Premium Discount",
                description="Apply discount for premium customers",
                inputs=[
                    RuleInput(name="customerType", description="Type", data_type=DataType.STRING),
                    RuleInput(name="amount", description="Amount", data_type=DataType.NUMBER),
                ],
                outputs=[
                    RuleOutput(
                        name="discount",
                        description="Discount rate",
                        data_type=DataType.NUMBER,
                        possible_values=["10", "20"],
                    ),
                ],
                conditions=[
                    Condition(
                        variable="customerType",
                        operator=ConditionOperator.EQUALS,
                        value="premium",
                    ),
                ],
                source_anchor=SourceAnchorSchema(document_id="test"),
            ),
        ]

    def test_generate_drl(
        self,
        generator: DroolsGenerator,
        sample_rules: list[ExtractedRuleBase],
    ) -> None:
        """Test generating DRL file."""
        drl = generator.generate_drl(
            rules=sample_rules,
            package_name="com.example.rules",
        )

        assert drl.package_name == "com.example.rules"
        assert len(drl.rules) == 2
        assert len(drl.type_declarations) == 1

    def test_generate_drl_type_declaration(
        self,
        generator: DroolsGenerator,
        sample_rules: list[ExtractedRuleBase],
    ) -> None:
        """Test that type declaration includes all fields."""
        drl = generator.generate_drl(
            rules=sample_rules,
            package_name="test",
        )

        type_decl = drl.type_declarations[0]
        assert "age" in type_decl.fields
        assert "customerType" in type_decl.fields
        assert "eligible" in type_decl.fields
        assert "discount" in type_decl.fields

    def test_generate_rule_conditions(
        self,
        generator: DroolsGenerator,
        sample_rules: list[ExtractedRuleBase],
    ) -> None:
        """Test that rule conditions are generated."""
        drl = generator.generate_drl(
            rules=sample_rules,
            package_name="test",
        )

        # Find the age eligibility rule
        age_rule = next(r for r in drl.rules if "Age" in r.name)
        assert len(age_rule.conditions) > 0
        assert any(">= 18" in c for c in age_rule.conditions[0].constraints)

    def test_generate_rule_actions(
        self,
        generator: DroolsGenerator,
        sample_rules: list[ExtractedRuleBase],
    ) -> None:
        """Test that rule actions are generated."""
        drl = generator.generate_drl(
            rules=sample_rules,
            package_name="test",
        )

        rule = drl.rules[0]
        assert len(rule.actions) > 0
        assert rule.actions[0].action_type == "modify"

    def test_to_drl_string(
        self,
        generator: DroolsGenerator,
        sample_rules: list[ExtractedRuleBase],
    ) -> None:
        """Test converting DRL file to string."""
        drl = generator.generate_drl(
            rules=sample_rules,
            package_name="com.example.rules",
        )

        drl_string = generator.to_drl_string(drl)

        assert "package com.example.rules" in drl_string
        assert "declare Fact" in drl_string
        assert "rule" in drl_string
        assert "when" in drl_string
        assert "then" in drl_string
        assert "end" in drl_string

    def test_sanitize_name(self, generator: DroolsGenerator) -> None:
        """Test rule name sanitization."""
        assert generator._sanitize_name("My Rule") == "My_Rule"
        assert generator._sanitize_name("123Rule") == "_123Rule"
        assert generator._sanitize_name("rule-with-dashes") == "rule_with_dashes"

    def test_generate_constraint_equals(self, generator: DroolsGenerator) -> None:
        """Test generating equality constraint."""
        condition = Condition(
            variable="status",
            operator=ConditionOperator.EQUALS,
            value="active",
        )

        constraint = generator._generate_constraint(condition)

        assert constraint == 'status == "active"'

    def test_generate_constraint_between(self, generator: DroolsGenerator) -> None:
        """Test generating between constraint."""
        condition = Condition(
            variable="score",
            operator=ConditionOperator.BETWEEN,
            value=0,
            value2=100,
        )

        constraint = generator._generate_constraint(condition)

        assert "score >= 0" in constraint
        assert "score <= 100" in constraint

    def test_generate_constraint_in_list(self, generator: DroolsGenerator) -> None:
        """Test generating IN constraint."""
        condition = Condition(
            variable="type",
            operator=ConditionOperator.IN,
            value=["A", "B", "C"],
        )

        constraint = generator._generate_constraint(condition)

        assert "type in" in constraint

    def test_generate_constraint_is_null(self, generator: DroolsGenerator) -> None:
        """Test generating null check."""
        condition = Condition(
            variable="email",
            operator=ConditionOperator.IS_NULL,
            value=None,
        )

        constraint = generator._generate_constraint(condition)

        assert constraint == "email == null"

    def test_generate_kjar(
        self,
        generator: DroolsGenerator,
        sample_rules: list[ExtractedRuleBase],
    ) -> None:
        """Test KJAR configuration generation."""
        kjar = generator.generate_kjar(
            rules=sample_rules,
            group_id="com.example",
            artifact_id="my-rules",
            version="1.0.0",
        )

        assert kjar.module.group_id == "com.example"
        assert kjar.module.artifact_id == "my-rules"
        assert kjar.module.version == "1.0.0"
        assert len(kjar.drl_files) == 1

    def test_generate_kmodule_xml(
        self,
        generator: DroolsGenerator,
        sample_rules: list[ExtractedRuleBase],
    ) -> None:
        """Test kmodule.xml generation."""
        kjar = generator.generate_kjar(
            rules=sample_rules,
            group_id="com.example",
            artifact_id="rules",
        )

        kmodule = generator.generate_kmodule_xml(kjar)

        assert "<kmodule" in kmodule
        assert "kbase" in kmodule
        assert "ksession" in kmodule

    def test_generate_pom_xml(
        self,
        generator: DroolsGenerator,
        sample_rules: list[ExtractedRuleBase],
    ) -> None:
        """Test pom.xml generation."""
        kjar = generator.generate_kjar(
            rules=sample_rules,
            group_id="com.example",
            artifact_id="rules",
        )

        pom = generator.generate_pom_xml(kjar)

        assert "<groupId>com.example</groupId>" in pom
        assert "<artifactId>rules</artifactId>" in pom
        assert "drools-core" in pom

    def test_empty_rules(self, generator: DroolsGenerator) -> None:
        """Test handling empty rules."""
        drl = generator.generate_drl(
            rules=[],
            package_name="test",
        )

        assert drl.package_name == "test"
        assert len(drl.rules) == 0


class TestDroolsValidator:
    """Tests for Drools validation."""

    @pytest.fixture
    def validator(self) -> DroolsValidator:
        """Create a Drools validator."""
        return DroolsValidator()

    @pytest.fixture
    def valid_drl(self) -> DRLFile:
        """Create a valid DRL file."""
        return DRLFile(
            package_name="com.example.rules",
            imports=[
                DroolsImport(class_name="java.util.List"),
            ],
            type_declarations=[
                DroolsTypeDeclaration(
                    name="Customer",
                    fields={"age": "Integer", "name": "String"},
                ),
            ],
            rules=[
                DroolsRule(
                    name="Test Rule",
                    conditions=[
                        DroolsCondition(
                            pattern_type="Customer",
                            binding="$c",
                            constraints=["age >= 18"],
                        ),
                    ],
                    actions=[
                        DroolsAction(
                            action_type="modify",
                            target="$c",
                            code="status = true",
                        ),
                    ],
                ),
            ],
        )

    def test_validate_valid_drl(
        self,
        validator: DroolsValidator,
        valid_drl: DRLFile,
    ) -> None:
        """Test validating a valid DRL file."""
        result = validator.validate(valid_drl)

        assert result.is_valid
        assert len(result.errors) == 0

    def test_validate_missing_package(self, validator: DroolsValidator) -> None:
        """Test validation with missing package."""
        drl = DRLFile(
            package_name="",
            rules=[],
        )

        result = validator.validate(drl)

        assert not result.is_valid
        assert any(e.error_type == "missing_package" for e in result.errors)

    def test_validate_invalid_package(self, validator: DroolsValidator) -> None:
        """Test validation with invalid package name."""
        drl = DRLFile(
            package_name="123invalid",
            rules=[],
        )

        result = validator.validate(drl)

        assert not result.is_valid
        assert any(e.error_type == "invalid_package" for e in result.errors)

    def test_validate_duplicate_rule_names(self, validator: DroolsValidator) -> None:
        """Test validation catches duplicate rule names."""
        drl = DRLFile(
            package_name="test.rules",
            rules=[
                DroolsRule(
                    name="Same Name",
                    conditions=[
                        DroolsCondition(pattern_type="Fact", binding="$f"),
                    ],
                    actions=[
                        DroolsAction(action_type="custom", code="// action"),
                    ],
                ),
                DroolsRule(
                    name="Same Name",
                    conditions=[
                        DroolsCondition(pattern_type="Fact", binding="$f"),
                    ],
                    actions=[
                        DroolsAction(action_type="custom", code="// action"),
                    ],
                ),
            ],
        )

        result = validator.validate(drl)

        assert not result.is_valid
        assert any(e.error_type == "duplicate_rule" for e in result.errors)

    def test_validate_undefined_binding(self, validator: DroolsValidator) -> None:
        """Test validation warns on undefined binding."""
        drl = DRLFile(
            package_name="test.rules",
            rules=[
                DroolsRule(
                    name="Test",
                    conditions=[
                        DroolsCondition(pattern_type="Fact", binding="$fact"),
                    ],
                    actions=[
                        DroolsAction(
                            action_type="modify",
                            target="$undefined",  # This binding doesn't exist
                            code="test = true",
                        ),
                    ],
                ),
            ],
        )

        result = validator.validate(drl)

        # Should have warning about undefined binding
        assert any(e.error_type == "undefined_binding" for e in result.warnings)

    def test_validate_drl_string_valid(self, validator: DroolsValidator) -> None:
        """Test validating valid DRL string."""
        drl_string = """
package com.example.rules;

import java.util.List;

declare Customer
    age : Integer
end

rule "Test Rule"
when
    $c : Customer(age >= 18)
then
    modify($c) { status = true };
end
"""

        result = validator.validate_drl_string(drl_string)

        assert result.is_valid

    def test_validate_drl_string_missing_package(
        self,
        validator: DroolsValidator,
    ) -> None:
        """Test validating DRL string without package."""
        drl_string = """
rule "Test Rule"
when
    $c : Customer()
then
    // action
end
"""

        result = validator.validate_drl_string(drl_string)

        assert not result.is_valid
        assert any(e.error_type == "missing_package" for e in result.errors)

    def test_validate_drl_string_unbalanced_braces(
        self,
        validator: DroolsValidator,
    ) -> None:
        """Test validating DRL with unbalanced braces."""
        drl_string = """
package test;

rule "Test"
when
    $c : Customer()
then
    modify($c) { status = true
end
"""

        result = validator.validate_drl_string(drl_string)

        assert not result.is_valid
        assert any(e.error_type == "unbalanced_braces" for e in result.errors)

    def test_validate_drl_string_missing_when(
        self,
        validator: DroolsValidator,
    ) -> None:
        """Test validating DRL with missing when clause."""
        drl_string = """
package test;

rule "Test"
then
    // action
end
"""

        result = validator.validate_drl_string(drl_string)

        assert not result.is_valid
        assert any(e.error_type == "missing_when" for e in result.errors)

    def test_validate_drl_string_unclosed_rule(
        self,
        validator: DroolsValidator,
    ) -> None:
        """Test validating DRL with unclosed rule."""
        drl_string = """
package test;

rule "Test"
when
    $c : Customer()
then
    // action
"""

        result = validator.validate_drl_string(drl_string)

        assert not result.is_valid
        assert any(e.error_type == "unclosed_rule" for e in result.errors)

