import os
from sqlalchemy import create_engine, Column, String, Integer, Float, DateTime, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime
import uuid

from app.core.config import get_settings

settings = get_settings()

database_url = (settings.database_url or "").strip()
if not database_url:
    database_url = "sqlite:///./data/repodoctor.db"
if database_url.startswith("jdbc:"):
    database_url = database_url[len("jdbc:"):]
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)

is_sqlite = database_url.startswith("sqlite")
if is_sqlite:
    os.makedirs("data", exist_ok=True)

engine = create_engine(
    database_url,
    connect_args={"check_same_thread": False} if is_sqlite else {},
    pool_pre_ping=not is_sqlite,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class AnalysisResultModel(Base):
    """Maps to analysis_results table — mirrors Java AnalysisResult entity."""
    __tablename__ = "analysis_results"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    repository_url = Column(String, nullable=False)
    owner = Column(String)
    repository_name = Column(String)
    analysis_date = Column(DateTime, default=datetime.utcnow)
    status = Column(String)
    overall_score = Column(Integer)
    grade = Column(String)
    repository_health = Column(String)
    hygiene_score = Column(Integer, nullable=True)
    readme_score = Column(Integer, nullable=True)
    structure_score = Column(Integer, nullable=True)
    commit_quality_score = Column(Integer, nullable=True)
    documentation_score = Column(Integer, nullable=True)
    code_quality_score = Column(Integer, nullable=True)
    overall_confidence = Column(Float, nullable=True)
    recommendation_count = Column(Integer, default=0)
    analysis_snapshot = Column(Text)  # JSON payload

    def to_dict(self):
        return {
            "id": self.id,
            "repositoryUrl": self.repository_url,
            "owner": self.owner,
            "repositoryName": self.repository_name,
            "analysisDate": self.analysis_date.isoformat() if self.analysis_date else None,
            "status": self.status,
            "overallScore": self.overall_score,
            "grade": self.grade,
            "repositoryHealth": self.repository_health,
            "hygieneScore": self.hygiene_score,
            "readmeScore": self.readme_score,
            "structureScore": self.structure_score,
            "commitQualityScore": self.commit_quality_score,
            "documentationScore": self.documentation_score,
            "codeQualityScore": self.code_quality_score,
            "overallConfidence": self.overall_confidence,
            "recommendationCount": self.recommendation_count,
        }


def create_tables():
    Base.metadata.create_all(bind=engine)


# Auto-create tables on import
create_tables()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

