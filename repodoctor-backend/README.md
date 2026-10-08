# 🩺 RepoDoctor — Python FastAPI Backend

Full Python port of the original Java/Spring Boot backend.

## 🛠 Tech Stack
| Java (Original) | Python (This) |
|---|---|
| Spring Boot 3.5 | FastAPI 0.115 |
| JPA + H2 Database | SQLAlchemy + SQLite |
| CompletableFuture | ThreadPoolExecutor |
| Caffeine Cache | cachetools TTLCache |
| OpenPDF + JFreeChart | ReportLab |
| RestClient + Retry | httpx + tenacity |

## 🚀 Setup & Run

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure environment
```bash
cp .env.example .env
# Edit .env and add your GITHUB_TOKEN
```

### 3. Run the server
```bash
python run.py
# OR
uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload
```

The API starts at: **http://localhost:8080**
- Swagger UI: http://localhost:8080/swagger-ui
- API Docs: http://localhost:8080/api-docs

### 4. Run the Frontend (unchanged)
```bash
cd ../repodoctor-frontend
npm install
npm run dev
# Frontend at http://localhost:5173
```

## 📁 Project Structure
```
repodoctor-python/
├── app/
│   ├── main.py                    # FastAPI app (replaces RepodoctorApplication.java)
│   ├── core/
│   │   ├── config.py              # Settings (replaces @Value annotations)
│   │   └── database.py            # SQLAlchemy setup (replaces JPA/Hibernate)
│   ├── models/
│   │   └── schemas.py             # Pydantic models (replaces Java DTOs)
│   ├── routers/
│   │   └── api.py                 # FastAPI routes (replaces all Controllers)
│   └── services/
│       ├── github_service.py      # GitHub API (replaces GitHubService.java)
│       ├── utils.py               # URL parser, file filter, type detector
│       ├── analysis_orchestrator.py  # Main pipeline (replaces AnalyzeController)
│       ├── overall_score_service.py  # Score aggregation
│       ├── recommendation_service.py # Recommendations
│       ├── analysis_result_service.py # DB persistence
│       ├── pdf_service.py         # PDF generation (replaces RepositoryPdfService)
│       └── analyzers/
│           ├── hygiene_analyzer.py
│           ├── readme_analyzer.py
│           ├── commit_quality_analyzer.py
│           ├── code_quality_analyzer.py
│           ├── documentation_analyzer.py
│           └── structure_analyzer.py
├── data/                          # SQLite database (auto-created)
├── requirements.txt
├── .env.example
└── run.py
```

## 🔌 API Endpoints (same as Java version)
| Method | Endpoint | Description |
|---|---|---|
| POST | /api/analyze | Start repository analysis |
| GET | /api/analyze/{jobId}/status | Poll analysis status |
| GET | /api/analyses | Get analysis history |
| GET | /api/analyses/{id} | Get specific analysis |
| DELETE | /api/analyses/{id} | Delete analysis |
| GET | /api/analyze/{id}/pdf | Download PDF report |
| GET | /api/github/rate-limit | Check GitHub rate limit |
| GET | /api/health | Health check |
