# Hackathon Submission Checklist

Submit these **3 items**:

## 1. GitHub Repository

Push this project to a public GitHub repo. Before pushing:

```powershell
cd "c:\AI RECRUITER"
git init
git add .
git commit -m "AI Recruiter: semantic candidate ranking platform"
git remote add origin https://github.com/YOUR_USERNAME/ai-recruiter.git
git push -u origin main
```

Ensure the repo includes:
- [x] All source code (`src/`, `app.py`)
- [x] `requirements.txt` and `README.md`
- [x] `scripts/generate_submission.py`
- [x] `.gitignore` (excludes `.cache/`, secrets)

Do **not** commit `.cache/` or large model files — the model downloads on first run.

---

## 2. Approach Deck (PDF)

Generate the PDF:

```powershell
pip install fpdf2
python scripts/generate_submission.py
```

Output: `submission/AI_Recruiter_Approach.pdf`

Alternatively, build slides in PowerPoint/Google Slides using the outline in `docs/DECK_OUTLINE.md` and export to PDF.

---

## 3. Ranked Output File

Required columns: **`candidate_id`**, **`rank`**, **`score`**, **`reasoning`**

Generate with:

```powershell
python scripts/generate_submission.py --jd path/to/official_jd.txt --candidates path/to/official_candidates.jsonl
```

Output: `submission/ranked_candidates.csv`

> **Important:** When you receive the official hackathon JD and candidate dataset, re-run the script with those files before submitting.

---

## Quick Verification

| Deliverable | Location | Status |
|-------------|----------|--------|
| Working code | GitHub repo | Push required |
| Approach PDF | `submission/AI_Recruiter_Approach.pdf` | Run script |
| Ranked CSV | `submission/ranked_candidates.csv` | Run script |

---

## Demo Flow (for judges)

1. `streamlit run app.py`
2. Upload official JD + candidate JSONL
3. Click **Analyze & Rank Candidates**
4. Show top candidate in **Candidate Intelligence Panel** (reasoning + score breakdown)
5. Download ranked CSV from **Download Center**
