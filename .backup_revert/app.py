"""
AI Recruiter — Intelligent Candidate Discovery & Ranking System
Streamlit dashboard for semantic candidate ranking.
"""

import sys
from pathlib import Path

# Ensure project root is on path
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st
import pandas as pd

from src.data_loader import load_job_description, load_candidates, get_dataset_stats, DataLoadError
from src.ranker import Ranker
from src.exporter import export_ranked_csv, export_ranked_excel, get_csv_bytes, get_excel_bytes
from src.dashboard_utils import (
    apply_filters,
    plot_experience_distribution,
    plot_behavior_score_distribution,
    plot_candidate_quality_distribution,
    plot_top_skills,
    plot_score_breakdown_bar,
    plot_score_scatter,
    format_candidate_table,
    get_job_intel_summary,
    COLORS,
)
from src.utils import OUTPUTS_DIR, setup_logging

logger = setup_logging()

# Page config
st.set_page_config(
    page_title="AI Recruiter",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.2rem;
        font-weight: 700;
        color: #1E3A5F;
        margin-bottom: 0.2rem;
    }
    .sub-header {
        font-size: 1.1rem;
        color: #6B7280;
        margin-bottom: 1.5rem;
    }
    .metric-card {
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 8px;
        padding: 1rem;
    }
    .score-high { color: #10B981; font-weight: 600; }
    .score-mid { color: #F59E0B; font-weight: 600; }
    .score-low { color: #EF4444; font-weight: 600; }
    div[data-testid="stSidebar"] { background-color: #F8FAFC; }
</style>
""", unsafe_allow_html=True)


def init_session_state():
    defaults = {
        "jd_text": None,
        "candidates": None,
        "ranked_df": None,
        "job_intel": None,
        "analysis_complete": False,
        "progress_message": "",
        "progress_value": 0.0,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def score_class(score: float) -> str:
    if score >= 70:
        return "score-high"
    if score >= 50:
        return "score-mid"
    return "score-low"


def render_header():
    st.markdown('<p class="main-header">🎯 AI Recruiter</p>', unsafe_allow_html=True)
    st.markdown(
        '<p class="sub-header">Intelligent Candidate Discovery & Ranking System — '
        'Semantic understanding, not keyword matching</p>',
        unsafe_allow_html=True,
    )


def render_upload_section():
    st.header("📁 Upload Center")
    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Job Description")
        st.caption("Supports .docx or .txt — up to 500 MB per file")
        jd_file = st.file_uploader(
            "Upload JD (.docx or .txt)",
            type=["docx", "txt"],
            key="jd_upload",
        )
        if jd_file is not None:
            try:
                st.session_state.jd_text = load_job_description(jd_file.read())
                st.success(f"✅ JD loaded ({len(st.session_state.jd_text):,} characters)")
                with st.expander("Preview JD"):
                    st.text(st.session_state.jd_text[:2000])
            except DataLoadError as e:
                st.error(f"Failed to load JD: {e}")

    with col2:
        st.subheader("Candidate Dataset")
        st.caption("Supports .jsonl or .json — up to 500 MB per file")
        cand_file = st.file_uploader(
            "Upload Candidates (.jsonl or .json array)",
            type=["jsonl", "json"],
            key="cand_upload",
        )
        if cand_file is not None:
            try:
                st.session_state.candidates = load_candidates(cand_file)
                stats = get_dataset_stats(st.session_state.candidates)
                st.success(f"✅ {stats['total_candidates']} candidates loaded ({cand_file.name})")
                st.json(stats)
            except DataLoadError as e:
                st.error(f"Failed to load candidates: {e}")
                st.info(
                    "Expected format: JSONL (one candidate per line) or JSON array. "
                    "Each record needs `candidate_id` (or `id`). "
                    "See README.md for the full schema."
                )


def render_analysis_section():
    st.header("⚙️ Analysis")
    ready = st.session_state.jd_text and st.session_state.candidates

    if not ready:
        st.info("Upload both a Job Description and Candidate Dataset to begin analysis.")
        return

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Candidates", len(st.session_state.candidates))
    with col2:
        st.metric("JD Length", f"{len(st.session_state.jd_text):,} chars")
    with col3:
        status = "✅ Complete" if st.session_state.analysis_complete else "⏳ Ready"
        st.metric("Status", status)

    if st.button("🚀 Analyze & Rank Candidates", type="primary", use_container_width=True):
        run_analysis()

    if st.session_state.progress_message:
        st.progress(st.session_state.progress_value)
        st.caption(st.session_state.progress_message)


def run_analysis():
    # Create real-time progress placeholders
    progress_placeholder = st.empty()
    status_placeholder = st.empty()

    def progress_cb(message: str, value: float):
        st.session_state.progress_message = message
        st.session_state.progress_value = value
        # Update placeholders in real-time
        progress_placeholder.progress(value)
        status_placeholder.caption(f"⏳ {message} ({int(value * 100)}%)")

    try:
        with st.spinner("Running AI analysis pipeline..."):
            ranker = Ranker(progress_callback=progress_cb)
            ranked_df = ranker.rank(
                st.session_state.jd_text,
                st.session_state.candidates,
            )
            st.session_state.ranked_df = ranked_df
            st.session_state.job_intel = ranker.job_intelligence
            st.session_state.analysis_complete = True

            # Auto-save to outputs
            path = ranker.save_default_output(ranked_df)
            st.session_state.output_path = path
            logger.info("Analysis complete, saved to %s", path)

        st.success("✅ Analysis complete! Results are ready below.")
        progress_placeholder.empty()
        status_placeholder.empty()
        st.rerun()
    except Exception as e:
        logger.exception("Analysis failed")
        st.error(f"Analysis failed: {e}")


def render_job_intelligence():
    if not st.session_state.job_intel:
        return

    st.header("🧠 Job Intelligence")
    summary = get_job_intel_summary(st.session_state.job_intel)
    cols = st.columns(3)
    items = list(summary.items())
    for i, (key, val) in enumerate(items):
        with cols[i % 3]:
            st.markdown(f"**{key}**")
            st.write(val)


def render_results_section():
    if st.session_state.ranked_df is None:
        return

    st.header("📊 Results — Top Candidates")
    df = st.session_state.ranked_df

    # Filters
    with st.expander("🔍 Search & Filters", expanded=False):
        col1, col2, col3 = st.columns(3)
        with col1:
            search = st.text_input("Search", placeholder="Name, role, skills...")
            min_score = st.slider("Min Score", 0, 100, 0)
        with col2:
            max_score = st.slider("Max Score", 0, 100, 100)
            open_only = st.checkbox("Open to work only")
        with col3:
            min_yoe = st.number_input("Min Years Exp", min_value=0.0, value=0.0, step=0.5)
            max_yoe = st.number_input("Max Years Exp", min_value=0.0, value=20.0, step=0.5)
            sort_by = st.selectbox(
                "Sort by",
                ["rank", "final_score", "semantic_score", "years_of_experience"],
            )

    filtered = apply_filters(
        df,
        search_text=search,
        min_score=min_score,
        max_score=max_score,
        open_to_work_only=open_only,
        min_yoe=min_yoe if min_yoe > 0 else None,
        max_yoe=max_yoe if max_yoe < 20 else None,
        sort_by=sort_by,
        sort_ascending=sort_by == "rank",
    )

    st.caption(f"Showing {len(filtered)} of {len(df)} candidates")
    display_df = format_candidate_table(filtered)
    st.dataframe(display_df, use_container_width=True, height=400)

    # Candidate detail panel
    st.subheader("🔎 Candidate Intelligence Panel")
    candidate_ids = filtered["candidate_id"].tolist()
    if candidate_ids:
        selected_id = st.selectbox("Select candidate for detailed analysis", candidate_ids)
        row = filtered[filtered["candidate_id"] == selected_id].iloc[0]
        render_candidate_detail(row)


def render_candidate_detail(row: pd.Series):
    col1, col2 = st.columns([1, 1])

    with col1:
        st.markdown(f"### {row.get('profile_headline', row['candidate_id'])}")
        st.markdown(f"**Role:** {row.get('current_role', 'N/A')}")
        st.markdown(f"**Rank:** #{row['rank']} | **Final Score:** {row['final_score']:.1f}")
        st.markdown(f"**Recommendation:** {row.get('overall_recommendation', 'N/A')}")
        st.markdown(f"**Confidence:** {row.get('confidence_score', 0):.0f}%")

        st.markdown("**Reasoning**")
        st.info(row.get("reasoning", ""))

        strengths = row.get("strengths", [])
        if strengths:
            st.markdown("**Strengths**")
            for s in strengths:
                st.markdown(f"✅ {s}")

        risks = row.get("potential_risks", [])
        if risks:
            st.markdown("**Potential Risks**")
            for r in risks:
                st.markdown(f"⚠️ {r}")

        gaps = row.get("skill_gaps", [])
        if gaps:
            st.markdown("**Skill Gaps**")
            for g in gaps:
                st.markdown(f"❌ {g}")

    with col2:
        st.plotly_chart(plot_score_breakdown_bar(row), use_container_width=True)

        beh = row.get("behavior_details", {})
        if isinstance(beh, dict):
            st.markdown("**Behavior Signals**")
            beh_display = {
                "Open to Work": beh.get("open_to_work", False),
                "Notice Period": f"{beh.get('notice_period_days', 'N/A')} days",
                "Response Rate": f"{beh.get('recruiter_response_rate', 0):.0%}",
                "GitHub Activity": beh.get("github_activity_score", 0),
                "Availability Score": beh.get("availability_score", 0),
                "Engagement Score": beh.get("engagement_score", 0),
            }
            st.json(beh_display)

        skill_det = row.get("skill_details", {})
        if isinstance(skill_det, dict):
            st.markdown("**Skill Match**")
            st.json({
                "Core Matched": skill_det.get("core_skills_matched", []),
                "Adjacent": skill_det.get("adjacent_skills", []),
                "Transferable": skill_det.get("transferable_skills", []),
                "Strength": skill_det.get("skill_strength", "N/A"),
            })


def render_analytics_section():
    if st.session_state.ranked_df is None:
        return

    st.header("📈 Analytics")
    df = st.session_state.ranked_df

    col1, col2 = st.columns(2)
    with col1:
        st.plotly_chart(plot_experience_distribution(df), use_container_width=True)
    with col2:
        st.plotly_chart(plot_behavior_score_distribution(df), use_container_width=True)

    col3, col4 = st.columns(2)
    with col3:
        st.plotly_chart(plot_candidate_quality_distribution(df), use_container_width=True)
    with col4:
        st.plotly_chart(plot_top_skills(df), use_container_width=True)

    st.plotly_chart(plot_score_scatter(df), use_container_width=True)


def render_download_section():
    if st.session_state.ranked_df is None:
        return

    st.header("💾 Download Center")
    df = st.session_state.ranked_df
    col1, col2, col3 = st.columns(3)

    with col1:
        csv_bytes = get_csv_bytes(df)
        st.download_button(
            label="📥 Download Ranked CSV",
            data=csv_bytes,
            file_name="ranked_candidates.csv",
            mime="text/csv",
            use_container_width=True,
        )

    with col2:
        excel_bytes = get_excel_bytes(df)
        st.download_button(
            label="📥 Download Excel",
            data=excel_bytes,
            file_name="ranked_candidates.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )

    with col3:
        if hasattr(st.session_state, "output_path"):
            st.info(f"Auto-saved: `{st.session_state.output_path}`")
        else:
            default_path = OUTPUTS_DIR / "ranked_candidates.csv"
            if default_path.exists():
                st.info(f"Saved: `{default_path}`")


def render_sidebar():
    with st.sidebar:
        st.markdown("## Navigation")
        st.markdown("---")
        st.markdown("### Pipeline")
        st.markdown("1. Upload JD")
        st.markdown("2. Upload Candidates")
        st.markdown("3. Analyze")
        st.markdown("4. Review Results")
        st.markdown("5. Download")
        st.markdown("---")
        st.markdown("### Scoring Weights")
        st.markdown("- Semantic: **50%**")
        st.markdown("- Behavior: **20%**")
        st.markdown("- Experience: **20%**")
        st.markdown("- Skills: **10%**")
        st.markdown("---")
        st.markdown("### Model")
        st.markdown("`all-MiniLM-L6-v2`")
        st.markdown("---")
        if st.button("🔄 Reset Session"):
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.rerun()


def main():
    init_session_state()
    render_sidebar()
    render_header()
    render_upload_section()
    st.markdown("---")
    render_analysis_section()
    if st.session_state.analysis_complete:
        st.markdown("---")
        render_job_intelligence()
        st.markdown("---")
        render_results_section()
        st.markdown("---")
        render_analytics_section()
        st.markdown("---")
        render_download_section()


if __name__ == "__main__":
    main()
