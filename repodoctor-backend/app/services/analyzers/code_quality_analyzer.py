"""
Code Quality Analyzer — replaces Java CodeQualityAnalyzerService.
Fetches source files in parallel and scans for secrets, debug prints, large files.
"""

import json
import re
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional
from app.models.schemas import AnalysisStatus, DimensionResult
from app.services.utils import is_vendor_or_build_path
import app.services.github_service as github_service

logger = logging.getLogger(__name__)

TODO_PATTERN = re.compile(r"\b(TODO|FIXME|HACK)\b", re.IGNORECASE)
SECRET_PATTERN = re.compile(
    r'(?i)(api[_-]?key|secret|password)\s*[=:]\s*(["\'])([^"\'\\r\\n]{8,})\2'
)

SOURCE_EXTENSIONS = {
    ".java", ".py", ".js", ".ts", ".jsx", ".tsx",
    ".go", ".cs", ".cpp", ".c", ".h", ".hpp",
    ".php", ".rb", ".dart", ".swift", ".kt", ".ipynb"
}


def analyze_code_quality(
    owner: str,
    repository: str,
    branch: str,
    useful_files: List[str],
    repository_type: str,
) -> DimensionResult:
    source_files = _filter_source_files(useful_files)

    if not source_files:
        return DimensionResult.not_analyzable(
            "No analyzable source code found (only config/docs/vendor)."
        )

    # Fetch all files in parallel (replaces Java CompletableFuture streams)
    file_contents: Dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=10) as executor:
        future_to_file = {
            executor.submit(github_service.get_raw_file_content, owner, repository, branch, f): f
            for f in source_files
        }
        for future in as_completed(future_to_file):
            file_path = future_to_file[future]
            try:
                content = future.result()
                if content:
                    file_contents[file_path] = content
            except Exception as e:
                logger.debug("Failed to fetch %s: %s", file_path, str(e))

    if not file_contents:
        return DimensionResult.not_analyzable("Failed to fetch contents of any source files.")

    score = 100
    large_files = large_source_files = debug_files = possible_secret_files = []
    large_files: List[str] = []
    possible_secret_files: List[str] = []
    debug_statement_files: List[str] = []

    files_with_todos = files_with_secrets = debug_count = analyzed = 0
    total_impl_lines = impl_heavy = generated_like = 0

    evidence: List[str] = []
    reasons: List[str] = []

    for file_path, content in file_contents.items():
        if not content.strip():
            continue

        # Handle Jupyter notebooks
        if file_path.lower().endswith(".ipynb"):
            content = _extract_notebook_code(content)
            if not content:
                continue

        analyzed += 1
        lines = content.splitlines()
        non_blank = sum(1 for l in lines if l.strip())
        total_impl_lines += non_blank

        if non_blank > 50:
            impl_heavy += 1
        if non_blank > 1000 or "generated" in file_path:
            generated_like += 1
        if len(lines) > 500:
            large_files.append(file_path)

        if TODO_PATTERN.search(content):
            files_with_todos += 1
        if SECRET_PATTERN.search(content):
            files_with_secrets += 1
            possible_secret_files.append(file_path)

        if not file_path.lower().endswith(".ipynb"):
            if ("console.log(" in content or
                    "System.out.println(" in content or
                    "print(" in content):
                debug_count += 1
                debug_statement_files.append(file_path)

    if analyzed == 0:
        return DimensionResult.not_analyzable("Failed to fetch contents of any source files.")

    # Score penalties (same as Java)
    penalty_secrets = min(40, files_with_secrets * 20)
    penalty_debug = min(10, debug_count * 2)
    massive_files = len(large_files)
    penalty_massive = min(20, massive_files * 5)

    score = max(0, min(98, 100 - penalty_massive - penalty_secrets - penalty_debug))

    breakdown = {"Base Score": 100}
    if penalty_massive > 0:
        breakdown["Massive File Penalty"] = -penalty_massive
    breakdown["Hardcoded Secrets Penalty"] = -penalty_secrets
    breakdown["Debug Statements Penalty"] = -penalty_debug

    if massive_files > 0:
        evidence.append(f"{massive_files} files are exceptionally large (>500 lines) which may indicate God Classes.")
        reasons.append(f"✘ {massive_files} exceptionally large files detected")
    else:
        reasons.append("✔ Codebase modularity appears healthy (no massive God Classes)")

    if files_with_todos > 0:
        evidence.append(f"{files_with_todos} files contain TODO/FIXME comments, indicating active technical debt tracking.")
        reasons.append("✔ Active technical debt tracking (TODOs present)")
    else:
        reasons.append("ℹ No TODO/FIXME markers found")

    if files_with_secrets > 0:
        evidence.append(f"{files_with_secrets} files appear to contain hardcoded secrets or API keys.")
        reasons.append(f"✘ Hardcoded secrets or API keys detected in {files_with_secrets} files")
    else:
        reasons.append("✔ No hardcoded secrets detected")

    if debug_count > 0:
        evidence.append(f"{debug_count} files contain leftover debug statements (e.g., console.log, print).")
        reasons.append(f"✘ Leftover debug statements (console.log, print) in {debug_count} files")
    else:
        reasons.append("✔ Clean from basic leftover debug prints")

    if not evidence:
        evidence.append("No major code quality issues detected (no massive files, secrets, or debug prints).")

    details = {
        "Score Breakdown": breakdown,
        "sourceFilesAnalyzed": analyzed,
        "realSourceFileCount": analyzed,
        "totalImplementationLines": total_impl_lines,
        "implementationHeavyFileCount": impl_heavy,
        "generatedLikeFileCount": generated_like,
        "largeSourceFileCount": len(large_files),
        "largeSourceFiles": large_files,
        "todoFixmeCount": files_with_todos,
        "possibleSecretCount": files_with_secrets,
        "possibleSecretFiles": possible_secret_files,
        "debugStatementCount": debug_count,
        "debugStatementFiles": debug_statement_files,
        "longFunctionCount": 0,
        "reasons": reasons,
    }

    return DimensionResult(
        status=AnalysisStatus.SUCCESS,
        score=score,
        confidence=max(0.1, min(1.0, analyzed / 10.0)),
        confidence_reason=f"Based on {analyzed} analyzed source files",
        total_candidate_item_count=len(source_files),
        analyzed_item_count=analyzed,
        failed_item_count=len(source_files) - analyzed,
        evidence=evidence,
        details=details,
    )


def _filter_source_files(files: List[str]) -> List[str]:
    valid = []
    for f in (files or []):
        lower = f.lower().replace("\\", "/")
        if is_vendor_or_build_path(f):
            continue
        if lower.endswith((".min.js", ".min.css", "-min.js", ".d.ts")):
            continue
        ext = "." + lower.split(".")[-1] if "." in lower.split("/")[-1] else ""
        if ext in SOURCE_EXTENSIONS:
            valid.append(f)

    valid.sort()
    return valid[:50]


def _extract_notebook_code(notebook_json: str) -> str:
    try:
        root = json.loads(notebook_json)
        cells = root.get("cells", [])
        code_parts = []
        for cell in cells:
            if cell.get("cell_type") == "code":
                source = cell.get("source", [])
                if isinstance(source, list):
                    code_parts.append("".join(source))
                elif isinstance(source, str):
                    code_parts.append(source)
        return "\n".join(code_parts)
    except Exception:
        return ""
