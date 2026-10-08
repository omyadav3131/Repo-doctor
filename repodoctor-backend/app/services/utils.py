"""
Utility services — replaces Java RepositoryParserService,
RepositoryFileFilterService, ExcludedPathService, RepositoryTypeDetector.
"""

import re
from typing import Dict, List, Optional, Any

# ──────────────────────────────────────────────
# Repository URL Parser
# ──────────────────────────────────────────────
_GITHUB_URL_PATTERNS = [
    re.compile(r"github\.com[/:]([^/]+)/([^/.\s]+?)(?:\.git)?/?$"),
]


def parse_repository_url(url: str) -> tuple[str, str]:
    """Parse GitHub URL into (owner, repo) — replaces RepositoryParserService."""
    url = url.strip().rstrip("/")
    for pattern in _GITHUB_URL_PATTERNS:
        match = pattern.search(url)
        if match:
            return match.group(1), match.group(2)
    raise ValueError(f"Invalid GitHub repository URL: {url}")


# ──────────────────────────────────────────────
# Excluded Paths (replaces ExcludedPathService)
# ──────────────────────────────────────────────
VENDOR_BUILD_DIRS = {
    "node_modules", "vendor", ".gradle", "build", "dist",
    "target", "__pycache__", ".pytest_cache", "venv", ".venv",
    "env", ".env_dir", "eggs", ".eggs", "site-packages",
    ".mvn", ".idea", ".vscode", ".git", "coverage",
    "htmlcoverage", ".nyc_output", "out", "bin", "obj",
    "packages", "Pods", ".dart_tool", ".pub-cache",
    "bower_components", "jspm_packages", ".cache",
}

VENDOR_BUILD_FILES_SUFFIXES = {
    ".lock", ".sum", "-lock.json",
}


def is_vendor_or_build_path(path: str) -> bool:
    """Return True if the file path is in a vendor/build directory."""
    lower = path.lower().replace("\\", "/")
    parts = lower.split("/")
    for part in parts[:-1]:  # directories only
        if part in VENDOR_BUILD_DIRS:
            return True
    return False


def get_matched_vendor_or_build_path(path: str) -> Optional[str]:
    """Return the matched vendor/build directory name, or None."""
    lower = path.lower().replace("\\", "/")
    parts = lower.split("/")
    for part in parts[:-1]:
        if part in VENDOR_BUILD_DIRS:
            return part
    return None


# ──────────────────────────────────────────────
# File Filter (replaces RepositoryFileFilterService)
# ──────────────────────────────────────────────
USEFUL_EXTENSIONS = {
    ".java", ".py", ".js", ".ts", ".jsx", ".tsx",
    ".go", ".cs", ".cpp", ".c", ".h", ".hpp",
    ".php", ".rb", ".dart", ".swift", ".kt",
    ".rs", ".scala", ".md", ".txt", ".yml", ".yaml",
    ".json", ".xml", ".toml", ".ini", ".cfg",
    ".html", ".css", ".scss", ".sass",
    ".sh", ".bat", ".ps1", ".ipynb",
    "dockerfile", ".gitignore", "license",
    "makefile", ".env.example",
}


def filter_useful_files(repository_tree: Dict[str, Any]) -> List[str]:
    """Return list of useful file paths — replaces RepositoryFileFilterService."""
    tree: List[Dict[str, Any]] = repository_tree.get("tree", [])
    useful = []
    for item in tree:
        item_type = item.get("type", "")
        if item_type != "blob":
            continue
        path: str = item.get("path", "")
        if is_vendor_or_build_path(path):
            continue
        lower = path.lower()
        name = lower.split("/")[-1]
        ext = "." + name.split(".")[-1] if "." in name else ""
        if ext in USEFUL_EXTENSIONS or name in USEFUL_EXTENSIONS:
            useful.append(path)
    return useful


# ──────────────────────────────────────────────
# Repository Type Detector
# ──────────────────────────────────────────────
def detect_repository_type(language: Optional[str], files: List[str]) -> str:
    """Determine repo type — replaces Java RepositoryTypeDetector."""
    if not files:
        return "EMPTY"

    lower_files = [f.lower() for f in files]
    file_names = [f.split("/")[-1] for f in lower_files]

    # README-only
    if len(files) <= 3 and all("readme" in f or "license" in f for f in lower_files):
        return "README_ONLY"

    has_notebooks = any(f.endswith(".ipynb") for f in lower_files)
    has_python = any(f.endswith(".py") for f in lower_files)
    has_java = any(f.endswith(".java") for f in lower_files)
    has_js = any(f.endswith(".js") or f.endswith(".jsx") for f in lower_files)
    has_ts = any(f.endswith(".ts") or f.endswith(".tsx") for f in lower_files)
    has_go = any(f.endswith(".go") for f in lower_files)
    has_dart = any(f.endswith(".dart") for f in lower_files)
    has_html = any(f.endswith(".html") for f in lower_files)
    has_css = any(f.endswith(".css") for f in lower_files)
    has_vue = any(f.endswith(".vue") for f in lower_files)

    # Notebooks / ML / Data Science
    if has_notebooks:
        return "JUPYTER_NOTEBOOK"
    if has_python and any(f in file_names for f in ["requirements.txt", "setup.py", "pyproject.toml"]):
        lower_all = " ".join(lower_files)
        if any(kw in lower_all for kw in ["train", "model", "dataset", "ml", "ai", "predict"]):
            return "MACHINE_LEARNING"
        return "PYTHON"

    # Frontend frameworks
    if has_ts or has_js:
        if any("angular" in f or "ng-" in f for f in lower_files):
            return "ANGULAR"
        if any("vue" in f for f in lower_files) or has_vue:
            return "VUE"
        if any("react" in f or "jsx" in f for f in lower_files):
            return "REACT"
        return "JAVASCRIPT"

    # Java / Spring
    if has_java:
        if any("pom.xml" == f or "build.gradle" == f for f in file_names):
            return "SPRING_BOOT"
        return "JAVA"

    if has_go:
        return "GO"
    if has_dart:
        return "FLUTTER"
    if (has_html or has_css) and not has_python:
        return "HTML_CSS"

    lang = (language or "").upper()
    if lang:
        return lang

    return "STANDARD"
