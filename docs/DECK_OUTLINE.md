# AI Recruiter — Deck Outline (for PPT/PDF)

Use these slides if you prefer building your own deck in PowerPoint or Google Slides.

---

## Slide 1 — Title
**AI Recruiter: Intelligent Candidate Discovery & Ranking**

Subtitle: Making hiring smarter with semantic AI, not keyword matching

Your name / team / date

---

## Slide 2 — The Problem
- ATS systems match keywords, not meaning
- Great candidates get filtered out (e.g. "Retrieval Systems" vs "Recommendation Systems")
- Recruiters can't trust black-box rankings without explanations

---

## Slide 3 — Our Solution
- Understand the **job** deeply (skills, seniority, intent)
- Understand each **candidate** holistically (career, skills, behavior)
- Rank by **overall fit** with transparent reasoning
- Deliver a **shortlist recruiters can trust**

---

## Slide 4 — Architecture (diagram)
```
Upload JD + Candidates
        ↓
Job Intelligence Engine → Semantic JD representation
        ↓
Candidate Narrative Engine → Rich profile embeddings
        ↓
Hybrid Scoring (Semantic 50% + Behavior 20% + Experience 20% + Skill 10%)
        ↓
Explainable Ranking → Shortlist + CSV
```

---

## Slide 5 — Job Intelligence Engine
Infers from JD (not keyword lists):
- Required / preferred skills
- Seniority level & experience
- Product vs services preference
- Industry signals, location, hiring intent

---

## Slide 6 — Semantic Matching
- Model: `sentence-transformers/all-MiniLM-L6-v2`
- Embeds JD semantic text + candidate narrative
- Cosine similarity captures **meaning**
- Example: Vector Search ≈ Semantic Search ≈ Hybrid Retrieval

---

## Slide 7 — Experience & Behavior Intelligence
**Experience:** YOE, career growth, leadership, production ML domains

**Behavior (redrob_signals):** availability, recruiter response rate, GitHub activity, interview completion, open-to-work, notice period

---

## Slide 8 — Explainable AI
Every candidate gets:
- Recruiter-friendly **reasoning** paragraph
- **Strengths**, **skill gaps**, **potential risks**
- **Overall recommendation** (Strong Hire / Consider / Pass)
- **Score breakdown** with weights

---

## Slide 9 — Sample Results
Show top 3 from your ranked output:
| Rank | Candidate | Score | Why |
|------|-----------|-------|-----|
| 1 | ... | ... | Semantic + experience fit |
| 2 | ... | ... | ... |
| 3 | ... | ... | ... |

Contrast with a low-ranked candidate to show it's not keyword matching.

---

## Slide 10 — Tech Stack & How to Run
- Python, Streamlit, Sentence Transformers, Pandas, Plotly
- `pip install -r requirements.txt && streamlit run app.py`
- Batch embeddings + caching for scale

---

## Slide 11 — Why This Wins
- **Outcome-focused:** trusted shortlist, not a tech demo
- **Explainable:** every rank has a reason
- **Production-ready:** modular, logged, cached, upload-driven
- **Generalizable:** works with any JSONL following the schema

---

## Slide 12 — Thank You / Q&A
GitHub: [your repo URL]
Demo: `streamlit run app.py`
