"""
Hygiene Analyzer — replaces Java RepositoryHygieneService.
Checks for README, .gitignore, license, CI/CD, dirty files, etc.
"""

import logging
from typing import Any, Dict, List, Optional
from app.models.schemas import AnalysisStatus, DimensionResult
from app.services.utils import get_matched_vendor_or_build_path

logger = logging.getLogger(__name__)


def analyze_hygiene(repository_tree: Dict[str, Any], repository_type: str) -> DimensionResult:
    tree: List[Dict[str, Any]] = repository_tree.get("tree", [])

    if not isinstance(tree, list):
        return DimensionResult.fetch_failed("Repository tree is malformed or unavailable")

    if not tree:
        return DimensionResult.not_analyzable("Repository tree is empty")

    truncated: bool = repository_tree.get("truncated", False)
    status = AnalysisStatus.PARTIAL if truncated else AnalysisStatus.SUCCESS
    confidence = 0.6 if truncated else 1.0

    # Flags
    has_readme = has_gitignore = has_license = has_actions = False
    has_security = has_templates = has_dependabot = has_codeowners = False
    has_dirty_files = False

    issues: List[str] = []
    evidence: List[str] = []
    explicit_dirty_files: List[str] = []
    bulk_dirty_dirs: Dict[str, int] = {}

    is_personal = repository_type in ("PORTFOLIO", "HTML_CSS", "JUPYTER_NOTEBOOK")

    for item in tree:
        path: str = item.get("path", "")
        lower = path.lower()

        if lower in ("readme.md", "readme"):
            has_readme = True
        if lower == ".gitignore":
            has_gitignore = True
        if lower in ("license", "license.md"):
            has_license = True
        if lower.startswith(".github/workflows/") or lower == ".travis.yml":
            has_actions = True
        if lower in ("security.md", ".github/security.md"):
            has_security = True
        if "issue_template" in lower or "pull_request_template" in lower:
            has_templates = True
        if lower == ".github/dependabot.yml":
            has_dependabot = True
        if lower in ("codeowners", ".github/codeowners"):
            has_codeowners = True

        # Dirty files detection
        vendor_dir = get_matched_vendor_or_build_path(path)
        if vendor_dir:
            has_dirty_files = True
            bulk_dirty_dirs[vendor_dir] = bulk_dirty_dirs.get(vendor_dir, 0) + 1
        elif any(lower.endswith(ext) for ext in
                 (".pyc", ".class", ".log", ".tmp", ".bak", ".mv.db", ".trace.db", ".h2.db")) \
                or lower == ".env":
            has_dirty_files = True
            explicit_dirty_files.append(path)
            issues.append(f"Dirty file committed: {path}")

    for dir_name, count in bulk_dirty_dirs.items():
        msg = f"{dir_name}/ ({count} files committed)"
        explicit_dirty_files.append(msg)
        issues.append(f"Bulk dirty directory committed: {msg}")

    reasons: List[str] = []
    score_presence = score_completeness = score_quality = 0

    # Presence scoring
    if has_readme:
        score_presence += 15
        evidence.append("README found.")
        reasons.append("✔ README detected")
    else:
        issues.append("Missing README.")
        reasons.append("✘ Missing README")

    if has_gitignore:
        score_presence += 15
        evidence.append(".gitignore found.")
        reasons.append("✔ .gitignore detected")
    else:
        issues.append("Missing .gitignore.")
        reasons.append("✘ Missing .gitignore")

    if has_license:
        score_presence += 10
        evidence.append("License found.")
        reasons.append("✔ License detected")

    if not has_dirty_files:
        score_quality += 20
        evidence.append("No dirty files or secrets (.env, pycache, etc.) committed.")
        reasons.append("✔ No dirty/generated files committed")
    else:
        reasons.append(f"✘ Dirty/generated files committed ({len(explicit_dirty_files)})")

    # Context-aware scoring
    if is_personal:
        score_completeness += 20
        score_quality += 20
        evidence.append("Portfolio/Personal repo logic applied. Advanced OSS hygiene not required.")
        reasons.append("✔ Adjusted expectations for personal/portfolio repo")
    else:
        is_enterprise = len(tree) > 200 or has_dependabot or has_codeowners or has_security

        if has_actions:
            score_completeness += 10
            evidence.append("CI/CD pipeline (e.g. GitHub Actions) detected.")
            reasons.append("✔ CI/CD pipeline detected")
        elif is_enterprise:
            reasons.append("✘ No CI/CD pipeline detected in a large codebase")
        else:
            score_completeness += 10
            reasons.append("ℹ No CI/CD pipeline, but not strictly required for small repos")

        score_completeness += 5  # security — free points if missing
        if has_security:
            evidence.append("Security policy detected.")
            reasons.append("✔ SECURITY.md detected")

        score_completeness += 5  # templates — free points
        if has_templates:
            evidence.append("Issue/PR templates detected.")
            reasons.append("✔ Issue/PR templates detected")

        score_quality += 10  # dependabot — free points
        if has_dependabot:
            evidence.append("Dependabot / Dependency management detected.")
            reasons.append("✔ Dependency management (Dependabot) detected")

        score_quality += 10  # codeowners — free points
        if has_codeowners:
            evidence.append("CODEOWNERS detected.")
            reasons.append("✔ CODEOWNERS detected")

    total_score = min(100, score_presence + score_completeness + score_quality)

    details = {
        "Score Breakdown": {
            "Presence": score_presence,
            "Completeness": score_completeness,
            "Quality": score_quality,
        },
        "reasons": reasons,
        "dirtyFilesFound": has_dirty_files,
        "dirtyFiles": explicit_dirty_files,
    }

    return DimensionResult(
        status=status,
        score=total_score,
        confidence=confidence,
        confidence_reason=(
            "Repository tree was truncated by GitHub API (100k+ limit)"
            if truncated else "Repository is fully analyzed"
        ),
        status_reason="Repository tree is truncated by GitHub API limit" if truncated else None,
        total_candidate_item_count=len(tree),
        analyzed_item_count=len(tree),
        failed_item_count=0,
        evidence=evidence,
        issues=issues,
        details=details,
    )
