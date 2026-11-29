from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, AliasChoices, ConfigDict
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
    model_config = ConfigDict(populate_by_name=True)

    status: AnalysisStatus
    status_reason: Optional[str] = Field(default=None, alias="statusReason")
    score: Optional[int] = None
    confidence: Optional[float] = None
    confidence_reason: Optional[str] = Field(default=None, alias="confidenceReason")
    weight: Optional[float] = None
    contribution: Optional[float] = None
    total_candidate_item_count: Optional[int] = Field(default=None, alias="totalCandidateItemCount")
    analyzed_item_count: Optional[int] = Field(default=None, alias="analyzedItemCount")
    failed_item_count: Optional[int] = Field(default=None, alias="failedItemCount")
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
    model_config = ConfigDict(populate_by_name=True)

    owner: str
    repository_name: str = Field(alias="repository")
    repository_url: str = Field(alias="repositoryUrl")
    description: Optional[str] = None
    stars: Optional[int] = None
    forks: Optional[int] = None
    watchers: Optional[int] = None
    open_issues: Optional[int] = Field(default=None, alias="openIssues")
    language: Optional[str] = None
    license: Optional[str] = None
    default_branch: str = Field(default="main", alias="defaultBranch")
    updated_at: Optional[str] = Field(default=None, alias="lastUpdated")
    archived: bool = False
    file_count: int = Field(default=0, alias="fileCount")


# ──────────────────────────────────────────────
# AnalysisScope
# ──────────────────────────────────────────────
class AnalysisScope(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    commit_limit: int = Field(default=100, alias="commitLimit")
    file_limit: int = Field(default=50, alias="fileLimit")
    tree_was_truncated: bool = Field(default=False, alias="treeWasTruncated")
    note: str = "Analysis covers the most recent 100 commits and up to 50 source code files."


# ──────────────────────────────────────────────
# Recommendation
# ──────────────────────────────────────────────
class Recommendation(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    priority: str  # CRITICAL | HIGH | MEDIUM | LOW
    category: str
    title: str
    description: str
    affected_items: List[str] = Field(default_factory=list, alias="affectedItems")
    evidence: str = ""
    example: str = ""
    benefit: str = ""
    impact_score: int = Field(default=0, alias="impactScore")


# ──────────────────────────────────────────────
# OverallResult
# ──────────────────────────────────────────────
class OverallResult(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    status: AnalysisStatus
    score: int
    base_score: Optional[int] = Field(default=None, alias="baseScore")
    confidence: float
    grade: str
    health: str = Field(alias="repositoryHealth")
    valid_dimension_count: int = Field(alias="validDimensionCount")
    excluded_dimensions: List[str] = Field(default_factory=list, alias="excludedDimensions")
    warnings: List[str] = []
    evidence: List[str] = []
    reasoning: List[str] = []
    unsupported_metrics: List[str] = Field(default_factory=list, alias="unsupportedMetrics")
    unknown_metrics: List[str] = Field(default_factory=list, alias="unknownMetrics")
    is_partial: bool = Field(default=False, alias="isPartial")
    repository_type: Optional[str] = Field(default=None, alias="repositoryType")
    adjustments: Dict[str, str] = {}
    weighted_dimensions: Dict[str, DimensionResult] = Field(default_factory=dict, alias="weightedDimensions")


# ──────────────────────────────────────────────
# Request / Response
# ──────────────────────────────────────────────
class AnalyzeRequest(BaseModel):
    repository_url: str = Field(
        validation_alias=AliasChoices("repository_url", "repositoryUrl")
    )


class AnalysisResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    analysis_id: Optional[str] = Field(default=None, alias="analysisId")
    analyzed_at: Optional[datetime] = Field(default=None, alias="analyzedAt")
    repository: RepositoryMetadata
    scope: AnalysisScope
    hygiene: Optional[DimensionResult] = None
    readme: Optional[DimensionResult] = None
    structure: Optional[DimensionResult] = None
    commit_quality: Optional[DimensionResult] = Field(default=None, alias="commitQuality")
    documentation: Optional[DimensionResult] = None
    code_quality: Optional[DimensionResult] = Field(default=None, alias="codeQuality")
    overall: OverallResult
    recommendations: List[Recommendation] = []
    status: str = "REPOSITORY_ANALYSIS_COMPLETED"
    warnings: List[str] = []
