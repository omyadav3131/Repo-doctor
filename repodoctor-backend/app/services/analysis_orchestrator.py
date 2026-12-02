"""
Analysis Orchestrator — replaces Java AnalyzeController's performAnalysis() method.
Runs all 6 analyzers in parallel using ThreadPoolExecutor with a 90-second timeout.
"""

import logging
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError as FuturesTimeoutError
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.models.schemas import (
    AnalysisResponse, AnalysisScope, AnalysisStatus, DimensionResult,
    RepositoryMetadata,
)
from app.services import github_service
from app.services.utils import (
    detect_repository_type, filter_useful_files, parse_repository_url
)
from app.services.analyzers import (
    hygiene_analyzer, readme_analyzer, commit_quality_analyzer,
    code_quality_analyzer, documentation_analyzer, structure_analyzer,
)
from app.services.overall_score_service import calculate_overall_score
from app.services.recommendation_service import generate_recommendations
from app.services.analysis_result_service import save_analysis

logger = logging.getLogger(__name__)
ANALYSIS_TIMEOUT = 90  # seconds


def perform_analysis(repository_url: str) -> AnalysisResponse:
    """Full analysis pipeline — mirrors Java AnalyzeController.performAnalysis()."""
    start_time = time.time()
    logger.info("Starting analysis for %s", repository_url)

    # 1. Parse URL
    owner, repository = parse_repository_url(repository_url)

    # 2. Fetch repo metadata
    repo_data = github_service.get_repository(owner, repository)
    default_branch = repo_data.get("default_branch") or "main"
    archived = bool(repo_data.get("archived", False))
    license_val = _extract_license(repo_data)

    # 3. Fetch repository tree
    tree_start = time.time()
    repo_tree = github_service.get_repository_tree(owner, repository, default_branch)
    logger.info("[TIMING] Tree fetch took %.0f ms", (time.time() - tree_start) * 1000)

    tree_was_truncated = bool(repo_tree.get("truncated", False))

    # 4. Filter useful files
    useful_files = filter_useful_files(repo_tree)

    # 5. Cap tree for very large repos (>10000 items)
    raw_tree: List[Dict[str, Any]] = repo_tree.get("tree", [])
    if len(raw_tree) > 10000:
        useful_paths = set(useful_files)
        reduced = [i for i in raw_tree if i.get("type") == "tree" or i.get("path") in useful_paths]
        repo_tree["tree"] = reduced
        logger.info("[TIMING] Tree size capped from %d to %d", len(raw_tree), len(reduced))

    # 6. Build metadata
    metadata = RepositoryMetadata(
        owner=owner,
        repository_name=repository,
        repository_url=repository_url.strip(),
        description=repo_data.get("description"),
        stars=_safe_int(repo_data.get("stargazers_count")),
        forks=_safe_int(repo_data.get("forks_count")),
        watchers=_safe_int(repo_data.get("watchers_count")),
        open_issues=_safe_int(repo_data.get("open_issues_count")),
        language=repo_data.get("language"),
        license=license_val,
        default_branch=default_branch,
        updated_at=repo_data.get("updated_at"),
        archived=archived,
        file_count=len(useful_files),
    )

    scope = AnalysisScope(
        commit_limit=100,
        file_limit=50,
        tree_was_truncated=tree_was_truncated,
        note="Analysis covers the most recent 100 commits and up to 50 source code files.",
    )

    # 7. Handle empty repositories
    if not useful_files:
        return _build_empty_response(metadata, scope, repository_url, owner, repository,
                                     default_branch, repo_tree)

    warnings: List[str] = []
    if archived:
        warnings.append("This repository is archived and is no longer actively maintained.")

    repo_type = detect_repository_type(metadata.language, useful_files)

    # 8. Run all 6 analyzers in parallel (mirrors Java CompletableFuture.supplyAsync)
    timeout = 180 if len(repo_tree.get("tree", [])) > 10000 else ANALYSIS_TIMEOUT

    hygiene = readme = structure = commit_qual = docs = code_qual = None

    def run_hygiene():
        s = time.time()
        r = hygiene_analyzer.analyze_hygiene(repo_tree, repo_type)
        logger.info("[TIMING] Hygiene took %.0f ms", (time.time() - s) * 1000)
        return "hygiene", r

    def run_readme():
        s = time.time()
        readme_data = github_service.get_readme(owner, repository)
        if not readme_data:
            return "readme", DimensionResult.not_analyzable("No README file found in the repository")
        r = readme_analyzer.analyze_readme(readme_data, repo_type)
        logger.info("[TIMING] README took %.0f ms", (time.time() - s) * 1000)
        return "readme", r

    def run_structure():
        s = time.time()
        r = structure_analyzer.analyze_structure(owner, repository, default_branch, repo_tree, repo_type)
        logger.info("[TIMING] Structure took %.0f ms", (time.time() - s) * 1000)
        return "structure", r

    def run_commits():
        s = time.time()
        commits = github_service.get_commits(owner, repository)
        r = commit_quality_analyzer.analyze_commits(commits, repo_type)
        logger.info("[TIMING] Commits took %.0f ms", (time.time() - s) * 1000)
        return "commits", r

    def run_docs():
        s = time.time()
        r = documentation_analyzer.analyze_documentation(
            owner, repository, default_branch, useful_files, repo_type
        )
        logger.info("[TIMING] Docs took %.0f ms", (time.time() - s) * 1000)
        return "docs", r

    def run_code():
        s = time.time()
        r = code_quality_analyzer.analyze_code_quality(
            owner, repository, default_branch, useful_files, repo_type
        )
        logger.info("[TIMING] Code quality took %.0f ms", (time.time() - s) * 1000)
        return "code", r

    tasks = [run_hygiene, run_readme, run_structure, run_commits, run_docs, run_code]
    results: Dict[str, DimensionResult] = {}

    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = {executor.submit(fn): fn.__name__ for fn in tasks}
        try:
            for future in as_completed(futures, timeout=timeout):
                key, result = future.result()
                results[key] = result
        except FuturesTimeoutError:
            warnings.append(
                f"Analysis timed out after {ANALYSIS_TIMEOUT} seconds. "
                "Some dimensions may have incomplete results."
            )
            for future in futures:
                if future.done() and not future.cancelled():
                    try:
                        key, result = future.result(timeout=0)
                        results[key] = result
                    except Exception:
                        pass

    _fallback = DimensionResult.fetch_failed("Analysis dimension timed out or failed")
    hygiene = results.get("hygiene", _fallback)
    readme = results.get("readme", _fallback)
    structure = results.get("structure", _fallback)
    commit_qual = results.get("commits", _fallback)
    docs = results.get("docs", _fallback)
    code_qual = results.get("code", _fallback)

    # 9. Overall score
    overall = calculate_overall_score(hygiene, readme, structure, commit_qual, docs, code_qual, repo_type)

    # 10. Recommendations
    recommendations = generate_recommendations(hygiene, readme, structure, commit_qual, docs, code_qual, repo_type)

    status = "REPOSITORY_ANALYSIS_COMPLETED" if overall.status == AnalysisStatus.SUCCESS \
        else "REPOSITORY_ANALYSIS_PARTIAL"
    warnings.extend(overall.warnings)

    response = AnalysisResponse(
        repository=metadata,
        scope=scope,
        hygiene=overall.weighted_dimensions.get("Hygiene", hygiene),
        readme=overall.weighted_dimensions.get("README", readme),
        structure=overall.weighted_dimensions.get("Project Structure", structure),
        commit_quality=overall.weighted_dimensions.get("Commit Quality", commit_qual),
        documentation=overall.weighted_dimensions.get("Documentation", docs),
        code_quality=overall.weighted_dimensions.get("Code Quality", code_qual),
        overall=overall,
        recommendations=recommendations,
        status=status,
        warnings=warnings,
    )

    # 11. Save to DB
    try:
        saved = save_analysis(response, repository_url)
        response.analysis_id = saved.id
        response.analyzed_at = saved.analysis_date
    except Exception as e:
        logger.error("Failed to save analysis result: %s", str(e), exc_info=True)
        response.warnings.append(f"Analysis result was not persisted to the database: {str(e)}")

    logger.info("[TIMING] Total analysis for %s/%s: %.0f ms",
                owner, repository, (time.time() - start_time) * 1000)
    return response


def _build_empty_response(
    metadata: RepositoryMetadata,
    scope: AnalysisScope,
    repository_url: str,
    owner: str,
    repository: str,
    default_branch: str,
    repo_tree: Dict[str, Any],
) -> AnalysisResponse:
    empty_dim = DimensionResult.not_analyzable("Repository has no analyzable files")
    repo_type = detect_repository_type(metadata.language, [])
    overall = calculate_overall_score(
        empty_dim, empty_dim, empty_dim,
        empty_dim, empty_dim, empty_dim, repo_type
    )
    response = AnalysisResponse(
        repository=metadata,
        scope=scope,
        hygiene=overall.weighted_dimensions.get("Hygiene", empty_dim),
        readme=overall.weighted_dimensions.get("README", empty_dim),
        structure=overall.weighted_dimensions.get("Project Structure", empty_dim),
        commit_quality=overall.weighted_dimensions.get("Commit Quality", empty_dim),
        documentation=overall.weighted_dimensions.get("Documentation", empty_dim),
        code_quality=overall.weighted_dimensions.get("Code Quality", empty_dim),
        overall=overall,
        recommendations=[],
        status="REPOSITORY_ANALYSIS_COMPLETED",
        warnings=["Repository appears to be empty or contains no analyzable files."],
    )
    try:
        saved = save_analysis(response, repository_url)
        response.analysis_id = saved.id
        response.analyzed_at = saved.analysis_date
    except Exception as e:
        logger.error("Failed to save empty repo analysis: %s", str(e))
    return response


def _extract_license(repo_data: Dict[str, Any]) -> Optional[str]:
    lic = repo_data.get("license")
    if isinstance(lic, dict):
        spdx = lic.get("spdx_id")
        if spdx and spdx != "NOASSERTION":
            return spdx
        return lic.get("name")
    return None


def _safe_int(val: Any) -> Optional[int]:
    if isinstance(val, (int, float)):
        return int(val)
    return None
