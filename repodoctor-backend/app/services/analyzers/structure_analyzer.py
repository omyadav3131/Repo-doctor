"""
Project Structure Analyzer — replaces Java ProjectStructureAnalyzerService.
Examines repository tree for proper directory layout, tests, duplicates, and root clutter.
"""

import re
import logging
from typing import Any, Dict, List, Set, Tuple
from app.models.schemas import AnalysisStatus, DimensionResult
from app.services.utils import is_vendor_or_build_path
import app.services.github_service as github_service

logger = logging.getLogger(__name__)

COMMON_SRC_DIRS = ["src/", "app/", "backend/", "backend/app/", "server/", "api/", "client/", "frontend/"]

APP_ENTRYPOINTS = {
    "app.py", "main.py", "manage.py", "run.py", "wsgi.py", "asgi.py", "server.py",
    "index.js", "server.js", "app.js", "main.go", "main.java", "program.cs",
    "build.rs", "setup.py", "index.ts", "main.ts", "settings.py", "config.py",
    "setup.cfg", "pyproject.toml", "makefile", "dockerfile",
}

BOILERPLATE_FILENAMES = {
    "__init__.py", "package-info.java", "module-info.java", "mod.rs", "lib.rs",
    "cargo.toml", "go.mod", "routes.py", "models.py", "views.py", "forms.py", "urls.py",
    "admin.py", "serializers.py", "tests.py", "conftest.py", "index.js", "index.ts",
}


def analyze_structure(
    owner: str,
    repository: str,
    branch: str,
    repository_tree: Dict[str, Any],
    repository_type: str,
) -> DimensionResult:
    if not repository_tree:
        return DimensionResult.fetch_failed("Repository tree is null")

    tree: List[Dict[str, Any]] = repository_tree.get("tree", [])
    if not isinstance(tree, list):
        return DimensionResult.fetch_failed("Repository tree is malformed or unavailable")
    if not tree:
        return DimensionResult.not_analyzable("Repository tree is empty")

    score_presence = score_completeness = score_quality = 0
    evidence: List[str] = []
    reasons: List[str] = []
    details: Dict[str, Any] = {}

    # Count files in directories
    def count_files(prefix: str) -> int:
        return sum(1 for i in tree if _is_blob(i) and
                   (i["path"].lower().startswith(prefix) or f"/{prefix}" in i["path"].lower()))

    def count_ends_with(suffix: str) -> int:
        return sum(1 for i in tree if _is_blob(i) and i["path"].lower().endswith(suffix))

    src_files = sum(count_files(d) for d in COMMON_SRC_DIRS)
    test_files = count_files("test/") + count_files("tests/") + count_files("spec/")
    lib_files = count_files("lib/")
    docs_files = count_files("docs/")
    config_files = count_files("config/") + count_files(".github/")
    public_files = count_files("public/") + count_files("assets/") + count_files("resources/")

    has_src = src_files > 0
    has_tests = test_files > 0
    has_lib = lib_files > 0

    # Presence
    if has_src or has_lib:
        score_presence += 15
        evidence.append("Source code directory detected.")
        reasons.append("✔ Source directory detected")
    else:
        reasons.append("✘ No dedicated source directory found")

    if has_tests:
        score_presence += 10
        evidence.append("Test directory detected.")
        reasons.append("✔ Test directory detected")
    else:
        reasons.append("✘ No test directory found")

    if config_files > 0:
        score_presence += 5
        evidence.append("Configuration isolated in dedicated directories.")
        reasons.append("✔ Config/GitHub directory isolated")

    if docs_files > 0:
        score_presence += 5

    # Type-specific completeness & quality
    if repository_type in ("SPRING_BOOT", "JAVA"):
        if any(count_files(d) > 0 for d in
               ["src/main/java/", "backend/src/main/java/", "app/src/main/java/"]):
            score_completeness += 15
            evidence.append("Standard Java/Spring Boot layout (src/main/java) followed.")
            reasons.append("✔ Standard Spring Boot source structure")
        else:
            reasons.append("✘ Missing standard Java source structure")

        if any(count_files(d) > 0 for d in
               ["src/test/java/", "backend/src/test/java/", "app/src/test/java/"]):
            score_completeness += 15
            evidence.append("Standard Java/Spring Boot test layout (src/test/java) followed.")
            reasons.append("✔ Standard Spring Boot test structure")

        nested_java = sum(1 for i in tree if _is_blob(i) and
                          any(p in i["path"] for p in
                              ["src/main/java/com/", "src/main/java/org/",
                               "backend/src/main/java/com/", "app/src/main/java/com/"]))
        if nested_java > 0:
            score_quality += 35
            evidence.append("Proper package nesting (com/org) detected.")
            reasons.append("✔ Professional package nesting detected")
        else:
            reasons.append("✘ Flat package hierarchy")

    elif repository_type in ("REACT", "VUE", "ANGULAR", "NODE", "JAVASCRIPT"):
        if has_src:
            score_completeness += 15
        if public_files > 0:
            score_completeness += 15
            evidence.append("Static assets/public directory isolated.")
            reasons.append("✔ Public/assets directory isolated")

        components = (count_files("src/components/") + count_files("src/utils/") +
                      count_files("src/services/") + count_files("app/components/") +
                      count_files("frontend/src/components/"))
        if components > 0:
            score_quality += 35
            evidence.append("Logical module separation detected in frontend structure.")
            reasons.append("✔ Clear module separation (components, utils, etc)")
        else:
            reasons.append("✘ Flat component hierarchy")

    elif repository_type in ("PYTHON", "DJANGO"):
        if has_src or has_lib or has_tests:
            score_completeness += 15
        init_count = count_ends_with("__init__.py")
        app_count = sum(count_ends_with(f) for f in ["routes.py", "models.py", "views.py", "main.py"])
        if init_count > 0 or app_count > 0:
            score_completeness += 15
            evidence.append("Python module structure or organized app files followed.")
            reasons.append("✔ Standard Python module/app structure")
        if init_count >= 3 or app_count >= 2:
            score_quality += 35
            evidence.append("Good Python package nesting or app organization detected.")
            reasons.append("✔ Organized Python packages/app")

    elif repository_type in ("JUPYTER_NOTEBOOK", "DOCUMENTATION_REPOSITORY"):
        score_completeness += 20
        score_quality += 30
        evidence.append("Flat or simple structure acceptable for Notebooks/Docs.")
        reasons.append("✔ Structure is appropriate for Notebooks/Docs")
        if docs_files > 0 or src_files > 0:
            score_completeness += 10
            score_quality += 5

    elif repository_type in ("MACHINE_LEARNING", "DATA_SCIENCE", "DATASET_REPOSITORY"):
        data_sources = (count_files("notebooks/") + count_files("data/") +
                        count_files("models/") + count_files("scripts/") + src_files)
        if data_sources > 0:
            score_completeness += 20
            evidence.append("Data Science structure (notebooks/data/models/scripts) detected.")
            reasons.append("✔ Standard Data Science folder organization")
        if count_ends_with(".ipynb") > 2:
            score_quality += 10
            evidence.append("Organized notebooks found.")
            reasons.append("✔ Good notebook organization")
        if count_ends_with("requirements.txt") > 0 or count_ends_with("environment.yml") > 0:
            score_completeness += 10
            score_quality += 10
            evidence.append("Environment config present.")
            reasons.append("✔ Environment configuration present")
        score_quality += 15

    elif repository_type == "FLUTTER":
        if has_lib:
            score_completeness += 15
        if has_tests:
            score_completeness += 15
        modules = (count_files("lib/screens/") + count_files("lib/models/") +
                   count_files("lib/widgets/"))
        if modules > 0:
            score_quality += 35
            evidence.append("Logical module separation detected in Flutter structure.")
            reasons.append("✔ Clear module separation (screens, widgets, models)")
        else:
            reasons.append("✘ Flat lib directory hierarchy")

    elif repository_type in ("README_ONLY", "EMPTY"):
        score_presence = score_completeness = score_quality = 0
        evidence.append("No project structure expected or present for a single-file or empty repository.")
        reasons.append("✔ No structure needed for empty/README-only repo")

    else:
        if has_src or has_lib:
            score_completeness += 15
        if has_tests:
            score_completeness += 15
        if src_files > 5:
            score_quality += 20
        if config_files > 0:
            score_quality += 15

    # Cap scores
    score_presence = min(30, score_presence)
    score_completeness = min(35, score_completeness)
    score_quality = min(35, score_quality)
    total_score = min(98, score_presence + score_completeness + score_quality)

    # Failsafe for truly empty repos
    total_blobs = sum(1 for i in tree if _is_blob(i))
    if total_blobs < 5 and total_score > 50 and repository_type != "DOCUMENTATION_REPOSITORY":
        total_score = 20
        evidence.append("Score reduced due to severe lack of actual files.")
        reasons.append("✘ Severe lack of source files reduces structural score")

    # Root clutter analysis
    root_clutter: List[str] = []
    filename_to_paths: Dict[str, List[str]] = {}
    suspicious_candidates: List[str] = []
    all_paths: Set[str] = set()

    root_file_count = sum(1 for i in tree if _is_blob(i) and "/" not in i["path"])

    for item in tree:
        if not _is_blob(item):
            continue
        path = item["path"]
        all_paths.add(path)
        if is_vendor_or_build_path(path):
            continue
        lower = path.lower()
        parts = path.split("/")
        filename = parts[-1].lower()
        base = filename.rsplit(".", 1)[0] if "." in filename else filename

        if len(parts) == 1 and root_file_count >= 12 and _is_root_clutter(lower):
            root_clutter.append(path)

        if filename not in BOILERPLATE_FILENAMES:
            filename_to_paths.setdefault(filename, []).append(path)

        if re.search(r"[-_ ](v2|final|copy|backup)$", base):
            suspicious_candidates.append(path)

    # Duplicate detection (content-based)
    duplicate_files: Dict[str, List[str]] = {}
    comparisons = 0
    MAX_COMPARISONS = 200

    for fname, paths in filename_to_paths.items():
        if len(paths) > 1:
            if comparisons >= MAX_COMPARISONS:
                break
            actual_dupes = _find_actual_duplicates(
                owner, repository, branch, paths, comparisons, MAX_COMPARISONS
            )
            comparisons += len(paths) * (len(paths) - 1) // 2
            if len(actual_dupes) > 1:
                duplicate_files[fname] = actual_dupes

    dupe_count = sum(len(v) for v in duplicate_files.values())

    # Suspicious named files
    suspicious_named: List[str] = []
    for sus in suspicious_candidates[:20]:  # limit checks
        parts = sus.rsplit("/", 1)
        dir_part = parts[0] + "/" if len(parts) > 1 else ""
        fname = parts[-1]
        base_fname = re.sub(r"(?i)[-_ ](v2|final|copy|backup)(\.[a-z0-9]+)?$", r"\2", fname)
        base_path = dir_part + base_fname
        if base_path in all_paths:
            c1 = github_service.get_raw_file_content(owner, repository, branch, sus)
            c2 = github_service.get_raw_file_content(owner, repository, branch, base_path)
            if c1 and c2 and c1.strip() == c2.strip():
                suspicious_named.append(sus)

    if root_clutter:
        reasons.append(f"✘ Root directory is cluttered ({len(root_clutter)} files)")
    if dupe_count > 0:
        reasons.append(f"✘ Potential duplicate files detected ({dupe_count})")

    details = {
        "Score Breakdown": {
            "Presence": score_presence,
            "Completeness": score_completeness,
            "Quality": score_quality,
        },
        "rootClutterCount": len(root_clutter),
        "rootClutter": root_clutter,
        "duplicateLookingFileCount": dupe_count,
        "duplicateLookingFiles": duplicate_files,
        "suspiciousNamedFileCount": len(suspicious_named),
        "suspiciousNamedFiles": suspicious_named,
        "reasons": reasons,
    }

    truncated = repository_tree.get("truncated", False)
    status = AnalysisStatus.PARTIAL if truncated else AnalysisStatus.SUCCESS

    return DimensionResult(
        status=status,
        score=total_score,
        confidence=0.6 if truncated else 1.0,
        confidence_reason=(
            "Repository tree was truncated by GitHub API (100k+ limit)"
            if truncated else "Repository is fully analyzed"
        ),
        status_reason="Repository tree is truncated by GitHub API limit" if truncated else None,
        total_candidate_item_count=len(tree),
        analyzed_item_count=len(tree),
        failed_item_count=0,
        evidence=evidence,
        details=details,
    )


def _is_blob(item: Dict[str, Any]) -> bool:
    return item.get("type") == "blob"


def _is_root_clutter(lower_path: str) -> bool:
    if lower_path in APP_ENTRYPOINTS:
        return False
    return bool(re.search(r"\.(java|py|cpp|c|h|cs|go|rs|php|rb|swift|kt|dart)$", lower_path))


def _find_actual_duplicates(
    owner: str, repo: str, branch: str,
    paths: List[str], done: int, max_comp: int
) -> List[str]:
    is_dupe = [False] * len(paths)
    for i in range(len(paths)):
        for j in range(i + 1, len(paths)):
            if done >= max_comp:
                break
            p1_parts = paths[i].lower().split("/")
            p2_parts = paths[j].lower().split("/")
            # Skip if top-level dirs differ
            if len(p1_parts) > 1 and len(p2_parts) > 1 and p1_parts[0] != p2_parts[0]:
                continue
            c1 = github_service.get_raw_file_content(owner, repo, branch, paths[i])
            c2 = github_service.get_raw_file_content(owner, repo, branch, paths[j])
            done += 1
            if c1 and c2 and c1.strip() == c2.strip():
                is_dupe[i] = is_dupe[j] = True
    return [paths[i] for i in range(len(paths)) if is_dupe[i]]
