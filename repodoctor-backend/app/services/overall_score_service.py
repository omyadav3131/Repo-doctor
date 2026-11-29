"""
Overall Repository Score Service — replaces Java OverallRepositoryScoreService.
Aggregates 6 dimension scores with dynamic weight redistribution.
"""

from typing import Dict, List, Optional
from app.models.schemas import AnalysisStatus, DimensionResult, OverallResult

BASE_WEIGHTS: Dict[str, float] = {
    "Hygiene": 0.15,
    "README": 0.15,
    "Project Structure": 0.15,
    "Commit Quality": 0.15,
    "Documentation": 0.15,
    "Code Quality": 0.25,
}


def calculate_overall_score(
    hygiene: Optional[DimensionResult],
    readme: Optional[DimensionResult],
    structure: Optional[DimensionResult],
    commit_quality: Optional[DimensionResult],
    documentation: Optional[DimensionResult],
    code_quality: Optional[DimensionResult],
    repository_type: str,
) -> OverallResult:
    dimensions = {
        "Hygiene": hygiene,
        "README": readme,
        "Project Structure": structure,
        "Commit Quality": commit_quality,
        "Documentation": documentation,
        "Code Quality": code_quality,
    }

    excluded: List[str] = []
    unsupported: List[str] = []
    unknown: List[str] = []
    warnings: List[str] = []
    evidence: List[str] = []
    reasoning: List[str] = []

    valid_weight_sum = 0.0
    valid_count = 0
    total_conf_weight = 0.0
    total_conf_score = 0.0

    for name, result in dimensions.items():
        if result is None:
            excluded.append(name)
            continue

        if result.status in (AnalysisStatus.SUCCESS, AnalysisStatus.PARTIAL) and result.score is not None:
            valid_weight_sum += BASE_WEIGHTS[name]
            valid_count += 1
            conf = result.confidence if result.confidence is not None else 1.0
            total_conf_score += conf * BASE_WEIGHTS[name]
            total_conf_weight += BASE_WEIGHTS[name]
        else:
            excluded.append(name)
            if result.status_reason:
                warnings.append(f"{name} excluded: {result.status_reason}")
            if result.status in (AnalysisStatus.NOT_ANALYZABLE, AnalysisStatus.UNSUPPORTED,
                                 AnalysisStatus.RATE_LIMITED, AnalysisStatus.FETCH_FAILED):
                unsupported.append(name)
            else:
                unknown.append(name)

        # Collect dimension reasons
        reasons_list = result.details.get("reasons", [])
        if isinstance(reasons_list, list):
            for r in reasons_list:
                reasoning.append(f"[{name}] {r}")

    if valid_weight_sum <= 0 or valid_count == 0:
        return OverallResult(
            status=AnalysisStatus.NOT_ANALYZABLE,
            score=0,
            base_score=0,
            confidence=0.0,
            grade="F",
            health="CRITICAL",
            valid_dimension_count=0,
            excluded_dimensions=excluded,
            warnings=warnings,
            evidence=evidence,
            reasoning=reasoning,
            unsupported_metrics=unsupported,
            unknown_metrics=unknown,
            is_partial=True,
            repository_type=repository_type,
            adjustments={},
            weighted_dimensions={},
        )

    overall_confidence = total_conf_score / total_conf_weight if total_conf_weight > 0 else 0.0
    overall_confidence = max(0.0, min(1.0, overall_confidence))

    # Weighted score calculation with dynamic redistribution
    final_score_raw = 0.0
    weighted_dims: Dict[str, DimensionResult] = {}

    for name, result in dimensions.items():
        if (result is not None and
                result.status in (AnalysisStatus.SUCCESS, AnalysisStatus.PARTIAL) and
                result.score is not None):
            base_weight = BASE_WEIGHTS[name]
            redistributed = base_weight / valid_weight_sum
            contribution = result.score * redistributed
            final_score_raw += contribution

            weighted_dims[name] = result.model_copy_with(
                weight=round(redistributed, 4),
                contribution=round(contribution, 2),
            )
            evidence.append(
                f"{name} contributed {round(contribution, 2)} to the final score "
                f"(Weight: {round(redistributed * 100, 2)}%)."
            )

    final_score = int(round(max(0, min(100, final_score_raw))))
    health = _map_health(final_score)
    grade = _calculate_grade(final_score)
    final_status = AnalysisStatus.SUCCESS if not excluded else AnalysisStatus.PARTIAL

    adjustments: Dict[str, str] = {}
    if excluded:
        adjustments["Weight Redistribution"] = (
            f"Excluded {', '.join(excluded)}; weights redistributed across {valid_count} active dimensions."
        )

    return OverallResult(
        status=final_status,
        score=final_score,
        base_score=final_score,
        confidence=round(overall_confidence, 2),
        grade=grade,
        health=health,
        valid_dimension_count=valid_count,
        excluded_dimensions=excluded,
        warnings=warnings,
        evidence=evidence,
        reasoning=reasoning,
        unsupported_metrics=unsupported,
        unknown_metrics=unknown,
        is_partial=final_status == AnalysisStatus.PARTIAL,
        repository_type=repository_type,
        adjustments=adjustments,
        weighted_dimensions=weighted_dims,
    )


def _map_health(score: int) -> str:
    if score >= 90:
        return "EXCELLENT"
    if score >= 75:
        return "GOOD"
    if score >= 50:
        return "NEEDS_IMPROVEMENT"
    if score >= 25:
        return "POOR"
    return "CRITICAL"


def _calculate_grade(score: int) -> str:
    if score >= 90:
        return "A+"
    if score >= 80:
        return "A"
    if score >= 70:
        return "B"
    if score >= 60:
        return "C"
    if score >= 50:
        return "D"
    return "F"
