"""
Drools DRL importer for round-trip editing.
Parses existing DRL files into DRLFile objects.
"""

import re
from typing import Any

from config import get_logger
from models.drools import (
    DRLFile,
    DroolsAction,
    DroolsCondition,
    DroolsDialect,
    DroolsImport,
    DroolsRule,
    DroolsTypeDeclaration,
)

logger = get_logger(__name__)


class DroolsImporter:
    """
    Imports Drools DRL files into DRLFile objects.
    Supports round-trip editing by parsing existing DRL files.
    """

    def __init__(self) -> None:
        """Initialize the Drools importer."""
        pass

    def parse_drl(self, drl_content: str) -> DRLFile:
        """
        Parse DRL content into a DRLFile object.

        Args:
            drl_content: DRL file content as string

        Returns:
            DRLFile object

        Raises:
            ValueError: If DRL is invalid or cannot be parsed
        """
        lines = drl_content.split("\n")
        
        # Parse package
        package_name = self._parse_package(lines)
        
        # Parse imports
        imports = self._parse_imports(lines)
        
        # Parse globals (if any)
        globals_list = self._parse_globals(lines)
        
        # Parse type declarations
        type_declarations = self._parse_type_declarations(lines)
        
        # Parse functions (if any)
        functions = []  # Simplified - full function parsing would be more complex
        
        # Parse queries (if any)
        queries = []  # Simplified
        
        # Parse rules
        rules = self._parse_rules(lines)
        
        return DRLFile(
            package_name=package_name,
            imports=imports,
            globals=globals_list,
            type_declarations=type_declarations,
            functions=functions,
            queries=queries,
            rules=rules,
        )

    def _parse_package(self, lines: list[str]) -> str:
        """Parse package declaration."""
        for line in lines:
            line = line.strip()
            if line.startswith("package "):
                package = line.replace("package", "").strip().rstrip(";")
                return package
        return ""

    def _parse_imports(self, lines: list[str]) -> list[DroolsImport]:
        """Parse import statements."""
        imports = []
        for line in lines:
            line = line.strip()
            if line.startswith("import "):
                import_stmt = line.replace("import", "").strip().rstrip(";")
                # Handle static imports
                is_static = "static" in import_stmt
                if is_static:
                    import_stmt = import_stmt.replace("static", "").strip()
                
                # Handle function imports
                is_function = import_stmt.endswith(".*")
                if is_function:
                    import_stmt = import_stmt.rstrip(".*")
                
                imports.append(
                    DroolsImport(
                        class_name=import_stmt,
                        is_static=is_static,
                        is_function=is_function,
                    )
                )
        return imports

    def _parse_globals(self, lines: list[str]) -> list[dict[str, Any]]:
        """Parse global declarations."""
        globals_list = []
        in_global = False
        current_global = None
        
        for line in lines:
            line_stripped = line.strip()
            if line_stripped.startswith("global "):
                parts = line_stripped.replace("global", "").strip().rstrip(";").split()
                if len(parts) >= 2:
                    global_type = parts[0]
                    global_name = parts[1]
                    globals_list.append({
                        "type": global_type,
                        "name": global_name,
                    })
        
        return globals_list

    def _parse_type_declarations(self, lines: list[str]) -> list[DroolsTypeDeclaration]:
        """Parse type declarations (declare ... end)."""
        type_decls = []
        in_declare = False
        declare_start = -1
        declare_name = ""
        declare_fields: dict[str, str] = {}
        
        for i, line in enumerate(lines):
            line_stripped = line.strip()
            
            if line_stripped.startswith("declare "):
                in_declare = True
                declare_start = i
                # Extract type name
                match = re.match(r"declare\s+(\w+)", line_stripped)
                if match:
                    declare_name = match.group(1)
                declare_fields = {}
            
            elif in_declare:
                if line_stripped == "end":
                    # End of declaration
                    type_decls.append(
                        DroolsTypeDeclaration(
                            name=declare_name,
                            fields=declare_fields,
                        )
                    )
                    in_declare = False
                    declare_name = ""
                    declare_fields = {}
                else:
                    # Parse field
                    # Format: field_name : Type
                    field_match = re.match(r"(\w+)\s*:\s*(\S+)", line_stripped)
                    if field_match:
                        field_name = field_match.group(1)
                        field_type = field_match.group(2).rstrip(";")
                        declare_fields[field_name] = field_type
        
        return type_decls

    def _parse_rules(self, lines: list[str]) -> list[DroolsRule]:
        """Parse rule definitions."""
        rules = []
        in_rule = False
        current_rule: dict[str, Any] = {}
        rule_lines: list[str] = []
        rule_start = -1
        
        for i, line in enumerate(lines):
            line_stripped = line.strip()
            
            # Start of rule
            if line_stripped.startswith("rule "):
                if in_rule:
                    # Parse previous rule
                    rule = self._parse_rule_content(current_rule, rule_lines)
                    if rule:
                        rules.append(rule)
                
                # Start new rule
                in_rule = True
                rule_start = i
                rule_lines = []
                current_rule = {}
                
                # Extract rule name
                match = re.match(r'rule\s+"([^"]+)"', line_stripped)
                if not match:
                    match = re.match(r"rule\s+(\w+)", line_stripped)
                if match:
                    current_rule["name"] = match.group(1)
                
                # Parse rule attributes
                if "dialect" in line_stripped:
                    if "mvel" in line_stripped.lower():
                        current_rule["dialect"] = DroolsDialect.MVEL
                    elif "java" in line_stripped.lower():
                        current_rule["dialect"] = DroolsDialect.JAVA
                
                rule_lines.append(line)
            
            elif in_rule:
                rule_lines.append(line)
                
                # End of rule
                if line_stripped == "end":
                    rule = self._parse_rule_content(current_rule, rule_lines)
                    if rule:
                        rules.append(rule)
                    in_rule = False
                    current_rule = {}
                    rule_lines = []
        
        # Handle last rule if file doesn't end with "end"
        if in_rule and current_rule:
            rule = self._parse_rule_content(current_rule, rule_lines)
            if rule:
                rules.append(rule)
        
        return rules

    def _parse_rule_content(
        self,
        rule_meta: dict[str, Any],
        rule_lines: list[str],
    ) -> DroolsRule | None:
        """Parse the content of a rule (when/then blocks)."""
        if "name" not in rule_meta:
            return None
        
        content = "\n".join(rule_lines)
        
        # Extract description (if any)
        description = None
        desc_match = re.search(r'@description\s*\(\s*"([^"]+)"', content)
        if desc_match:
            description = desc_match.group(1)
        
        # Parse when block
        when_match = re.search(r"when\s+(.*?)\s+then", content, re.DOTALL)
        when_content = when_match.group(1) if when_match else ""
        
        # Parse conditions
        conditions = self._parse_conditions(when_content)
        
        # Parse then block
        then_match = re.search(r"then\s+(.*?)(?:\s+end|$)", content, re.DOTALL)
        then_content = then_match.group(1) if then_match else ""
        
        # Parse actions
        actions = self._parse_actions(then_content)
        
        return DroolsRule(
            name=rule_meta["name"],
            description=description,
            dialect=rule_meta.get("dialect", DroolsDialect.MVEL),
            conditions=conditions,
            actions=actions,
        )

    def _parse_conditions(self, when_content: str) -> list[DroolsCondition]:
        """Parse when block conditions."""
        conditions = []
        
        # Split by lines and parse each condition
        lines = [l.strip() for l in when_content.split("\n") if l.strip()]
        
        for line in lines:
            line = line.rstrip(";")
            
            # Pattern: $var : Type(constraints)
            pattern_match = re.match(r'(\$\w+)\s*:\s*(\w+)\s*\((.*?)\)', line)
            if pattern_match:
                binding = pattern_match.group(1)
                pattern_type = pattern_match.group(2)
                constraints = pattern_match.group(3)
                
                # Parse constraints (split by comma or &&)
                constraint_list = [c.strip() for c in re.split(r'[,&]+', constraints) if c.strip()]
                
                conditions.append(
                    DroolsCondition(
                        pattern_type=pattern_type,
                        binding=binding,
                        constraints=constraint_list,
                    )
                )
        
        return conditions

    def _parse_actions(self, then_content: str) -> list[DroolsAction]:
        """Parse then block actions."""
        actions = []
        
        # Split by lines
        lines = [l.strip() for l in then_content.split("\n") if l.strip()]
        
        for line in lines:
            line = line.rstrip(";")
            
            # Detect action type
            if line.startswith("modify("):
                # modify($fact) { ... }
                match = re.match(r"modify\s*\(([^)]+)\)\s*\{([^}]+)\}", line)
                if match:
                    target = match.group(1)
                    code = match.group(2).strip()
                    actions.append(
                        DroolsAction(
                            action_type="modify",
                            target=target,
                            code=code,
                        )
                    )
            elif "=" in line and not line.startswith("//"):
                # Assignment: field = value
                actions.append(
                    DroolsAction(
                        action_type="assign",
                        target="",
                        code=line,
                    )
                )
            elif line.startswith("insert(") or line.startswith("update("):
                # insert/update actions
                actions.append(
                    DroolsAction(
                        action_type="insert" if "insert" in line else "update",
                        target="",
                        code=line,
                    )
                )
        
        return actions

