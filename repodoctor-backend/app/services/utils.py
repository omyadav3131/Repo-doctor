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
_ML_MODEL_EXTS = (".pkl", ".joblib", ".h5", ".hdf5", ".pt", ".pth", ".onnx", ".safetensors", ".tflite")
_ML_TOKENS = {
    "train", "training", "predict", "prediction", "inference", "dataset", "datasets",
    "sklearn", "scikit", "pytorch", "tensorflow", "keras", "xgboost", "lightgbm",
    "yolo", "transformer", "embeddings", "preprocessor", "feature_engineering",
}
_WEB_APP_MARKERS = {
    "manage.py", "wsgi.py", "asgi.py", "routes.py", "views.py", "urls.py",
    "schemas.py", "forms.py", "controllers", "templates", "static", "migrations",
}


def detect_repository_type(language: Optional[str], files: List[str]) -> str:
    """Determine repo type accurately using path tokens and project manifests."""
    if not files:
        return "EMPTY"

    lower_files = [f.lower().replace("\\", "/") for f in files]
    file_names = {f.split("/")[-1] for f in lower_files}
    path_tokens = set()
    for f in lower_files:
        for seg in f.split("/"):
            base = seg.rsplit(".", 1)[0] if "." in seg else seg
            for tok in re.split(r"[-_.\s]+", base):
                if tok:
                    path_tokens.add(tok)

    # README-only
    if len(files) <= 3 and all("readme" in f or "license" in f for f in lower_files):
        return "README_ONLY"

    has_notebooks = any(f.endswith(".ipynb") for f in lower_files)
    has_python = any(f.endswith(".py") for f in lower_files)
    has_java = any(f.endswith(".java") for f in lower_files)
    has_js = any(f.endswith(".js") or f.endswith(".jsx") for f in lower_files)
    has_ts = any(f.endswith(".ts") or f.endswith(".tsx") for f in lower_files)
    has_go = any(f.endswith(".go") for f in lower_files)
    has_rust = any(f.endswith(".rs") for f in lower_files)
    has_dart = any(f.endswith(".dart") for f in lower_files)
    has_html = any(f.endswith(".html") for f in lower_files)
    has_css = any(f.endswith(".css") for f in lower_files)
    has_vue = any(f.endswith(".vue") for f in lower_files)
    has_react = any(f.endswith((".jsx", ".tsx")) for f in lower_files)

    has_any_code = any([has_python, has_java, has_js, has_ts, has_go, has_rust, has_dart, has_notebooks])
    if not has_any_code and not has_html and not has_css:
        if any(f.endswith(".md") for f in lower_files):
            return "DOCUMENTATION_REPOSITORY"

    if has_notebooks and not has_java and not has_react and not has_vue:
        return "JUPYTER_NOTEBOOK"

    # Python projects (Web apps, APIs, CLI tools, or ML)
    if has_python:
        has_ml_artifacts = any(f.endswith(_ML_MODEL_EXTS) for f in lower_files)
        ml_token_hits = path_tokens & _ML_TOKENS
        is_web_app = bool(
            (file_names & _WEB_APP_MARKERS)
            or any("/templates/" in f or "/static/" in f or "/routes/" in f for f in lower_files)
            or (has_html and has_css)
        )
        if has_ml_artifacts or (len(ml_token_hits) >= 2 and not is_web_app) or ("train" in ml_token_hits and not is_web_app):
            return "MACHINE_LEARNING"
        if has_react or has_vue or has_ts:
            return "FULL_STACK"
        return "PYTHON"

    # Frontend / JS / TS frameworks
    if has_ts or has_js or has_vue:
        if "angular.json" in file_names or any("angular" in tok for tok in path_tokens):
            return "ANGULAR"
        if has_vue or "vue.config.js" in file_names:
            return "VUE"
        if has_react:
            return "REACT"
        return "TYPESCRIPT" if has_ts else "JAVASCRIPT"

    # Java / Spring
    if has_java:
        if "pom.xml" in file_names or "build.gradle" in file_names or "build.gradle.kts" in file_names:
            return "SPRING_BOOT"
        return "JAVA"

    if has_go:
        return "GO"
    if has_rust:
        return "RUST"
    if has_dart:
        return "FLUTTER"
    if has_html or has_css:
        return "HTML_CSS"

    lang = (language or "").strip().upper()
    return lang if lang else "SOFTWARE"

    return "STANDARD"
