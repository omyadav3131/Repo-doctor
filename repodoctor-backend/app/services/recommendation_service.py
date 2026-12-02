"""
Recommendation Service — replaces Java RepositoryRecommendationService.
Generates prioritized, actionable recommendations from dimension results.
"""

from typing import Any, Dict, List, Optional
from app.models.schemas import DimensionResult, Recommendation


def generate_recommendations(
    hygiene: Optional[DimensionResult],
    readme: Optional[DimensionResult],
    structure: Optional[DimensionResult],
    commit_quality: Optional[DimensionResult],
    documentation: Optional[DimensionResult],
    code_quality: Optional[DimensionResult],
    repository_type: str,
) -> List[Recommendation]:
    recs: List[Recommendation] = []

    # ── HYGIENE ──────────────────────────────────────────
    if hygiene and hygiene.details:
        if hygiene.details.get("dirtyFilesFound"):
            dirty = _str_list(hygiene.details, "dirtyFiles")
            recs.append(Recommendation(
                priority="HIGH",
                category="REPOSITORY_HYGIENE",
                title="Clean repository metadata and generated files",
                description="Remove IDE metadata, generated files and unnecessary committed artifacts.",
                affected_items=dirty,
                evidence=f"Detected {len(dirty)} generated/dirty files committed to the repository.",
                example=", ".join(dirty[:3]) + ("..." if len(dirty) > 3 else ""),
                benefit="Prevents merge conflicts, reduces repository size, and improves security.",
                impact_score=15,
            ))

    # ── README ────────────────────────────────────────────
    if readme and readme.details:
        missing = _find_missing_readme_sections(_get_dict(readme.details, "readmeChecks"))
        if missing:
            recs.append(Recommendation(
                priority="HIGH" if len(missing) > 3 else "MEDIUM",
                category="README",
                title="Improve README documentation",
                description=f"Add or improve missing README sections: {', '.join(missing)}.",
                affected_items=missing,
                evidence="Important README sections are missing.",
                example=f"Missing: {', '.join(missing)}",
                benefit="Improves developer onboarding and repository professionalism.",
                impact_score=10,
            ))

    # ── PROJECT STRUCTURE ─────────────────────────────────
    if repository_type == "EMPTY":
        recs.append(Recommendation(
            priority="HIGH",
            category="PROJECT_STRUCTURE",
            title="Initialize the repository",
            description="This repository appears to be completely empty. Start by adding a README, a LICENSE, and your source code.",
            affected_items=[],
            evidence="No files found in the repository.",
            example="File count is 0.",
            benefit="Establishes a base repository layout.",
            impact_score=50,
        ))
    elif repository_type == "README_ONLY":
        recs.append(Recommendation(
            priority="HIGH",
            category="PROJECT_STRUCTURE",
            title="Add meaningful implementation",
            description="This repository only contains a minimal README. Add actual source code, documentation, or project files.",
            affected_items=[],
            evidence="Only README found.",
            example="Source file count is 0.",
            benefit="Provides actual implementation value.",
            impact_score=50,
        ))
    elif structure and structure.details:
        root_clutter_count = _int_val(structure.details, "rootClutterCount")
        if root_clutter_count > 0:
            clutter = _str_list(structure.details, "rootClutter")
            recs.append(Recommendation(
                priority="HIGH" if root_clutter_count >= 10 else "MEDIUM",
                category="PROJECT_STRUCTURE",
                title="Reduce root directory clutter",
                description="Move database utilities, migration scripts and non-essential artifacts into dedicated directories.",
                affected_items=clutter,
                evidence=f"Root directory is cluttered with {root_clutter_count} unstructured files.",
                example=", ".join(clutter[:3]) + ("..." if len(clutter) > 3 else ""),
                benefit="Makes repository navigation significantly easier.",
                impact_score=10,
            ))

        dupe_count = _int_val(structure.details, "duplicateLookingFileCount")
        if dupe_count > 0:
            dupes = _flatten_duplicate_files(structure.details.get("duplicateLookingFiles"))
            recs.append(Recommendation(
                priority="MEDIUM",
                category="PROJECT_STRUCTURE",
                title="Review duplicate-looking files",
                description="Review files with identical names and remove or rename genuinely duplicated implementations.",
                affected_items=dupes,
                evidence=f"Found {dupe_count} potentially duplicated files.",
                example="Duplicates found for: " + ", ".join(dupes[:3]),
                benefit="Reduces confusion and maintenance overhead.",
                impact_score=5,
            ))

        sus_count = _int_val(structure.details, "suspiciousNamedFileCount")
        if sus_count > 0:
            sus_files = _str_list(structure.details, "suspiciousNamedFiles")
            recs.append(Recommendation(
                priority="LOW",
                category="PROJECT_STRUCTURE",
                title="Review suspicious versioned filenames",
                description="Avoid filenames such as v2, final, copy or backup when version control already tracks file history.",
                affected_items=sus_files,
                evidence=f"Found {sus_count} files with versioning suffixes.",
                example=", ".join(sus_files[:3]),
                benefit="Adheres to Git best practices.",
                impact_score=2,
            ))

    # ── COMMIT QUALITY ────────────────────────────────────
    if commit_quality and commit_quality.details and (commit_quality.score is None or commit_quality.score < 100):
        generic_count = _int_val(commit_quality.details, "genericCommitCount")
        if generic_count > 0:
            generic_msgs = _str_list(commit_quality.details, "genericCommitMessages")
            recs.append(Recommendation(
                priority="LOW",
                category="COMMIT_QUALITY",
                title="Use descriptive commit messages",
                description="Replace generic commit messages with clear action-oriented descriptions of the actual change.",
                affected_items=generic_msgs,
                evidence=f"Found {generic_count} generic/vague commits.",
                example="Examples: " + ", ".join(generic_msgs[:3]),
                benefit="Improves project history traceability.",
                impact_score=5,
            ))

        repeated_count = _int_val(commit_quality.details, "repeatedMessageCount")
        if repeated_count > 0:
            repeated_issues = [
                i for i in _str_list(commit_quality.details, "commitIssues")
                if i.startswith("Repeated commit message:")
            ]
            recs.append(Recommendation(
                priority="LOW",
                category="COMMIT_QUALITY",
                title="Avoid repeated commit messages",
                description="Write commit messages that describe each individual change instead of repeatedly reusing the same message.",
                affected_items=repeated_issues,
                evidence=f"Found {repeated_count} instances of repeated commit messages.",
                example="Repeated instances found in commit history.",
                benefit="Provides accurate context for code changes.",
                impact_score=5,
            ))

    # ── DOCUMENTATION ─────────────────────────────────────
    if (repository_type not in ("EMPTY", "README_ONLY")
            and documentation and documentation.details
            and (documentation.score is None or documentation.score < 100)):
        if documentation.details.get("needsDocumentationImprovement") and (documentation.score is None or documentation.score < 90):
            undoc = _str_list(documentation.details, "largeUndocumentedFiles")
            coverage = _float_val(documentation.details, "documentationCoverage")
            doc_score = documentation.score if documentation.score is not None else 0
            recs.append(Recommendation(
                priority="HIGH" if (coverage < 10.0 and doc_score < 70) else "MEDIUM",
                category="DOCUMENTATION",
                title="Improve source code documentation",
                description="Add meaningful docstrings or documentation comments to important classes and functions.",
                affected_items=undoc,
                evidence=f"Documentation coverage is low ({round(coverage, 2)}%).",
                example="Undocumented large files: " + (", ".join(undoc[:3]) if undoc else "None specifically identified"),
                benefit="Makes codebase significantly easier to understand and maintain.",
                impact_score=15,
            ))

    # ── CODE QUALITY ──────────────────────────────────────
    if code_quality and code_quality.details:
        analyzed = _int_val(code_quality.details, "sourceFilesAnalyzed")
        impl_heavy = _int_val(code_quality.details, "implementationHeavyFileCount")
        total_impl = _int_val(code_quality.details, "totalImplementationLines")
        generated = _int_val(code_quality.details, "generatedLikeFileCount")

        NON_SOFTWARE = {"JUPYTER_NOTEBOOK", "DATA_SCIENCE", "MACHINE_LEARNING",
                        "PORTFOLIO", "HTML_CSS", "DATASET_REPOSITORY", "POWER_BI",
                        "README_ONLY", "EMPTY"}
        is_software = repository_type not in NON_SOFTWARE

        if analyzed > 0 and is_software and (impl_heavy < 4 or total_impl < 250 or generated > 0):
            recs.append(Recommendation(
                priority="CRITICAL",
                category="IMPLEMENTATION_DEPTH",
                title="Increase real implementation depth",
                description="Repository appears to contain limited business implementation. Add production-grade services, domain logic and tests.",
                affected_items=[
                    f"Analyzed source files: {analyzed}",
                    f"Substantial implementation files: {impl_heavy}",
                    f"Implementation lines: {total_impl}",
                    f"Generated/template-like files: {generated}",
                ],
                evidence="Very low ratio of core implementation code.",
                example=f"Total implementation lines: {total_impl}",
                benefit="Transforms the project from a toy/template into a real application.",
                impact_score=20,
            ))

        secrets = _int_val(code_quality.details, "possibleSecretCount")
        if secrets > 0:
            secret_files = _str_list(code_quality.details, "possibleSecretFiles")
            recs.append(Recommendation(
                priority="CRITICAL",
                category="SECURITY",
                title="Remove possible hardcoded secrets",
                description="Move credentials and secrets to environment variables and rotate any exposed credentials immediately.",
                affected_items=secret_files,
                evidence=f"Detected {secrets} possible hardcoded secrets/keys.",
                example="Found in: " + ", ".join(secret_files[:3]),
                benefit="Prevents severe security breaches.",
                impact_score=25,
            ))

        large_count = _int_val(code_quality.details, "largeSourceFileCount")
        if large_count > 0:
            large_files = _str_list(code_quality.details, "largeSourceFiles")
            recs.append(Recommendation(
                priority="HIGH",
                category="CODE_QUALITY",
                title="Split large source files",
                description="Break large source files into smaller modules or services with focused responsibilities.",
                affected_items=large_files,
                evidence=f"Detected {large_count} files over 500 lines.",
                example="Files: " + ", ".join(large_files[:3]),
                benefit="Improves readability and enforces Single Responsibility Principle.",
                impact_score=10,
            ))

        debug_count = _int_val(code_quality.details, "debugStatementCount")
        if debug_count > 0:
            debug_files = _str_list(code_quality.details, "debugStatementFiles")
            recs.append(Recommendation(
                priority="HIGH" if debug_count >= 20 else "MEDIUM",
                category="CODE_QUALITY",
                title="Remove production debug statements",
                description="Replace temporary print or console debug statements with structured application logging where necessary.",
                affected_items=debug_files,
                evidence=f"Detected leftover print/console.log statements in {debug_count} files.",
                example="Files: " + ", ".join(debug_files[:3]),
                benefit="Cleans up production logs and standardizes observability.",
                impact_score=5,
            ))

    # Deduplicate by title and sort by priority
    seen = set()
    unique = []
    for r in recs:
        if r.title not in seen:
            seen.add(r.title)
            unique.append(r)

    priority_rank = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    unique.sort(key=lambda r: priority_rank.get(r.priority, 4))
    return unique


# ── Helpers ──────────────────────────────────────────────

def _str_list(source: Dict[str, Any], key: str) -> List[str]:
    val = source.get(key, [])
    if isinstance(val, list):
        items = [str(i) for i in val if i is not None]
        if len(items) > 10:
            items = items[:10] + [f"+ {len(items) - 10} more files affected."]
        return items
    return []


def _int_val(source: Dict[str, Any], key: str) -> int:
    val = source.get(key, 0)
    return int(val) if isinstance(val, (int, float)) else 0


def _float_val(source: Dict[str, Any], key: str) -> float:
    val = source.get(key, 0.0)
    return float(val) if isinstance(val, (int, float)) else 0.0


def _get_dict(source: Dict[str, Any], key: str) -> Optional[Dict]:
    val = source.get(key)
    return val if isinstance(val, dict) else None


def _find_missing_readme_sections(checks: Optional[Dict]) -> List[str]:
    if not checks:
        return []
    return [k for k, v in checks.items() if not v]


def _flatten_duplicate_files(dupe_obj: Any) -> List[str]:
    if not isinstance(dupe_obj, dict):
        return []
    files = []
    for paths in dupe_obj.values():
        if isinstance(paths, list):
            files.extend(str(p) for p in paths if p)
    return files
