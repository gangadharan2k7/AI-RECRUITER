"""
Generate hackathon submission deliverables:
  - submission/ranked_candidates.csv  (required format)
  - submission/AI_Recruiter_Approach.pdf

Usage:
  python scripts/generate_submission.py
  python scripts/generate_submission.py --jd path/to/jd.txt --candidates path/to/data.jsonl
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.data_loader import load_job_description, load_candidates
from src.ranker import Ranker
from src.exporter import export_submission_csv, export_ranked_csv


def generate_pdf(output_path: Path) -> Path:
    """Build approach deck PDF using fpdf2."""
    try:
        from fpdf import FPDF
    except ImportError:
        raise SystemExit(
            "fpdf2 required for PDF generation. Install: pip install fpdf2"
        )

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)

    def add_title_page():
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 28)
        pdf.ln(40)
        pdf.cell(0, 12, "AI Recruiter", new_x="LMARGIN", new_y="NEXT", align="C")
        pdf.set_font("Helvetica", "", 16)
        pdf.cell(0, 10, "Intelligent Candidate Discovery & Ranking", new_x="LMARGIN", new_y="NEXT", align="C")
        pdf.ln(8)
        pdf.set_font("Helvetica", "I", 12)
        pdf.cell(0, 8, "Hackathon Submission Deck", new_x="LMARGIN", new_y="NEXT", align="C")

    def sanitize(text: str) -> str:
        return (
            text.replace("\u2014", "-")
            .replace("\u2013", "-")
            .replace("\u2248", "~")
            .replace("\u2192", "->")
        )

    def add_section(title: str, bullets: list[str]):
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 18)
        pdf.cell(0, 10, sanitize(title), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)
        pdf.set_font("Helvetica", "", 11)
        for b in bullets:
            pdf.multi_cell(0, 6, f"  -  {sanitize(b)}")
            pdf.ln(1)

    add_title_page()

    add_section("The Problem", [
        "Traditional ATS systems rely on keyword matching and miss strong candidates.",
        "Recruiters need systems that understand meaning, career trajectory, and fit.",
        "Rankings must be explainable - recruiters need to trust and act on results.",
    ])

    add_section("Our Approach", [
        "Semantic understanding over keyword overlap (sentence-transformers embeddings).",
        "Multi-signal hybrid scoring: meaning + behavior + experience + skills.",
        "Explainable AI: every candidate gets recruiter-friendly reasoning.",
        "Modular pipeline: Job Intelligence -> Candidate Narratives -> Rank -> Explain.",
    ])

    add_section("Architecture", [
        "Job Intelligence Engine: infers seniority, skills, intent from JD.",
        "Candidate Narrative Engine: rich profile text for embedding generation.",
        "Semantic Engine: all-MiniLM-L6-v2 cosine similarity (JD vs narrative).",
        "Experience Engine: YOE, career growth, production ML domain signals.",
        "Behavior Engine: redrob_signals — availability, engagement, responsiveness.",
        "Skill Engine: core/adjacent/transferable skills via semantic clusters.",
        "Reasoning Engine: strengths, risks, gaps, hire recommendation.",
        "Streamlit dashboard for upload, analyze, review, and download.",
    ])

    add_section("Scoring Formula", [
        "All dimensions normalized to 0-100.",
        "Final Score = 50% Semantic + 20% Behavior + 20% Experience + 10% Skill.",
        "Semantic (50%): primary signal — captures meaning, not keywords.",
        "Behavior (20%): open-to-work, notice period, recruiter engagement.",
        "Experience (20%): years, growth, leadership, production ML domains.",
        "Skill (10%): structural + semantic skill alignment with skill gaps.",
        "Transparent score breakdown shown per candidate in dashboard.",
    ])

    add_section("Why Not Keyword Matching?", [
        "Embeddings understand: Recommendation Systems ~ Retrieval Systems.",
        "Vector Search ~ Semantic Search ~ Hybrid Retrieval.",
        "Skill clusters map adjacent competencies without exact string match.",
        "Candidate narratives encode full career context, not skill tags alone.",
    ])

    add_section("Sample Results (Demo JD)", [
        "#1 CAND-001 (70.7): Senior ML Engineer, search/ranking/retrieval - Strong Hire.",
        "#2 CAND-008 (63.3): Senior ML Engineer, LLM/RAG — strong semantic fit.",
        "#3 CAND-002 (59.5): Staff ML Platform — deep infra, moderate domain fit.",
        "Junior backend candidates correctly rank lower despite keyword overlap.",
    ])

    add_section("Tech Stack", [
        "Python, Streamlit, Pandas, NumPy, Sentence Transformers.",
        "Scikit-learn, Plotly, python-docx, openpyxl, tqdm, logging.",
        "Batch embeddings + disk cache for performance on large datasets.",
    ])

    add_section("How to Run", [
        "pip install -r requirements.txt",
        "streamlit run app.py",
        "Upload JD (.docx/.txt) + candidates (.jsonl) -> Analyze -> Download CSV.",
        "CLI: python scripts/generate_submission.py --jd ... --candidates ...",
    ])

    output_path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(output_path))
    return output_path


def main():
    parser = argparse.ArgumentParser(description="Generate submission deliverables")
    parser.add_argument(
        "--jd",
        default=str(ROOT / "sample_data" / "job_description.txt"),
        help="Path to job description file",
    )
    parser.add_argument(
        "--candidates",
        default=str(ROOT / "sample_data" / "candidates.jsonl"),
        help="Path to candidates JSONL file",
    )
    parser.add_argument(
        "--output-dir",
        default=str(ROOT / "submission"),
        help="Output directory for submission files",
    )
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    print("Loading data...")
    jd = load_job_description(args.jd)
    candidates = load_candidates(args.candidates)

    print(f"Ranking {len(candidates)} candidates...")
    ranker = Ranker()
    results = ranker.rank(jd, candidates)

    submission_csv = out_dir / "ranked_candidates.csv"
    export_submission_csv(results, submission_csv)
    export_ranked_csv(results, ROOT / "outputs" / "ranked_candidates.csv")

    print("Generating approach PDF...")
    pdf_path = generate_pdf(out_dir / "AI_Recruiter_Approach.pdf")

    print("\nSubmission files ready:")
    print(f"  1. Ranked output:  {submission_csv}")
    print(f"  2. Approach PDF:   {pdf_path}")
    print(f"  3. GitHub repo:    push this project folder")
    print("\nTop 5 shortlist:")
    print(results[["rank", "candidate_id", "final_score", "overall_recommendation"]].head().to_string(index=False))


if __name__ == "__main__":
    main()
