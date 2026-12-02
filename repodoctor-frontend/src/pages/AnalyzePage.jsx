import { useState, useEffect } from "react";
import { analyzeRepository, getPdfReportUrl, getErrorMessage } from "../api.js";

const LOADING_STEPS = [
  "Connecting to GitHub...",
  "Fetching repository data...",
  "Analyzing code quality...",
  "Generating scores...",
  "Building recommendations...",
];

// Helper to determine grade color class
function getGradeColorClass(grade) {
  if (!grade) return 'grade-neutral';
  if (grade.startsWith('A')) return 'grade-excellent';
  if (grade.startsWith('B')) return 'grade-good';
  if (grade.startsWith('C')) return 'grade-fair';
  if (grade.startsWith('D')) return 'grade-poor';
  return 'grade-critical';
}

// Helper to determine score color class
function getScoreColorClass(score) {
  if (score == null) return 'score-neutral';
  if (score >= 85) return 'score-excellent';
  if (score >= 70) return 'score-good';
  if (score >= 50) return 'score-fair';
  if (score >= 35) return 'score-poor';
  return 'score-critical';
}

function AnalyzePage() {
  const [repositoryUrl, setRepositoryUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [loadingStep, setLoadingStep] = useState(0);
  const [analysis, setAnalysis] = useState(null);
  const [error, setError] = useState("");
  const [recommendationFilter, setRecommendationFilter] = useState("ALL");
  const [repoInfoExpanded, setRepoInfoExpanded] = useState(false);

  // Clear intervals on unmount
  useEffect(() => {
    return () => {
      // Any cleanup needed
    };
  }, []);

  const handleAnalyze = async () => {
    const trimmed = repositoryUrl.trim();
    if (!trimmed) {
      setError("Please enter a GitHub repository URL.");
      return;
    }

    const match = trimmed.match(/^https?:\/\/github\.com\/([^/]+)\/([^/]+)\/?$/i);
    if (!match) {
      setError("Enter a valid public GitHub repository URL (e.g., https://github.com/owner/repo).");
      return;
    }

    setLoading(true);
    setError("");
    setAnalysis(null);
    setRecommendationFilter("ALL");
    setRepoInfoExpanded(false);
    setLoadingStep(0);

    const stepInterval = setInterval(() => {
      setLoadingStep((prev) => (prev < LOADING_STEPS.length - 1 ? prev + 1 : prev));
    }, 3000);

    try {
      const data = await analyzeRepository(trimmed);
      setAnalysis(data);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      clearInterval(stepInterval);
      setLoading(false);
    }
  };

  const downloadPdf = () => {
    if (!analysis?.repository) return;
    const url = getPdfReportUrl(analysis.repository.owner, analysis.repository.repository);
    window.open(url, "_blank");
  };

  const formatLabel = (value) => {
    if (!value) return "Unknown";
    return String(value)
      .replaceAll("_", " ")
      .replace(/\b\w/g, (c) => c.toUpperCase());
  };

  const recommendations = Array.isArray(analysis?.recommendations)
    ? analysis.recommendations
    : [];

  const filteredRecommendations = recommendations.filter(
    (r) => recommendationFilter === "ALL" || r.priority === recommendationFilter
  );

  const scoreItems = [
    { label: "Repository Hygiene", result: analysis?.hygiene },
    { label: "README Quality", result: analysis?.readme },
    { label: "Project Structure", result: analysis?.structure },
    { label: "Commit Quality", result: analysis?.commitQuality },
    { label: "Documentation", result: analysis?.documentation },
    { label: "Code Quality", result: analysis?.codeQuality },
  ];

  const finalScore = analysis?.overall?.score ?? 0;
  const grade = analysis?.overall?.grade || "N/A";
  const gradeClass = getGradeColorClass(grade);
  const ringOffset = 314 - (314 * finalScore) / 100;

  return (
    <>
      {/* Hero Section */}
      <section className="hero">
        <div className="hero-badge">
          <span className="status-dot" />
          CODEBASE &amp; HYGIENE DIAGNOSTICS
        </div>
        <h2>
          Inspect repository health.
          <br />
          <span>Ship cleaner codebases.</span>
        </h2>
        <p>
          Audit repository hygiene, documentation coverage, project structure,
          commit history, and code quality across any public GitHub repository.
        </p>
      </section>

      {/* Analyzer Input */}
      <section className="analyzer-card">
        <div className="input-group">
          <div className="input-wrapper">
            <svg className="input-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M9 19c-5 1.5-5-2.5-7-3m14 6v-3.87a3.37 3.37 0 0 0-.94-2.61c3.14-.35 6.44-1.54 6.44-7A5.44 5.44 0 0 0 20 4.77 5.07 5.07 0 0 0 19.91 1S18.73.65 16 2.48a13.38 13.38 0 0 0-7 0C6.27.65 5.09 1 5.09 1A5.07 5.07 0 0 0 5 4.77a5.44 5.44 0 0 0-1.5 3.78c0 5.42 3.3 6.61 6.44 7A3.37 3.37 0 0 0 9 18.13V22"/>
            </svg>
            <input
              type="text"
              value={repositoryUrl}
              onChange={(e) => setRepositoryUrl(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && !loading) handleAnalyze(); }}
              placeholder="https://github.com/owner/repository"
              disabled={loading}
            />
          </div>
          <button type="button" onClick={handleAnalyze} disabled={loading}>
            {loading ? (
              <>
                <span className="spinner" /> Analyzing…
              </>
            ) : (
              <>
                Run Audit
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                  <line x1="5" y1="12" x2="19" y2="12"/>
                  <polyline points="12 5 19 12 12 19"/>
                </svg>
              </>
            )}
          </button>
        </div>

        <div className="sample-repos">
          <span className="sample-label">Try:</span>
          {[
            "https://github.com/tiangolo/fastapi",
            "https://github.com/facebook/react",
            "https://github.com/omyadav3131/AI-WAF",
          ].map((sampleUrl) => (
            <button
              key={sampleUrl}
              type="button"
              className="sample-chip"
              disabled={loading}
              onClick={() => setRepositoryUrl(sampleUrl)}
            >
              {sampleUrl.replace("https://github.com/", "")}
            </button>
          ))}
        </div>

        {error && (
          <div className="error-card" role="alert">
            <div className="error-card-icon">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="12" cy="12" r="10"/>
                <line x1="12" y1="8" x2="12" y2="12"/>
                <line x1="12" y1="16" x2="12.01" y2="16"/>
              </svg>
            </div>
            <div className="error-card-content">
              <p className="error-card-title">Analysis failed</p>
              <p className="error-card-message">{error}</p>
            </div>
            <button type="button" className="error-card-dismiss" onClick={() => setError("")} aria-label="Dismiss error">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <line x1="18" y1="6" x2="6" y2="18"/>
                <line x1="6" y1="6" x2="18" y2="18"/>
              </svg>
            </button>
          </div>
        )}
      </section>

      {/* Loading Progress */}
      {loading && (
        <section className="loading-section">
          <div className="loading-header">
            <div className="loading-spinner-ring">
              <svg className="loading-ring-svg" viewBox="0 0 48 48">
                <circle cx="24" cy="24" r="20" fill="none" stroke="var(--border)" strokeWidth="3"/>
                <circle cx="24" cy="24" r="20" fill="none" stroke="var(--accent)" strokeWidth="3" strokeLinecap="round" strokeDasharray="126" strokeDashoffset="80" className="loading-ring-arc"/>
              </svg>
            </div>
            <div>
              <h3 className="loading-title">Analyzing repository</h3>
              <p className="loading-subtitle">This usually takes 15–30 seconds</p>
            </div>
          </div>
          <div className="loading-steps">
            {LOADING_STEPS.map((step, index) => (
              <div
                key={step}
                className={`loading-step ${index < loadingStep ? "done" : ""} ${index === loadingStep ? "active" : ""}`}
              >
                <div className="step-indicator">
                  {index < loadingStep ? (
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
                      <polyline points="20 6 9 17 4 12"/>
                    </svg>
                  ) : index === loadingStep ? (
                    <span className="step-pulse" />
                  ) : (
                    <span className="step-number">{index + 1}</span>
                  )}
                </div>
                <span className="step-label">{step}</span>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Empty State */}
      {!analysis && !loading && !error && (
        <section className="feature-strip">
          <div className="feature-tile">
            <span className="feature-index">01</span>
            <h4>6-Axis Health Score</h4>
            <p>Evaluates hygiene, README, structure, commits, docs, and code quality with dynamic weight redistribution.</p>
          </div>
          <div className="feature-tile">
            <span className="feature-index">02</span>
            <h4>Actionable Findings</h4>
            <p>Pinpoints large files, missing sections, debug statements, and exposed secrets with exact file paths.</p>
          </div>
          <div className="feature-tile">
            <span className="feature-index">03</span>
            <h4>Audit PDF &amp; History</h4>
            <p>Persists every scan to your history dashboard with one-click downloadable PDF reports.</p>
          </div>
        </section>
      )}

      {/* Analysis Results */}
      {analysis && (
        <section className="results-section">
          {/* Header */}
          <div className="results-header">
            <div>
              <span className="section-label">REPOSITORY ANALYSIS</span>
              <h3 className="repository-name">
                {analysis.repository?.owner}/{analysis.repository?.repository}
              </h3>
              <div className="repository-meta">
                <span className="health-badge">{formatLabel(analysis.overall?.repositoryHealth)}</span>
                {analysis.repository?.archived && <span className="archived-badge">Archived</span>}
                {analysis.repository?.language && (
                  <span className="telemetry-pill">{analysis.repository.language}</span>
                )}
                {typeof analysis.repository?.stars === "number" && (
                  <span className="telemetry-pill">★ {analysis.repository.stars}</span>
                )}
                {typeof analysis.repository?.fileCount === "number" && analysis.repository.fileCount > 0 && (
                  <span className="telemetry-pill">{analysis.repository.fileCount} files</span>
                )}
                {analysis.repository?.license && (
                  <span className="telemetry-pill">{analysis.repository.license}</span>
                )}
              </div>
            </div>
            <div className="results-actions">
              <button type="button" className="secondary-button" onClick={downloadPdf}>
                Download PDF Report
              </button>
            </div>
          </div>

          {/* OVERALL SCORE HERO (Stage 2) */}
          <div className={`score-hero ${gradeClass}`}>
            <div className="score-hero-ring">
              <svg viewBox="0 0 120 120" className="radial-ring">
                <circle className="ring-bg" cx="60" cy="60" r="50" strokeWidth="8" />
                <circle className="ring-fill" cx="60" cy="60" r="50" strokeWidth="8"
                        strokeDasharray="314" strokeDashoffset={ringOffset} />
              </svg>
              <div className="ring-content">
                <span className="ring-score">{finalScore}</span>
                <span className="ring-max">/100</span>
              </div>
            </div>
            
            <div className="score-hero-details">
              <div className="hero-grade">
                <span className="grade-label">Overall Grade</span>
                <strong className="grade-value">{grade}</strong>
              </div>
              <div className="hero-metrics-grid">
                <MetricCard label="Base Score" value={analysis.overall?.baseScore} suffix="/100" />
                <MetricCard label="Type" value={formatLabel(analysis.overall?.repositoryType)} />
                <MetricCard label="Issues" value={recommendations.length} />
              </div>
            </div>
          </div>

          {/* Repository Info (Stage 3 - Collapsible) */}
          <div className="collapsible-section">
            <button type="button" className="collapsible-header" onClick={() => setRepoInfoExpanded(!repoInfoExpanded)}>
              <div className="collapsible-title">
                <span className="section-label">REPOSITORY INFORMATION</span>
                <h3>Repository Details</h3>
              </div>
              <div className={`chevron-icon ${repoInfoExpanded ? 'expanded' : ''}`}>
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <polyline points="6 9 12 15 18 9"/>
                </svg>
              </div>
            </button>
            
            {repoInfoExpanded && (
              <div className="repo-info-grid">
                <InfoItem label="Owner" value={analysis.repository?.owner} />
                <InfoItem label="Name" value={analysis.repository?.repository} />
                <InfoItem label="Description" value={analysis.repository?.description || "No description"} />
                <InfoItem label="Stars" value={analysis.repository?.stars} />
                <InfoItem label="Forks" value={analysis.repository?.forks} />
                <InfoItem label="Watchers" value={analysis.repository?.watchers} />
                <InfoItem label="Open Issues" value={analysis.repository?.openIssues} />
                <InfoItem label="Language" value={analysis.repository?.language || "Not specified"} />
                <InfoItem label="License" value={analysis.repository?.license || "None"} />
                <InfoItem label="Default Branch" value={analysis.repository?.defaultBranch} />
                <InfoItem label="Last Updated" value={analysis.repository?.lastUpdated
                  ? new Date(analysis.repository.lastUpdated).toLocaleDateString() : "—"} />
              </div>
            )}
          </div>

          {/* Adjustments (Stage 3 callout style) */}
          {analysis.overall?.adjustments && Object.keys(analysis.overall.adjustments).length > 0 && (
            <div className="callout-card callout-warning">
              <div className="callout-icon">⚖️</div>
              <div className="callout-content">
                <h4>Scoring Adjustments</h4>
                <ul className="callout-list">
                  {Object.entries(analysis.overall.adjustments).map(([key, val], i) => (
                    <li key={i}><strong>{key}:</strong> {val}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}

          {/* Warnings */}
          {analysis.warnings?.length > 0 && (
            <div className="callout-card callout-alert" role="alert">
              <div className="callout-icon">⚠️</div>
              <div className="callout-content">
                <h4>Analysis Notes</h4>
                <ul className="callout-list">
                  {analysis.warnings.map((w, i) => <li key={i}>{w}</li>)}
                </ul>
              </div>
            </div>
          )}

          {/* Score Breakdown (Stage 3 colors) */}
          <div className="section-header">
            <span className="section-label">QUALITY ANALYSIS</span>
            <h3>Score Breakdown</h3>
            <p>Repository quality across all analysis dimensions.</p>
          </div>

          <div className="score-breakdown-grid">
            {scoreItems.map((item) => (
              <ScoreCard key={item.label} label={item.label} result={item.result} formatLabel={formatLabel} />
            ))}
          </div>

          {/* Recommendations (Stage 4 accordions) */}
          {recommendations.length > 0 && (
            <>
              <div className="section-header">
                <span className="section-label">RECOMMENDATIONS</span>
                <h3>Actionable Recommendations</h3>
                <p>Prioritized improvements for your repository.</p>
              </div>

              <div className="filter-tabs">
                {["ALL", "CRITICAL", "HIGH", "MEDIUM", "LOW"]
                  .filter((f) => f === "ALL" || f !== "CRITICAL" || recommendations.some((r) => r.priority === "CRITICAL"))
                  .map((filter) => {
                    const count = filter === "ALL"
                      ? recommendations.length
                      : recommendations.filter((r) => r.priority === filter).length;
                    return (
                      <button
                        type="button"
                        key={filter}
                        className={`filter-tab ${recommendationFilter === filter ? "active" : ""}`}
                        onClick={() => setRecommendationFilter(filter)}
                      >
                        {filter} <span className="filter-count">{count}</span>
                      </button>
                    );
                  })}
              </div>

              <div className="recommendation-list">
                {filteredRecommendations.map((rec, index) => (
                  <RecommendationAccordion key={index} rec={rec} formatLabel={formatLabel} />
                ))}
              </div>
            </>
          )}
        </section>
      )}
    </>
  );
}

function MetricCard({ label, value, suffix = "", featured = false }) {
  return (
    <div className={`metric-card ${featured ? "featured" : ""}`}>
      <span>{label}</span>
      <strong>
        {value ?? "N/A"}
        {suffix && <small>{suffix}</small>}
      </strong>
    </div>
  );
}

function InfoItem({ label, value }) {
  return (
    <div className="info-item">
      <span className="info-label">{label}</span>
      <span className="info-value">{value ?? "—"}</span>
    </div>
  );
}

function ScoreCard({ label, result, formatLabel }) {
  const [showFindings, setShowFindings] = useState(false);
  const score = result?.score;
  const isMissing = score === null || score === undefined;
  const safeScore = isMissing ? 0 : Number(score);
  const confidence = result?.confidence;
  const status = result?.status || "UNKNOWN";
  const scoreColorClass = getScoreColorClass(score);
  const evidenceList = Array.isArray(result?.evidence) ? result.evidence : [];
  const issuesList = Array.isArray(result?.issues) ? result.issues : [];
  const totalFindings = evidenceList.length + issuesList.length;

  return (
    <div className={`score-breakdown-card ${scoreColorClass}`}>
      <div className="score-card-header">
        <span>{label}</span>
        {typeof confidence === "number" && confidence < 0.3 ? (
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                <span className="limited-data-badge">Limited Data</span>
                <strong style={{ opacity: 0.5, fontWeight: "normal" }}>{isMissing ? "N/A" : `${safeScore}/100`}</strong>
            </div>
        ) : (
            <strong>{isMissing ? "N/A" : `${safeScore}/100`}</strong>
        )}
      </div>
      <div className="score-card-meta">
        <span className={`status-chip status-${String(status).toLowerCase()}`}>
          {formatLabel(status)}
        </span>
        <span title={result?.confidenceReason}>
          Confidence: {typeof confidence === "number" ? `${Math.round(confidence * 100)}%` : "N/A"}
        </span>
      </div>
      {(typeof result?.weight === "number" || typeof result?.contribution === "number") && (
        <div className="score-weight-row">
          {typeof result?.weight === "number" && <span>Weight: {Math.round(result.weight * 100)}%</span>}
          {typeof result?.contribution === "number" && <span>+{result.contribution} pts</span>}
        </div>
      )}
      {result?.confidenceReason && (
        <div className="confidence-reason">
           {result.confidenceReason}
        </div>
      )}
      <div className="score-track">
        <div className="score-fill" style={{ width: `${Math.min(safeScore, 100)}%` }} />
      </div>
      {totalFindings > 0 && (
        <div className="score-findings-wrapper">
          <button
            type="button"
            className="score-details-toggle"
            onClick={() => setShowFindings((v) => !v)}
          >
            <span>{showFindings ? "Hide" : "Inspect"} findings ({totalFindings})</span>
            <span>{showFindings ? "−" : "+"}</span>
          </button>
          {showFindings && (
            <ul className="score-findings-list">
              {issuesList.map((item, idx) => (
                <li key={`i-${idx}`} className="finding-issue">! {item}</li>
              ))}
              {evidenceList.map((item, idx) => (
                <li key={`e-${idx}`} className="finding-evidence">✓ {item}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

function RecommendationAccordion({ rec, formatLabel }) {
  // HIGH and CRITICAL start expanded, others start collapsed
  const isHighPriority = rec.priority === 'HIGH' || rec.priority === 'CRITICAL';
  const [expanded, setExpanded] = useState(isHighPriority);

  return (
    <article className={`recommendation-card priority-border-${String(rec.priority).toLowerCase()} ${expanded ? 'expanded' : ''}`}>
      <button type="button" className="recommendation-header" onClick={() => setExpanded(!expanded)}>
        <div className="recommendation-meta-wrapper">
          <div className="recommendation-meta">
            <span className={`priority-badge priority-${String(rec.priority).toLowerCase()}`}>
              {formatLabel(rec.priority)}
            </span>
            <span className="category-badge">{formatLabel(rec.category)}</span>
          </div>
          <h4 className="recommendation-title">{rec.title}</h4>
        </div>
        <div className="recommendation-toggle">
           <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className={`chevron-icon ${expanded ? 'expanded' : ''}`}>
             <polyline points="6 9 12 15 18 9"/>
           </svg>
        </div>
      </button>
      
      {expanded && (
        <div className="recommendation-body">
          <p>{rec.description}</p>
          {(rec.evidence || rec.example || rec.benefit) && (
            <div className="rec-diagnostics-grid">
              {rec.evidence && (
                <div className="rec-diag-item">
                  <span>Evidence</span>
                  <p>{rec.evidence}</p>
                </div>
              )}
              {rec.example && (
                <div className="rec-diag-item">
                  <span>Example</span>
                  <p>{rec.example}</p>
                </div>
              )}
              {rec.benefit && (
                <div className="rec-diag-item">
                  <span>Impact</span>
                  <p>{rec.benefit}</p>
                </div>
              )}
            </div>
          )}
          {Array.isArray(rec.affectedItems) && rec.affectedItems.length > 0 && (
            <div className="affected-items">
              <span>Affected Items</span>
              <ul>
                {rec.affectedItems.map((item, i) => <li key={i}>{String(item)}</li>)}
              </ul>
            </div>
          )}
        </div>
      )}
    </article>
  );
}

export default AnalyzePage;
