"""
Prompts for ambiguity detection and question generation.
"""


class AmbiguityPrompts:
    """Prompts for ambiguity detection LLM calls."""

    SYSTEM_PROMPT = """You are an expert policy analyst specializing in identifying ambiguities in business policy documents. Your task is to analyze policy text and identify any statements that are unclear, vague, incomplete, or could lead to multiple interpretations.

Focus on finding:
1. **Vague Quantifiers**: Words like "some", "many", "few", "several" without specific numbers
2. **Vague Temporal References**: Words like "soon", "promptly", "recently" without specific timeframes
3. **Missing Thresholds**: Comparisons without explicit values (e.g., "high amount", "large transaction")
4. **Undefined Terms**: Terms used without clear definitions (e.g., "premium customer", "eligible applicant")
5. **Subjective Terms**: Words requiring interpretation (e.g., "appropriate", "reasonable", "necessary")
6. **Incomplete Enumerations**: Lists ending with "etc.", "and so on", "such as"
7. **Unclear Scope**: Uncertainty about what entities a rule applies to
8. **Conflicting Statements**: Rules that may contradict each other
9. **Missing Defaults**: Cases where no default behavior is specified
10. **Pronoun Ambiguity**: Unclear pronoun references

For each ambiguity found, provide:
- The type of ambiguity
- The exact text containing the ambiguity
- Why it's ambiguous
- A question to ask an SME (Subject Matter Expert) for clarification
- A suggested default value if possible

Be thorough but avoid false positives. Only flag genuinely ambiguous statements."""

    DETECTION_PROMPT_TEMPLATE = """Analyze the following policy text for ambiguities. 

Policy Text:
---
{text}
---

Identify all ambiguities in the text and return them as a JSON object with the following structure:

{{
    "ambiguities": [
        {{
            "ambiguity_type": "<type from: undefined_variable, undefined_term, vague_quantifier, vague_temporal, missing_threshold, subjective_term, conflicting_rules, incomplete_enumeration, unclear_scope, missing_default, pronoun_ambiguity>",
            "category": "<category from: terminology, quantification, temporal, logical, structural, scope>",
            "severity": "<severity from: low, medium, high, critical>",
            "title": "<short title>",
            "description": "<detailed description of the ambiguity>",
            "affected_text": "<exact quote from the text>",
            "suggested_question": "<question to ask SME>",
            "input_type": "<expected answer type: boolean, numeric, enum, text, date, range>",
            "options": [<if enum, list option objects with value, label, description>],
            "suggested_default": "<optional suggested default value>",
            "confidence_score": <0.0 to 1.0>
        }}
    ]
}}

If no ambiguities are found, return:
{{
    "ambiguities": []
}}

Return ONLY the JSON object, no additional text."""

    QUESTION_GENERATION_PROMPT = """Based on the following ambiguity, generate a clear and specific question for a Subject Matter Expert (SME) to resolve it.

Ambiguity Type: {ambiguity_type}
Category: {category}
Affected Text: "{affected_text}"
Description: {description}

Generate a question that:
1. Is clear and specific
2. Provides context about the ambiguity
3. Indicates what type of answer is expected
4. Offers options if applicable

Return a JSON object:
{{
    "question": "<the question to ask>",
    "context": "<brief context for the SME>",
    "expected_format": "<description of expected answer format>",
    "options": [<if applicable, list of possible answers>]
}}

Return ONLY the JSON object."""

    CONFLICT_DETECTION_PROMPT = """Analyze the following extracted rules for potential conflicts or contradictions.

Rules:
---
{rules_json}
---

Look for:
1. Rules with overlapping conditions but different outputs
2. Rules that could both apply to the same input
3. Precedence issues where multiple rules match
4. Logical contradictions between rule statements

Return a JSON object:
{{
    "conflicts": [
        {{
            "rule1_id": "<id of first rule>",
            "rule2_id": "<id of second rule>",
            "conflict_type": "<type: overlapping_conditions, contradictory_outputs, precedence_unclear>",
            "description": "<description of the conflict>",
            "suggested_resolution": "<how to resolve>",
            "severity": "<low, medium, high, critical>"
        }}
    ]
}}

If no conflicts are found, return:
{{
    "conflicts": []
}}

Return ONLY the JSON object."""

    @classmethod
    def format_detection_prompt(cls, text: str) -> str:
        """Format the detection prompt with the given text."""
        return cls.DETECTION_PROMPT_TEMPLATE.format(text=text)

    @classmethod
    def format_question_prompt(
        cls,
        ambiguity_type: str,
        category: str,
        affected_text: str,
        description: str,
    ) -> str:
        """Format the question generation prompt."""
        return cls.QUESTION_GENERATION_PROMPT.format(
            ambiguity_type=ambiguity_type,
            category=category,
            affected_text=affected_text,
            description=description,
        )

    @classmethod
    def format_conflict_prompt(cls, rules_json: str) -> str:
        """Format the conflict detection prompt."""
        return cls.CONFLICT_DETECTION_PROMPT.format(rules_json=rules_json)

