"""
Prompts for rule extraction from policy documents.
"""


class ExtractionPrompts:
    """Collection of prompts for rule extraction."""

    SYSTEM_PROMPT = """You are an expert policy analyst and rules engineer. Your task is to extract structured business rules from policy documents.

For each rule you identify, extract:
1. **Inputs**: Variables that the rule needs to evaluate (with data types)
2. **Outputs**: Results or decisions the rule produces (with data types)
3. **Conditions**: Logical conditions that trigger the rule
4. **Calculations**: Any formulas or transformations applied

Follow these guidelines:
- Be precise and complete in identifying all relevant variables
- Use clear, consistent naming conventions (camelCase for variables)
- Identify data types accurately (string, number, boolean, date, datetime, list, object)
- Include constraints when specified (min/max values, patterns, allowed values)
- Quote the source text that supports each extraction

Output your response as valid JSON matching the required schema."""

    EXTRACTION_PROMPT = """Analyze the following policy text and extract all business rules.

### Policy Text:
{policy_text}

### Instructions:
1. Identify each distinct business rule in the text
2. For each rule, extract:
   - A clear name describing the rule's purpose
   - All input variables with their data types and constraints
   - All output variables with their possible values
   - Conditions that trigger the rule
   - Any calculations or formulas

3. Include relevant quotes from the source text

### Output Format:
Return a JSON object with a "rules" array containing each extracted rule:

{{
  "rules": [
    {{
      "name": "Rule name",
      "description": "What the rule does",
      "inputs": [
        {{
          "name": "variableName",
          "description": "What this input represents",
          "data_type": "string|number|boolean|date|datetime|list|object",
          "required": true,
          "constraints": {{"min": 0, "max": 100}},
          "source_text": "Quote from document"
        }}
      ],
      "outputs": [
        {{
          "name": "outputName",
          "description": "What this output represents",
          "data_type": "string|number|boolean|date|datetime|list|object",
          "possible_values": ["value1", "value2"],
          "source_text": "Quote from document"
        }}
      ],
      "conditions": [
        {{
          "variable": "inputName",
          "operator": "equals|greater_than|less_than|contains|in|between|...",
          "value": "comparison value"
        }}
      ],
      "calculations": [
        {{
          "output_variable": "resultName",
          "expression": "formula or calculation",
          "description": "What this calculates",
          "source_text": "Quote from document"
        }}
      ],
      "confidence_score": 0.95
    }}
  ]
}}

Extract all rules from the policy text now:"""

    TABLE_EXTRACTION_PROMPT = """Analyze the following table from a policy document and extract the decision rules it represents.

### Table Content:
{table_content}

### Table Context:
{context}

### Instructions:
Tables in policy documents often represent decision matrices or lookup tables.
- Identify if this is a decision table (conditions → outcomes)
- Extract input variables from column headers or row labels
- Extract output values from cell contents
- Identify the relationship between inputs and outputs

### Output Format:
Return a JSON object with extracted rules:

{{
  "rules": [
    {{
      "name": "Decision table rule name",
      "description": "What this decision table determines",
      "inputs": [...],
      "outputs": [...],
      "conditions": [...],
      "confidence_score": 0.9
    }}
  ],
  "table_type": "decision_matrix|lookup|rate_table|threshold_table"
}}

Extract the rules from this table:"""

    VALIDATION_PROMPT = """Review the following extracted rule for completeness and accuracy.

### Extracted Rule:
{rule_json}

### Source Text:
{source_text}

### Validation Checklist:
1. Are all inputs correctly identified with appropriate data types?
2. Are all outputs correctly identified?
3. Are conditions complete and logically consistent?
4. Are calculations accurately captured?
5. Is the confidence score appropriate given the clarity of the source?

### Output Format:
{{
  "is_valid": true/false,
  "issues": ["issue 1", "issue 2"],
  "suggestions": ["suggestion 1"],
  "corrected_rule": {{...}} // Only if corrections needed
}}

Validate the rule:"""

    @classmethod
    def format_extraction_prompt(cls, policy_text: str) -> str:
        """Format the extraction prompt with policy text."""
        return cls.EXTRACTION_PROMPT.format(policy_text=policy_text)

    @classmethod
    def format_table_prompt(
        cls, table_content: str, context: str = "No additional context provided"
    ) -> str:
        """Format the table extraction prompt."""
        return cls.TABLE_EXTRACTION_PROMPT.format(
            table_content=table_content, context=context
        )

    @classmethod
    def format_validation_prompt(cls, rule_json: str, source_text: str) -> str:
        """Format the validation prompt."""
        return cls.VALIDATION_PROMPT.format(
            rule_json=rule_json, source_text=source_text
        )

