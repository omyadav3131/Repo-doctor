"""
API Router — replaces Java AnalyzeController, AnalysisController, HealthController.
Provides all REST endpoints consumed by the React frontend.
"""

import json
import logging
from typing import Any, Dict, List
from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse
import io

from app.models.schemas import AnalysisResponse, AnalyzeRequest
from app.services.analysis_orchestrator import perform_analysis
from app.services.analysis_result_service import (
    get_all_analyses, get_analysis_by_id, delete_analysis_by_id
)
from app.services.github_service import get_rate_limit, GitHubApiException
from app.services.utils import parse_repository_url

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

# In-memory job store (replaces Java AnalysisJobService)
_jobs: Dict[str, Dict[str, Any]] = {}


@router.get("/health")
def health_check():
    return {"status": "UP", "service": "RepoDoctor Python API"}


@router.post("/analyze")
def analyze_repository(request: AnalyzeRequest, background_tasks: BackgroundTasks):
    """
    Accepts a repo URL, starts async analysis, returns a jobId.
    Frontend polls /api/analyze/{jobId}/status.
    """
    import uuid
    job_id = str(uuid.uuid4())
    _jobs[job_id] = {"status": "PENDING", "result": None}

    def run_job():
        try:
            result = perform_analysis(request.repository_url)
            _jobs[job_id] = {"status": "COMPLETED", "result": result}
        except GitHubApiException as e:
            logger.error("Job %s GitHub error (%s): %s", job_id, e.status_code, e.message)
            _jobs[job_id] = {"status": f"FAILED:{e.message}", "result": None}
        except ValueError as e:
            _jobs[job_id] = {"status": f"FAILED:{str(e)}", "result": None}
        except Exception as e:
            logger.error("Job %s failed: %s", job_id, str(e), exc_info=True)
            _jobs[job_id] = {"status": f"FAILED:{str(e)}", "result": None}

    background_tasks.add_task(run_job)
    return {"jobId": job_id, "status": "PENDING"}


@router.get("/analyze/{job_id}/status")
def get_job_status(job_id: str):
    """Poll this endpoint until status is COMPLETED or FAILED."""
    job = _jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    status = job["status"]
    if status == "COMPLETED":
        result = job["result"]
        if hasattr(result, "model_dump"):
            return result.model_dump(by_alias=True, mode="json")
        return result
    if status.startswith("FAILED:"):
        message = status.replace("FAILED:", "", 1).strip()
        return JSONResponse(status_code=500, content={"jobId": job_id, "status": status, "message": message})
    return {"jobId": job_id, "status": status}


@router.get("/analyses/dashboard")
def get_dashboard_stats():
    """Get statistics for dashboard."""
    from app.services.analysis_result_service import get_dashboard_statistics
    return get_dashboard_statistics()

@router.get("/analyses")
def get_history(page: int = 0, size: int = 20):
    """Get paginated analysis history — replaces Java AnalysisController."""
    try:
        records = get_all_analyses(page=page, size=size)
        results = []
        for r in records:
            snapshot = {}
            if isinstance(r.analysis_snapshot, dict):
                snapshot = r.analysis_snapshot
            elif isinstance(r.analysis_snapshot, str) and r.analysis_snapshot.strip():
                try:
                    snapshot = json.loads(r.analysis_snapshot)
                except Exception:
                    snapshot = {}
            results.append({
                "id": str(r.id) if r.id is not None else "",
                "repositoryUrl": r.repository_url,
                "owner": r.owner,
                "repositoryName": r.repository_name,
                "analysisDate": r.analysis_date.isoformat() if hasattr(r.analysis_date, "isoformat") else (str(r.analysis_date) if r.analysis_date else None),
                "status": r.status,
                "overallScore": r.overall_score,
                "grade": r.grade,
                "repositoryHealth": r.repository_health,
                "hygieneScore": r.hygiene_score,
                "readmeScore": r.readme_score,
                "structureScore": r.structure_score,
                "commitQualityScore": r.commit_quality_score,
                "documentationScore": r.documentation_score,
                "codeQualityScore": r.code_quality_score,
                "overallConfidence": r.overall_confidence,
                "recommendationCount": r.recommendation_count,
                "snapshot": snapshot,
            })
        return results
    except Exception as e:
        logger.error("Failed to fetch analysis history: %s", str(e), exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"errorCode": "HISTORY_FETCH_FAILED", "message": f"Failed to load history: {str(e)}"}
        )


@router.get("/analyses/{analysis_id}")
def get_analysis(analysis_id: str):
    """Get a specific analysis by ID."""
    record = get_analysis_by_id(analysis_id)
    if not record:
        raise HTTPException(status_code=404, detail="Analysis not found")
    try:
        return json.loads(record.analysis_snapshot)
    except Exception:
        raise HTTPException(status_code=500, detail="Failed to parse analysis data")


@router.delete("/analyses/{analysis_id}")
def delete_analysis(analysis_id: str):
    """Delete a specific analysis by ID."""
    deleted = delete_analysis_by_id(analysis_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return {"message": "Analysis deleted successfully"}


@router.get("/github/rate-limit")
def github_rate_limit():
    """Check current GitHub API rate limit."""
    try:
        return get_rate_limit()
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.get("/analyses/{owner}/{repo}/report/pdf")
def download_pdf(owner: str, repo: str):
    """Generate and download a PDF report for a specific repository (Frontend expects this route format)."""
    from app.services.pdf_service import generate_pdf
    from app.services.analysis_result_service import get_analysis_by_repo_name
    try:
        record = get_analysis_by_repo_name(owner, repo)
        if not record:
            raise HTTPException(status_code=404, detail="Analysis not found")
        if isinstance(record.analysis_snapshot, dict):
            snapshot = record.analysis_snapshot
        elif isinstance(record.analysis_snapshot, str) and record.analysis_snapshot.strip():
            snapshot = json.loads(record.analysis_snapshot)
        else:
            snapshot = {}
        pdf_bytes = generate_pdf(snapshot, record)
        return StreamingResponse(
            io.BytesIO(pdf_bytes),
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="repodoctor-{repo}.pdf"'
            }
        )
    except Exception as e:
        logger.error("Failed to generate PDF for %s/%s: %s", owner, repo, str(e), exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"errorCode": "PDF_GENERATION_FAILED", "message": f"Failed to generate PDF: {str(e)}"}
        )
