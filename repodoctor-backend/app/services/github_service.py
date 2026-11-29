"""
GitHub API service — replaces Java GitHubService.
Uses httpx for async HTTP with retry logic via tenacity.
Caches responses with cachetools to avoid rate limit hits.
"""

import logging
import httpx
from typing import Any, Dict, List, Optional
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from cachetools import TTLCache
from functools import wraps

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

GITHUB_BASE_URL = "https://api.github.com"
CONNECT_TIMEOUT = 10.0
READ_TIMEOUT = 30.0

# In-memory TTL caches (replaces Spring Caffeine Cache)
_repo_cache: TTLCache = TTLCache(maxsize=256, ttl=300)
_tree_cache: TTLCache = TTLCache(maxsize=256, ttl=300)
_readme_cache: TTLCache = TTLCache(maxsize=256, ttl=300)
_commits_cache: TTLCache = TTLCache(maxsize=256, ttl=300)


class GitHubApiException(Exception):
    def __init__(self, status_code: int, error_code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message


def _build_headers() -> Dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "RepoDoctor",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if settings.github_token and settings.github_token.strip():
        headers["Authorization"] = f"Bearer {settings.github_token}"
    return headers


def _handle_error(response: httpx.Response) -> None:
    status = response.status_code

    if status == 401:
        raise GitHubApiException(401, "GITHUB_AUTHENTICATION_FAILED",
                                 "GitHub authentication failed. Check your GitHub token.")

    if status == 403:
        remaining = response.headers.get("X-RateLimit-Remaining")
        if remaining == "0":
            reset_header = response.headers.get("X-RateLimit-Reset", "")
            message = "GitHub API rate limit exceeded."
            try:
                import time
                minutes = max(1, (int(reset_header) - int(time.time())) // 60)
                message += f" Resets in approximately {minutes} minutes."
            except Exception:
                pass
            raise GitHubApiException(429, "GITHUB_RATE_LIMIT_EXCEEDED", message)
        raise GitHubApiException(403, "GITHUB_ACCESS_DENIED",
                                 "GitHub API access was denied for this repository.")

    if status == 404:
        raise GitHubApiException(404, "REPOSITORY_NOT_FOUND",
                                 "GitHub repository or requested resource was not found.")

    if status == 409:
        raise GitHubApiException(409, "REPOSITORY_EMPTY",
                                 "Repository is empty or has no content.")

    raise GitHubApiException(502, "GITHUB_API_ERROR",
                             f"GitHub API request failed with status {status}")


@retry(
    retry=retry_if_exception_type(GitHubApiException),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=2, min=2, max=16),
    reraise=True,
)
def get_repository(owner: str, repository: str) -> Dict[str, Any]:
    """Fetch repository metadata. Cached for 5 minutes."""
    cache_key = f"repo:{owner}/{repository}"
    if cache_key in _repo_cache:
        return _repo_cache[cache_key]

    try:
        with httpx.Client(timeout=httpx.Timeout(READ_TIMEOUT, connect=CONNECT_TIMEOUT)) as client:
            resp = client.get(
                f"{GITHUB_BASE_URL}/repos/{owner}/{repository}",
                headers=_build_headers()
            )
            if resp.status_code != 200:
                _handle_error(resp)
            data = resp.json()
            if data.get("default_branch") is None:
                logger.warning("Repository has no default branch (possibly empty): %s/%s", owner, repository)
            _repo_cache[cache_key] = data
            return data
    except httpx.ConnectError:
        raise GitHubApiException(503, "GITHUB_CONNECTION_ERROR", "Unable to connect to GitHub API.")


@retry(
    retry=retry_if_exception_type(GitHubApiException),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=2, min=2, max=16),
    reraise=True,
)
def get_repository_tree(owner: str, repository: str, branch: str) -> Dict[str, Any]:
    """Fetch the recursive file tree. Cached for 5 minutes."""
    cache_key = f"tree:{owner}/{repository}/{branch}"
    if cache_key in _tree_cache:
        return _tree_cache[cache_key]

    try:
        with httpx.Client(timeout=httpx.Timeout(READ_TIMEOUT, connect=CONNECT_TIMEOUT)) as client:
            resp = client.get(
                f"{GITHUB_BASE_URL}/repos/{owner}/{repository}/git/trees/{branch}",
                params={"recursive": "1"},
                headers=_build_headers()
            )
            if resp.status_code in (404, 409):
                logger.warning("Repository tree not available for %s/%s (status %d)",
                               owner, repository, resp.status_code)
                return {"tree": [], "truncated": False}
            if resp.status_code != 200:
                _handle_error(resp)
            data = resp.json()
            _tree_cache[cache_key] = data
            return data
    except httpx.ConnectError:
        raise GitHubApiException(503, "GITHUB_CONNECTION_ERROR", "Unable to connect to GitHub API.")


@retry(
    retry=retry_if_exception_type(GitHubApiException),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=2, min=2, max=16),
    reraise=True,
)
def get_readme(owner: str, repository: str) -> Optional[Dict[str, Any]]:
    """Fetch README data. Returns None if no README exists."""
    cache_key = f"readme:{owner}/{repository}"
    if cache_key in _readme_cache:
        return _readme_cache[cache_key]

    try:
        with httpx.Client(timeout=httpx.Timeout(READ_TIMEOUT, connect=CONNECT_TIMEOUT)) as client:
            resp = client.get(
                f"{GITHUB_BASE_URL}/repos/{owner}/{repository}/readme",
                headers=_build_headers()
            )
            if resp.status_code == 404:
                _readme_cache[cache_key] = None
                return None
            if resp.status_code != 200:
                _handle_error(resp)
            data = resp.json()
            _readme_cache[cache_key] = data
            return data
    except httpx.ConnectError:
        raise GitHubApiException(503, "GITHUB_CONNECTION_ERROR", "Unable to connect to GitHub API.")


@retry(
    retry=retry_if_exception_type(GitHubApiException),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=2, min=2, max=16),
    reraise=True,
)
def get_commits(owner: str, repository: str) -> List[Dict[str, Any]]:
    """Fetch last 100 commits. Cached for 5 minutes."""
    cache_key = f"commits:{owner}/{repository}"
    if cache_key in _commits_cache:
        return _commits_cache[cache_key]

    try:
        with httpx.Client(timeout=httpx.Timeout(READ_TIMEOUT, connect=CONNECT_TIMEOUT)) as client:
            resp = client.get(
                f"{GITHUB_BASE_URL}/repos/{owner}/{repository}/commits",
                params={"per_page": 100},
                headers=_build_headers()
            )
            if resp.status_code == 409:
                logger.warning("No commits found for %s/%s (empty repo)", owner, repository)
                return []
            if resp.status_code != 200:
                _handle_error(resp)
            data = resp.json()
            _commits_cache[cache_key] = data
            return data
    except httpx.ConnectError:
        raise GitHubApiException(503, "GITHUB_CONNECTION_ERROR", "Unable to connect to GitHub API.")


def get_raw_file_content(owner: str, repository: str, branch: str, file_path: str) -> Optional[str]:
    """Fetch raw content of a single file from GitHub."""
    url = f"https://raw.githubusercontent.com/{owner}/{repository}/{branch}/{file_path}"
    try:
        with httpx.Client(timeout=httpx.Timeout(20.0, connect=10.0)) as client:
            resp = client.get(url, headers={"User-Agent": "RepoDoctor"})
            if resp.status_code == 200:
                return resp.text
            return None
    except Exception as e:
        logger.debug("Failed to fetch %s: %s", file_path, str(e))
        return None


def get_rate_limit() -> Dict[str, Any]:
    """Check current GitHub API rate limit."""
    with httpx.Client(timeout=httpx.Timeout(10.0)) as client:
        resp = client.get(f"{GITHUB_BASE_URL}/rate_limit", headers=_build_headers())
        return resp.json()
