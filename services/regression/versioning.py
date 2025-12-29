"""
Regression testing with versioning and diff reports.
Tracks rule changes across versions and generates diff reports.
"""

import hashlib
import json
from datetime import datetime
from typing import Any

from config import get_logger
from models.rule import ExtractedRuleBase

logger = get_logger(__name__)


class RuleVersion:
    """Represents a version of a rule set."""

    def __init__(
        self,
        version_id: str,
        timestamp: datetime,
        rules: list[ExtractedRuleBase],
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Initialize a rule version."""
        self.version_id = version_id
        self.timestamp = timestamp
        self.rules = rules
        self.metadata = metadata or {}
        self.rule_hashes = self._compute_rule_hashes()

    def _compute_rule_hashes(self) -> dict[str, str]:
        """Compute hash for each rule based on its content."""
        hashes = {}
        for rule in self.rules:
            # Create a stable representation of the rule
            rule_repr = {
                "name": rule.name,
                "description": rule.description,
                "inputs": [
                    {
                        "name": inp.name,
                        "data_type": inp.data_type.value if hasattr(inp.data_type, "value") else str(inp.data_type),
                        "description": inp.description,
                    }
                    for inp in rule.inputs
                ],
                "outputs": [
                    {
                        "name": out.name,
                        "data_type": out.data_type.value if hasattr(out.data_type, "value") else str(out.data_type),
                        "description": out.description,
                    }
                    for out in rule.outputs
                ],
                "conditions": [
                    {
                        "variable": cond.variable,
                        "operator": cond.operator.value if hasattr(cond.operator, "value") else str(cond.operator),
                        "value": str(cond.value),
                    }
                    for cond in (rule.conditions or [])
                ],
                "calculations": [
                    {
                        "output_variable": calc.output_variable,
                        "expression": calc.expression,
                        "description": calc.description,
                    }
                    for calc in (rule.calculations or [])
                ],
            }
            rule_json = json.dumps(rule_repr, sort_keys=True)
            rule_hash = hashlib.sha256(rule_json.encode()).hexdigest()[:16]
            hashes[rule.name] = rule_hash
        return hashes


class RuleVersionManager:
    """Manages rule versions and generates diff reports."""

    def __init__(self) -> None:
        """Initialize the version manager."""
        self.versions: dict[str, RuleVersion] = {}

    def create_version(
        self,
        rules: list[ExtractedRuleBase],
        version_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> RuleVersion:
        """
        Create a new version of rules.

        Args:
            rules: List of extracted rules
            version_id: Optional version ID (auto-generated if not provided)
            metadata: Optional metadata (document_id, source, etc.)

        Returns:
            RuleVersion object
        """
        if version_id is None:
            version_id = f"v{len(self.versions) + 1}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        version = RuleVersion(
            version_id=version_id,
            timestamp=datetime.now(),
            rules=rules,
            metadata=metadata,
        )

        self.versions[version_id] = version
        logger.info(
            "Created rule version",
            version_id=version_id,
            rule_count=len(rules),
        )

        return version

    def get_version(self, version_id: str) -> RuleVersion | None:
        """Get a specific version by ID."""
        return self.versions.get(version_id)

    def list_versions(self) -> list[RuleVersion]:
        """List all versions sorted by timestamp."""
        return sorted(
            self.versions.values(),
            key=lambda v: v.timestamp,
            reverse=True,
        )

    def compare_versions(
        self,
        version1_id: str,
        version2_id: str,
    ) -> dict[str, Any]:
        """
        Compare two versions and generate a diff report.

        Args:
            version1_id: First version ID (baseline)
            version2_id: Second version ID (comparison)

        Returns:
            Diff report with added, removed, and modified rules
        """
        v1 = self.get_version(version1_id)
        v2 = self.get_version(version2_id)

        if not v1 or not v2:
            raise ValueError(f"One or both versions not found: {version1_id}, {version2_id}")

        # Create rule maps by name
        rules1 = {rule.name: rule for rule in v1.rules}
        rules2 = {rule.name: rule for rule in v2.rules}

        # Find added rules
        added = [
            {
                "name": rule.name,
                "description": rule.description,
                "hash": v2.rule_hashes.get(rule.name),
            }
            for name, rule in rules2.items()
            if name not in rules1
        ]

        # Find removed rules
        removed = [
            {
                "name": rule.name,
                "description": rule.description,
                "hash": v1.rule_hashes.get(rule.name),
            }
            for name, rule in rules1.items()
            if name not in rules2
        ]

        # Find modified rules
        modified = []
        for name in set(rules1.keys()) & set(rules2.keys()):
            hash1 = v1.rule_hashes.get(name)
            hash2 = v2.rule_hashes.get(name)
            if hash1 != hash2:
                rule1 = rules1[name]
                rule2 = rules2[name]
                modified.append({
                    "name": name,
                    "old_hash": hash1,
                    "new_hash": hash2,
                    "changes": self._compute_rule_changes(rule1, rule2),
                })

        # Find unchanged rules
        unchanged = [
            {
                "name": name,
                "hash": v1.rule_hashes.get(name),
            }
            for name in set(rules1.keys()) & set(rules2.keys())
            if v1.rule_hashes.get(name) == v2.rule_hashes.get(name)
        ]

        return {
            "version1": {
                "id": version1_id,
                "timestamp": v1.timestamp.isoformat(),
                "rule_count": len(v1.rules),
            },
            "version2": {
                "id": version2_id,
                "timestamp": v2.timestamp.isoformat(),
                "rule_count": len(v2.rules),
            },
            "summary": {
                "added": len(added),
                "removed": len(removed),
                "modified": len(modified),
                "unchanged": len(unchanged),
            },
            "added": added,
            "removed": removed,
            "modified": modified,
            "unchanged": unchanged,
        }

    def _compute_rule_changes(
        self,
        rule1: ExtractedRuleBase,
        rule2: ExtractedRuleBase,
    ) -> dict[str, Any]:
        """Compute detailed changes between two rules."""
        changes = {}

        # Compare basic fields
        if rule1.description != rule2.description:
            changes["description"] = {
                "old": rule1.description,
                "new": rule2.description,
            }

        # Compare inputs
        inputs1 = {inp.name: inp for inp in rule1.inputs}
        inputs2 = {inp.name: inp for inp in rule2.inputs}
        if inputs1 != inputs2:
            changes["inputs"] = {
                "added": [inp.name for inp in rule2.inputs if inp.name not in inputs1],
                "removed": [inp.name for inp in rule1.inputs if inp.name not in inputs2],
                "modified": [
                    inp.name
                    for inp in rule2.inputs
                    if inp.name in inputs1 and inputs1[inp.name] != inp
                ],
            }

        # Compare outputs
        outputs1 = {out.name: out for out in rule1.outputs}
        outputs2 = {out.name: out for out in rule2.outputs}
        if outputs1 != outputs2:
            changes["outputs"] = {
                "added": [out.name for out in rule2.outputs if out.name not in outputs1],
                "removed": [out.name for out in rule1.outputs if out.name not in outputs2],
                "modified": [
                    out.name
                    for out in rule2.outputs
                    if out.name in outputs1 and outputs1[out.name] != out
                ],
            }

        # Compare conditions
        conditions1 = rule1.conditions or []
        conditions2 = rule2.conditions or []
        if conditions1 != conditions2:
            changes["conditions"] = {
                "old_count": len(conditions1),
                "new_count": len(conditions2),
            }

        # Compare calculations
        calculations1 = rule1.calculations or []
        calculations2 = rule2.calculations or []
        if calculations1 != calculations2:
            changes["calculations"] = {
                "old_count": len(calculations1),
                "new_count": len(calculations2),
            }

        return changes

    def generate_diff_report(
        self,
        version1_id: str,
        version2_id: str,
        format: str = "json",
    ) -> str:
        """
        Generate a formatted diff report.

        Args:
            version1_id: Baseline version ID
            version2_id: Comparison version ID
            format: Output format ("json", "markdown", "csv")

        Returns:
            Formatted diff report
        """
        diff = self.compare_versions(version1_id, version2_id)

        if format == "json":
            return json.dumps(diff, indent=2)
        elif format == "markdown":
            return self._format_markdown_diff(diff)
        elif format == "csv":
            return self._format_csv_diff(diff)
        else:
            raise ValueError(f"Unsupported format: {format}")

    def _format_markdown_diff(self, diff: dict[str, Any]) -> str:
        """Format diff as Markdown."""
        lines = [
            "# Rule Version Comparison Report",
            "",
            f"**Baseline:** {diff['version1']['id']} ({diff['version1']['timestamp']})",
            f"**Comparison:** {diff['version2']['id']} ({diff['version2']['timestamp']})",
            "",
            "## Summary",
            "",
            f"- **Added:** {diff['summary']['added']} rules",
            f"- **Removed:** {diff['summary']['removed']} rules",
            f"- **Modified:** {diff['summary']['modified']} rules",
            f"- **Unchanged:** {diff['summary']['unchanged']} rules",
            "",
        ]

        if diff["added"]:
            lines.append("## Added Rules")
            lines.append("")
            for rule in diff["added"]:
                lines.append(f"- **{rule['name']}**: {rule.get('description', 'No description')}")
            lines.append("")

        if diff["removed"]:
            lines.append("## Removed Rules")
            lines.append("")
            for rule in diff["removed"]:
                lines.append(f"- **{rule['name']}**: {rule.get('description', 'No description')}")
            lines.append("")

        if diff["modified"]:
            lines.append("## Modified Rules")
            lines.append("")
            for rule in diff["modified"]:
                lines.append(f"### {rule['name']}")
                for field, change in rule["changes"].items():
                    if isinstance(change, dict) and "old" in change:
                        lines.append(f"- **{field}**:")
                        lines.append(f"  - Old: {change['old']}")
                        lines.append(f"  - New: {change['new']}")
                    elif isinstance(change, dict):
                        lines.append(f"- **{field}**: {json.dumps(change, indent=2)}")
                lines.append("")

        return "\n".join(lines)

    def _format_csv_diff(self, diff: dict[str, Any]) -> str:
        """Format diff as CSV."""
        import csv
        from io import StringIO

        output = StringIO()
        writer = csv.writer(output)

        # Header
        writer.writerow(["Change Type", "Rule Name", "Description", "Details"])

        # Added rules
        for rule in diff["added"]:
            writer.writerow([
                "ADDED",
                rule["name"],
                rule.get("description", ""),
                "",
            ])

        # Removed rules
        for rule in diff["removed"]:
            writer.writerow([
                "REMOVED",
                rule["name"],
                rule.get("description", ""),
                "",
            ])

        # Modified rules
        for rule in diff["modified"]:
            changes_str = json.dumps(rule["changes"])
            writer.writerow([
                "MODIFIED",
                rule["name"],
                "",
                changes_str,
            ])

        return output.getvalue()








