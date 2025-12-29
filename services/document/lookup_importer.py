"""
CSV/Excel lookup table importer.
Converts lookup tables into structured data for rule extraction.
"""

import csv
from io import BytesIO, StringIO
from typing import Any

from config import get_logger

logger = get_logger(__name__)


class LookupTableImporter:
    """Imports CSV/Excel lookup tables for rule extraction."""

    def import_csv(
        self,
        csv_content: str | bytes,
        has_header: bool = True,
    ) -> list[dict[str, Any]]:
        """
        Import CSV lookup table.

        Args:
            csv_content: CSV content as string or bytes
            has_header: Whether the CSV has a header row

        Returns:
            List of dictionaries representing rows
        """
        if isinstance(csv_content, bytes):
            csv_content = csv_content.decode("utf-8")

        reader = csv.DictReader(StringIO(csv_content)) if has_header else None

        if reader:
            return list(reader)
        else:
            # No header - use generic column names
            lines = csv_content.strip().split("\n")
            rows = []
            for line in lines:
                values = next(csv.reader([line]))
                rows.append({f"column_{i}": val for i, val in enumerate(values)})
            return rows

    def import_excel(
        self,
        excel_bytes: bytes,
        sheet_name: str | None = None,
        has_header: bool = True,
    ) -> list[dict[str, Any]]:
        """
        Import Excel lookup table.

        Args:
            excel_bytes: Excel file content as bytes
            sheet_name: Optional sheet name (uses first sheet if not specified)
            has_header: Whether the sheet has a header row

        Returns:
            List of dictionaries representing rows
        """
        try:
            import openpyxl

            workbook = openpyxl.load_workbook(BytesIO(excel_bytes), data_only=True)

            if sheet_name:
                sheet = workbook[sheet_name]
            else:
                sheet = workbook.active

            rows = []
            data_rows = list(sheet.iter_rows(values_only=True))

            if not data_rows:
                return []

            if has_header:
                headers = [str(cell) if cell else f"column_{i}" for i, cell in enumerate(data_rows[0])]
                data_rows = data_rows[1:]
            else:
                headers = [f"column_{i}" for i in range(len(data_rows[0]))]

            for row in data_rows:
                if not any(row):  # Skip empty rows
                    continue
                rows.append({headers[i]: str(cell) if cell is not None else "" for i, cell in enumerate(row)})

            return rows

        except ImportError:
            logger.warning("openpyxl not installed, cannot import Excel files")
            raise ValueError("Excel import requires openpyxl library. Install with: pip install openpyxl")
        except Exception as e:
            logger.exception("Excel import failed", error=str(e))
            raise ValueError(f"Failed to import Excel file: {str(e)}")

    def convert_to_rules(
        self,
        lookup_data: list[dict[str, Any]],
        input_columns: list[str],
        output_columns: list[str],
        rule_name_prefix: str = "LookupRule",
    ) -> list[dict[str, Any]]:
        """
        Convert lookup table data into rule-like structures.

        Args:
            lookup_data: List of row dictionaries
            input_columns: Column names to use as inputs
            output_columns: Column names to use as outputs
            rule_name_prefix: Prefix for generated rule names

        Returns:
            List of rule-like dictionaries
        """
        rules = []

        for i, row in enumerate(lookup_data):
            # Extract inputs
            inputs = {}
            for col in input_columns:
                if col in row:
                    inputs[col] = row[col]

            # Extract outputs
            outputs = {}
            for col in output_columns:
                if col in row:
                    outputs[col] = row[col]

            # Create rule structure
            rule = {
                "name": f"{rule_name_prefix}_{i+1}",
                "description": f"Lookup rule from row {i+1}",
                "inputs": [
                    {
                        "name": col,
                        "value": inputs[col],
                        "data_type": self._infer_type(inputs[col]),
                    }
                    for col in input_columns
                    if col in inputs
                ],
                "outputs": [
                    {
                        "name": col,
                        "value": outputs[col],
                        "data_type": self._infer_type(outputs[col]),
                    }
                    for col in output_columns
                    if col in outputs
                ],
                "source": "lookup_table",
                "row_index": i + 1,
            }

            rules.append(rule)

        return rules

    def _infer_type(self, value: str) -> str:
        """Infer data type from string value."""
        if not value or value.strip() == "":
            return "string"

        value = value.strip()

        # Try number
        try:
            float(value)
            if "." in value:
                return "number"
            return "number"
        except ValueError:
            pass

        # Try boolean
        if value.lower() in ("true", "false", "yes", "no", "1", "0"):
            return "boolean"

        # Default to string
        return "string"








