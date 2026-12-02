"""
Analysis Result Service — replaces Java AnalysisResultService.
Persists analysis results to SQLite via SQLAlchemy.
"""

import json
import logging
import uuid
from datetime import datetime
from sqlalchemy import text
from app.core import database as db_module
from app.core.database import AnalysisResultModel, SessionLocal
from app.models.schemas import AnalysisResponse

logger = logging.getLogger(__name__)


def save_analysis(response: AnalysisResponse, repository_url: str) -> AnalysisResultModel:
    db = SessionLocal()
    try:
        record_kwargs = dict(
            repository_url=repository_url,
            owner=response.repository.owner,
            repository_name=response.repository.repository_name,
            analysis_date=datetime.utcnow(),
            status=response.status,
            overall_score=response.overall.score if response.overall else None,
            grade=response.overall.grade if response.overall else None,
            repository_health=response.overall.health if response.overall else None,
            hygiene_score=response.hygiene.score if response.hygiene else None,
            readme_score=response.readme.score if response.readme else None,
            structure_score=response.structure.score if response.structure else None,
            commit_quality_score=response.commit_quality.score if response.commit_quality else None,
            documentation_score=response.documentation.score if response.documentation else None,
            code_quality_score=response.code_quality.score if response.code_quality else None,
            overall_confidence=response.overall.confidence if response.overall else None,
            recommendation_count=len(response.recommendations) if response.recommendations else 0,
            analysis_snapshot=response.model_dump_json(by_alias=True),
        )
        if db_module.ID_IS_INTEGER:
            if not db_module.ID_HAS_DEFAULT:
                next_id = db.execute(text("SELECT COALESCE(MAX(id), 0) + 1 FROM analysis_results")).scalar()
                record_kwargs["id"] = int(next_id or 1)
        else:
            record_kwargs["id"] = str(uuid.uuid4())
        record = AnalysisResultModel(**record_kwargs)
        db.add(record)
        db.commit()
        db.refresh(record)
        logger.info("Saved analysis result id=%s for %s", record.id, repository_url)
        return record
    except Exception as e:
        db.rollback()
        logger.error("Failed to save analysis: %s", str(e))
        raise
    finally:
        db.close()


def get_all_analyses(page: int = 0, size: int = 20):
    db = SessionLocal()
    try:
        return (
            db.query(AnalysisResultModel)
            .order_by(AnalysisResultModel.analysis_date.desc())
            .offset(page * size)
            .limit(size)
            .all()
        )
    finally:
        db.close()


def _coerce_id(analysis_id: str):
    if db_module.ID_IS_INTEGER:
        try:
            return int(analysis_id)
        except (TypeError, ValueError):
            return analysis_id
    return analysis_id


def get_analysis_by_id(analysis_id: str):
    db = SessionLocal()
    try:
        return db.query(AnalysisResultModel).filter(
            AnalysisResultModel.id == _coerce_id(analysis_id)
        ).first()
    finally:
        db.close()


def delete_analysis_by_id(analysis_id: str) -> bool:
    db = SessionLocal()
    try:
        record = db.query(AnalysisResultModel).filter(
            AnalysisResultModel.id == _coerce_id(analysis_id)
        ).first()
        if not record:
            return False
        db.delete(record)
        db.commit()
        return True
    except Exception as e:
        db.rollback()
        logger.error("Failed to delete analysis: %s", str(e))
        raise
    finally:
        db.close()


def get_dashboard_statistics():
    from sqlalchemy import func
    db = SessionLocal()
    try:
        total = db.query(func.count(AnalysisResultModel.id)).scalar()
        avg_score = db.query(func.avg(AnalysisResultModel.overall_score)).scalar() or 0.0
        excellent = db.query(func.count(AnalysisResultModel.id)).filter(
            AnalysisResultModel.grade.in_(["A+", "A"])
        ).scalar()
        needs_work = db.query(func.count(AnalysisResultModel.id)).filter(AnalysisResultModel.grade.in_(['C', 'D', 'F'])).scalar()
        
        latest = (
            db.query(AnalysisResultModel)
            .order_by(AnalysisResultModel.analysis_date.desc())
            .first()
        )
        recent_analysis = (
            {"owner": latest.owner, "repositoryName": latest.repository_name}
            if latest else None
        )

        return {
            "totalAnalyses": total,
            "averageScore": round(float(avg_score)),
            "excellentRepos": excellent,
            "needsWorkRepos": needs_work,
            "recentAnalysis": recent_analysis,
            "recentAnalyses": [recent_analysis] if recent_analysis else [],
        }
    finally:
        db.close()

def get_analysis_by_repo_name(owner: str, repo: str):
    db = SessionLocal()
    try:
        return db.query(AnalysisResultModel).filter(
            AnalysisResultModel.owner == owner,
            AnalysisResultModel.repository_name == repo
        ).order_by(AnalysisResultModel.analysis_date.desc()).first()
    finally:
        db.close()

