"""
PDF Report Service — replaces Java RepositoryPdfService.
Generates professional PDF reports using ReportLab + Matplotlib.
"""

import io
import logging
from datetime import datetime
from typing import Any, Dict, Optional
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, KeepTogether
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT

logger = logging.getLogger(__name__)

# Color palette
PRIMARY = colors.HexColor("#1a1a2e")
ACCENT = colors.HexColor("#0f3460")
GREEN = colors.HexColor("#16213e")
GOLD = colors.HexColor("#e94560")
LIGHT_BG = colors.HexColor("#f8f9fa")
WHITE = colors.white
DARK_TEXT = colors.HexColor("#2d2d2d")
GRAY = colors.HexColor("#6c757d")

GRADE_COLORS = {
    "A+": colors.HexColor("#28a745"),
    "A":  colors.HexColor("#28a745"),
    "B":  colors.HexColor("#17a2b8"),
    "C":  colors.HexColor("#ffc107"),
    "D":  colors.HexColor("#fd7e14"),
    "F":  colors.HexColor("#dc3545"),
}

PRIORITY_COLORS = {
    "CRITICAL": colors.HexColor("#dc3545"),
    "HIGH":     colors.HexColor("#fd7e14"),
    "MEDIUM":   colors.HexColor("#ffc107"),
    "LOW":      colors.HexColor("#28a745"),
}


def generate_pdf(snapshot: Dict[str, Any], record: Any) -> bytes:
    """Generate a PDF report for the analysis and return as bytes."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm,
        topMargin=2*cm, bottomMargin=2*cm,
        title=f"RepoDoctor Report — {record.repository_name}"
    )

    styles = getSampleStyleSheet()
    story = []

    repo = snapshot.get("repository", {})
    overall = snapshot.get("overall", {})
    recommendations = snapshot.get("recommendations", [])

    # ── Header ──────────────────────────────────────────────
    repo_owner = repo.get("owner") or getattr(record, "owner", "") or ""
    repo_name = (
        repo.get("repository")
        or repo.get("repository_name")
        or getattr(record, "repository_name", "")
        or ""
    )
    story.append(_h1("RepoDoctor Analysis Report", styles))
    story.append(Spacer(1, 0.3*cm))
    story.append(_para(
        f"<b>{xml_escape(str(repo_owner))}/{xml_escape(str(repo_name))}</b> — "
        f"Generated {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}",
        styles, size=10, color=GRAY
    ))
    story.append(HRFlowable(width="100%", thickness=2, color=ACCENT, spaceAfter=12))

    # ── Overall Score ────────────────────────────────────────
    score = overall.get("score", getattr(record, "overall_score", 0) or 0)
    grade = overall.get("grade", getattr(record, "grade", "F") or "F")
    health = (
        overall.get("repositoryHealth")
        or overall.get("health")
        or getattr(record, "repository_health", "UNKNOWN")
        or "UNKNOWN"
    )
    grade_color = GRADE_COLORS.get(grade, DARK_TEXT)

    overall_table = Table(
        [[
            Paragraph(f'<font color="#{_hex(grade_color)}"><b>{xml_escape(str(grade))}</b></font>', _bold_style(56, TA_CENTER)),
            Paragraph(f'<b>{score}/100</b><br/><font size="11">{xml_escape(str(health))}</font>', _bold_style(28, TA_CENTER)),
        ]],
        colWidths=[4*cm, 12*cm]
    )
    overall_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), LIGHT_BG),
        ("BACKGROUND", (1, 0), (1, 0), PRIMARY),
        ("TEXTCOLOR", (1, 0), (1, 0), WHITE),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [LIGHT_BG, PRIMARY]),
        ("BOX", (0, 0), (-1, -1), 1, ACCENT),
        ("TOPPADDING", (0, 0), (-1, -1), 16),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 16),
    ]))
    story.append(overall_table)
    story.append(Spacer(1, 0.5*cm))

    # ── Repository Info ──────────────────────────────────────
    story.append(_h2("Repository Information", styles))
    info_data = [
        ["Field", "Value"],
        ["URL", str(repo.get("repositoryUrl") or repo.get("repository_url") or getattr(record, "repository_url", "") or "")],
        ["Language", str(repo.get("language") or "N/A")],
        ["License", str(repo.get("license") or "None")],
        ["Stars", str(repo.get("stars") if repo.get("stars") is not None else 0)],
        ["Forks", str(repo.get("forks") if repo.get("forks") is not None else 0)],
        ["Open Issues", str(repo.get("openIssues") if repo.get("openIssues") is not None else (repo.get("open_issues") or 0))],
        ["Default Branch", str(repo.get("defaultBranch") or repo.get("default_branch") or "main")],
        ["Last Updated", str(repo.get("lastUpdated") or repo.get("updated_at") or "Unknown")],
        ["Archived", "Yes" if repo.get("archived") else "No"],
    ]
    story.append(_make_table(info_data))
    story.append(Spacer(1, 0.5*cm))

    # ── Dimension Scores ────────────────────────────────────
    story.append(_h2("Dimension Score Breakdown", styles))
    dim_keys = [
        (("hygiene",), "Hygiene"),
        (("readme",), "README"),
        (("structure",), "Project Structure"),
        (("commitQuality", "commit_quality"), "Commit Quality"),
        (("documentation",), "Documentation"),
        (("codeQuality", "code_quality"), "Code Quality"),
    ]
    dim_data = [["Dimension", "Score", "Weight", "Status"]]
    for keys, label in dim_keys:
        dim = None
        for k in keys:
            if snapshot.get(k):
                dim = snapshot.get(k)
                break
        if dim:
            dim_data.append([
                label,
                str(dim.get("score", "N/A")),
                f"{round((dim.get('weight') or 0) * 100, 1)}%",
                str(dim.get("status", "UNKNOWN")),
            ])
    story.append(_make_table(dim_data, header_color=ACCENT))
    story.append(Spacer(1, 0.5*cm))

    # ── Recommendations ─────────────────────────────────────
    if recommendations:
        story.append(_h2("Actionable Recommendations", styles))
        for i, rec in enumerate(recommendations[:10], 1):
            priority = str(rec.get("priority", "LOW"))
            p_color = PRIORITY_COLORS.get(priority, GRAY)
            title = xml_escape(str(rec.get("title", "")))
            desc = xml_escape(str(rec.get("description", "")))
            story.append(KeepTogether([
                _para(
                    f'<font color="#{_hex(p_color)}"><b>[{xml_escape(priority)}]</b></font> '
                    f'<b>{i}. {title}</b>',
                    styles, size=11
                ),
                _para(desc, styles, size=10, color=DARK_TEXT),
                Spacer(1, 0.2*cm),
            ]))

    # ── Build PDF ───────────────────────────────────────────
    doc.build(story)
    return buffer.getvalue()


def _h1(text: str, styles) -> Paragraph:
    style = ParagraphStyle("h1", fontSize=20, fontName="Helvetica-Bold",
                           textColor=PRIMARY, spaceAfter=6, spaceBefore=6)
    return Paragraph(text, style)


def _h2(text: str, styles) -> Paragraph:
    style = ParagraphStyle("h2", fontSize=13, fontName="Helvetica-Bold",
                           textColor=ACCENT, spaceAfter=6, spaceBefore=10)
    return Paragraph(text, style)


def _para(text: str, styles, size: int = 10, color=None) -> Paragraph:
    style = ParagraphStyle(
        "custom", fontSize=size,
        textColor=color or DARK_TEXT,
        spaceAfter=4, leading=size * 1.4
    )
    return Paragraph(text, style)


def _bold_style(size: int, align=TA_LEFT) -> ParagraphStyle:
    return ParagraphStyle("bold", fontSize=size, fontName="Helvetica-Bold",
                           alignment=align, leading=size * 1.2)


def _make_table(data, header_color=PRIMARY):
    col_widths = [5*cm] + [14*cm / max(len(data[0]) - 1, 1)] * (len(data[0]) - 1)
    t = Table(data, colWidths=col_widths)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), header_color),
        ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 10),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, LIGHT_BG]),
        ("FONTSIZE", (0, 1), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#dee2e6")),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]
    t.setStyle(TableStyle(style))
    return t


def _hex(color) -> str:
    try:
        r = int(color.red * 255)
        g = int(color.green * 255)
        b = int(color.blue * 255)
        return f"{r:02x}{g:02x}{b:02x}"
    except Exception:
        return "000000"
