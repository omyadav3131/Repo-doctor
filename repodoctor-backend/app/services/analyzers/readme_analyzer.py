"""
README Analyzer — replaces Java ReadmeAnalyzerService.
Decodes base64 README content and scores it on Presence, Completeness, Quality.
"""

import base64
import re
import logging
from typing import Any, Dict, List, Optional
from app.models.schemas import AnalysisStatus, DimensionResult

logger = logging.getLogger(__name__)


def analyze_readme(readme_data: Optional[Dict[str, Any]], repository_type: str) -> DimensionResult:
    if not readme_data:
        return DimensionResult.not_analyzable("No README file found in the repository")

    # Decode base64 content (same as Java's Base64.getDecoder())
    encoded = readme_data.get("content", "")
    clean = re.sub(r"\s", "", encoded)
    try:
        content = base64.b64decode(clean).decode("utf-8", errors="replace")
    except Exception:
        return DimensionResult.not_analyzable("Failed to decode README content")

    evidence: List[str] = []
    reasons: List[str] = []

    score_presence = score_completeness = score_quality = 0

    # Presence (Max 30)
    score_presence += 15  # exists
    if len(content) > 50:
        score_presence += 15
        evidence.append("README is present and contains some text.")
        reasons.append("✔ README is present and non-empty")
    else:
        evidence.append("README is practically empty.")
        reasons.append("✘ README is practically empty")

    readme_checks: Dict[str, bool] = {}

    if len(content) > 50:
        # Completeness checks (Max 40)
        has_overview = _has_heading(content, "overview", "business problem", "about")
        has_installation = _has_heading(content, "install", "setup", "getting started")
        has_usage = _has_heading(content, "usage", "run", "quickstart", "how to use")
        has_config = _has_heading(content, "env", "config", "environment")
        has_architecture = _has_heading(content, "architecture", "design", "structure", "repository structure")
        has_features = _has_heading(content, "features")
        has_screenshots = _has_heading(content, "screenshot", "dashboard", "ui")
        has_results = _has_heading(content, "result", "model evaluation", "evaluation", "metrics", "performance")
        has_contributing = _has_heading(content, "contributing", "license", "author", "future work")
        has_api_docs = _has_heading(content, "api", "docs", "documentation", "examples", "notebook guide")

        repo_type_upper = (repository_type or "").upper()
        expect_screenshots = repo_type_upper in ("REACT", "VUE", "ANGULAR", "FLUTTER", "PORTFOLIO", "HTML_CSS")
        expect_results = repo_type_upper in ("MACHINE_LEARNING", "DATA_SCIENCE", "JUPYTER_NOTEBOOK", "DATASET_REPOSITORY")

        readme_checks = {
            "Overview / Business Problem": has_overview,
            "Installation instructions": has_installation,
            "Usage examples": has_usage,
            "Configuration details": has_config,
            "Architecture / Features": has_features or has_architecture,
            "Contributing / License": has_contributing,
            "API / Documentation": has_api_docs,
        }
        if expect_screenshots:
            readme_checks["Screenshots / Dashboards"] = has_screenshots
        if expect_results:
            readme_checks["Results / Model Evaluation"] = has_results

        score_per_check = 40.0 / len(readme_checks)
        for key, present in readme_checks.items():
            if present:
                score_completeness += score_per_check
                evidence.append(f"{key} section found.")
                reasons.append(f"✔ {key} documented")
            else:
                if key in ("Installation instructions", "Usage examples"):
                    reasons.append(f"✘ Missing {key.lower()}")

        # Quality (Max 30)
        if len(content) >= 500:
            score_quality += 5
        if len(content) >= 1500:
            score_quality += 5
            reasons.append("✔ Extensive README documentation")

        if _has_code_block(content):
            score_quality += 10
            evidence.append("Code blocks detected.")
            reasons.append("✔ Useful code blocks/snippets included")
        if _has_markdown_link(content):
            score_quality += 5
        if _has_image_or_badge(content):
            score_quality += 5
            evidence.append("Images or badges detected.")
            reasons.append("✔ Images or badges used for presentation")

        if _is_boilerplate(content):
            score_quality -= 20
            evidence.append("README appears to be mostly generated boilerplate.")
            reasons.append("✘ README appears to be unedited boilerplate")

    # Cap sub-scores
    score_presence = max(0, min(30, score_presence))
    score_completeness = max(0, min(40, int(score_completeness)))
    score_quality = max(0, min(30, score_quality))
    total_score = min(98, score_presence + score_completeness + score_quality)

    details = {
        "Score Breakdown": {
            "Presence": score_presence,
            "Completeness": score_completeness,
            "Quality": score_quality,
        },
        "contentLength": len(content),
        "reasons": reasons,
        "readmeChecks": readme_checks,
    }

    return DimensionResult(
        status=AnalysisStatus.SUCCESS,
        score=total_score,
        confidence=max(0.1, min(1.0, len(content) / 750.0)),
        confidence_reason=f"Based on README length ({len(content)} characters)",
        evidence=evidence,
        details=details,
    )


def _has_heading(content: str, *keywords: str) -> bool:
    lines = content.splitlines()
    in_target = False
    for line in lines:
        stripped = line.strip()
        if re.match(r"^#{1,6}\s+", stripped):
            heading_text = re.sub(r"^#{1,6}\s+", "", stripped).lower()
            in_target = any(kw in heading_text for kw in keywords)
        elif in_target and stripped:
            return True
    return False


def _has_code_block(content: str) -> bool:
    if "```" in content:
        return True
    lines = content.splitlines()
    indent_count = 0
    for line in lines:
        if line.startswith("    ") and line.strip():
            indent_count += 1
            if indent_count >= 2:
                return True
        else:
            indent_count = 0
    return False


def _has_markdown_link(content: str) -> bool:
    return bool(re.search(r"\[.*?\]\(.*?\)", content, re.DOTALL))


def _has_image_or_badge(content: str) -> bool:
    return "![" in content or "<img" in content


def _is_boilerplate(content: str) -> bool:
    markers = 0
    boilerplate_patterns = [
        r"\[project_name\]", r"\[Your Project\]", r"<project_name>",
        r"<your_name>", r"<!-- TODO", r"<!-- Add",
    ]
    for pattern in boilerplate_patterns:
        if re.search(pattern, content, re.IGNORECASE):
            markers += 1
    lower = content.lower()
    if "about the project" in lower and "built with" in lower:
        if lower.index("built with") > lower.index("about the project"):
            markers += 1
    return markers >= 2
