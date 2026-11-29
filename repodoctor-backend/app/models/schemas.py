from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, AliasChoices
from datetime import datetime


# ──────────────────────────────────────────────
# Enums (mirrors Java AnalysisStatus enum)
# ──────────────────────────────────────────────
class AnalysisStatus(str, Enum):
    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"
    NOT_ANALYZABLE = "NOT_ANALYZABLE"
    FETCH_FAILED = "FETCH_FAILED"
    UNSUPPORTED = "UNSUPPORTED"
    RATE_LIMITED = "RATE_LIMITED"   


# ──────────────────────────────────────────────
# DimensionResult (mirrors Java DimensionResult)
# ──────────────────────────────────────────────
class DimensionResult(BaseModel):
    status: AnalysisStatus
    status_reason: Optional[str] = None
    score: Optional[int] = None
    confidence: Optional[float] = None
    confidence_reason: Optional[str] = None
    weight: Optional[float] = None
    contribution: Optional[float] = None
    total_candidate_item_count: Optional[int] = None
    analyzed_item_count: Optional[int] = None
    failed_item_count: Optional[int] = None
    evidence: List[str] = []
    issues: List[str] = []
    details: Dict[str, Any] = {}

    @classmethod
    def not_analyzable(cls, reason: str) -> "DimensionResult":
        return cls(status=AnalysisStatus.NOT_ANALYZABLE, status_reason=reason)

    @classmethod
    def fetch_failed(cls, reason: str) -> "DimensionResult":
        return cls(status=AnalysisStatus.FETCH_FAILED, status_reason=reason)

    def model_copy_with(self, **kwargs) -> "DimensionResult":
        data = self.model_dump()
        data.update(kwargs)
        return DimensionResult(**data)


# ──────────────────────────────────────────────
# RepositoryMetadata
# ──────────────────────────────────────────────
class RepositoryMetadata(BaseModel):
    owner: str
    repository_name: str
    repository_url: str
    description: Optional[str] = None
    stars: Optional[int] = None
    forks: Optional[int] = None
    watchers: Optional[int] = None
    open_issues: Optional[int] = None
    language: Optional[str] = None
    license: Optional[str] = None
    default_branch: str = "main"
    updated_at: Optional[str] = None
    archived: bool = False
    file_count: int = 0


# ──────────────────────────────────────────────
# AnalysisScope
# ──────────────────────────────────────────────
class AnalysisScope(BaseModel):
    commit_limit: int = 100
    file_limit: int = 50
    tree_was_truncated: bool = False
    note: str = "Analysis covers the most recent 100 commits and up to 50 source code files."


# ──────────────────────────────────────────────
# Recommendation
# ──────────────────────────────────────────────
class Recommendation(BaseModel):
    priority: str  # CRITICAL | HIGH | MEDIUM | LOW
    category: str
    title: str
    description: str
    affected_items: List[str] = []
    evidence: str = ""
    example: str = ""
    benefit: str = ""
    impact_score: int = 0


# ──────────────────────────────────────────────
# OverallResult
# ──────────────────────────────────────────────
class OverallResult(BaseModel):
    status: AnalysisStatus
    score: int
    confidence: float
    grade: str
    health: str
    valid_dimension_count: int
    excluded_dimensions: List[str] = []
    warnings: List[str] = []
    evidence: List[str] = []
    reasoning: List[str] = []
    unsupported_metrics: List[str] = []
    unknown_metrics: List[str] = []
    is_partial: bool = False
    repository_type: Optional[str] = None
    weighted_dimensions: Dict[str, DimensionResult] = {}


# ──────────────────────────────────────────────
# Request / Response
# ──────────────────────────────────────────────
class AnalyzeRequest(BaseModel):
    repository_url: str = Field(
        validation_alias=AliasChoices("repository_url", "repositoryUrl")
    )


class AnalysisResponse(BaseModel):
    analysis_id: Optional[str] = None
    analyzed_at: Optional[datetime] = None
    repository: RepositoryMetadata
    scope: AnalysisScope
    hygiene: Optional[DimensionResult] = None
    readme: Optional[DimensionResult] = None
    structure: Optional[DimensionResult] = None
    commit_quality: Optional[DimensionResult] = None
    documentation: Optional[DimensionResult] = None
    code_quality: Optional[DimensionResult] = None
    overall: OverallResult
    recommendations: List[Recommendation] = []
    status: str = "REPOSITORY_ANALYSIS_COMPLETED"
    warnings: List[str] = []
