"""
Export reports for ambiguity detection and rule analysis.
Supports PDF and CSV formats.
"""

import csv
from datetime import datetime
from io import BytesIO, StringIO
from typing import Any

from config import get_logger
from models.ambiguity import AmbiguityDetection

logger = get_logger(__name__)


class ReportExporter:
    """Exports ambiguity and rule analysis reports."""

    def export_ambiguity_csv(
        self,
        ambiguities: list[AmbiguityDetection],
        include_resolved: bool = False,
    ) -> str:
        """
        Export ambiguities as CSV.

        Args:
            ambiguities: List of ambiguity detections
            include_resolved: Whether to include resolved ambiguities

        Returns:
            CSV content as string
        """
        output = StringIO()
        writer = csv.writer(output)

        # Header
        writer.writerow([
            "ID",
            "Type",
            "Category",
            "Severity",
            "Text Snippet",
            "Location",
            "Resolution Status",
            "Resolution Value",
            "Detected At",
        ])

        # Data rows
        for amb in ambiguities:
            if not include_resolved and amb.resolution:
                continue

            writer.writerow([
                amb.id,
                amb.ambiguity_type.value if hasattr(amb.ambiguity_type, "value") else str(amb.ambiguity_type),
                amb.category.value if hasattr(amb.category, "value") else str(amb.category),
                amb.severity.value if hasattr(amb.severity, "value") else str(amb.severity),
                amb.text_snippet[:100] if amb.text_snippet else "",
                f"{amb.source_anchor.document_id}:{amb.source_anchor.chunk_ids[0]}" if amb.source_anchor and amb.source_anchor.chunk_ids else "",
                "RESOLVED" if amb.resolution else "UNRESOLVED",
                amb.resolution.resolution_value if amb.resolution else "",
                amb.detected_at.isoformat() if amb.detected_at else "",
            ])

        return output.getvalue()

    def export_ambiguity_pdf(
        self,
        ambiguities: list[AmbiguityDetection],
        title: str = "Ambiguity Detection Report",
        include_resolved: bool = False,
    ) -> bytes:
        """
        Export ambiguities as PDF.

        Args:
            ambiguities: List of ambiguity detections
            title: Report title
            include_resolved: Whether to include resolved ambiguities

        Returns:
            PDF content as bytes
        """
        try:
            from reportlab.lib import colors
            from reportlab.lib.pagesizes import letter
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.lib.units import inch
            from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

            buffer = BytesIO()
            doc = SimpleDocTemplate(buffer, pagesize=letter)
            story = []
            styles = getSampleStyleSheet()

            # Title
            title_style = styles["Heading1"]
            story.append(Paragraph(title, title_style))
            story.append(Spacer(1, 0.2 * inch))

            # Summary
            unresolved = [a for a in ambiguities if not a.resolution]
            resolved = [a for a in ambiguities if a.resolution]
            
            summary_data = [
                ["Total Ambiguities", str(len(ambiguities))],
                ["Unresolved", str(len(unresolved))],
                ["Resolved", str(len(resolved))],
            ]
            summary_table = Table(summary_data, colWidths=[3 * inch, 2 * inch])
            summary_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.grey),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 12),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 12),
                ("BACKGROUND", (0, 1), (-1, -1), colors.beige),
                ("GRID", (0, 0), (-1, -1), 1, colors.black),
            ]))
            story.append(summary_table)
            story.append(Spacer(1, 0.3 * inch))

            # Ambiguities table
            if include_resolved:
                display_ambiguities = ambiguities
            else:
                display_ambiguities = unresolved

            if display_ambiguities:
                # Table header
                table_data = [[
                    "ID",
                    "Type",
                    "Severity",
                    "Text Snippet",
                    "Status",
                ]]

                # Table rows
                for amb in display_ambiguities:
                    table_data.append([
                        amb.id[:8],
                        amb.ambiguity_type.value if hasattr(amb.ambiguity_type, "value") else str(amb.ambiguity_type),
                        amb.severity.value if hasattr(amb.severity, "value") else str(amb.severity),
                        (amb.text_snippet[:50] + "...") if amb.text_snippet and len(amb.text_snippet) > 50 else (amb.text_snippet or ""),
                        "RESOLVED" if amb.resolution else "UNRESOLVED",
                    ])

                table = Table(table_data, colWidths=[1 * inch, 1.5 * inch, 1 * inch, 2.5 * inch, 1 * inch])
                table.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.grey),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                    ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, 0), 10),
                    ("BOTTOMPADDING", (0, 0), (-1, 0), 12),
                    ("BACKGROUND", (0, 1), (-1, -1), colors.beige),
                    ("GRID", (0, 0), (-1, -1), 1, colors.black),
                    ("FONTSIZE", (0, 1), (-1, -1), 8),
                ]))
                story.append(table)

            # Footer
            story.append(Spacer(1, 0.3 * inch))
            footer_text = f"Generated on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
            story.append(Paragraph(footer_text, styles["Normal"]))

            # Build PDF
            doc.build(story)
            pdf_bytes = buffer.getvalue()
            buffer.close()

            return pdf_bytes

        except ImportError:
            logger.warning("reportlab not installed, cannot generate PDF")
            # Return a simple text-based report
            return self._generate_text_report(ambiguities, title, include_resolved).encode("utf-8")

    def _generate_text_report(
        self,
        ambiguities: list[AmbiguityDetection],
        title: str,
        include_resolved: bool,
    ) -> str:
        """Generate a simple text-based report when PDF library is not available."""
        lines = [
            title,
            "=" * len(title),
            "",
            f"Generated: {datetime.now().isoformat()}",
            "",
        ]

        unresolved = [a for a in ambiguities if not a.resolution]
        resolved = [a for a in ambiguities if a.resolution]

        lines.extend([
            "Summary:",
            f"  Total Ambiguities: {len(ambiguities)}",
            f"  Unresolved: {len(unresolved)}",
            f"  Resolved: {len(resolved)}",
            "",
        ])

        if include_resolved:
            display_ambiguities = ambiguities
        else:
            display_ambiguities = unresolved

        if display_ambiguities:
            lines.append("Ambiguities:")
            for amb in display_ambiguities:
                lines.extend([
                    f"  - {amb.id}: {amb.ambiguity_type} ({amb.severity})",
                    f"    Text: {amb.text_snippet[:100] if amb.text_snippet else 'N/A'}",
                    f"    Status: {'RESOLVED' if amb.resolution else 'UNRESOLVED'}",
                    "",
                ])

        return "\n".join(lines)








