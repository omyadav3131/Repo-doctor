"""
Analysis Result Service — replaces Java AnalysisResultService.
Persists analysis results to SQLite via SQLAlchemy.
"""

import json
import logging
from datetime import datetime
from app.core.database import AnalysisResultModel, SessionLocal
from app.models.schemas import AnalysisResponse

logger = logging.getLogger(__name__)


def save_analysis(response: AnalysisResponse, repository_url: str) -> AnalysisResultModel:
    db = SessionLocal()
    try:
        record = AnalysisResultModel(
            repository_url=repository_url,
            owner=response.repository.owner,
            repository_name=response.repository.repository_name,
            analysis_date=datetime.utcnow(),
            status=response.status,
            overall_score=response.overall.score if response.overall else None,
            grade=response.overall.grade if response.overall else None,
            repository_health=response.overall.health if response.overall else None,
            hygiene_score=response.dimensions.hygiene.score if response.dimensions and response.dimensions.hygiene else None,
            readme_score=response.dimensions.readme.score if response.dimensions and response.dimensions.readme else None,
            structure_score=response.dimensions.structure.score if response.dimensions and response.dimensions.structure else None,
            commit_quality_score=response.dimensions.commit_quality.score if response.dimensions and response.dimensions.commit_quality else None,
            documentation_score=response.dimensions.documentation.score if response.dimensions and response.dimensions.documentation else None,
            code_quality_score=response.dimensions.code_quality.score if response.dimensions and response.dimensions.code_quality else None,
            overall_confidence=response.overall.confidence if response.overall else None,
            recommendation_count=len(response.recommendations) if response.recommendations else 0,
            analysis_snapshot=response.model_dump_json(by_alias=True),
        )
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


def get_analysis_by_id(analysis_id: str):
    db = SessionLocal()
    try:
        return db.query(AnalysisResultModel).filter(
            AnalysisResultModel.id == analysis_id
        ).first()
    finally:
        db.close()


def delete_analysis_by_id(analysis_id: str) -> bool:
    db = SessionLocal()
    try:
        record = db.query(AnalysisResultModel).filter(
            AnalysisResultModel.id == analysis_id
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
        excellent = db.query(func.count(AnalysisResultModel.id)).filter(AnalysisResultModel.grade == 'A').scalar()
        needs_work = db.query(func.count(AnalysisResultModel.id)).filter(AnalysisResultModel.grade.in_(['C', 'D', 'F'])).scalar()
        
        return {
            "totalAnalyses": total,
            "averageScore": round(float(avg_score)),
            "excellentRepos": excellent,
            "needsWorkRepos": needs_work,
            "recentAnalyses": []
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

