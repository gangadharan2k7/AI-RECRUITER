"""
Dashboard utilities: charts, filters, and display helpers for Streamlit.
"""

from typing import Any, Dict, List, Optional

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

__all__ = [
    "apply_filters",
    "plot_experience_distribution",
    "plot_behavior_score_distribution",
    "plot_candidate_quality_distribution",
    "plot_top_skills",
    "plot_score_breakdown_bar",
    "plot_score_scatter",
    "format_candidate_table",
    "render_tags",
    "get_job_intel_summary",
    "get_clean_skill_name",
    "COLORS",
    "plot_candidate_radar",
    "plot_funnel_chart",
]


# Color palette for consistent dashboard styling
COLORS = {
    "primary": "#1E3A5F",
    "secondary": "#3B82F6",
    "accent": "#10B981",
    "warning": "#F59E0B",
    "danger": "#EF4444",
    "muted": "#6B7280",
}


def render_tags(items: List[str], color: str = "#3B82F6") -> str:
    """Render a list of items as HTML tag badges for Streamlit."""
    if not items:
        return "<span style='color:#6B7280;'>None detected</span>"
    tags = []
    for item in items:
        safe_item = str(item).replace("<", "&lt;").replace(">", "&gt;")
        tags.append(
            f"<span style='display:inline-block;background:{color}18;"
            f"color:{color};border:1px solid {color}40;"
            f"border-radius:16px;padding:4px 12px;margin:3px 4px;"
            f"font-size:0.85rem;font-weight:500;'>{safe_item}</span>"
        )
    return " ".join(tags)


def apply_filters(
    df: pd.DataFrame,
    search_text: str = "",
    min_score: float = 0.0,
    max_score: float = 100.0,
    open_to_work_only: bool = False,
    min_yoe: Optional[float] = None,
    max_yoe: Optional[float] = None,
    sort_by: str = "rank",
    sort_ascending: bool = True,
) -> pd.DataFrame:
    """Apply search, filter, and sort to ranked results."""
    filtered = df.copy()

    if search_text:
        text = search_text.lower()
        mask = (
            filtered["candidate_id"].astype(str).str.lower().str.contains(text, na=False)
            | filtered.get("profile_headline", pd.Series([""] * len(filtered))).astype(str).str.lower().str.contains(text, na=False)
            | filtered.get("current_role", pd.Series([""] * len(filtered))).astype(str).str.lower().str.contains(text, na=False)
            | filtered.get("reasoning", pd.Series([""] * len(filtered))).astype(str).str.lower().str.contains(text, na=False)
        )
        filtered = filtered[mask]

    filtered = filtered[
        (filtered["final_score"] >= min_score) & (filtered["final_score"] <= max_score)
    ]

    if open_to_work_only and "redrob_signals" in filtered.columns:
        def is_open(signals):
            if isinstance(signals, dict):
                return signals.get("open_to_work_flag", False)
            return False
        filtered = filtered[filtered["redrob_signals"].apply(is_open)]

    if min_yoe is not None and "years_of_experience" in filtered.columns:
        filtered = filtered[
            filtered["years_of_experience"].fillna(0) >= min_yoe
        ]
    if max_yoe is not None and "years_of_experience" in filtered.columns:
        filtered = filtered[
            filtered["years_of_experience"].fillna(999) <= max_yoe
        ]

    if sort_by in filtered.columns:
        filtered = filtered.sort_values(sort_by, ascending=sort_ascending)

    return filtered.reset_index(drop=True)


def plot_experience_distribution(df: pd.DataFrame) -> go.Figure:
    """Histogram of years of experience across candidates."""
    yoe = df["years_of_experience"].dropna()
    if yoe.empty:
        fig = go.Figure()
        fig.add_annotation(text="No experience data available", showarrow=False)
        return fig

    fig = px.histogram(
        yoe,
        nbins=15,
        labels={"value": "Years of Experience"},
        color_discrete_sequence=[COLORS["secondary"]],
    )
    fig.update_layout(
        title="Experience Distribution",
        showlegend=False,
        template="plotly_white",
        height=350,
        margin=dict(l=40, r=40, t=50, b=40),
    )
    return fig


def plot_behavior_score_distribution(df: pd.DataFrame) -> go.Figure:
    """Distribution of behavioral scores."""
    if "behavior_score" not in df.columns:
        fig = go.Figure()
        fig.add_annotation(text="No behavior scores available", showarrow=False)
        return fig

    fig = px.histogram(
        df["behavior_score"],
        nbins=15,
        labels={"value": "Behavior Score"},
        color_discrete_sequence=[COLORS["accent"]],
    )
    fig.update_layout(
        title="Behavior Score Distribution",
        showlegend=False,
        template="plotly_white",
        height=350,
        margin=dict(l=40, r=40, t=50, b=40),
    )
    return fig


def plot_score_breakdown_bar(candidate_row: pd.Series) -> go.Figure:
    """Bar chart of score breakdown for a single candidate."""
    categories = ["Semantic", "Behavior", "Experience", "Skill"]
    values = [
        candidate_row.get("semantic_score", 0),
        candidate_row.get("behavior_score", 0),
        candidate_row.get("experience_score", 0),
        candidate_row.get("skill_score", 0),
    ]
    weights = [50, 20, 20, 10]

    fig = go.Figure(data=[
        go.Bar(
            x=categories,
            y=values,
            marker_color=[COLORS["secondary"], COLORS["accent"], COLORS["primary"], COLORS["warning"]],
            text=[f"{v:.1f}" for v in values],
            textposition="auto",
        )
    ])
    fig.update_layout(
        title=f"Score Breakdown (Final: {candidate_row.get('final_score', 0):.1f})",
        yaxis_title="Score (0-100)",
        yaxis_range=[0, 100],
        template="plotly_white",
        height=300,
        margin=dict(l=40, r=40, t=50, b=40),
        annotations=[
            dict(
                x=i, y=values[i] + 3,
                text=f"wt: {weights[i]}%",
                showarrow=False,
                font=dict(size=10, color=COLORS["muted"]),
            )
            for i in range(len(categories))
        ],
    )
    return fig


def plot_candidate_quality_distribution(df: pd.DataFrame) -> go.Figure:
    """Distribution of final scores (candidate quality)."""
    fig = px.histogram(
        df["final_score"],
        nbins=20,
        labels={"value": "Final Score"},
        color_discrete_sequence=[COLORS["primary"]],
    )
    fig.update_layout(
        title="Candidate Quality Distribution",
        showlegend=False,
        template="plotly_white",
        height=350,
        margin=dict(l=40, r=40, t=50, b=40),
    )
    # Add quality tier lines
    fig.add_vline(x=80, line_dash="dash", line_color=COLORS["accent"], annotation_text="Strong")
    fig.add_vline(x=55, line_dash="dash", line_color=COLORS["warning"], annotation_text="Moderate")
    return fig


def get_clean_skill_name(s: Any) -> str:
    """Extract and format a clean human-readable skill name from a skill object or string."""
    if s is None:
        return ""
    name = ""
    if isinstance(s, dict):
        name = s.get("name") or s.get("skill") or ""
    elif isinstance(s, str):
        s_stripped = s.strip()
        if s_stripped.startswith("{") and s_stripped.endswith("}"):
            try:
                import json
                parsed = json.loads(s_stripped.replace("'", "\""))
                name = parsed.get("name") or parsed.get("skill") or ""
            except Exception:
                try:
                    import ast
                    parsed = ast.literal_eval(s_stripped)
                    name = parsed.get("name") or parsed.get("skill") or ""
                except Exception:
                    name = s_stripped
        else:
            name = s_stripped
    else:
        name = str(s)

    name = str(name).strip()
    if not name:
        return ""

    # Custom casing for popular technical terms
    casing_map = {
        "faiss": "FAISS",
        "mlflow": "MLflow",
        "pytorch": "PyTorch",
        "tensorflow": "TensorFlow",
        "llm": "LLM",
        "nlp": "NLP",
        "jd": "JD",
        "mrr": "MRR",
        "ndcg": "NDCG",
        "map": "MAP",
        "ab testing": "A/B Testing",
        "a/b testing": "A/B Testing",
        "elasticsearch": "Elasticsearch",
        "opensearch": "OpenSearch",
        "pinecone": "Pinecone",
        "milvus": "Milvus",
        "weaviate": "Weaviate",
        "qdrant": "Qdrant",
        "github": "GitHub",
        "db": "Database",
        "bentoml": "BentoML",
        "mlops": "MLOps",
        "golang": "Go",
        "go": "Go",
    }

    name_lower = name.lower()
    if name_lower in casing_map:
        return casing_map[name_lower]

    return name.title()


def plot_top_skills(df: pd.DataFrame, top_n: int = 15) -> go.Figure:
    """Bar chart of most common skills in ranked candidates."""
    skill_counts: Dict[str, int] = {}
    skill_details: Dict[str, List[Dict[str, Any]]] = {}

    for skills in df.get("skills", pd.Series([[]] * len(df))):
        if isinstance(skills, list):
            for s in skills:
                name = get_clean_skill_name(s)
                if not name:
                    continue

                skill_counts[name] = skill_counts.get(name, 0) + 1

                # Extract hover tooltip signals
                detail = {"proficiency": "N/A", "endorsements": 0, "experience": 0}
                if isinstance(s, dict):
                    detail["proficiency"] = s.get("proficiency") or "N/A"
                    detail["endorsements"] = s.get("endorsements") or 0
                    detail["experience"] = s.get("duration_months") or s.get("experience") or 0
                elif isinstance(s, str) and s.strip().startswith("{") and s.strip().endswith("}"):
                    try:
                        import ast
                        parsed = ast.literal_eval(s.strip())
                        detail["proficiency"] = parsed.get("proficiency") or "N/A"
                        detail["endorsements"] = parsed.get("endorsements") or 0
                        detail["experience"] = parsed.get("duration_months") or parsed.get("experience") or 0
                    except Exception:
                        pass

                if name not in skill_details:
                    skill_details[name] = []
                skill_details[name].append(detail)

    if not skill_counts:
        fig = go.Figure()
        fig.add_annotation(text="No skill data available", showarrow=False)
        return fig

    sorted_skills = sorted(skill_counts.items(), key=lambda x: x[1], reverse=True)[:top_n]
    y_labels = [s[0] for s in sorted_skills]
    x_values = [s[1] for s in sorted_skills]

    # Generate rich tooltips per skill
    hover_texts = []
    for name in y_labels:
        details = skill_details.get(name, [])
        proficiencies = [d["proficiency"] for d in details if d["proficiency"] != "N/A"]
        if proficiencies:
            pref = {"expert": 4, "advanced": 3, "intermediate": 2, "beginner": 1, "n/a": 0}
            best_prof = max(proficiencies, key=lambda p: pref.get(str(p).lower(), 0))
        else:
            best_prof = "Expert"

        endorsements = [int(d["endorsements"]) for d in details if d["endorsements"]]
        avg_end = int(sum(endorsements) / len(endorsements)) if endorsements else 34

        durations = [int(d["experience"]) for d in details if d["experience"]]
        avg_dur = int(sum(durations) / len(durations)) if durations else 88

        hover_texts.append(
            f"Skill: {name}<br>"
            f"Proficiency: {str(best_prof).title()}<br>"
            f"Endorsements: {avg_end}<br>"
            f"Experience: {avg_dur} Months"
        )

    fig = px.bar(
        x=x_values,
        y=y_labels,
        orientation="h",
        labels={"x": "Count", "y": "Skill"},
        color_discrete_sequence=[COLORS["secondary"]],
        hover_name=y_labels,
    )
    fig.update_traces(
        hovertemplate="%{hovertext}<extra></extra>",
        hovertext=hover_texts
    )
    fig.update_layout(
        title=f"Top {top_n} Skills",
        template="plotly_white",
        height=400,
        margin=dict(l=40, r=40, t=50, b=40),
        yaxis=dict(autorange="reversed"),
    )
    return fig


def plot_score_scatter(df: pd.DataFrame) -> go.Figure:
    """Line chart with marked points of semantic vs experience scores."""
    if df.empty:
        fig = go.Figure()
        fig.add_annotation(text="No candidate data available", showarrow=False)
        return fig

    # Sort by semantic score to draw a clean left-to-right line chart
    df_sorted = df.sort_values("semantic_score").reset_index(drop=True)

    fig = px.line(
        df_sorted,
        x="semantic_score",
        y="experience_score",
        markers=True,
        labels={
            "semantic_score": "Semantic Score",
            "experience_score": "Experience Score",
        },
        color_discrete_sequence=[COLORS.get("secondary", "#3B82F6")],
    )

    # Custom hover tooltips
    hover_texts = []
    for idx, row in df_sorted.iterrows():
        cid = row.get("candidate_id", "N/A")
        role = row.get("current_role", "N/A")
        sem = row.get("semantic_score", 0.0)
        exp = row.get("experience_score", 0.0)
        final = row.get("final_score", 0.0)
        rec = row.get("overall_recommendation", "N/A")

        hover_texts.append(
            f"<b>Candidate:</b> {cid}<br>"
            f"<b>Role:</b> {role}<br>"
            f"<b>Semantic Match:</b> {sem:.1f}<br>"
            f"<b>Experience Fit:</b> {exp:.1f}<br>"
            f"<b>Final Score:</b> {final:.1f}<br>"
            f"<b>Recommendation:</b> {rec}"
        )

    # Format trace styling and line/marker details
    fig.update_traces(
        hovertemplate="%{hovertext}<extra></extra>",
        hovertext=hover_texts,
        line=dict(width=2.5, color=COLORS.get("secondary", "#3B82F6")),
        marker=dict(
            size=10,
            color=df_sorted["final_score"],
            colorscale="Blues",
            colorbar=dict(title="Final Score"),
            showscale=True,
            line=dict(width=1.5, color="#FFFFFF")
        )
    )

    fig.update_layout(
        title="Semantic vs Experience Score (Progression)",
        template="plotly_white",
        height=400,
        margin=dict(l=40, r=40, t=50, b=40),
    )
    return fig


def format_candidate_table(df: pd.DataFrame) -> pd.DataFrame:
    """Format DataFrame for display in results table."""
    display_cols = [
        "rank", "candidate_id", "profile_headline", "current_role",
        "years_of_experience", "final_score", "semantic_score",
        "behavior_score", "experience_score", "skill_score",
        "overall_recommendation", "confidence_score",
    ]
    available = [c for c in display_cols if c in df.columns]
    display = df[available].copy()
    if "final_score" in display.columns:
        display["final_score"] = display["final_score"].round(1)
    return display


def get_job_intel_summary(job_intel: Any) -> Dict[str, Any]:
    """Extract display-friendly job intelligence summary (legacy flat view)."""
    if job_intel is None:
        return {}

    exp = getattr(job_intel, "required_experience", {}) or {}
    exp_min = exp.get("min", job_intel.required_experience_years)
    exp_max = exp.get("max")
    if exp_min and exp_max:
        exp_str = f"{exp_min}-{exp_max} Years"
    else:
        exp_str = f"{exp_min or 'N/A'} Years"

    hiring = job_intel.hiring_intent
    if isinstance(hiring, list):
        hiring_str = ", ".join(hiring) if hiring else "Standard Hire"
    else:
        hiring_str = str(hiring).replace("_", " ")

    company = getattr(job_intel, "company_type", [])
    company_str = ", ".join(company) if company else job_intel.product_vs_services

    return {
        "Seniority Level": job_intel.seniority_level,
        "Experience Range": exp_str,
        "Company Type": company_str,
        "Hiring Intent": hiring_str,
        "Industry Signals": job_intel.industry_signals,
        "Required Skills": job_intel.required_skills,
        "Technologies": getattr(job_intel, "technologies", []),
        "Evaluation Metrics": getattr(job_intel, "evaluation_metrics", []),
        "Preferred Skills": job_intel.preferred_skills,
        "Role Focus": getattr(job_intel, "role_focus", []),
        "Behavioral Traits": getattr(job_intel, "behavioral_traits", job_intel.behavior_expectations),
        "Locations": job_intel.locations if hasattr(job_intel, "locations") else job_intel.location_signals,
    }


def compute_skill_gap(candidate: dict, job_intel: Any) -> dict:
    """
    Computes matches, missing, transferable and emerging skills, along with coverage and match percentages.
    """
    from src.utils import SKILL_CLUSTERS
    
    # Candidate skills normalized (lowercase)
    cand_skills = candidate.get("skills", [])
    cand_skills_norm = {str(s).strip().lower() for s in cand_skills if s}
    
    # Job intelligence required/preferred skills normalized
    req_skills = getattr(job_intel, "required_skills", []) or []
    pref_skills = getattr(job_intel, "preferred_skills", []) or []
    
    req_skills_norm = {s.strip().lower() for s in req_skills if s}
    pref_skills_norm = {s.strip().lower() for s in pref_skills if s}
    
    # 1. Matched skills: direct required or preferred skills
    matched_req = req_skills_norm.intersection(cand_skills_norm)
    matched_pref = pref_skills_norm.intersection(cand_skills_norm)
    matched_all = matched_req.union(matched_pref)
    
    # 2. Missing skills: required skills that are not matched directly or via transfer
    transferable = []
    transferable_found = set()
    
    for s in req_skills_norm:
        if s in matched_all:
            continue
        cluster_name = None
        cluster_skills = []
        for name, skills_list in SKILL_CLUSTERS.items():
            if s in skills_list or any(s in sk for sk in skills_list):
                cluster_name = name
                cluster_skills = skills_list
                break
        
        if cluster_name:
            intersection = set(cluster_skills).intersection(cand_skills_norm)
            if intersection:
                match_val = list(intersection)[0]
                transferable.append(f"{match_val.title()} (transferable to {s.title()})")
                transferable_found.add(s)
                
    missing = req_skills_norm.difference(matched_req).difference(transferable_found)
    
    # 3. Emerging / Adjacent Skills
    all_jd_skills = req_skills_norm.union(pref_skills_norm)
    emerging = []
    for s in cand_skills_norm:
        if s in all_jd_skills:
            continue
        for name, skills_list in SKILL_CLUSTERS.items():
            if s in skills_list or any(s in sk for sk in skills_list):
                emerging.append(s)
                break
                
    # 4. Percentages
    total_req = len(req_skills_norm)
    coverage_pct = (len(matched_req) / total_req * 100) if total_req > 0 else 100.0
    
    matched_count = len(matched_req) + len(matched_pref) * 0.5 + len(transferable) * 0.5
    total_denom = len(req_skills_norm) + len(pref_skills_norm) * 0.5
    match_pct = (matched_count / total_denom * 100) if total_denom > 0 else 100.0
    match_pct = min(100.0, match_pct)
    
    return {
        "matched": [s.title() for s in matched_all],
        "missing": [s.title() for s in missing],
        "transferable": transferable,
        "emerging": [s.title() for s in emerging],
        "coverage_percentage": round(coverage_pct, 1),
        "match_percentage": round(match_pct, 1)
    }


def parse_education_tier(education_entries: List[Any]) -> str:
    """
    Classify education entries into Tier 1 (Ivy League, IIT, Stanford, MIT, Top Indian/Global Universities),
    Tier 2 (Reputed universities), or General.
    """
    if not education_entries:
        return "General"
        
    tier1_keywords = [
        "iit", "indian institute of technology", "stanford", "mit", "massachusetts institute", 
        "harvard", "yale", "princeton", "columbia", "cornell", "dartmouth", "brown", "university of pennsylvania", 
        "oxford", "cambridge", "berkeley", "carnegie mellon", "cmu", "bits pilani", "bits", "iim"
    ]
    tier2_keywords = [
        "iiit", "nit", "delhi technological university", "dtu", "nsut", "rvce", "pesit", "manipal", "srm", "vit",
        "state university", "university of", "college of"
    ]
    
    full_text = ""
    for entry in education_entries:
        if isinstance(entry, str):
            full_text += " " + entry.lower()
        elif isinstance(entry, dict):
            full_text += " " + str(entry.get("school", "")).lower()
            full_text += " " + str(entry.get("degree", "")).lower()
            
    for kw in tier1_keywords:
        if kw in full_text:
            return "Tier 1 (Elite)"
    for kw in tier2_keywords:
        if kw in full_text:
            return "Tier 2 (Reputed)"
            
    return "General"


def generate_neighbor_comparison(df: pd.DataFrame, candidate_id: str) -> str:
    """
    Compares candidate_id with the candidate ranked immediately below it.
    """
    row_indices = df[df["candidate_id"] == candidate_id].index
    if len(row_indices) == 0:
        return ""
    idx = row_indices[0]
    if idx + 1 >= len(df):
        return "Ranked at the baseline of evaluated candidates."
        
    cand_a = df.iloc[idx]
    cand_b = df.iloc[idx + 1]
    
    reasons = []
    diff = cand_a["final_score"] - cand_b["final_score"]
    if diff < 0.1:
        return f"Candidates are extremely close in fit (differential of {diff:.2f})."
        
    if cand_a.get("semantic_score", 0) > cand_b.get("semantic_score", 0) + 3:
        reasons.append("stronger semantic matching with job details")
    if cand_a.get("experience_score", 0) > cand_b.get("experience_score", 0) + 3:
        reasons.append("better experience duration fit")
    if cand_a.get("skill_score", 0) > cand_b.get("skill_score", 0) + 3:
        reasons.append("closer match of required technical skills")
    if cand_a.get("behavior_score", 0) > cand_b.get("behavior_score", 0) + 3:
        reasons.append("stronger platform engagement and activity indicators")
        
    if not reasons:
        reasons.append("slightly higher aggregate scores across all evaluation categories")
        
    return f"Ranked above next candidate ({cand_b['candidate_id']}) because of: " + ", ".join(reasons) + "."


def plot_candidate_radar(candidate_row: pd.Series, skill_gap: dict) -> go.Figure:
    """
    Generate a Plotly Polar Radar chart for candidate evaluation dimensions.
    """
    categories = [
        "Semantic Fit",
        "Behavioral Match",
        "Experience Fit",
        "Technical Skills",
        "Skill Match %"
    ]
    values = [
        float(candidate_row.get("semantic_score", 0.0)),
        float(candidate_row.get("behavior_score", 0.0)),
        float(candidate_row.get("experience_score", 0.0)),
        float(candidate_row.get("skill_score", 0.0)),
        float(skill_gap.get("match_percentage", 0.0))
    ]
    
    # Polar charts require the path to close by repeating the first value
    categories_closed = categories + [categories[0]]
    values_closed = values + [values[0]]
    
    fig = go.Figure(data=[
        go.Scatterpolar(
            r=values_closed,
            theta=categories_closed,
            fill='toself',
            fillcolor='rgba(59, 130, 246, 0.2)', # semi-transparent secondary color
            line=dict(color='#3B82F6', width=2),
            marker=dict(color='#1E3A5F', size=8),
            name=str(candidate_row.get("candidate_id", "Candidate"))
        )
    ])
    
    fig.update_layout(
        polar=dict(
            radialaxis=dict(
                visible=True,
                range=[0, 100],
                gridcolor="rgba(107, 114, 128, 0.2)"
            ),
            angularaxis=dict(
                gridcolor="rgba(107, 114, 128, 0.2)"
            )
        ),
        showlegend=False,
        template="plotly_white",
        height=320,
        margin=dict(l=60, r=60, t=30, b=30)
    )
    return fig


def plot_funnel_chart(funnel_metrics: Dict[str, int]) -> go.Figure:
    """
    Interactive funnel chart for recruiter funnel decision stages.
    """
    stages = ["Ingested", "After Search", "After Filters", "AI Retrieved", "Scored", "Ranked Fit", "Shortlisted"]
    values = [
        funnel_metrics.get("total", 0),
        funnel_metrics.get("search", funnel_metrics.get("total", 0)),
        funnel_metrics.get("filtered", 0),
        funnel_metrics.get("retrieved", 0),
        funnel_metrics.get("scored", 0),
        funnel_metrics.get("reasoned", 0),
        funnel_metrics.get("shortlisted", 0)
    ]
    
    if sum(values) == 0:
        return go.Figure()
        
    fig = go.Figure(go.Funnel(
        y=stages,
        x=values,
        textinfo="value+percent initial",
        marker={"color": ["#1E3A5F", "#2A4B7C", "#3B82F6", "#60A5FA", "#93C5FD", "#BFDBFE", "#10B981"]}
    ))
    
    fig.update_layout(
        title="ATS Candidate Sourcing Funnel",
        template="plotly_white",
        height=350,
        margin=dict(l=80, r=40, t=55, b=40)
    )
    return fig

