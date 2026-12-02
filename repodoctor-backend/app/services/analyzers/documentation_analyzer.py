"""
Documentation Quality Analyzer — replaces Java DocumentationQualityAnalyzerService.
Fetches source files in parallel and checks comment/docstring density.
"""

import json
import re
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List
from app.models.schemas import AnalysisStatus, DimensionResult
import app.services.github_service as github_service

logger = logging.getLogger(__name__)

MAX_FILES = 50
SOURCE_EXTENSIONS = {".java", ".py", ".js", ".ts", ".jsx", ".tsx",
                     ".go", ".cs", ".cpp", ".c", ".php", ".rb", ".ipynb"}


def analyze_documentation(
    owner: str,
    repository: str,
    branch: str,
    useful_files: List[str],
    repository_type: str,
) -> DimensionResult:
    source_files = [f for f in useful_files if _is_source_file(f)][:MAX_FILES]
    docs_files = [f for f in useful_files
                  if "/docs/" in f.lower() or f.lower().endswith(".md")]

    if not source_files and not docs_files:
        return DimensionResult.not_analyzable("No source files or documentation files found.")

    score_presence = score_completeness = score_quality = 0
    evidence: List[str] = []
    reasons: List[str] = []

    if docs_files:
        score_presence += 15
        evidence.append("Dedicated documentation files/folders found.")
        reasons.append("✔ Dedicated documentation files/folders found")
    else:
        reasons.append("✘ No dedicated documentation files found")

    files_with_comments = total_doc_lines = total_code_lines = fetch_failed = files_analyzed = 0
    large_undocumented: List[str] = []

    is_notebook = repository_type == "JUPYTER_NOTEBOOK"

    # Fetch files in parallel
    file_contents: Dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {
            executor.submit(github_service.get_raw_file_content, owner, repository, branch, f): f
            for f in source_files
        }
        for future in as_completed(futures):
            f = futures[future]
            try:
                content = future.result()
                if content and content.strip():
                    file_contents[f] = content
                else:
                    fetch_failed += 1
            except Exception:
                fetch_failed += 1

    for file_path, content in file_contents.items():
        files_analyzed += 1
        if file_path.lower().endswith(".ipynb"):
            doc_lines, code_lines = _analyze_notebook(content)
            if doc_lines > 0:
                files_with_comments += 1
            total_doc_lines += doc_lines
            total_code_lines += code_lines
        else:
            doc_lines, code_lines = _analyze_source(content)
            if doc_lines > 0:
                files_with_comments += 1
            total_doc_lines += doc_lines
            total_code_lines += code_lines
            if doc_lines == 0 and code_lines > 100:
                large_undocumented.append(file_path)

    if files_analyzed > 0:
        ratio = files_with_comments / files_analyzed
        if ratio >= 0.70:
            score_presence += 15
            evidence.append("Most source files contain inline comments or docstrings.")
            reasons.append("✔ Strong inline comment/docstring presence across files")
        elif ratio >= 0.40:
            score_presence += 10
            evidence.append("Source code contains reasonable inline comments or docstrings.")
            reasons.append("✔ Source code contains reasonable inline comments")
        elif ratio >= 0.15:
            score_presence += 6
            reasons.append("ℹ Moderate inline comment presence; more files could be documented")
        elif ratio > 0:
            score_presence += 3
            reasons.append("ℹ Sparse inline comments across source files")
        else:
            reasons.append("✘ No inline comments or docstrings detected in source files")

        doc_coverage_pct = (
            (total_doc_lines / (total_doc_lines + total_code_lines)) * 100.0
            if total_code_lines > 0 else (100.0 if total_doc_lines > 0 else 0.0)
        )

        if is_notebook:
            if doc_coverage_pct >= 20.0:
                score_completeness += 40
                evidence.append("Healthy ratio of Markdown to Code cells in Notebook.")
                reasons.append("✔ Healthy ratio of Markdown to Code cells")
            elif doc_coverage_pct >= 10.0:
                score_completeness += 30
            elif doc_coverage_pct >= 5.0:
                score_completeness += 20
            elif total_doc_lines > 0:
                score_completeness += 10
        else:
            if doc_coverage_pct >= 15.0:
                score_completeness += 40
                evidence.append("Healthy ratio of comments/docstrings to source lines.")
                reasons.append("✔ Good ratio of comments/docstrings to source lines")
            elif doc_coverage_pct >= 10.0:
                score_completeness += 30
                reasons.append("ℹ Moderate comment-to-code ratio (10-15%)")
            elif doc_coverage_pct >= 5.0:
                score_completeness += 20
                reasons.append("ℹ Low comment-to-code ratio (5-10%)")
            elif total_doc_lines > 0:
                score_completeness += 10
                reasons.append("✘ Very low comment-to-code ratio (<5%)")

        if total_doc_lines > 30:
            score_quality += 15
        elif total_doc_lines > 0:
            score_quality += 5

        non_readme_docs = [f for f in docs_files if not f.lower().endswith("readme.md")]
        if any("/docs/" in f.lower() for f in docs_files) or len(non_readme_docs) >= 2:
            score_quality += 15
            evidence.append("External documentation files detected.")
            reasons.append("✔ External documentation files detected")
        elif len(non_readme_docs) == 1:
            score_quality += 10
        elif len(docs_files) >= 1:
            score_quality += 5

        if large_undocumented:
            score_quality = max(0, score_quality - min(15, len(large_undocumented) * 5))

    elif repository_type == "DOCUMENTATION_REPOSITORY":
        if len(docs_files) > 2:
            score_presence = 30
            score_completeness = 20
            evidence.append("Multiple documentation files detected.")
            reasons.append("✔ Multiple documentation files detected")
            if len(docs_files) >= 5:
                score_completeness += 20
            if any("/docs/" in f.lower() or "/guides/" in f.lower() for f in docs_files):
                score_quality += 30
                evidence.append("Dedicated docs/ hierarchy detected.")
                reasons.append("✔ Dedicated docs hierarchy detected")
            elif len(docs_files) > 10:
                score_quality += 15
        else:
            score_presence = 15
            score_completeness = 10
            score_quality = 0
            reasons.append("✘ Minimal documentation for a docs repository")

    if large_undocumented:
        reasons.append(f"✘ Large undocumented files detected ({len(large_undocumented)})")

    score_presence = min(30, score_presence)
    score_completeness = min(40, score_completeness)
    score_quality = min(30, score_quality)
    total_score = min(98, score_presence + score_completeness + score_quality)

    doc_coverage = 0.0
    if total_code_lines > 0:
        doc_coverage = total_doc_lines / (total_doc_lines + total_code_lines) * 100.0
    elif total_doc_lines > 0:
        doc_coverage = 100.0

    if files_analyzed == 0:
        confidence = 0.1
        confidence_reason = "No documentation-eligible files found"
    else:
        total = files_analyzed + fetch_failed
        confidence = max(0.1, (files_analyzed / total) * min(1.0, files_analyzed / 10.0))
        confidence_reason = f"Successfully parsed {files_analyzed} of {total} valid files"

    details = {
        "Score Breakdown": {
            "Presence": score_presence,
            "Completeness": score_completeness,
            "Quality": score_quality,
        },
        "filesWithComments": files_with_comments,
        "totalDocLines": total_doc_lines,
        "totalCodeLines": total_code_lines,
        "documentationCoverage": round(doc_coverage, 2),
        "largeUndocumentedFiles": large_undocumented,
        "reasons": reasons,
        "needsDocumentationImprovement": bool(
            large_undocumented or (files_analyzed > 0 and doc_coverage < 15.0)
        ),
    }

    return DimensionResult(
        status=AnalysisStatus.SUCCESS,
        score=total_score,
        confidence=confidence,
        confidence_reason=confidence_reason,
        total_candidate_item_count=len(source_files) + len(docs_files),
        analyzed_item_count=files_analyzed,
        failed_item_count=fetch_failed,
        evidence=evidence,
        details=details,
    )


def _is_source_file(path: str) -> bool:
    lower = path.lower()
    return any(lower.endswith(ext) for ext in SOURCE_EXTENSIONS)


def _analyze_source(content: str) -> tuple[int, int]:
    doc_lines = code_lines = 0
    in_block = False
    for line in content.splitlines():
        trimmed = line.strip()
        if not trimmed:
            continue
        if trimmed.startswith("/*") or trimmed.startswith('"""') or trimmed.startswith("'''"):
            if not (trimmed.endswith("*/") or trimmed.endswith('"""') or trimmed.endswith("'''")):
                in_block = True
            doc_lines += 1
            continue
        if in_block:
            if trimmed.endswith("*/") or trimmed.endswith('"""') or trimmed.endswith("'''"):
                in_block = False
            doc_lines += 1
            continue
        if trimmed.startswith("//") or trimmed.startswith("#"):
            doc_lines += 1
            continue
        code_lines += 1
    return doc_lines, code_lines


def _analyze_notebook(content: str) -> tuple[int, int]:
    doc_lines = code_lines = 0
    try:
        root = json.loads(content)
        for cell in root.get("cells", []):
            cell_type = cell.get("cell_type", "")
            source = cell.get("source", [])
            lines = len(source) if isinstance(source, list) else len(str(source).splitlines())
            if cell_type == "markdown":
                doc_lines += lines
            elif cell_type == "code":
                code_lines += lines
    except Exception:
        for match in re.finditer(r'"cell_type":\s*"(markdown|code)"', content):
            if match.group(1) == "markdown":
                doc_lines += 5
            else:
                code_lines += 10
    return doc_lines, code_lines
