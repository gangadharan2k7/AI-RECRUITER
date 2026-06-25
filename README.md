# AI Recruiter: Intelligent Candidate Discovery & Ranking System

An AI-powered recruiting platform that ranks candidates using **semantic understanding**, not keyword matching. Built for recruiters who need to find the best-fit candidates based on meaning, career trajectory, production experience, and behavioral signals.

## Why AI Recruiter?

Traditional ATS systems miss great candidates because they rely on keyword overlap. AI Recruiter behaves like an elite recruiter:

- Understands the **actual meaning** of job descriptions
- Evaluates **full candidate context** (career history, skills, signals)
- Ranks by **overall fit** with transparent score breakdowns
- Explains **why** each candidate was ranked highly

## Technology Stack

| Component | Technology |
|-----------|------------|
| Runtime | Python 3.10+ |
| UI | Streamlit |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2` |
| Data | Pandas, NumPy |
| ML | Scikit-learn, Sentence Transformers |
| Documents | python-docx, openpyxl |
| Charts | Plotly |

## Project Structure

```
AI-Recruiter/
├── src/
│   ├── data_loader.py       # JD & JSONL loading
│   ├── text_builder.py      # Job intelligence & candidate narratives
│   ├── semantic_engine.py   # Embedding generation & similarity
│   ├── scoring_engine.py    # Experience, behavior, skill scoring
│   ├── reasoning_engine.py  # Explainable AI reasoning
│   ├── ranker.py            # Main ranking orchestrator
│   ├── exporter.py          # CSV & Excel export
│   ├── dashboard_utils.py   # Charts and filters
│   └── utils.py             # Logging, caching, helpers
├── sample_data/
│   ├── candidates.jsonl     # Sample candidate dataset
│   └── job_description.txt  # Sample job description
├── outputs/                 # Auto-generated ranked results
├── app.py                   # Streamlit dashboard
├── requirements.txt
└── README.md
```

## Quick Start

### 1. Install Dependencies

```bash
cd "AI RECRUITER"
pip install -r requirements.txt
```

> First run downloads the `all-MiniLM-L6-v2` model (~90MB). Requires Python 3.10+.

### 2. Run the Dashboard

```bash
streamlit run app.py
```

Open `http://localhost:8501` in your browser.

### 3. Upload & Analyze

1. Upload a Job Description (`.docx` or `.txt`)
2. Upload a Candidate Dataset (`.jsonl`)
3. Click **Analyze & Rank Candidates**
4. Review results, analytics, and download ranked CSV/Excel

Sample files are in `sample_data/` for testing.

## User Workflow

```
Upload JD → Upload Candidates → Analyze
    ↓
AI Understands JD → AI Understands Candidates
    ↓
Semantic Ranking → Behavior Analysis → Experience Analysis
    ↓
Explainable Ranking → Top Candidate Shortlist → Download CSV
```

## Candidate Dataset Schema

Each line in the `.jsonl` file must be a JSON object. Required field: `candidate_id`.

```json
{
  "candidate_id": "CAND-001",
  "profile_headline": "Senior ML Engineer | Search & Ranking",
  "summary": "Senior ML Engineer with 7 years experience...",
  "current_role": "Senior ML Engineer",
  "years_of_experience": 7.2,
  "career_history": [
    {
      "title": "Senior ML Engineer",
      "company": "TechScale Inc",
      "duration": "2021-Present",
      "description": "Built hybrid retrieval system..."
    }
  ],
  "career_descriptions": ["Additional career notes"],
  "education": [
    {"degree": "MS Computer Science", "institution": "Stanford", "year": "2018"}
  ],
  "skills": ["Python", "Machine Learning", "Ranking Systems"],
  "certifications": ["AWS ML Specialty"],
  "languages": ["English"],
  "redrob_signals": {
    "profile_completeness_score": 92,
    "recruiter_response_rate": 0.85,
    "github_activity_score": 78,
    "search_appearance_30d": 45,
    "saved_by_recruiters_30d": 12,
    "interview_completion_rate": 0.9,
    "offer_acceptance_rate": 0.75,
    "open_to_work_flag": true,
    "notice_period_days": 30,
    "last_active_date": "2025-06-10"
  }
}
```

Extra fields are allowed. Missing fields use sensible defaults.

## Scoring Architecture

### Hybrid Formula (0–100)

| Dimension | Weight | Description |
|-----------|--------|-------------|
| Semantic | 50% | Embedding similarity (JD ↔ candidate narrative) |
| Behavior | 20% | Redrob signals: availability, engagement, responsiveness |
| Experience | 20% | Years, career growth, leadership, domain expertise |
| Skill | 10% | Semantic + structural skill alignment |

```
final_score = 0.50 × semantic + 0.20 × behavior + 0.20 × experience + 0.10 × skill
```

### Semantic Matching

Uses `all-MiniLM-L6-v2` to understand meaning:

- Recommendation Systems ≈ Retrieval Systems
- Vector Search ≈ Semantic Search
- Ranking Infrastructure ≈ Search Relevance Engineering

### Experience Intelligence

Scores based on:

- Years of experience vs. requirement
- Career growth trajectory
- Leadership exposure
- Product company experience
- Production deployment, ranking, retrieval, LLM, evaluation domains

### Behavioral Intelligence

Uses `redrob_signals` for:

- Availability score (open to work, notice period, last active)
- Engagement score (response rate, GitHub, saves, interview completion)
- Penalties for inactive candidates, long notice periods, low responsiveness

## Output Format

Results are saved to `outputs/ranked_candidates.csv`:

| Column | Description |
|--------|-------------|
| `candidate_id` | Unique identifier |
| `rank` | Final ranking (1 = best) |
| `score` | Final hybrid score (0–100) |
| `reasoning` | Recruiter-friendly explanation |

Extended export includes semantic, behavior, experience, skill scores, strengths, gaps, and recommendations.

## Dashboard Sections

1. **Upload Center** — JD and candidate dataset upload
2. **Analysis** — Processing progress and status
3. **Job Intelligence** — Inferred requirements from JD
4. **Results** — Searchable, filterable ranked table
5. **Candidate Intelligence Panel** — Detailed per-candidate analysis
6. **Analytics** — Experience, skills, behavior, quality distributions
7. **Download Center** — CSV and Excel export

## Performance

- **Batch embedding generation** with configurable batch size (default 32)
- **Embedding cache** in `.cache/` to avoid recomputation
- **Modular architecture** for independent engine testing
- Handles large datasets with progress bars via `tqdm`

## CLI Usage (without Streamlit)

```python
from src.data_loader import load_job_description, load_candidates
from src.ranker import Ranker

jd = load_job_description("sample_data/job_description.txt")
candidates = load_candidates("sample_data/candidates.jsonl")

ranker = Ranker()
results = ranker.rank(jd, candidates)
ranker.save_default_output(results)

print(results[["rank", "candidate_id", "final_score", "reasoning"]].head())
```

## Logging

Logging is configured in `src/utils.py`. All modules log to stdout with timestamps:

```
2025-06-17 10:00:00 | ai_recruiter | INFO | Loaded 8 candidates
```

## License

MIT
