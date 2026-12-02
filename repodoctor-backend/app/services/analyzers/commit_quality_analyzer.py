"""
Commit Quality Analyzer — replaces Java CommitQualityAnalyzerService.
Classifies commits as GOOD / WEAK / GENERIC / MERGE and scores them.
"""

import re
import logging
from enum import Enum
from typing import Any, Dict, List, Optional
from app.models.schemas import AnalysisStatus, DimensionResult

logger = logging.getLogger(__name__)

GENERIC_MESSAGES = {
    "update", "updates", "updated", "fix", "fixed", "changes", "change",
    "done", "final", "test", "testing", "commit", "initial commit",
    "first commit", "upload files", "uploaded files", "add files", "added files",
    "minor changes", "small changes", "bug fix", "latest", "new changes",
}

VAGUE_PHRASES = [
    "some changes", "some updates", "some fixes", "new features",
    "project changes", "project files", "code changes", "updated code",
    "update code", "updated project", "update project", "misc changes",
    "minor update", "small update", "various changes", "few changes",
]

ACTION_VERBS = {
    "add", "added", "implement", "implemented", "create", "created",
    "build", "built", "fix", "fixed", "resolve", "resolved",
    "remove", "removed", "delete", "deleted", "refactor", "refactored",
    "optimize", "optimized", "improve", "improved", "update", "updated",
    "configure", "configured", "integrate", "integrated", "migrate", "migrated",
    "replace", "replaced", "rename", "renamed", "handle", "handled",
    "prevent", "prevented", "support", "supported", "enable", "enabled",
    "disable", "disabled", "validate", "validated", "design", "designed",
    "deploy", "deployed", "document", "documented", "revise", "revised",
    "refine", "refined", "change", "changed", "expose", "exposed",
    "clean", "cleaned", "cleanup", "restore", "restored", "move", "moved",
    "reorganize", "reorganized", "simplify", "simplified", "enhance", "enhanced",
    "correct", "corrected", "adjust", "adjusted", "introduce", "introduced",
    "extend", "extended", "protect", "protected", "allow", "allowed",
}

MERGE_PATTERN = re.compile(r"(?i)^merge\s+(pull request|branch|remote-tracking branch|tag).*")
VERSION_ONLY_PATTERN = re.compile(r"(?i)^v?\d+(?:\.\d+){0,3}$")
CONVENTIONAL_COMMIT_PATTERN = re.compile(
    r"(?i)^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)"
    r"(\([a-z0-9._-]+\))?!?:\s+.+"
)


class CommitType(Enum):
    GOOD = "GOOD"
    WEAK = "WEAK"
    GENERIC = "GENERIC"
    MERGE = "MERGE"


def analyze_commits(commits: List[Dict[str, Any]], repository_type: str) -> DimensionResult:
    if not commits:
        return DimensionResult.not_analyzable("No commits found")

    total_commits = good = weak = generic = merge = conventional = 0
    total_length = 0
    generic_messages: List[str] = []
    weak_messages: List[str] = []
    commit_issues: List[str] = []
    reasons: List[str] = []
    evidence: List[str] = []
    message_frequency: Dict[str, int] = {}

    for commit_data in commits:
        message = _extract_message(commit_data)
        if not message or not message.strip():
            continue
        first_line = message.splitlines()[0].strip()
        if not first_line:
            continue

        total_commits += 1
        total_length += len(first_line)

        commit_type = _classify_commit(first_line)

        if commit_type != CommitType.MERGE:
            normalized = _normalize(first_line)
            message_frequency[normalized] = message_frequency.get(normalized, 0) + 1

        if commit_type == CommitType.GOOD:
            good += 1
        elif commit_type == CommitType.WEAK:
            weak += 1
            weak_messages.append(first_line)
            commit_issues.append(f"Weak commit message: {first_line}")
        elif commit_type == CommitType.GENERIC:
            generic += 1
            generic_messages.append(first_line)
            commit_issues.append(f"Generic commit message: {first_line}")
        elif commit_type == CommitType.MERGE:
            merge += 1

        if commit_type != CommitType.MERGE and CONVENTIONAL_COMMIT_PATTERN.match(first_line):
            conventional += 1

    non_merge = total_commits - merge

    if non_merge == 0:
        return DimensionResult.not_analyzable(
            "All analyzed commits are merge commits or no meaningful commits found"
        )

    if non_merge >= 5:
        status = AnalysisStatus.SUCCESS
        confidence = min(1.0, non_merge / 20.0)
    else:
        status = AnalysisStatus.PARTIAL
        confidence = non_merge / 20.0

    repeated_count = _calculate_repeated(message_frequency, commit_issues)
    avg_length = round(total_length / total_commits, 2) if total_commits > 0 else 0.0

    score = _calculate_score(total_commits, good, weak, generic, merge, conventional, repeated_count)

    if good > 0:
        good_ratio = good / non_merge
        if good_ratio >= 0.7:
            reasons.append("✔ Excellent use of descriptive, action-oriented commits")
        elif good_ratio >= 0.4:
            reasons.append("✔ Good mix of descriptive commits")

    if conventional > 0:
        reasons.append(f"✔ Conventional Commit format detected ({conventional} commits)")
    if generic > 0:
        reasons.append(f"✘ Generic commit messages detected ({generic} commits)")
    if repeated_count > 0:
        reasons.append(f"✘ Repeated identical commit messages used ({repeated_count} instances)")
    if weak > 0 and generic == 0:
        reasons.append(f"✘ Vague commit messages detected ({weak} commits)")

    details = {
        "totalCommitsAnalyzed": total_commits,
        "goodCommitCount": good,
        "weakCommitCount": weak,
        "genericCommitCount": generic,
        "mergeCommitCount": merge,
        "conventionalCommitCount": conventional,
        "repeatedMessageCount": repeated_count,
        "averageMessageLength": avg_length,
        "genericCommitMessages": generic_messages,
        "weakCommitMessages": weak_messages,
        "commitIssues": commit_issues,
        "reasons": reasons,
        "scopeNote": "Analysis covers the most recent 100 commits.",
    }

    result = DimensionResult(
        status=status,
        score=score,
        confidence=confidence,
        total_candidate_item_count=len(commits),
        analyzed_item_count=total_commits,
        failed_item_count=0,
        issues=commit_issues,
        evidence=evidence,
        details=details,
    )
    if status == AnalysisStatus.PARTIAL:
        result = result.model_copy_with(
            status_reason=f"Only {non_merge} non-merge commits available (minimum 5 required for full confidence)"
        )
    return result


def _classify_commit(message: str) -> CommitType:
    normalized = _normalize(message)

    if MERGE_PATTERN.match(message):
        return CommitType.MERGE
    if normalized in GENERIC_MESSAGES:
        return CommitType.GENERIC
    if VERSION_ONLY_PATTERN.match(normalized):
        return CommitType.GENERIC
    if len(normalized) < 8:
        return CommitType.GENERIC
    if _contains_vague_phrase(normalized):
        return CommitType.WEAK
    if CONVENTIONAL_COMMIT_PATTERN.match(message):
        return CommitType.GOOD
    if len(normalized) < 15:
        return CommitType.WEAK
    if _contains_action_verb(normalized):
        return CommitType.GOOD
    return CommitType.WEAK


def _contains_vague_phrase(normalized: str) -> bool:
    return any(phrase in normalized for phrase in VAGUE_PHRASES)


def _contains_action_verb(normalized: str) -> bool:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", normalized)
    words = cleaned.strip().split()
    return any(w in ACTION_VERBS for w in words[:5])


def _calculate_repeated(frequency: Dict[str, int], issues: List[str]) -> int:
    count = 0
    for msg, freq in frequency.items():
        if freq > 1:
            count += freq - 1
            issues.append(f"Repeated commit message: {msg} ({freq} times)")
    return count


def _calculate_score(total, good, weak, generic, merge, conventional, repeated) -> int:
    quality_relevant = total - merge
    if quality_relevant <= 0:
        return 0

    weighted = good + (weak * 0.40)
    ratio = weighted / quality_relevant
    score = round(ratio * 100)

    conventional_ratio = conventional / quality_relevant
    if conventional_ratio >= 0.2:
        score += 5

    # Penalize generic and repeated commit messages directly
    if generic > 0:
        score -= min(20, generic * 3)
    if repeated > 0:
        score -= min(15, repeated * 2)

    # A repo with generic or repeated commits cannot earn a perfect 100
    if generic > 0 or repeated > 0:
        score = min(score, 94)

    return max(0, min(score, 100))


def _extract_message(commit_data: Dict[str, Any]) -> Optional[str]:
    commit_obj = commit_data.get("commit")
    if not isinstance(commit_obj, dict):
        return None
    return commit_obj.get("message")


def _normalize(message: str) -> str:
    return re.sub(r"\s+", " ", message.lower().strip())
