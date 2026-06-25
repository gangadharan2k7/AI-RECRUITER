"""
AI Recruiter V2 — Intelligent Candidate Discovery & Ranking Platform
Professional recruiter dashboard with advanced search, shortlist workspace, candidate comparison, and dynamic diagnostics.
"""

import sys
import os
import uuid
import time as pytime
import json
import hashlib
import threading
import copy
import io
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import psutil

# Ensure project root is on path
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEBUG_MODE = False



try:
    from src.data_loader import (
        load_job_description,
        build_lightweight_index,
        load_candidate_by_offset,
        get_lightweight_dataset_stats,
        detect_and_normalize_to_jsonl_bytes,
        candidates_to_dataframe,
        DataLoadError
    )
except ImportError:
    import importlib
    import src.data_loader
    try:
        importlib.reload(src.data_loader)
    except Exception:
        pass
    from src.data_loader import (
        load_job_description,
        build_lightweight_index,
        load_candidate_by_offset,
        get_lightweight_dataset_stats,
        detect_and_normalize_to_jsonl_bytes,
        candidates_to_dataframe,
        DataLoadError
    )
from src.ranker import Ranker
from src.exporter import export_ranked_csv, get_csv_bytes
from src.dashboard_utils import (
    apply_filters,
    plot_experience_distribution,
    plot_behavior_score_distribution,
    plot_candidate_quality_distribution,
    plot_top_skills,
    plot_score_breakdown_bar,
    plot_score_scatter,
    format_candidate_table,
    render_tags,
    get_clean_skill_name,
    compute_skill_gap,
    parse_education_tier,
    generate_neighbor_comparison,
    COLORS,
    plot_candidate_radar,
    plot_funnel_chart
)
from src.schema_validator import CandidateSchemaValidator, normalize_candidate
try:
    from src.utils import OUTPUTS_DIR, setup_logging, _CACHE_STATS, safe_get_current_role
except ImportError:
    from src.utils import OUTPUTS_DIR, setup_logging
    _CACHE_STATS = {"hits": 0, "reads": 0}
    def safe_get_current_role(candidate):
        return candidate.get("current_role") or candidate.get("current_title") or "Unknown Role"

# Import theme system for enterprise UI
from src.theme import apply_theme

logger = setup_logging()

try:
    from src.utils import get_candidate_company
    assert callable(get_candidate_company)
    logger.info("get_candidate_company loaded successfully")
except Exception as e:
    logger.error(
        f"FAILED_IMPORT_get_candidate_company: {e}"
    )
    raise






def _extract_text_from_pdf_bytes(file_bytes: bytes) -> str:
    text = ""
    try:
        import pdfplumber
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text() or ""
                text += page_text + "\n"
    except Exception:
        pass
    if not text.strip():
        try:
            import PyPDF2
            pdf_reader = PyPDF2.PdfReader(io.BytesIO(file_bytes))
            for page in pdf_reader.pages:
                text += (page.extract_text() or "") + "\n"
        except Exception:
            pass
    return text.strip()

def _extract_text_from_excel_bytes(file_bytes: bytes) -> str:
    try:
        df = pd.read_excel(io.BytesIO(file_bytes))
        text_lines = []
        for _, row in df.iterrows():
            line_parts = [str(val).strip() for val in row if not pd.isna(val)]
            if line_parts:
                text_lines.append(" | ".join(line_parts))
        return "\n".join(text_lines)
    except Exception as e:
        return f"Failed to extract Excel content: {e}"

def _convert_any_candidate_file_to_jsonl_bytes(file_bytes: bytes, filename: str) -> Tuple[bytes, str, int]:
    import re
    lower_name = filename.lower()
    
    if lower_name.endswith((".jsonl", ".json")) or file_bytes.strip().startswith((b"[", b"{")):
        return detect_and_normalize_to_jsonl_bytes(file_bytes)
        
    elif lower_name.endswith((".csv", ".xlsx", ".xls")):
        try:
            if lower_name.endswith(".csv"):
                df = pd.read_csv(io.BytesIO(file_bytes))
            else:
                df = pd.read_excel(io.BytesIO(file_bytes))
            
            records = []
            columns = list(df.columns)
            
            def find_col(aliases):
                for col in columns:
                    if col.lower().strip() in aliases:
                        return col
                return None
                
            name_col = find_col(["name", "candidate name", "fullname", "full name", "candidate"])
            email_col = find_col(["email", "email address", "mail"])
            phone_col = find_col(["phone", "phone number", "mobile", "contact"])
            skills_col = find_col(["skills", "skill", "technologies", "key skills"])
            exp_col = find_col(["experience", "experience_years", "experience years", "years of experience", "exp", "yoe"])
            edu_col = find_col(["education", "degree", "qualification"])
            role_col = find_col(["role", "title", "current_role", "current_title", "current role", "current title", "job title"])
            comp_col = find_col(["company", "current_company", "current company", "employer"])
            loc_col = find_col(["location", "address", "city", "state", "country"])
            sum_col = find_col(["summary", "about", "profile", "description"])

            for idx, row in df.iterrows():
                name = str(row[name_col]).strip() if name_col and not pd.isna(row[name_col]) else f"Candidate {idx+1}"
                email = str(row[email_col]).strip() if email_col and not pd.isna(row[email_col]) else "N/A"
                phone = str(row[phone_col]).strip() if phone_col and not pd.isna(row[phone_col]) else "N/A"
                
                skills_val = row[skills_col] if skills_col and not pd.isna(row[skills_col]) else []
                if isinstance(skills_val, str):
                    skills = [s.strip() for s in re.split(r"[,;|]", skills_val) if s.strip()]
                elif isinstance(skills_val, list):
                    skills = [str(s).strip() for s in skills_val if str(s).strip()]
                else:
                    skills = []
                    
                exp_val = row[exp_col] if exp_col and not pd.isna(row[exp_col]) else 0.0
                try:
                    exp_years = float(exp_val)
                except ValueError:
                    match = re.search(r"(\d+(?:\.\d+)?)", str(exp_val))
                    exp_years = float(match.group(1)) if match else 0.0
                    
                edu_val = row[edu_col] if edu_col and not pd.isna(row[edu_col]) else []
                if isinstance(edu_val, str):
                    edu = [e.strip() for e in re.split(r"[,;|]", edu_val) if e.strip()]
                elif isinstance(edu_val, list):
                    edu = [str(e).strip() for e in edu_val if str(e).strip()]
                else:
                    edu = ["Not Specified"]
                    
                role = str(row[role_col]).strip() if role_col and not pd.isna(row[role_col]) else "Unknown"
                company = str(row[comp_col]).strip() if comp_col and not pd.isna(row[comp_col]) else "Unknown"
                location = str(row[loc_col]).strip() if loc_col and not pd.isna(row[loc_col]) else "Unknown"
                summary = str(row[sum_col]).strip() if sum_col and not pd.isna(row[sum_col]) else ""
                
                raw_text = f"Name: {name}\nRole: {role} at {company}\nLocation: {location}\nSkills: {', '.join(skills)}\nEducation: {', '.join(edu)}\nSummary: {summary}"
                
                records.append({
                    "name": name,
                    "email": email,
                    "phone": phone,
                    "skills": skills,
                    "experience_years": exp_years,
                    "education": edu,
                    "current_role": role,
                    "current_company": company,
                    "location": location,
                    "summary": summary,
                    "raw_text": raw_text
                })
                
            f_out = io.BytesIO()
            for r in records:
                line = json.dumps(r) + "\n"
                f_out.write(line.encode('utf-8'))
            return f_out.getvalue(), "CSV/Excel", len(records)
        except Exception as e:
            logger.error("Failed to parse CSV/Excel candidates: %s", e)
            raise DataLoadError(f"Failed to parse CSV/Excel candidate dataset: {e}")

    else:
        try:
            from src.resume_parser import ResumeParser
            parser = ResumeParser()
            candidate = parser.parse_file(file_bytes, filename)
            
            f_out = io.BytesIO()
            line = json.dumps(candidate) + "\n"
            f_out.write(line.encode('utf-8'))
            return f_out.getvalue(), f"Resume ({Path(filename).suffix[1:].upper()})", 1
        except Exception as e:
            logger.error("Failed to parse resume as candidate: %s", e)
            raise DataLoadError(f"Failed to parse candidate profile file: {e}")


# Page Config
st.set_page_config(
    page_title="AI Recruiter",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded"
)

theme_mode = st.session_state.get("theme_mode", "dark")
# apply_theme(theme_mode)

# Custom CSS injection disabled for debugging.

class AnalysisStatus:
    def __init__(self):
        self.message: str = ""
        self.progress: float = 0.0
        self.complete: bool = False
        self.failed: bool = False
        self.error_msg: str = ""
        self.result: Any = None
        self.job_intel: Any = None
        self.diagnostics: Dict[str, Any] = {}
        self.funnel_metrics: Dict[str, int] = {}
        self.stage_timings: Dict[str, float] = {}
        self.output_path: Optional[str] = None


@st.cache_data(ttl=3600, max_entries=10)
def init_session_state_cached():
    """Cached session state initialization for performance."""
    defaults = {
        "active_section": "dashboard",
        "theme_mode": "light",
        "jd_text": None,
        "candidates": None,
        "lightweight_index": None,
        "metadata_index": None,
        "metadata_df": None,
        "search_engine": None,
        "filter_engine": None,
        "search_indexes": None,
        "fast_mode_pipeline": None,
        "memory_manager": None,
        "candidates_file_path": None,
        "candidates_file_bytes": None,
        "candidates_count": 0,
        "ranked_df": None,
        "job_intel": None,
        "analysis_complete": False,
        "analysis_results": None,
        "ranked_candidates": None,
        "analysis_stage_timings": {},
        "progress_message": "",
        "progress_value": 0.0,
        "diagnostics_metrics": {
            "render_time": 0.0,
            "search_time": 0.0,
            "filter_time": 0.0,
            "ranking_time": 0.0,
            "copilot_time": 0.0,
            "upload_time": 0.0,
            "button_execution_time": 0.0,
            "page_load_time": 0.0,
            "memory": "N/A",
            "memory_usage_mb": 0.0
        },
        "enterprise_mode_enabled": False,
        "vector_search_limit": 500000,
        "retrieval_limit": 500000,
        "analysis_running": False,
        "last_error": None,
        "last_analysis_error": None,
        "analysis_last_heartbeat": None,
        "analysis_processed_count": 0,
        "analysis_status": None,
        "shortlist": set(),
        "shortlists": {
            "High Priority": [],
            "Medium Priority": [],
            "To Interview": [],
            "Rejected": []
        },
        "compare_list": [],
        "candidate_tags": {},
        "pipeline_stages": {
            "Applied": [],
            "Screening": [],
            "Technical Interview": [],
            "Onsite Interview": [],
            "Offer": [],
            "Hired": [],
            "Rejected": []
        },
        "funnel_metrics": {
            "total": 0,
            "filtered": 0,
            "retrieved": 0,
            "scored": 0,
            "reasoned": 0
        },
        "search_profiles": {
            "Senior ML Search": {
                "min_yoe": 5.0,
                "max_yoe": 15.0,
                "open_only": False,
                "favorite": False,
                "pinned": False,
                "archived": False,
                "shared": False,
                "created_at": str(pd.Timestamp.now())
            },
            "Open to Work Search": {
                "open_only": True,
                "notice": 30,
                "response": 60,
                "edu_tiers": ["Tier 1 (Elite)"],
                "locations": [],
                "work_modes": [],
                "favorite": False,
                "pinned": False,
                "archived": False,
                "shared": False,
                "created_at": str(pd.Timestamp.now())
            }
        },
        "filters_applied": False,
        "rankings_generated": False,
        "auto_apply_jd_filters": False,
        "upload_diagnostics": {
            "status": "empty",
            "format": "unknown",
            "valid_candidates": 0,
            "invalid_candidates": 0,
            "total_candidates": 0,
            "load_time": 0.0,
            "errors": [],
            "warnings": []
        },
        "data_quality_report": {},
        "regression_guard_report": {},
        "show_upload": True,
        "filter_skills": [],
        "filter_industries": [],
        "filter_locations": [],
        "filter_work_modes": [],
        "filter_edu_tiers": [],
        "filter_min_yoe": 0.0,
        "filter_max_yoe": 25.0,
        "filter_open_only": False,
        "filter_notice": 90,
        "filter_response": 0,
        "filter_role": "",
        "filter_github": 0,
        "sort_mode": "Rank Ascending",
        "active_filters": [],
        "profile_panel_open": True,
        "dataset_overview_search": "",
        "dataset_stats": None,
        "first_cand_raw": None,
        "selected_candidate_id": None,
        "selected_candidate_index": None,
        "explorer_page": 1,
        "copilot_messages": [],
        "show_copilot": False,
        "talent_graph": None,
        "hiring_risk_scores": None,
        "rediscovered_candidates": None,
        "viz_skills_loaded": False,
        "viz_location_loaded": False,
        "viz_experience_loaded": False,
        "viz_recruiting_loaded": False,
        "viz_advanced_loaded": False,
        "show_debug_panel": False
    }
    return defaults

def init_session_state():
    defaults = init_session_state_cached()
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = copy.deepcopy(val)
    ensure_session_state_integrity()


def ensure_session_state_integrity():
    """Repair older sessions and keep frequently used state keys safe."""
    metric_defaults = {
        "render_time": 0.0,
        "search_time": 0.0,
        "filter_time": 0.0,
        "ranking_time": 0.0,
        "copilot_time": 0.0,
        "upload_time": 0.0,
        "button_execution_time": 0.0,
        "page_load_time": 0.0,
        "memory": "N/A",
        "memory_usage_mb": 0.0,
    }
    diagnostics = st.session_state.get("diagnostics_metrics")
    if not isinstance(diagnostics, dict):
        st.session_state.diagnostics_metrics = metric_defaults.copy()
    else:
        for key, default in metric_defaults.items():
            diagnostics.setdefault(key, default)

    if not isinstance(st.session_state.get("shortlist"), set):
        st.session_state.shortlist = set(st.session_state.get("shortlist") or [])

    if not isinstance(st.session_state.get("shortlists"), dict):
        st.session_state.shortlists = {
            "High Priority": [],
            "Medium Priority": [],
            "To Interview": [],
            "Rejected": [],
        }

    # Normalize saved search profile defaults and remove invalid profile entries.
    normalize_search_profiles(st.session_state.get("search_profiles", {}))

    for key, default in {
        "candidate_tags": {},
        "compare_list": [],
        "copilot_messages": [],
        "pipeline_stages": {
            "Applied": [],
            "Screening": [],
            "Technical Interview": [],
            "Onsite Interview": [],
            "Offer": [],
            "Hired": [],
            "Rejected": [],
        },
        "data_quality_report": {},
        "regression_guard_report": {},
    }.items():
        if not isinstance(st.session_state.get(key), type(default)):
            st.session_state[key] = copy.deepcopy(default)

    lightweight = st.session_state.get("lightweight_index")
    if lightweight and st.session_state.get("candidates") is None:
        st.session_state.candidates = lightweight
    if lightweight and not st.session_state.get("candidates_count"):
        st.session_state.candidates_count = len(lightweight)


def _normalize_chip_key(label: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in str(label)).strip("_").lower()


def build_active_filter_chips() -> List[dict]:
    active = []
    skills = st.session_state.get("filter_skills") or []
    for skill in skills:
        active.append({"label": str(skill), "type": "skill", "value": skill})

    industries = st.session_state.get("filter_industries") or []
    for industry in industries:
        active.append({"label": str(industry), "type": "industry", "value": industry})

    locations = st.session_state.get("filter_locations") or []
    for location in locations:
        active.append({"label": str(location), "type": "location", "value": location})

    role = str(st.session_state.get("filter_role", "") or "").strip()
    if role:
        active.append({"label": f"Role: {role}", "type": "role", "value": role})

    min_yoe = float(st.session_state.get("filter_min_yoe", 0.0) or 0.0)
    max_yoe = float(st.session_state.get("filter_max_yoe", 25.0) or 25.0)
    if min_yoe > 0 or max_yoe < 25:
        if max_yoe < 25:
            active.append({"label": f"{min_yoe:.0f}-{max_yoe:.0f} Years", "type": "experience", "value": (min_yoe, max_yoe)})
        else:
            active.append({"label": f"{min_yoe:.0f}+ Years", "type": "experience", "value": (min_yoe, max_yoe)})

    if st.session_state.get("filter_open_only", False):
        active.append({"label": "Open To Work", "type": "open_only", "value": True})

    notice = int(st.session_state.get("filter_notice", 90) or 90)
    if notice < 90:
        active.append({"label": f"Notice ≤ {notice} Days", "type": "notice", "value": notice})

    response = int(st.session_state.get("filter_response", 0) or 0)
    if response > 0:
        active.append({"label": f"Response ≥ {response}%", "type": "response", "value": response})

    edu_tiers = st.session_state.get("filter_edu_tiers") or []
    for tier in edu_tiers:
        active.append({"label": str(tier), "type": "education", "value": tier})

    st.session_state.active_filters = active
    return active


def get_search_profiles() -> dict:
    """Return a safe search profile dictionary from session state."""
    profiles = st.session_state.get("search_profiles")
    if not isinstance(profiles, dict):
        profiles = {}
        st.session_state.search_profiles = profiles
    normalize_search_profiles(profiles)
    return profiles


def get_search_profile(name: str) -> dict:
    """Return a saved search profile safely by name."""
    profile = get_search_profiles().get(name)
    return profile if isinstance(profile, dict) else {}


def normalize_search_profiles(profiles: dict) -> dict:
    """Normalize saved search profiles and remove invalid entries."""
    if not isinstance(profiles, dict):
        profiles = {}
        st.session_state.search_profiles = profiles

    for name, profile in list(profiles.items()):
        if not isinstance(profile, dict):
            profiles.pop(name, None)
            continue
        profile.setdefault("min_yoe", 0.0)
        profile.setdefault("max_yoe", 25.0)
        profile.setdefault("notice", 90)
        profile.setdefault("response", 0)
        profile.setdefault("open_only", False)
        profile.setdefault("edu_tiers", [])
        profile.setdefault("locations", [])
        profile.setdefault("work_modes", [])
        profile.setdefault("skills", [])
        profile.setdefault("industries", [])
        profile.setdefault("role", "")
        profile.setdefault("favorite", False)
        profile.setdefault("pinned", False)
        profile.setdefault("archived", False)
        profile.setdefault("shared", False)
        profile.setdefault("created_at", "")
    return profiles


def get_memory_usage_mb() -> float:
    try:
        return psutil.Process(os.getpid()).memory_info().rss / 1024 / 1024
    except Exception:
        return 0.0


def log_timing(metric_name: str, duration_ms: float, **extra: Any) -> None:
    """Log standard diagnostics and flag operations slower than 3 seconds."""
    memory_mb = get_memory_usage_mb()
    st.session_state.diagnostics_metrics["memory_usage_mb"] = memory_mb
    detail = " ".join(f"{key}={value}" for key, value in extra.items())
    logger.info("%s: %.2fms MEMORY_USAGE_MB: %.2f %s", metric_name, duration_ms, memory_mb, detail)
    if duration_ms > 3000:
        logger.warning("BOTTLENECK: %s took %.2fms (>3000ms) MEMORY_USAGE_MB: %.2f %s", metric_name, duration_ms, memory_mb, detail)


def candidate_data_loaded() -> bool:
    return bool(st.session_state.get("lightweight_index")) or bool(st.session_state.get("candidates"))


def get_all_uploaded_candidates() -> List[Dict[str, Any]]:
    """Return the full uploaded candidate dataset for explorer and baseline reporting."""
    if st.session_state.get("lightweight_index") is not None:
        return st.session_state.get("lightweight_index", [])
    if st.session_state.get("candidates") is not None:
        return st.session_state.get("candidates", [])
    return []


def safe_candidate(candidate: Any, candidate_id: Optional[str] = None) -> Dict[str, Any]:
    """Normalize candidate data and guard against malformed or missing payloads."""
    if not isinstance(candidate, dict):
        return normalize_candidate({"candidate_id": candidate_id or "unknown"}, candidate_id)
    cid = candidate.get("candidate_id") or candidate.get("id") or candidate_id
    return normalize_candidate(candidate, cid)


def validate_candidate_list(candidates: List[Any]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Validate and normalize a list of candidates while producing quality metrics."""
    total = 0
    invalid_records = 0
    missing_id = 0
    missing_title = 0
    missing_skills = 0
    missing_experience = 0
    missing_location = 0
    missing_offset = 0
    normalized_candidates: List[Dict[str, Any]] = []

    for idx, candidate in enumerate(candidates or []):
        total += 1
        if not isinstance(candidate, dict):
            invalid_records += 1
            normalized = safe_candidate({}, f"unknown_{idx}")
        else:
            normalized = safe_candidate(candidate, candidate.get("candidate_id") or candidate.get("id") or f"unknown_{idx}")

        if not normalized.get("candidate_id"):
            missing_id += 1
        if safe_get_current_role(normalized) == "Unknown Role":
            missing_title += 1
        if not normalized.get("normalized_skills") and not normalized.get("skills"):
            missing_skills += 1
        if not isinstance(normalized.get("years_of_experience"), (int, float)) or normalized.get("years_of_experience", 0) == 0:
            missing_experience += 1
        if not normalized.get("location") or str(normalized.get("location")).strip() == "":
            missing_location += 1
        if "file_offset" not in normalized or normalized.get("file_offset") is None:
            missing_offset += 1

        normalized_candidates.append(normalized)

    problem_rate = 0.0
    if total > 0:
        problem_rate = round(
            100.0 * (invalid_records + missing_id + missing_title + missing_skills + missing_experience + missing_location + missing_offset) / (total * 7),
            2
        )

    report = {
        "total_candidates": total,
        "invalid_records": invalid_records,
        "missing_candidate_id": missing_id,
        "missing_title_or_role": missing_title,
        "missing_skill_profile": missing_skills,
        "missing_experience_data": missing_experience,
        "missing_location_data": missing_location,
        "missing_file_offset": missing_offset,
        "problem_rate_percent": problem_rate,
        "normalized_candidates": len(normalized_candidates),
    }
    return normalized_candidates, report


def build_regression_guard_report(candidates: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Generate regression detection diagnostics from a normalized candidate list."""
    report = {
        "total_candidates": len(candidates or []),
        "invalid_records": 0,
        "missing_id": 0,
        "missing_role": 0,
        "missing_scores": 0,
        "missing_ranks": 0,
        "failed_filter_safe_fields": 0,
        "recommendation": "All candidate records are within expected schema bounds.",
    }

    for candidate in candidates or []:
        if not isinstance(candidate, dict):
            report["invalid_records"] += 1
            continue
        if not candidate.get("candidate_id"):
            report["missing_id"] += 1
        if safe_get_current_role(candidate) == "Unknown Role":
            report["missing_role"] += 1
        if candidate.get("final_score") is None:
            report["missing_scores"] += 1
        if candidate.get("rank") is None:
            report["missing_ranks"] += 1
        if not candidate.get("skills") and not candidate.get("normalized_skills"):
            report["failed_filter_safe_fields"] += 1

    if report["invalid_records"] or report["missing_id"] or report["missing_role"] or report["missing_scores"] or report["missing_ranks"]:
        report["recommendation"] = "Review any field mismatches in the data quality report and ensure candidate payloads are normalized before ranking."

    return report


def is_candidate_qualified(candidate: Dict[str, Any]) -> bool:
    """Qualified candidates are those with AI score at or above the qualification threshold."""
    score = candidate.get("final_score")
    return isinstance(score, (int, float)) and score >= 70


def is_candidate_rejected(candidate: Dict[str, Any]) -> bool:
    """Rejected candidates are those with an AI score below the qualification threshold."""
    score = candidate.get("final_score")
    return isinstance(score, (int, float)) and score < 70


def is_valid_ranked_candidate(candidate: Dict[str, Any]) -> bool:
    """Return True for ranked candidates with a valid score and rank."""
    if not isinstance(candidate, dict):
        return False
    rank = candidate.get("rank")
    score = candidate.get("final_score")
    if rank in (None, "", "-", float("inf")):
        return False
    if not isinstance(score, (int, float)):
        return False
    return True


def infer_rejection_reason(candidate: Dict[str, Any]) -> str:
    """Infer a human-readable rejection reason for rejected candidates."""
    if not isinstance(candidate, dict):
        return "No candidate data"
    score = candidate.get("final_score")
    if score is None or not isinstance(score, (int, float)):
        return "Missing AI score"
    if score <= 0:
        return "No ranking score generated"
    if candidate.get("skill_score", 0) < 50:
        return "Insufficient skills"
    if candidate.get("experience_score", 0) < 50:
        return "Experience below requirement"
    if candidate.get("semantic_score", 0) < 50:
        return "Low semantic match"
    if candidate.get("location_score", candidate.get("location_match", 0)) < 50:
        return "Location mismatch"
    return "Below AI qualification threshold"


def get_rank_sort_value(candidate: Dict[str, Any]) -> tuple:
    """
    Extract rank value for sorting. Unranked candidates sort to the end.
    Returns a tuple (is_unranked, rank_value) for proper sorting.
    """
    rank = candidate.get("rank")
    
    # Unranked candidates
    if rank in [None, "-", ""]:
        return (1, float("inf"))
    
    # Try to parse numeric rank value
    try:
        rank_num = int(str(rank).replace("#", "").strip())
        return (0, rank_num)
    except (ValueError, AttributeError):
        return (1, float("inf"))


def build_analysis_score_lookup() -> Dict[str, Dict[str, Any]]:
    """Return a lookup of scored analysis results keyed by candidate_id."""
    analysis_results = st.session_state.get("analysis_results") or []
    lookup: Dict[str, Dict[str, Any]] = {}
    for candidate in analysis_results:
        cid = candidate.get("candidate_id")
        if cid is not None:
            lookup[str(cid)] = candidate
    return lookup


def enrich_candidates_with_scores(source_list: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Attach score metadata from analysis results to uploaded candidates."""
    score_lookup = build_analysis_score_lookup()
    enriched = []
    for candidate in source_list:
        if not isinstance(candidate, dict):
            enriched.append(candidate)
            continue
        cid = candidate.get("candidate_id")
        if cid is not None and str(cid) in score_lookup:
            scored_candidate = score_lookup[str(cid)]
            enriched_candidate = dict(candidate)
            enriched_candidate.update({
                k: scored_candidate[k]
                for k in [
                    "final_score",
                    "rank",
                    "overall_recommendation",
                    "confidence_score",
                    "reasoning",
                    "strengths",
                    "potential_risks",
                    "skill_gaps",
                    "score_breakdown",
                    "experience_details",
                    "behavior_details",
                    "skill_details",
                ]
                if k in scored_candidate
            })
            enriched.append(enriched_candidate)
        else:
            enriched.append(candidate)
    return enriched


def get_candidate_source_list() -> List[Dict[str, Any]]:
    raw_candidates = get_all_uploaded_candidates()
    if raw_candidates:
        enriched = enrich_candidates_with_scores(raw_candidates)
        validated_candidates, report = validate_candidate_list(enriched)
        st.session_state.data_quality_report = report
        st.session_state.regression_guard_report = build_regression_guard_report(validated_candidates)
        logger.info(
            "SOURCE_LIST: using raw candidate source, length=%d, problems=%.2f%%",
            len(validated_candidates),
            report["problem_rate_percent"],
        )
        return validated_candidates

    if st.session_state.get("ranked_candidates"):
        validated_candidates, report = validate_candidate_list(st.session_state.get("ranked_candidates", []))
        st.session_state.data_quality_report = report
        st.session_state.regression_guard_report = build_regression_guard_report(validated_candidates)
        logger.info(
            "SOURCE_LIST: using ranked_candidates as source list, length=%d, problems=%.2f%%",
            len(validated_candidates),
            report["problem_rate_percent"],
        )
        return validated_candidates

    if st.session_state.get("analysis_results"):
        validated_candidates, report = validate_candidate_list(st.session_state.get("analysis_results", []))
        st.session_state.data_quality_report = report
        st.session_state.regression_guard_report = build_regression_guard_report(validated_candidates)
        logger.info(
            "SOURCE_LIST: using analysis_results as source list, length=%d, problems=%.2f%%",
            len(validated_candidates),
            report["problem_rate_percent"],
        )
        return validated_candidates

    logger.info(
        "SOURCE_LIST: no candidate source available, returning empty list",
    )
    return []


def is_ranking_active() -> bool:
    ranked_df = st.session_state.get("ranked_df")
    ranked_candidates = st.session_state.get("ranked_candidates")
    return ranked_df is not None or bool(ranked_candidates)


def run_analysis_cached(
    jd_text: str,
    candidates: Any,
    candidates_file_source: Any,
    vector_search_limit: int,
    retrieval_limit: int,
    fast_mode: bool,
    progress_callback=None
):
    """Run analysis on demand without caching large uploaded payloads."""
    ranker = Ranker(progress_callback=progress_callback)
    ranked_df = ranker.rank(
        jd_text,
        candidates,
        candidates_file_source,
        vector_search_limit=vector_search_limit,
        retrieval_limit=retrieval_limit,
        fast_mode=fast_mode
    )
    return (
        ranked_df,
        ranker.job_intelligence,
        ranker.diagnostics,
        ranker.funnel_metrics,
        getattr(ranker, "stage_timings", {}),
    )

def run_analysis(filtered_candidates_subset: List[Dict[str, Any]], progress_bar_placeholder=None, progress_text_placeholder=None):

    st.session_state.analysis_complete = False
    st.session_state.analysis_failed = False
    st.session_state.ranked_df = None
    st.session_state.analysis_results = None
    st.session_state.ranked_candidates = None
    st.session_state.job_intel = None
    st.session_state.analysis_running = True
    st.session_state.analysis_run_id = uuid.uuid4().hex
    st.session_state.analysis_attempts = st.session_state.get("analysis_attempts", 0) + 1
    st.session_state.last_analysis_triggered_at = pytime.time()
    st.session_state.last_analysis_error = None

    status = AnalysisStatus()
    st.session_state.analysis_status = status

    logger.info("ANALYSIS_STARTED")
    logger.info("candidate_count=%d", len(filtered_candidates_subset))

    st.session_state.analysis_debug = {
        "last_triggered_candidates": len(filtered_candidates_subset),
        "jd_loaded": bool(st.session_state.jd_text),
        "candidates_count": st.session_state.get("candidates_count", 0),
        "analysis_run_id": st.session_state.analysis_run_id,
        "analysis_attempts": st.session_state.analysis_attempts,
    }

    fast_mode_enabled = st.session_state.get("enterprise_mode_enabled", False)
    if st.session_state.get("candidates_count", 0) > 10000:
        fast_mode_enabled = True
        st.session_state.enterprise_mode_enabled = True
        logger.info("FAST_MODE_AUTO_ENABLED: dataset_size=%d > 10000", st.session_state.get("candidates_count", 0))

    # Define progress callback
    def progress_cb(message: str, value: float):
        status.message = message
        status.progress = value
        if progress_bar_placeholder is not None:
            progress_bar_placeholder.progress(min(max(value, 0.0), 1.0))
        if progress_text_placeholder is not None:
            progress_text_placeholder.write(f"⏳ {message} ({value*100:.0f}%)")

    # Run analysis worker synchronously!
    try:
        t0 = pytime.time()
        logger.info("DEBUG: run_analysis_worker starting with %d candidates", len(filtered_candidates_subset))
        
        # Call ranker synchronously
        ranker = Ranker(progress_callback=progress_cb)
        ranked_df = ranker.rank(
            st.session_state.jd_text,
            filtered_candidates_subset,
            st.session_state.get("candidates_file_bytes"),
            vector_search_limit=st.session_state.vector_search_limit,
            retrieval_limit=st.session_state.retrieval_limit,
            fast_mode=fast_mode_enabled
        )

        logger.info("DEBUG: run_analysis_cached completed, ranked_df type=%s", type(ranked_df))
        status.result = ranked_df
        status.job_intel = ranker.job_intelligence
        status.diagnostics = ranker.diagnostics or {}
        status.funnel_metrics = ranker.funnel_metrics or {}
        status.stage_timings = getattr(ranker, "stage_timings", {})
        
        duration_ms = (pytime.time() - t0) * 1000
        logger.info("RANKING_TIME_MS: %.2f MEMORY_USAGE_MB: %.2f", duration_ms, get_memory_usage_mb())
        status.complete = True
        
        # Process results
        if status.result is not None:
            logger.info("SESSION_WRITE_STARTED")
            stage_start = pytime.time()
            st.session_state.ranked_df = status.result
            ranked_records = status.result.to_dict(orient="records")
            st.session_state.ranked_candidates = ranked_records
            st.session_state.analysis_results = ranked_records
            st.session_state.job_intel = status.job_intel
            st.session_state.diagnostics_metrics.update(status.diagnostics or {})
            if status.funnel_metrics:
                st.session_state.funnel_metrics = status.funnel_metrics
            st.session_state.analysis_stage_timings = status.stage_timings or {}
            
            # Verify ranked_candidates contains correct fields and log success
            if ranked_records:
                first_rec = ranked_records[0]
                has_required_keys = all(k in first_rec for k in ["rank", "final_score", "skill_score", "semantic_score"])
                if has_required_keys:
                    logger.info("SESSION_WRITE_SUCCESS")
                    logger.info(f"RANKED_COUNT={len(ranked_records)}")
                else:
                    logger.warning("SESSION_WRITE_WARNING: missing keys in generated records")
            
            logger.info(f"STAGE_COMPLETE: SESSION_WRITE {pytime.time() - stage_start:.2f}s")
            
        else:
            raise ValueError("Analysis worker returned no results")

    except Exception as e:
        status.error_msg = traceback.format_exc()
        status.failed = True
        logger.error("DEBUG: analysis_worker failed with exception")
        raise e


# Helper to get current memory usage
def get_current_memory_usage() -> str:
    try:
        import psutil
        process = psutil.Process(os.getpid())
        return f"{process.memory_info().rss / (1024 * 1024):.1f} MB"
    except Exception:
        return "N/A"



def render_data_mapping_diagnostics(raw_candidate: Dict[str, Any], mapped_candidate: Dict[str, Any]):
    st.subheader("📋 Data Mapping Diagnostics")
    st.markdown("Verify the integration mapping between raw JSON fields and the flattened schema used by the UI.")
    
    profile_data = raw_candidate.get("profile", {}) if isinstance(raw_candidate.get("profile"), dict) else {}
    
    # Define mapping pairs
    mappings = [
        {"raw": "candidate_id", "mapped_name": "candidate_id", "raw_val": raw_candidate.get("candidate_id") or raw_candidate.get("id"), "mapped_val": mapped_candidate.get("candidate_id")},
        {"raw": "profile.current_title", "mapped_name": "current_role", "raw_val": safe_get_current_role(raw_candidate), "mapped_val": safe_get_current_role(mapped_candidate)},
        {"raw": "profile.years_of_experience", "mapped_name": "years_of_experience", "raw_val": profile_data.get("years_of_experience") or raw_candidate.get("years_of_experience"), "mapped_val": mapped_candidate.get("years_of_experience")},
        {"raw": "profile.location", "mapped_name": "location", "raw_val": profile_data.get("location") or raw_candidate.get("location"), "mapped_val": mapped_candidate.get("location")},
        {"raw": "profile.country", "mapped_name": "country", "raw_val": profile_data.get("country") or raw_candidate.get("country"), "mapped_val": mapped_candidate.get("country")},
        {"raw": "profile.headline", "mapped_name": "headline", "raw_val": profile_data.get("headline") or raw_candidate.get("profile_headline") or raw_candidate.get("headline"), "mapped_val": mapped_candidate.get("headline") or mapped_candidate.get("profile_headline")},
        {"raw": "profile.summary", "mapped_name": "summary", "raw_val": profile_data.get("summary") or raw_candidate.get("summary"), "mapped_val": mapped_candidate.get("summary")}
    ]
    
    rows = []
    for m in mappings:
        raw_exist = m["raw_val"] is not None
        mapped_exist = m["mapped_val"] is not None and str(m["mapped_val"]).strip() != "" and str(m["mapped_val"]).strip().lower() != "none"
        
        if raw_exist and not mapped_exist:
            status = "❌ Failed"
        elif not raw_exist:
            status = "⚠️ Missing in Raw"
        else:
            status = "✅ Success"
            
        rows.append({
            "Raw Field": m["raw"],
            "Mapped Field": m["mapped_name"],
            "Status": status
        })
        
    st.table(pd.DataFrame(rows))


def get_filtered_candidates(
    source_list: List[Dict[str, Any]],
    min_yoe: float,
    max_yoe: float,
    locations: List[str],
    work_modes: List[str],
    open_only: bool,
    notice_max: int,
    response_min: int,
    edu_tiers: List[str],
    global_search: str,
    skills_list: Optional[List[str]] = None,
    industry_filter: Optional[List[str]] = None,
    role_query: str = "",
    github_min: float = 0.0
) -> List[Dict[str, Any]]:
    """Fast Python-based in-memory list filtering for sub-millisecond execution."""
    filtered = []
    
    loc_set = {loc.lower() for loc in (locations or [])}
    mode_set = {mode.lower() for mode in (work_modes or [])}
    edu_set = {tier.lower() for tier in edu_tiers}
    ind_set = {ind.lower() for ind in (industry_filter or [])}
    skills_set_filter = {s.lower().strip() for s in (skills_list or []) if s.strip()}
    
    q = global_search.strip().lower()
    rq = role_query.strip().lower()
    
    for c in source_list:
        # 1. Experience filter
        yoe = c.get("years_of_experience")
        if yoe is not None:
            if yoe < min_yoe or yoe > max_yoe:
                continue
        else:
            if min_yoe > 0:
                continue
                
        # 2. Location filter
        c_loc = str(c.get("location", "")).lower()
        if loc_set:
            if not any(loc in c_loc for loc in loc_set):
                continue
                
        # 3. Work Mode filter
        if mode_set:
            is_match = False
            for mode in mode_set:
                if mode in c_loc:
                    is_match = True
                elif mode == "onsite" and not ("remote" in c_loc or "hybrid" in c_loc):
                    is_match = True
            if not is_match:
                continue
                
        # 4. Open to work flag
        is_open = False
        if "open_to_work" in c:
            is_open = bool(c["open_to_work"])
        elif "redrob_signals" in c and isinstance(c["redrob_signals"], dict):
            is_open = bool(c["redrob_signals"].get("open_to_work_flag", False))
        elif "behavior_details" in c and isinstance(c["behavior_details"], dict):
            is_open = bool(c["behavior_details"].get("open_to_work", False))
            
        if open_only and not is_open:
            continue
            
        # 5. Notice Period filter
        notice = 90
        if "notice_period_days" in c:
            notice = c["notice_period_days"]
        elif "redrob_signals" in c and isinstance(c["redrob_signals"], dict):
            notice = c["redrob_signals"].get("notice_period_days", 90)
        elif "behavior_details" in c and isinstance(c["behavior_details"], dict):
            notice = c["behavior_details"].get("notice_period_days", 90)
            
        if notice_max < 90 and notice > notice_max:
            continue
            
        # 6. Response Rate filter
        response_rate = 0.0
        if "recruiter_response_rate" in c:
            response_rate = float(c["recruiter_response_rate"])
        elif "redrob_signals" in c and isinstance(c["redrob_signals"], dict):
            response_rate = float(c["redrob_signals"].get("recruiter_response_rate", 0.0))
        elif "behavior_details" in c and isinstance(c["behavior_details"], dict):
            response_rate = float(c["behavior_details"].get("recruiter_response_rate", 0.0))
            
        if response_min > 0 and (response_rate * 100.0) < response_min:
            continue
            
        # 7. Education Tier filter
        edu_tier = str(c.get("education_tier", "General")).lower()
        if edu_set:
            if not any(tier in edu_tier for tier in edu_set):
                continue
                
        # 8. GitHub Activity filter
        github_activity = 0.0
        if "github_activity_score" in c:
            github_activity = float(c["github_activity_score"])
        elif "redrob_signals" in c and isinstance(c["redrob_signals"], dict):
            github_activity = float(c["redrob_signals"].get("github_activity_score", 0.0))
            
        if github_min > 0 and github_activity < github_min:
            continue
            
        # 9. Industry filter
        c_ind = str(c.get("industry", "Technology")).lower()
        if ind_set:
            if c_ind not in ind_set and not any(ind in c_ind for ind in ind_set):
                continue
                
        c_title = str(safe_get_current_role(c)).lower()
        if rq and rq not in c_title:
            continue
            
        # 11. Skills filter (AND logic)
        skills = c.get("skills", c.get("normalized_skills", []))
        if skills_set_filter:
            candidate_skills_set = set()
            if isinstance(skills, list):
                for sk in skills:
                    if isinstance(sk, dict):
                        sk_name = str(sk.get("name", "")).lower().strip()
                    else:
                        sk_name = str(sk).lower().strip()
                    if sk_name:
                        candidate_skills_set.add(sk_name)
            if not skills_set_filter.issubset(candidate_skills_set):
                continue
                
        # 12. Global Recruiter Search
        if q:
            cid = str(c.get("candidate_id", "")).lower()
            role = str(safe_get_current_role(c)).lower()
            industry = str(c.get("industry", "")).lower()
            
            if q not in cid and q not in role and q not in c_loc and q not in industry and q not in edu_tier:
                skills_match = False
                if isinstance(skills, list):
                    for sk in skills:
                        if isinstance(sk, dict):
                            sk_name = str(sk.get("name", "")).lower()
                        else:
                            sk_name = str(sk).lower()
                        if q in sk_name:
                            skills_match = True
                            break
                if not skills_match:
                    continue
                    
        filtered.append(c)
        
    return filtered


def _candidate_indices_for_query(metadata_index: Any, query: str) -> Optional[set]:
    """Return candidate indices matching a simple recruiter search query."""
    q = (query or "").strip().lower()
    if not q or metadata_index is None:
        return None

    t_start = pytime.time()
    matches = set()

    for idx, cid in enumerate(getattr(metadata_index, "candidate_ids", [])):
        if q in str(cid).lower():
            matches.add(idx)

    for index_name in ("role_index", "skill_index", "location_index", "company_index", "industry_index"):
        index_map = getattr(metadata_index, index_name, {}) or {}
        for value, indices in index_map.items():
            if q in str(value).lower():
                matches.update(indices)

    elapsed_ms = (pytime.time() - t_start) * 1000
    st.session_state.diagnostics_metrics["search_time"] = elapsed_ms / 1000
    log_timing("SEARCH_TIME_MS", elapsed_ms, query=q, matches=len(matches))
    return matches


def _candidate_indices_for_skills(metadata_index: Any, skills_filter: List[str]) -> Optional[set]:
    """Return candidate indices matching all selected skill filters."""
    skills_filter = [str(skill).strip().lower() for skill in (skills_filter or []) if str(skill).strip()]
    if not skills_filter or metadata_index is None:
        return None

    skill_index = getattr(metadata_index, "skill_index", {}) or {}
    matched: Optional[set] = None
    for skill in skills_filter:
        skill_matches = set()
        for indexed_skill, indices in skill_index.items():
            if skill in str(indexed_skill).lower():
                skill_matches.update(indices)
        matched = skill_matches if matched is None else matched.intersection(skill_matches)

    return matched or set()


def ensure_filter_engine():
    """Build DataFrame/filter engine lazily, only when a recruiter applies filters."""
    if st.session_state.get("filter_engine") is not None and st.session_state.get("metadata_df") is not None:
        return st.session_state.filter_engine

    metadata_index = st.session_state.get("metadata_index")
    if metadata_index is None:
        return None

    t_start = pytime.time()
    metadata_df = metadata_index.to_dataframe()
    from src.filter_engine import FilterEngine
    st.session_state.metadata_df = metadata_df
    st.session_state.filter_engine = FilterEngine(metadata_df)
    log_timing("FILTER_ENGINE_BUILD_TIME_MS", (pytime.time() - t_start) * 1000, rows=len(metadata_df))
    return st.session_state.filter_engine


def prepare_candidate_lists(
    global_search: str,
    min_yoe: float,
    max_yoe: float,
    locations: List[str],
    work_modes: List[str],
    open_only: bool,
    notice_max: int,
    response_min: int,
    edu_tiers: List[str],
    skills_list: List[str],
    industry_filter: List[str],
    role_query: str
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Prepare source and filtered candidates before any page renders."""
    source_list = get_candidate_source_list()
    if st.session_state.get("ranked_candidates") is not None:
        source_name = "ranked_candidates"
    elif st.session_state.get("analysis_results") is not None:
        source_name = "analysis_results"
    elif st.session_state.get("lightweight_index") is not None:
        source_name = "lightweight_index"
    else:
        source_name = "candidates"

    logger.info(
        "PREPARE_CANDIDATE_LISTS: source=%s, source_list_length=%d",
        source_name,
        len(source_list),
    )

    if not source_list:
        st.session_state.diagnostics_metrics["search_time"] = 0.0
        st.session_state.diagnostics_metrics["filter_time"] = 0.0
        return [], []

    query = (global_search or "").strip().lower()
    filters_active = any([
        min_yoe > 0,
        max_yoe < 25,
        bool(locations),
        bool(work_modes),
        open_only,
        notice_max < 90,
        response_min > 0,
        bool(edu_tiers),
        bool(skills_list),
        bool(industry_filter),
        bool((role_query or "").strip()),
        bool(st.session_state.get("auto_apply_jd_filters", False) and st.session_state.get("job_intel")),
    ])

    if not query and not filters_active:
        st.session_state.diagnostics_metrics["search_time"] = 0.0
        st.session_state.diagnostics_metrics["filter_time"] = 0.0
        return source_list, source_list

    t_filter_start = pytime.time()
    metadata_index = st.session_state.get("metadata_index")
    candidate_indices: Optional[set] = None

    if metadata_index is not None:
        query_indices = _candidate_indices_for_query(metadata_index, query)
        if query_indices is not None:
            candidate_indices = query_indices

        skill_indices = _candidate_indices_for_skills(metadata_index, skills_list)
        if skill_indices is not None:
            candidate_indices = skill_indices if candidate_indices is None else candidate_indices.intersection(skill_indices)

        structured_filters_active = any([
            min_yoe > 0,
            max_yoe < 25,
            bool(locations),
            open_only,
            notice_max < 90,
            response_min > 0,
            bool(edu_tiers),
            bool(industry_filter),
            bool((role_query or "").strip()),
        ])

        if structured_filters_active:
            filter_engine = ensure_filter_engine()
            if filter_engine is not None:
                response_threshold = response_min / 100.0 if response_min > 1 else response_min
                filtered_df, filter_stats = filter_engine.filter(
                    min_yoe=min_yoe,
                    max_yoe=max_yoe,
                    locations=locations,
                    open_only=open_only,
                    notice_max=notice_max,
                    response_min=response_threshold,
                    edu_tiers=edu_tiers,
                    industry_filter=industry_filter,
                    role_query=role_query,
                )
                df_indices = set(filtered_df.index.tolist())
                candidate_indices = df_indices if candidate_indices is None else candidate_indices.intersection(df_indices)
                st.session_state.diagnostics_metrics["filter_time"] = filter_stats.get("filter_time_ms", 0.0) / 1000

        if candidate_indices is None:
            filtered = source_list
        else:
            filtered = [source_list[i] for i in sorted(candidate_indices) if 0 <= i < len(source_list)]

        if work_modes:
            filtered = get_filtered_candidates(
                filtered,
                min_yoe=0.0,
                max_yoe=25.0,
                locations=[],
                work_modes=work_modes,
                open_only=False,
                notice_max=90,
                response_min=0,
                edu_tiers=[],
                global_search="",
                skills_list=[],
                industry_filter=[],
                role_query="",
            )
    else:
        filtered = get_filtered_candidates(
            source_list,
            min_yoe=min_yoe,
            max_yoe=max_yoe,
            locations=locations,
            work_modes=work_modes,
            open_only=open_only,
            notice_max=notice_max,
            response_min=response_min,
            edu_tiers=edu_tiers,
            global_search=query,
            skills_list=skills_list,
            industry_filter=industry_filter,
            role_query=role_query,
        )

    if st.session_state.get("auto_apply_jd_filters", False) and st.session_state.get("job_intel"):
        from src.ranker import pre_filter_lightweight_candidates
        filtered, _ = pre_filter_lightweight_candidates(filtered, st.session_state.job_intel)

    elapsed_ms = (pytime.time() - t_filter_start) * 1000
    st.session_state.diagnostics_metrics["filter_time"] = elapsed_ms / 1000
    log_timing("FILTER_TIME_MS", elapsed_ms, source=len(source_list), filtered=len(filtered))
    return source_list, filtered


# Funnel chart is imported from dashboard_utils


def run_analysis_sync(filtered_list):
    import re
    import time as pytime
    from src.utils import batch_cosine_similarity, normalize_score, get_candidate_company
    from src.data_loader import load_candidate_by_offset
    
    st.session_state.analysis_complete = False
    st.session_state.rankings_generated = False
    st.session_state.ranked_df = None
    st.session_state.analysis_results = None
    st.session_state.ranked_candidates = None
    
    status_bar = st.status("🧠 Running Recruiter Analysis...", expanded=True)
    with status_bar:
        # Step 1: Loading Candidates...
        st.write("Loading Candidates...")
        jd_text = st.session_state.jd_text
        job_intel = st.session_state.job_intel
        if job_intel is None:
            from src.text_builder import build_job_intelligence
            job_intel = build_job_intelligence(jd_text)
            st.session_state.job_intel = job_intel
        pytime.sleep(0.3)
        
        # Step 2: Applying Filters...
        st.write("Applying Filters...")
        total_filtered = len(filtered_list)
        pytime.sleep(0.3)
        
        # Step 3: Building Candidate Profiles...
        st.write("Building Candidate Profiles...")
        narrowed_list = list(filtered_list)
        
        # Retrieval-first narrowing logic
        if total_filtered > 5000:
            st.write(f"Narrowing {total_filtered} candidates to top 1000 using fast lexical scoring...")
            jd_req_skills = {s.lower().strip() for s in job_intel.required_skills}
            jd_pref_skills = {s.lower().strip() for s in job_intel.preferred_skills}
            jd_title_words = {w for w in re.findall(r'\w+', job_intel.seniority_level.lower() + " " + job_intel.raw_text.split('\n')[0].lower()) if len(w) > 2}
            
            for c in narrowed_list:
                skills_set = set(c.get("normalized_skills", []))
                skill_overlap = len(skills_set.intersection(jd_req_skills)) * 3.0
                skill_overlap += len(skills_set.intersection(jd_pref_skills)) * 1.5
                
                title_match = 0.0
                c_title_words = set(re.findall(r'\w+', str(safe_get_current_role(c)).lower()))
                if c_title_words.intersection(jd_title_words):
                    title_match = 5.0
                    
                c["retrieval_score"] = skill_overlap + title_match
                
            narrowed_list.sort(key=lambda x: x.get("retrieval_score", 0), reverse=True)
            narrowed_list = narrowed_list[:1000]
            st.write(f"Narrowed candidate pool to {len(narrowed_list)}.")
            
        total_candidates = st.session_state.candidates_count
        if total_candidates > 500000 and not st.session_state.get("enterprise_mode_enabled", False):
            st.session_state.enterprise_mode_enabled = True
            st.write("⚡ Auto-enabled Fast Mode for large dataset (>500k candidates).")
            
        pytime.sleep(0.3)
        
        # Step 4: Generating Embeddings...
        st.write("Generating Embeddings...")
        from src.semantic_engine import SemanticEngine, build_jd_skills_text
        from src.text_builder import build_candidate_narrative
        from src.scoring_engine import HybridScorer
        from src.reasoning_engine import ReasoningEngine
        
        sem_engine = SemanticEngine()
        scorer = HybridScorer()
        
        full_profiles = []
        for c in narrowed_list:
            if "file_offset" in c and st.session_state.get("candidates_file_bytes"):
                fc = load_candidate_by_offset(st.session_state.candidates_file_bytes, int(c["file_offset"]))
            else:
                fc = c
            full_profiles.append(fc)
            
        narratives = [build_candidate_narrative(fc) for fc in full_profiles]
        narrative_embs = sem_engine.encode(narratives, show_progress=False, use_cache=True)
        jd_emb = sem_engine.encode_single(job_intel.semantic_text)
        pytime.sleep(0.3)
        
        # Step 5: Running Semantic Analysis...
        st.write("Running Semantic Analysis...")
        similarities = batch_cosine_similarity(narrative_embs, jd_emb)
        semantic_scores = normalize_score(similarities, min_val=-0.2, max_val=1.0)
        pytime.sleep(0.3)
        
        # Step 6: Computing Skill Match...
        st.write("Computing Skill Match...")
        jd_skills_text = build_jd_skills_text(
            job_intel.required_skills,
            job_intel.preferred_skills,
            job_intel.raw_text,
        )
        skill_texts = [
            " ".join(str(s) for s in fc.get("skills", [])) + " " + narratives[i]
            for i, fc in enumerate(full_profiles)
        ]
        skill_scores = sem_engine.score_skill_semantic(jd_skills_text, skill_texts)
        pytime.sleep(0.3)
        
        # Step 7: Computing Experience Score...
        st.write("Computing Experience Score...")
        pytime.sleep(0.3)
        
        # Step 8: Computing Behavioral Score...
        st.write("Computing Behavioral Score...")
        pytime.sleep(0.3)
        
        # Step 9: Computing Confidence...
        st.write("Computing Confidence...")
        
        scored_candidates = []
        for i, fc in enumerate(full_profiles):
            sem_score = float(semantic_scores[i]) if i < len(semantic_scores) else 50.0  # type: ignore
            sem_skill = float(skill_scores[i]) if i < len(skill_scores) else None  # type: ignore
            
            hybrid = scorer.score_candidate(fc, job_intel, sem_score, sem_skill)
            confidence = ReasoningEngine()._compute_confidence(hybrid, fc)
            
            scored_candidates.append({
                "candidate_id": fc["candidate_id"],
                "profile_headline": fc.get("profile_headline", ""),
                "current_role": safe_get_current_role(fc),
                "current_title": safe_get_current_role(fc),
                "years_of_experience": fc.get("years_of_experience"),
                "location": fc.get("location", "Global / Unspecified"),
                "country": fc.get("country"),
                "semantic_score": hybrid["semantic_score"],
                "behavior_score": hybrid["behavior_score"],
                "experience_score": hybrid["experience_score"],
                "skill_score": hybrid["skill_score"],
                "confidence_score": confidence,
                "score_breakdown": hybrid,
                "experience_details": hybrid["experience_details"],
                "behavior_details": hybrid["behavior_details"],
                "skill_details": hybrid["skill_details"],
                "skills": fc.get("skills", []),
                "redrob_signals": fc.get("redrob_signals", {}),
                "file_offset": narrowed_list[i].get("file_offset"),
                "normalized_skills": narrowed_list[i].get("normalized_skills", []),
                "current_company": get_candidate_company(fc),
                "company": get_candidate_company(fc),
            })
            
        st.session_state.analysis_results = scored_candidates
        st.session_state.analysis_complete = True
        
        # Step 10: Analysis Complete
        st.write("Analysis Complete")
        status_bar.update(label="🧠 Analysis Complete!", state="complete", expanded=False)
        st.success("✅ Candidates analyzed successfully!")


def run_generate_rankings():
    import time as pytime
    from src.data_loader import load_candidate_by_offset
    
    if not st.session_state.get("analysis_complete") or not st.session_state.get("analysis_results"):
        st.error("Please run candidate analysis first.")
        return
        
    status_bar = st.status("🏆 Generating Candidate Rankings...", expanded=True)
    with status_bar:
        st.write("Recalculating final scores...")
        scored_list = [dict(c) for c in st.session_state.analysis_results]
        
        # Calculate final_score
        for c in scored_list:
            final_score = (
                0.50 * c["semantic_score"] +
                0.20 * c["experience_score"] +
                0.20 * c["behavior_score"] +
                0.10 * c["skill_score"]
            )
            c["final_score"] = round(final_score, 1)
            
        # Sort descending by final_score
        scored_list.sort(key=lambda x: x["final_score"], reverse=True)
        
        # Assign rank
        for idx, c in enumerate(scored_list):
            c["rank"] = idx + 1
            
        st.write("Generating AI reasoning and recommendations...")
        total_candidates = st.session_state.candidates_count
        fast_mode = st.session_state.get("enterprise_mode_enabled", False) or (total_candidates > 500000)
        reasoning_limit = 500000 if fast_mode else len(scored_list)
        
        from src.reasoning_engine import ReasoningEngine
        engine = ReasoningEngine()
        job_intel = st.session_state.job_intel
        
        for idx, c in enumerate(scored_list):
            rank = c["rank"]
            if idx < reasoning_limit:
                if "file_offset" in c and st.session_state.get("candidates_file_bytes"):
                    fc = load_candidate_by_offset(st.session_state.candidates_file_bytes, int(c["file_offset"]))
                else:
                    fc = c
                
                res = engine.generate(
                    fc,
                    job_intel,
                    c["score_breakdown"],
                    rank,
                    len(scored_list)
                )
                c["reasoning"] = res["reasoning"]
                c["strengths"] = res["strengths"]
                c["overall_recommendation"] = res["overall_recommendation"]
                c["confidence_score"] = res["confidence_score"]
            else:
                c["overall_recommendation"] = "Ready for evaluation. Select candidate to view detailed AI insights."
                c["reasoning"] = "Pending deep intelligence generation. Select this candidate in the details panel to generate explanations."
                c["strengths"] = []
                c["confidence_score"] = round(c["final_score"], 1)
                
        # Convert to DataFrame
        ranked_df = pd.DataFrame(scored_list)
        st.session_state.ranked_df = ranked_df
        st.session_state.ranked_candidates = scored_list
        st.session_state.rankings_generated = True
        st.write("Ranking Generation Complete")
        status_bar.update(label="🏆 Rankings Generated!", state="complete", expanded=False)
        st.success("✅ Rankings generated successfully!")


def render_resume_ranker():
    """Render the Resume Ranker feature with AI-powered insights."""
    from src.resume_parser import ResumeParser, ResumeRanker, validate_file, get_file_size_mb
    import base64
    import time as pytime
    import io
    
    st.markdown("## 🤖 AI Job Matcher")
    st.markdown("Upload resumes, match candidates to job requirements, and discover the best talent using AI.")
    
    # Initialize session state keys for Resume Ranker
    if "resume_ranker_jd" not in st.session_state:
        st.session_state.resume_ranker_jd = ""
    if "resume_ranker_jd_confirmed" not in st.session_state:
        st.session_state.resume_ranker_jd_confirmed = False
    if "resume_ranker_jd_summary" not in st.session_state:
        st.session_state.resume_ranker_jd_summary = None
    if "resume_ranker_uploaded_files" not in st.session_state:
        st.session_state.resume_ranker_uploaded_files = []
    if "resume_ranker_removed_files" not in st.session_state:
        st.session_state.resume_ranker_removed_files = set()
    if "resume_ranker_results" not in st.session_state:
        st.session_state.resume_ranker_results = None
    if "resume_ranker_processing" not in st.session_state:
        st.session_state.resume_ranker_processing = False
    if "resume_ranker_processing_time" not in st.session_state:
        st.session_state.resume_ranker_processing_time = 0.0
    if "uploader_session_counter" not in st.session_state:
        st.session_state.uploader_session_counter = 0
    if "selected_resume_candidate" not in st.session_state:
        st.session_state.selected_resume_candidate = None
    if "resume_results_page" not in st.session_state:
        st.session_state.resume_results_page = 1
    if "resume_ranker_parsed_preview" not in st.session_state:
        st.session_state.resume_ranker_parsed_preview = None
    if "resume_ranker_preview_key" not in st.session_state:
        st.session_state.resume_ranker_preview_key = None
    if "resume_ranker_company_catalog" not in st.session_state:
        st.session_state.resume_ranker_company_catalog = None
    if "resume_ranker_company_rankings" not in st.session_state:
        st.session_state.resume_ranker_company_rankings = None
    if "resume_ranker_company_file_key" not in st.session_state:
        st.session_state.resume_ranker_company_file_key = None
        
    parser = ResumeParser()
    ranker = ResumeRanker()
    import re

    _DEFAULT_APPLY_URLS = {
        "tcs": "https://www.tcs.com/careers",
        "infosys": "https://www.infosys.com/careers",
        "zoho": "https://www.zoho.com/careers",
        "accenture": "https://www.accenture.com/in-en/careers",
        "wipro": "https://careers.wipro.com",
        "cognizant": "https://careers.cognizant.com",
        "hcl": "https://www.hcltech.com/careers",
        "capgemini": "https://www.capgemini.com/careers",
    }

    def _parse_skills_field(raw_value):
        if raw_value is None or (isinstance(raw_value, float) and pd.isna(raw_value)):
            return []
        if isinstance(raw_value, list):
            return [str(s).strip() for s in raw_value if str(s).strip()]
        return [s.strip() for s in re.split(r"[,;/|]", str(raw_value)) if s.strip()]

    def _parse_experience_requirement(exp_text):
        if exp_text is None or (isinstance(exp_text, float) and pd.isna(exp_text)):
            return 0.0, 2.0
        text = str(exp_text).lower()
        range_match = re.search(r"(\d+(?:\.\d+)?)\s*[-–to]+\s*(\d+(?:\.\d+)?)", text)
        if range_match:
            return float(range_match.group(1)), float(range_match.group(2))
        single_match = re.search(r"(\d+(?:\.\d+)?)\+?\s*(?:years|yrs|yr)", text)
        if single_match:
            val = float(single_match.group(1))
            return val, val + 2.0
        if "fresher" in text or "entry" in text:
            return 0.0, 2.0
        return 0.0, 2.0

    def _normalize_column_name(name):
        return re.sub(r"[^a-z0-9]", "", str(name).lower())

    def _find_column(columns, aliases):
        normalized = {_normalize_column_name(col): col for col in columns}
        for alias in aliases:
            key = _normalize_column_name(alias)
            if key in normalized:
                return normalized[key]
        return None

    def _row_value(row, columns, aliases, default=""):
        col = _find_column(columns, aliases)
        if col is None:
            return default
        value = row.get(col, default)
        if pd.isna(value):
            return default
        return value

    def _company_apply_url(company_name):
        key = re.sub(r"[^a-z0-9]", "", str(company_name).lower())
        for known, url in _DEFAULT_APPLY_URLS.items():
            if known in key:
                return url
        return "https://www.google.com/search?q=" + str(company_name).replace(" ", "+") + "+careers"

    def _parse_company_block_text(block_text):
        lines = [line.strip() for line in block_text.strip().splitlines() if line.strip()]
        if not lines:
            return None
        company = {
            "name": lines[0],
            "skills": [],
            "experience": "0-2 Years",
            "education": "Any Degree",
            "salary": "N/A",
        }
        for line in lines[1:]:
            lower = line.lower()
            if lower.startswith("skills"):
                company["skills"] = _parse_skills_field(line.split(":", 1)[-1])
            elif lower.startswith("experience"):
                company["experience"] = line.split(":", 1)[-1].strip()
            elif lower.startswith("education"):
                company["education"] = line.split(":", 1)[-1].strip()
            elif lower.startswith("salary"):
                company["salary"] = line.split(":", 1)[-1].strip()
        if not company["skills"]:
            skill_line = next((line for line in lines if "," in line and not line.lower().startswith(("experience", "education", "salary"))), None)
            if skill_line:
                company["skills"] = _parse_skills_field(skill_line)
        min_exp, pref_exp = _parse_experience_requirement(company["experience"])
        company["min_exp"] = min_exp
        company["pref_exp"] = pref_exp
        company["apply_url"] = _company_apply_url(company["name"])
        return company if company["name"] else None

    def _extract_pdf_text(file_bytes):
        text = ""
        try:
            import pdfplumber
            with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text() or ""
                    text += page_text + "\n"
        except Exception:
            pass
        if not text.strip():
            try:
                import PyPDF2
                pdf_reader = PyPDF2.PdfReader(io.BytesIO(file_bytes))
                for page in pdf_reader.pages:
                    text += (page.extract_text() or "") + "\n"
            except Exception:
                return ""
        return text

    def _parse_company_dataset(uploaded_file):
        if uploaded_file is None:
            return []
        ext = Path(uploaded_file.name).suffix.lower()
        uploaded_file.seek(0)
        file_bytes = uploaded_file.read()
        companies = []

        if ext == ".csv":
            df = pd.read_csv(io.BytesIO(file_bytes))
            columns = list(df.columns)
            for _, row in df.iterrows():
                name = _row_value(row, columns, ["Company Name", "Company", "Name"])
                if not str(name).strip():
                    continue
                experience = _row_value(row, columns, ["Experience", "Experience Requirement", "Exp"], "0-2 Years")
                min_exp, pref_exp = _parse_experience_requirement(experience)
                companies.append({
                    "name": str(name).strip(),
                    "skills": _parse_skills_field(_row_value(row, columns, ["Required Skills", "Skills", "Skill"], "")),
                    "experience": str(experience).strip(),
                    "education": str(_row_value(row, columns, ["Education", "Education Requirement", "Edu"], "Any Degree")).strip(),
                    "salary": str(_row_value(row, columns, ["Salary", "Salary Range", "Compensation"], "N/A")).strip(),
                    "min_exp": min_exp,
                    "pref_exp": pref_exp,
                    "apply_url": _company_apply_url(name),
                })
        elif ext in (".xlsx", ".xls"):
            df = pd.read_excel(io.BytesIO(file_bytes))
            columns = list(df.columns)
            for _, row in df.iterrows():
                name = _row_value(row, columns, ["Company Name", "Company", "Name"])
                if not str(name).strip():
                    continue
                experience = _row_value(row, columns, ["Experience", "Experience Requirement", "Exp"], "0-2 Years")
                min_exp, pref_exp = _parse_experience_requirement(experience)
                companies.append({
                    "name": str(name).strip(),
                    "skills": _parse_skills_field(_row_value(row, columns, ["Required Skills", "Skills", "Skill"], "")),
                    "experience": str(experience).strip(),
                    "education": str(_row_value(row, columns, ["Education", "Education Requirement", "Edu"], "Any Degree")).strip(),
                    "salary": str(_row_value(row, columns, ["Salary", "Salary Range", "Compensation"], "N/A")).strip(),
                    "min_exp": min_exp,
                    "pref_exp": pref_exp,
                    "apply_url": _company_apply_url(name),
                })
        elif ext == ".pdf":
            pdf_text = _extract_pdf_text(file_bytes)
            blocks = re.split(r"\n\s*\n", pdf_text)
            for block in blocks:
                parsed = _parse_company_block_text(block)
                if parsed:
                    companies.append(parsed)
            if not companies and pdf_text.strip():
                parsed = _parse_company_block_text(pdf_text)
                if parsed:
                    companies.append(parsed)
        return companies

    def _ensure_company_catalog(uploaded_file):
        if uploaded_file is None:
            st.session_state.resume_ranker_company_catalog = None
            st.session_state.resume_ranker_company_file_key = None
            return None
        file_key = f"{uploaded_file.name}_{uploaded_file.size}"
        if (
            st.session_state.get("resume_ranker_company_file_key") == file_key
            and st.session_state.get("resume_ranker_company_catalog")
        ):
            return st.session_state.resume_ranker_company_catalog
        try:
            catalog = _parse_company_dataset(uploaded_file)
            st.session_state.resume_ranker_company_catalog = catalog if catalog else None
            st.session_state.resume_ranker_company_file_key = file_key
            st.session_state.resume_ranker_company_rankings = None
            return st.session_state.resume_ranker_company_catalog
        except Exception as e:
            logger.error(f"Failed to parse company dataset {uploaded_file.name}: {e}")
            st.session_state.resume_ranker_company_catalog = None
            st.session_state.resume_ranker_company_file_key = None
            return None

    def _normalize_skill_tokens(skills):
        tokens = set()
        for skill in skills or []:
            for part in str(skill).lower().replace("/", " ").replace(",", " ").split():
                part = part.strip(".")
                if len(part) >= 2:
                    tokens.add(part)
        return tokens

    def _skill_match_score(jd_skills, resume_skills, company_skills):
        profile_skills = _normalize_skill_tokens(list(jd_skills or []) + list(resume_skills or []))
        company_set = _normalize_skill_tokens(company_skills)
        if not profile_skills:
            return 0.0
        if not company_set:
            return 0.0
        overlap = len(profile_skills & company_set)
        return round(min(100.0, (overlap / max(len(company_set), 1)) * 100.0), 1)

    def _experience_match_score(candidate_years, min_exp, pref_exp):
        years = float(candidate_years or 0)
        if years >= min_exp and years <= pref_exp:
            return 100.0
        if years < min_exp:
            if min_exp <= 0:
                return round(max(40.0, 100.0 - (min_exp - years) * 20.0), 1)
            return round(max(0.0, 100.0 - (min_exp - years) * 35.0), 1)
        if years > pref_exp:
            return round(max(50.0, 100.0 - (years - pref_exp) * 10.0), 1)
        return 50.0

    def _education_match_score(education_list, company_education_req):
        req_text = str(company_education_req or "").lower().strip()
        if not req_text or req_text in ("any", "any degree", "not specified", "n/a", "na"):
            return 100.0
        resume_text = " ".join(str(e).lower() for e in (education_list or []))
        if not resume_text or resume_text in ("not specified", "none"):
            return 0.0
        req_parts = [p.strip() for p in re.split(r"[,/|]", req_text) if p.strip()]
        for part in req_parts:
            if part in resume_text:
                return 100.0
            for token in part.split():
                if len(token) >= 3 and token in resume_text:
                    return 100.0
        return 0.0

    def _recommendation_label(job_fit_score):
        if job_fit_score >= 90:
            return "Strongly Apply", "#10b981"
        if job_fit_score >= 75:
            return "Apply", "#22c55e"
        if job_fit_score >= 60:
            return "Consider", "#eab308"
        return "Improve Resume", "#ef4444"

    def _compute_company_rankings(jd_skills, resume_skills, experience_years, education_list, company_catalog):
        rankings = []
        for company in company_catalog or []:
            skill_score = _skill_match_score(jd_skills, resume_skills, company.get("skills", []))
            exp_score = _experience_match_score(
                experience_years,
                company.get("min_exp", 0),
                company.get("pref_exp", 2),
            )
            edu_score = _education_match_score(education_list, company.get("education", ""))
            job_fit = round(skill_score * 0.70 + exp_score * 0.20 + edu_score * 0.10, 1)
            selection_chance = round(job_fit, 1)
            rejection_risk = round(100.0 - selection_chance, 1)
            recommendation, badge_color = _recommendation_label(job_fit)
            rankings.append({
                "company": company.get("name", "Unknown"),
                "match_pct": job_fit,
                "job_fit_score": job_fit,
                "selection_chance": selection_chance,
                "rejection_risk": rejection_risk,
                "salary": company.get("salary", "N/A"),
                "recommendation": recommendation,
                "badge_color": badge_color,
                "apply_url": company.get("apply_url") or _company_apply_url(company.get("name", "")),
            })
        rankings.sort(key=lambda x: x["job_fit_score"], reverse=True)
        for idx, row in enumerate(rankings, start=1):
            row["rank"] = idx
        return rankings

    def _ensure_resume_preview():
        files = st.session_state.resume_ranker_uploaded_files
        if not files:
            st.session_state.resume_ranker_parsed_preview = None
            st.session_state.resume_ranker_preview_key = None
            return None
        first_file = files[0]
        preview_key = f"{first_file.name}_{first_file.size}"
        if (
            st.session_state.get("resume_ranker_preview_key") == preview_key
            and st.session_state.get("resume_ranker_parsed_preview")
        ):
            return st.session_state.resume_ranker_parsed_preview
        try:
            first_file.seek(0)
            candidate = parser.parse_file(first_file.read(), first_file.name)
            st.session_state.resume_ranker_parsed_preview = candidate
            st.session_state.resume_ranker_preview_key = preview_key
            return candidate
        except Exception as e:
            logger.error(f"Failed to parse preview resume {first_file.name}: {e}")
            return None

    def _get_jd_skills():
        summary = st.session_state.resume_ranker_jd_summary
        if summary and summary.get("skills"):
            return summary["skills"]
        return ranker._extract_jd_skills(st.session_state.resume_ranker_jd)

    def _render_company_recommendation_flow(rankings):
        if not rankings:
            st.warning("Please upload a company dataset before analysis.")
            return

        best = rankings[0]
        st.markdown("---")
        st.markdown("### 🏆 Best Match")
        with st.container(border=True):
            st.markdown(
                f"""
                <div style="border: 1px solid #334155; padding: 20px; border-radius: 10px;
                            background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);">
                    <h3 style="margin-top:0;color:#eab308;">🏆 {best['company']}</h3>
                    <p style="color:#e2e8f0;margin:8px 0;"><strong>Job Fit Score:</strong> {best['job_fit_score']:.0f}%</p>
                    <p style="color:#e2e8f0;margin:8px 0;"><strong>Selection Chance:</strong> {best['selection_chance']:.0f}%</p>
                    <p style="color:#e2e8f0;margin:8px 0;"><strong>Rejection Risk:</strong> {best['rejection_risk']:.0f}%</p>
                    <p style="color:#e2e8f0;margin:8px 0;"><strong>Salary:</strong> {best['salary']}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.progress(min(best["job_fit_score"] / 100.0, 1.0))
            st.link_button("Apply", best["apply_url"], use_container_width=True, type="primary")

        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown("### 📊 Company Rankings")
        table_rows = []
        for row in rankings:
            table_rows.append({
                "Rank": row["rank"],
                "Company": row["company"],
                "Job Fit Score": f"{row['job_fit_score']:.0f}%",
                "Selection Chance": f"{row['selection_chance']:.0f}%",
                "Rejection Risk": f"{row['rejection_risk']:.0f}%",
                "Salary": row["salary"],
                "Recommendation": row["recommendation"],
            })
        company_df = pd.DataFrame(table_rows)
        st.dataframe(company_df, use_container_width=True, hide_index=True)

    def _render_resume_candidate_preview(candidate):
        if not candidate:
            return
        st.markdown("#### 👤 Resume Profile Preview")
        with st.container(border=True):
            col_a, col_b = st.columns(2)
            with col_a:
                st.markdown(f"**Candidate Name:** {candidate.get('name') or 'Unknown'}")
                st.markdown(f"**Experience:** {candidate.get('experience_years', 0)} years")
            with col_b:
                skills = candidate.get("skills") or []
                st.markdown("**Extracted Skills:**")
                if skills:
                    st.markdown(", ".join(f"`{s}`" for s in skills[:12]))
                else:
                    st.markdown("*None extracted*")
            edu = candidate.get("education") or []
            if edu and edu != ["Not Specified"]:
                st.markdown("**Education:**")
                for item in edu[:4]:
                    st.markdown(f"- {str(item).title()}")
            else:
                st.markdown("**Education:** *Not available*")

    # ----------------------------------------------------
    # SCREEN 4: Processing Screen (exclusive)
    # ----------------------------------------------------
    if st.session_state.resume_ranker_processing and st.session_state.resume_ranker_results is None:
        st.markdown("---")
        st.markdown("### ⚙️ Processing Resumes")
        
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        step_box = st.container(border=True)
        with step_box:
            st.markdown("##### Ranking Pipeline Stages:")
            step1_status = st.empty()
            step2_status = st.empty()
            step3_status = st.empty()
            step4_status = st.empty()
            
            step1_status.markdown("⚪ 1. Extract text from resumes.")
            step2_status.markdown("⚪ 2. Parse candidate details (skills, experience, contact).")
            step3_status.markdown("⚪ 3. Match against job requirements (weighted scores).")
            step4_status.markdown("⚪ 4. Generate candidate rankings.")
            
        t_start = pytime.time()
        
        try:
            if not st.session_state.get("resume_ranker_company_catalog"):
                st.error("Please upload a company dataset before analysis.")
                st.session_state.resume_ranker_processing = False
                st.stop()

            step1_status.markdown("⏳ **1. Extracting text from resumes...**")
            progress_bar.progress(10)
            pytime.sleep(0.3)
            
            parsed_resumes = []
            total_files = len(st.session_state.resume_ranker_uploaded_files)
            
            step1_status.markdown("✅ **1. Text extraction complete.**")
            step2_status.markdown("⏳ **2. Parsing candidate profiles and skills...**")
            
            for idx, file in enumerate(st.session_state.resume_ranker_uploaded_files):
                try:
                    file.seek(0)
                    file_bytes = file.read()
                    candidate = parser.parse_file(file_bytes, file.name)
                    parsed_resumes.append(candidate)
                    
                    progress_pct = int((idx + 1) / total_files * 100)
                    progress_bar.progress(progress_pct)
                    status_text.text(f"⏳ Analyzing: {file.name} | Completed: {progress_pct}% ({idx + 1}/{total_files})")
                except Exception as e:
                    logger.error(f"Failed to parse file {file.name}: {e}")
                    parsed_resumes.append({
                        "filename": file.name,
                        "name": file.name.split('.')[0],
                        "email": "N/A",
                        "phone": "N/A",
                        "skills": [],
                        "experience_years": 0.0,
                        "education": ["Not Specified"],
                        "current_role": "Unknown",
                        "current_company": "Unknown",
                        "location": "Unknown",
                        "summary": f"Failed parsing: {str(e)}",
                        "raw_text": ""
                    })
            
            step2_status.markdown("✅ **2. Candidate profile parsing complete.**")
            step3_status.markdown("⏳ **3. Scoring candidates against Job Description...**")
            progress_bar.progress(70)
            pytime.sleep(0.4)
            
            jd_text = st.session_state.resume_ranker_jd
            ranked_candidates = ranker.rank_resumes(jd_text, parsed_resumes)

            top_resume = ranked_candidates[0] if ranked_candidates else (parsed_resumes[0] if parsed_resumes else {})
            company_rankings = _compute_company_rankings(
                _get_jd_skills(),
                top_resume.get("skills", []),
                top_resume.get("experience_years", 0),
                top_resume.get("education", []),
                st.session_state.resume_ranker_company_catalog,
            )
            st.session_state.resume_ranker_company_rankings = company_rankings
            
            step3_status.markdown("✅ **3. Candidate matching scoring complete.**")
            step4_status.markdown("⏳ **4. Generating candidate rankings & recommendation insights...**")
            progress_bar.progress(90)
            pytime.sleep(0.3)
            
            progress_bar.progress(100)
            step4_status.markdown("✅ **4. Rankings generated successfully!**")
            
            st.session_state.resume_ranker_results = ranked_candidates
            st.session_state.resume_ranker_processing = False
            st.session_state.resume_ranker_processing_time = round(pytime.time() - t_start, 2)
            st.success("✅ Analysis completed successfully!")
            st.rerun()
            
        except Exception as e:
            st.error(f"❌ Processing failed: {str(e)}")
            st.session_state.resume_ranker_processing = False
            logger.exception("Resume Ranker failure")

    # ----------------------------------------------------
    # SCREEN 5: Results Screen
    # ----------------------------------------------------
    elif st.session_state.resume_ranker_results is not None:
        rankings = st.session_state.get("resume_ranker_company_rankings")
        if rankings:
            _render_company_recommendation_flow(rankings)
        else:
            st.warning("Please upload a company dataset before analysis.")

        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("🔄 Start Over", key="restart_ranker_btn", type="secondary"):
            st.session_state.resume_ranker_jd = ""
            st.session_state.resume_ranker_jd_confirmed = False
            st.session_state.resume_ranker_jd_summary = None
            st.session_state.resume_ranker_uploaded_files = []
            st.session_state.resume_ranker_removed_files = set()
            st.session_state.resume_ranker_results = None
            st.session_state.resume_ranker_processing = False
            st.session_state.uploader_session_counter += 1
            st.session_state.selected_resume_candidate = None
            st.session_state.resume_results_page = 1
            st.session_state.resume_ranker_parsed_preview = None
            st.session_state.resume_ranker_preview_key = None
            st.session_state.resume_ranker_company_catalog = None
            st.session_state.resume_ranker_company_rankings = None
            st.session_state.resume_ranker_company_file_key = None
            st.rerun()

    # ----------------------------------------------------
    # PROGRESSIVE FLOW: Steps 1 → 2 → Company Recommendations
    # ----------------------------------------------------
    else:
        st.markdown("---")
        st.markdown("### 📝 Step 1: Job Description")
        
        with st.container(border=True):
            st.markdown("##### Paste or type the job description below:")
            jd_input = st.text_area(
                "Paste or type the job description here...",
                value=st.session_state.resume_ranker_jd,
                height=320,
                key="jd_input_widget",
                label_visibility="collapsed",
                placeholder="Paste or type the job description here..."
            )
            st.session_state.resume_ranker_jd = jd_input
            
            char_count = len(jd_input)
            st.markdown(f"<div style='text-align: right; color: #94a3b8; font-size: 0.85rem;'>Characters: {char_count:,}</div>", unsafe_allow_html=True)
            
            col_space, col_clear, col_sum = st.columns([3, 1, 1])
            with col_clear:
                if st.button("🗑️ Clear", key="clear_jd_btn", use_container_width=True):
                    st.session_state.resume_ranker_jd = ""
                    st.session_state.resume_ranker_jd_summary = None
                    st.session_state.resume_ranker_jd_confirmed = False
                    st.rerun()
            with col_sum:
                if st.button("📋 Summarize JD", key="summarize_jd_btn", type="primary", use_container_width=True):
                    if jd_input.strip():
                        with st.spinner("Analyzing job description..."):
                            skills = ranker._extract_jd_skills(jd_input)
                            experience = ranker._extract_jd_experience(jd_input)
                            education = ranker._extract_jd_education(jd_input)
                            responsibilities = ranker._extract_jd_responsibilities(jd_input)
                            
                            st.session_state.resume_ranker_jd_summary = {
                                "title": jd_input.split('\n')[0][:100].strip() if jd_input else "Untitled Role",
                                "skills": skills,
                                "experience": experience,
                                "education": education,
                                "responsibilities": responsibilities
                            }
                            st.rerun()
                    else:
                        st.error("Please paste or type a Job Description first.")

        if st.session_state.resume_ranker_jd_summary is not None:
            summary = st.session_state.resume_ranker_jd_summary
            with st.container(border=True):
                st.markdown("#### 📊 JD Summary")
                st.markdown(f"**Job Title:** `{summary['title']}`")
                col1, col2 = st.columns(2)
                with col1:
                    st.markdown("**Required Skills:**")
                    if summary['skills']:
                        for skill in summary['skills'][:8]:
                            st.markdown(f"- {skill}")
                        if len(summary['skills']) > 8:
                            st.caption(f"... and {len(summary['skills']) - 8} more skills detected.")
                    else:
                        st.markdown("*Not Specified*")
                    st.markdown("**Required Education:**")
                    if summary['education']:
                        for edu in summary['education']:
                            st.markdown(f"- {edu.title()}")
                    else:
                        st.markdown("*Not Specified*")
                with col2:
                    exp = summary['experience']
                    st.markdown("**Experience Required:**")
                    st.markdown(f"- Minimum: **{exp.get('min_years', 0)} years**")
                    st.markdown(f"- Preferred: **{exp.get('preferred_years', 5)} years**")
                    st.markdown("**Key Responsibilities:**")
                    if summary['responsibilities'] and summary['responsibilities'] != ["Not Specified"]:
                        for resp in summary['responsibilities'][:5]:
                            st.markdown(f"- {resp}")
                    else:
                        st.markdown("*Not Specified*")

                if not st.session_state.resume_ranker_jd_confirmed:
                    st.markdown("<br>", unsafe_allow_html=True)
                    col_space, col_edit, col_confirm = st.columns([3, 1, 1])
                    with col_edit:
                        if st.button("✏️ Edit JD", key="edit_jd_btn", use_container_width=True):
                            st.session_state.resume_ranker_jd_summary = None
                            st.rerun()
                    with col_confirm:
                        if st.button("✅ Confirm JD", key="confirm_jd_btn", type="primary", use_container_width=True):
                            st.session_state.resume_ranker_jd_confirmed = True
                            st.rerun()

        if st.session_state.resume_ranker_jd_confirmed:
            st.markdown("---")
            st.markdown("### 📤 Step 2: Upload Resumes")
            st.markdown(f"**Target Role:** `{st.session_state.resume_ranker_jd_summary.get('title', 'Untitled')}`")
            
            if st.button("⬅️ Change Job Description", key="back_to_jd_btn"):
                st.session_state.resume_ranker_jd_confirmed = False
                st.rerun()
                
            st.markdown("<br>", unsafe_allow_html=True)
            
            uploaded_files = st.file_uploader(
                "Drag and drop resumes here (PDF, DOCX, TXT, RTF)",
                type=['pdf', 'docx', 'doc', 'txt', 'rtf'],
                accept_multiple_files=True,
                key=f"resume_uploader_{st.session_state.uploader_session_counter}",
                help="Maximum size: 12 MB per file. Drag multiple files to batch rank them."
            )
            
            if uploaded_files:
                for f in uploaded_files:
                    if f.name not in st.session_state.resume_ranker_removed_files:
                        if not any(existing.name == f.name and existing.size == f.size for existing in st.session_state.resume_ranker_uploaded_files):
                            st.session_state.resume_ranker_uploaded_files.append(f)
                            
            if st.session_state.resume_ranker_uploaded_files:
                st.markdown(f"#### 📁 Uploaded Resumes ({len(st.session_state.resume_ranker_uploaded_files)})")
                
                for idx, file in enumerate(list(st.session_state.resume_ranker_uploaded_files)):
                    col_name, col_size, col_status, col_action = st.columns([3, 1, 1, 0.5])
                    with col_name:
                        st.markdown(f"📄 **{file.name}**")
                    with col_size:
                        st.caption(f"{get_file_size_mb(file):.2f} MB")
                    with col_status:
                        is_valid, error_msg = validate_file(file)
                        if is_valid:
                            st.markdown("<span style='color: #10b981;'>✅ Valid</span>", unsafe_allow_html=True)
                        else:
                            st.markdown(f"<span style='color: #ef4444;'>❌ {error_msg}</span>", unsafe_allow_html=True)
                    with col_action:
                        if st.button("🗑️", key=f"remove_file_{idx}_{file.name}"):
                            st.session_state.resume_ranker_removed_files.add(file.name)
                            st.session_state.resume_ranker_uploaded_files = [
                                f for f in st.session_state.resume_ranker_uploaded_files if f.name != file.name
                            ]
                            st.session_state.resume_ranker_parsed_preview = None
                            st.session_state.resume_ranker_preview_key = None
                            st.rerun()

                preview_candidate = _ensure_resume_preview()
                _render_resume_candidate_preview(preview_candidate)

                st.markdown("---")
                st.markdown("### 🏢 Upload Company Dataset")
                company_dataset_file = st.file_uploader(
                    "Upload company hiring requirements (CSV, XLSX, PDF)",
                    type=["csv", "xlsx", "xls", "pdf"],
                    key=f"company_dataset_uploader_{st.session_state.uploader_session_counter}",
                    help="Include Company Name, Required Skills, Experience, Education, and Salary.",
                )
                if company_dataset_file:
                    company_catalog = _ensure_company_catalog(company_dataset_file)
                    if company_catalog:
                        st.success(f"✅ Loaded {len(company_catalog)} companies from dataset.")
                        preview_rows = []
                        for company in company_catalog[:5]:
                            preview_rows.append({
                                "Company": company.get("name"),
                                "Skills": ", ".join(company.get("skills", [])[:6]),
                                "Experience": company.get("experience"),
                                "Education": company.get("education"),
                                "Salary": company.get("salary"),
                            })
                        if preview_rows:
                            st.dataframe(pd.DataFrame(preview_rows), use_container_width=True, hide_index=True)
                    else:
                        st.error("Could not parse the uploaded company dataset. Check file format and columns.")

                if not st.session_state.get("resume_ranker_company_catalog"):
                    st.warning("Please upload a company dataset before analysis.")

                st.markdown("---")
                col_space, col_discard, col_rank = st.columns([3, 1, 1])
                with col_discard:
                    if st.button("🗑️ Discard All", key="discard_all_resumes_btn", use_container_width=True):
                        st.session_state.uploader_session_counter += 1
                        st.session_state.resume_ranker_uploaded_files = []
                        st.session_state.resume_ranker_removed_files = set()
                        st.session_state.resume_ranker_parsed_preview = None
                        st.session_state.resume_ranker_preview_key = None
                        st.session_state.resume_ranker_company_catalog = None
                        st.session_state.resume_ranker_company_rankings = None
                        st.session_state.resume_ranker_company_file_key = None
                        st.rerun()
                with col_rank:
                    has_invalid = any(not validate_file(f)[0] for f in st.session_state.resume_ranker_uploaded_files)
                    has_company_data = bool(st.session_state.get("resume_ranker_company_catalog"))
                    disable_analyze = (
                        len(st.session_state.resume_ranker_uploaded_files) == 0
                        or has_invalid
                        or not has_company_data
                    )
                    if st.button("🔍 Analyze", key="rank_now_btn", type="primary", disabled=disable_analyze, use_container_width=True):
                        st.session_state.resume_ranker_processing = True
                        st.rerun()
            else:
                st.info("💡 Drag and drop candidate resumes above to begin.")


def main():
    global _CACHE_STATS
    init_session_state()
    t_render_start = pytime.time()

    jd_loaded = st.session_state.jd_text is not None
    cand_loaded = candidate_data_loaded()
    dataset_search = st.session_state.get("dataset_search", "")
    
    # Check if we should show the Resume Ranker (independent of candidate loading)
    if st.session_state.get("show_resume_ranker", False):
        render_resume_ranker()
        if st.button("← Back to Main App", key="back_from_resume_ranker"):
            st.session_state.show_resume_ranker = False
            st.rerun()
        return
    
    if cand_loaded and st.session_state.get("candidates") is None:
        st.session_state.candidates = get_candidate_source_list()

        with st.expander("📊 **Status & Diagnostics**", expanded=False):
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Job Description", "✅ Loaded" if jd_loaded else "❌ Not Loaded")
            with col2:
                st.metric("Candidates", "✅ Loaded" if cand_loaded else "❌ Not Loaded")
            with col3:
                ranked_count = len(st.session_state.get("ranked_candidates") or [])
                st.metric("Rankings", f"✅ {ranked_count}" if ranked_count > 0 else "❌ 0")

            col_search, col_actions = st.columns([5, 2])
            with col_search:
                dataset_search = st.text_input(
                    "🔍 Search Candidates",
                    placeholder="Search by ID, title, company, location, or skills",
                    label_visibility="collapsed",
                    key="dataset_search"
                )

            with col_actions:
                if st.button("📁 Upload / Reload", key="header_upload"):
                    st.session_state.show_upload = True
                    st.rerun()
                if st.button("🤖 AI Job Matcher", key="header_resume_ranker", type="secondary"):
                    st.session_state.show_resume_ranker = True
                    st.rerun()

    show_upload = st.session_state.get("show_upload", True)

    if show_upload or not cand_loaded:
        col_up_title, col_up_back = st.columns([5, 1])
        with col_up_title:
            st.markdown("## 📁 Upload Center")
        with col_up_back:
            if cand_loaded:
                if st.button("⬅️ Back to Explorer", key="back_to_explorer", use_container_width=True):
                    st.session_state.show_upload = False
                    st.rerun()
        st.markdown("Choose a workspace to begin exploring and ranking talent.")

        col_ws1, col_ws2 = st.columns(2)
        
        with col_ws1:
            st.markdown("""
            <div style="border: 1px solid #334155; padding: 25px; border-radius: 10px; background-color: #0f172a; min-height: 180px; display: flex; flex-direction: column; justify-content: space-between; margin-bottom: 20px;">
                <div>
                    <h3 style="margin-top:0;">🔍 Candidate Dataset Explorer</h3>
                    <p style="color: #94a3b8; font-size: 0.95rem;">Upload a candidate list (.jsonl, .json) to search, filter, and run semantic rankings against Job Descriptions.</p>
                </div>
            </div>
            """, unsafe_allow_html=True)
            
            st.markdown("#### Setup Explorer Files")
            jd_file = st.file_uploader("Upload Job Description (.docx, .txt)", type=None, key="uploader_jd")
            if jd_file is not None:
                try:
                    jd_bytes = jd_file.read()
                    jd_name = jd_file.name.lower()
                    if jd_name.endswith(".pdf"):
                        jd_text = _extract_text_from_pdf_bytes(jd_bytes)
                    elif jd_name.endswith((".xlsx", ".xls")):
                        jd_text = _extract_text_from_excel_bytes(jd_bytes)
                    elif jd_name.endswith(".csv"):
                        jd_text = jd_bytes.decode("utf-8", errors="replace")
                    else:
                        jd_text = load_job_description(jd_bytes)
                        
                    st.session_state.jd_text = jd_text
                    from src.text_builder import build_job_intelligence
                    st.session_state.job_intel = build_job_intelligence(st.session_state.jd_text)
                    st.success(f"✅ Job Description loaded ({len(st.session_state.jd_text):,} chars)")
                except Exception as exc:
                    st.error(f"Failed to load job description: {exc}")

            cand_file = st.file_uploader("Upload Candidates (.jsonl, .json)", type=None, key="uploader_candidates")
            if cand_file is not None:
                try:
                    cand_bytes = cand_file.read()
                    jsonl_bytes, format_detected, est_record_count = _convert_any_candidate_file_to_jsonl_bytes(cand_bytes, cand_file.name)
                    file_hash = hashlib.sha256(jsonl_bytes[:1024 * 1024]).hexdigest()[:16]
                    dataset_hash = f"{cand_file.name}_{len(jsonl_bytes)}_{file_hash}"

                    from src.utils import load_cache, save_cache
                    metadata_index = load_cache(f"metadata_index_{dataset_hash}")
                    if metadata_index is None:
                        from src.index_builder import build_metadata_index
                        metadata_index = build_metadata_index(jsonl_bytes)
                        save_cache(f"metadata_index_{dataset_hash}", metadata_index)

                    st.session_state.metadata_index = metadata_index
                    st.session_state.candidates_file_bytes = jsonl_bytes
                    st.session_state.candidates_count = metadata_index.total_candidates
                    st.session_state.enterprise_mode_enabled = metadata_index.total_candidates > 500000
                    st.session_state.upload_diagnostics = {
                        "status": "success",
                        "format": format_detected,
                        "total_candidates": metadata_index.total_candidates,
                    }

                    lightweight_index = metadata_index.to_lightweight_list() if hasattr(metadata_index, "to_lightweight_list") else []
                    st.session_state.lightweight_index = lightweight_index
                    st.session_state.candidates = lightweight_index
                    st.session_state.data_quality_report = None
                    st.session_state.regression_guard_report = None
                    st.session_state.ranked_df = None
                    st.session_state.ranked_candidates = None
                    st.session_state.analysis_results = None
                    st.session_state.analysis_complete = False
                    st.session_state.rankings_generated = False

                    if lightweight_index:
                        validated_list, quality_report = validate_candidate_list(lightweight_index)
                        st.session_state.lightweight_index = validated_list
                        st.session_state.candidates = validated_list
                        st.session_state.data_quality_report = quality_report
                        st.session_state.regression_guard_report = build_regression_guard_report(validated_list)

                    st.session_state.show_upload = False
                    st.success(f"✅ Loaded {metadata_index.total_candidates:,} candidates")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Failed to process candidate dataset: {exc}")

        with col_ws2:
            st.markdown("""
            <div style="border: 1px solid #334155; padding: 25px; border-radius: 10px; background-color: #0f172a; min-height: 180px; display: flex; flex-direction: column; justify-content: space-between; margin-bottom: 20px;">
                <div>
                    <h3 style="margin-top:0;">🤖 AI Job Matcher</h3>
                    <p style="color: #94a3b8; font-size: 0.95rem;">Upload resumes, match candidates to job requirements, and discover the best talent using AI.</p>
                </div>
            </div>
            """, unsafe_allow_html=True)
            
            st.markdown("#### Access Tool")
            st.markdown("<br><br>", unsafe_allow_html=True)
            if st.button("Launch AI Job Matcher", key="open_resume_ranker_card", use_container_width=True):
                st.session_state.show_resume_ranker = True
                st.rerun()

        st.markdown("---")
        st.markdown("### 📦 Sample Data")
        if st.button("Load Sample Job Description and Candidates", key="load_sample_data"):
            sample_jd_path = ROOT / "sample_data" / "job_description.txt"
            sample_candidates_path = ROOT / "sample_data" / "candidates.jsonl"
            if not sample_jd_path.exists():
                sample_jd_path = ROOT / "sample_data" / "sample_jd.txt"
            if not sample_candidates_path.exists():
                sample_candidates_path = ROOT / "sample_data" / "sample_candidates.jsonl"

            if sample_jd_path.exists() and sample_candidates_path.exists():
                with open(sample_jd_path, "r", encoding="utf-8") as f:
                    st.session_state.jd_text = f.read()
                from src.text_builder import build_job_intelligence
                st.session_state.job_intel = build_job_intelligence(st.session_state.jd_text)
                with open(sample_candidates_path, "rb") as f:
                    jsonl_bytes = f.read()

                from src.utils import load_cache, save_cache
                metadata_index = load_cache("metadata_index_sample")
                if metadata_index is None:
                    from src.index_builder import build_metadata_index
                    metadata_index = build_metadata_index(jsonl_bytes)
                    save_cache("metadata_index_sample", metadata_index)

                st.session_state.metadata_index = metadata_index
                st.session_state.candidates_file_bytes = jsonl_bytes
                st.session_state.candidates_count = metadata_index.total_candidates
                st.session_state.enterprise_mode_enabled = metadata_index.total_candidates > 500000
                lightweight_index = metadata_index.to_lightweight_list() if hasattr(metadata_index, "to_lightweight_list") else []
                st.session_state.lightweight_index = lightweight_index
                st.session_state.candidates = lightweight_index
                st.session_state.data_quality_report = None
                st.session_state.regression_guard_report = None
                st.session_state.ranked_df = None
                st.session_state.ranked_candidates = None
                st.session_state.analysis_results = None
                st.session_state.analysis_complete = False
                st.session_state.rankings_generated = False

                if lightweight_index:
                    validated_list, quality_report = validate_candidate_list(lightweight_index)
                    st.session_state.lightweight_index = validated_list
                    st.session_state.candidates = validated_list
                    st.session_state.data_quality_report = quality_report
                    st.session_state.regression_guard_report = build_regression_guard_report(validated_list)

                st.session_state.show_upload = False
                st.success(f"✅ Sample data loaded ({metadata_index.total_candidates:,} candidates)")
                st.rerun()
            else:
                st.error("Sample data files not found.")

    else:
        col_title, col_reupload = st.columns([5, 1])
        with col_title:
            st.markdown("## 📋 Dataset Explorer")
        with col_reupload:
            if st.button("🔄 Reupload Files", key="reupload_files_btn", use_container_width=True):
                st.session_state.show_upload = True
                st.rerun()
        raw_candidates = get_candidate_source_list()
        if not raw_candidates:
            st.info("Upload a candidate dataset to explore.")
        else:
            candidate_rows = []
            for candidate in raw_candidates:
                skills = candidate.get("normalized_skills") if isinstance(candidate.get("normalized_skills"), list) else candidate.get("skills")
                if isinstance(skills, list):
                    skills_str = ", ".join(str(s) for s in skills)
                else:
                    skills_str = str(skills or "")
                from src.utils import get_candidate_company
                comp = get_candidate_company(candidate)
                comp_disp = "⚠ Company Not Available" if comp == "Unknown" else comp
                candidate_rows.append({
                    "candidate_id": candidate.get("candidate_id", ""),
                    "current_title": candidate.get("current_title", ""),
                    "current_company": comp_disp,
                    "location": candidate.get("location", ""),
                    "years_of_experience": candidate.get("years_of_experience", 0),
                    "skills": skills_str,
                    "notice_period": candidate.get("notice_period", candidate.get("notice_period_days", "")),
                    "open_to_work": candidate.get("open_to_work", False),
                })

            if dataset_search:
                query = dataset_search.strip().lower()
                candidate_rows = [
                    row for row in candidate_rows
                    if query in str(row["candidate_id"]).lower()
                    or query in str(row["current_title"]).lower()
                    or query in str(row["current_company"]).lower()
                    or query in str(row["location"]).lower()
                    or query in str(row["skills"]).lower()
                ]

            sort_by = st.selectbox(
                "Sort by",
                [
                    "candidate_id",
                    "current_title",
                    "current_company",
                    "location",
                    "years_of_experience",
                    "notice_period",
                ],
                index=0,
                key="dataset_sort_by"
            )
            sort_order = st.radio("Order", ["Ascending", "Descending"], horizontal=True, index=0, key="dataset_sort_order")
            reverse = sort_order == "Descending"

            def _sort_key(row):
                value = row.get(sort_by, "")
                if sort_by == "years_of_experience":
                    try:
                        return float(value)
                    except Exception:
                        return -1.0
                if sort_by == "notice_period":
                    if isinstance(value, (int, float)):
                        return float(value)
                    text = str(value).strip()
                    if not text:
                        return float("inf") if reverse else float("-inf")
                    try:
                        return float(text.split()[0])
                    except Exception:
                        return float("inf") if reverse else float("-inf")
                return str(value).lower()

            candidate_rows = sorted(candidate_rows, key=_sort_key, reverse=reverse)

            page_size = st.selectbox("Rows per page", [20, 50, 100, 250], index=1, key="dataset_page_size")
            total_items = len(candidate_rows)
            total_pages = max(1, (total_items + page_size - 1) // page_size)
            page = st.number_input("Page", min_value=1, max_value=total_pages, value=1, step=1, key="dataset_page_number")
            start_idx = (page - 1) * page_size
            end_idx = min(start_idx + page_size, total_items)

            display_columns = [
                "candidate_id",
                "current_title",
                "current_company",
                "location",
                "years_of_experience",
                "skills",
                "notice_period",
                "open_to_work",
            ]
            df = pd.DataFrame(candidate_rows)
            st.markdown(f"Showing {start_idx + 1}-{end_idx} of {total_items:,} candidates")
            st.dataframe(df.iloc[start_idx:end_idx][display_columns], use_container_width=True)

            col_btn1, col_btn2 = st.columns([1, 1])
            with col_btn1:
                if st.button("🧠 Run Analysis", key="run_analysis", disabled=not jd_loaded, type="primary", use_container_width=True):
                    st.session_state.last_analysis_button_click = pytime.time()
                    logger.info("🔴 RUN_ANALYSIS_BUTTON_CLICKED: jd_loaded=%s cand_loaded=%s raw_candidates=%d", jd_loaded, cand_loaded, len(raw_candidates))
                    
                    # Debug: Show what we're about to do
                    debug_info = {
                        "button_clicked": True,
                        "cand_loaded": cand_loaded,
                        "jd_loaded": jd_loaded,
                        "raw_candidates_count": len(raw_candidates) if raw_candidates else 0,
                    }
                    logger.info(f"DEBUG_BUTTON_CLICK: {debug_info}")
                    
                    if not cand_loaded:
                        st.error("❌ Please upload candidates first")
                    elif not jd_loaded:
                        st.error("❌ Please upload a job description first")
                    else:
                        # Stale lock detection before starting analysis
                        if st.session_state.get("analysis_running", False):
                            last_heartbeat = st.session_state.get("analysis_last_heartbeat")
                            if last_heartbeat and (pytime.time() - last_heartbeat > 60.0):
                                logger.warning("STALE ANALYSIS LOCK DETECTED")
                                st.session_state.analysis_running = False
                                st.session_state.last_error = "Recovered stale analysis lock"
                                st.session_state.last_analysis_error = "Recovered stale analysis lock"
                            else:
                                logger.warning("ANALYSIS_DUPLICATE: analysis already running, skipping new run")
                                st.session_state.last_analysis_error = "Analysis already running"
                                st.session_state.last_error = "Analysis already running"
                                st.rerun()

                        # Create progress placeholders
                        progress_bar_placeholder = st.progress(0.0)
                        progress_text_placeholder = st.empty()
                        
                        try:
                            st.session_state.analysis_running = True
                            st.session_state.analysis_complete = False
                            st.session_state.last_error = None
                            st.session_state.last_analysis_error = None
                            st.session_state.analysis_last_heartbeat = pytime.time()
                            st.session_state.analysis_processed_count = 0
                            
                            # VERIFY RANKER IS ACTUALLY RUNNING logs
                            logger.info("ANALYSIS_STARTED")
                            logger.info("candidate_count=%d", len(raw_candidates))
                            
                            run_analysis(
                                [candidate for candidate in raw_candidates],
                                progress_bar_placeholder=progress_bar_placeholder,
                                progress_text_placeholder=progress_text_placeholder
                            )
                            
                            results = st.session_state.get("ranked_candidates")
                            if results is None:
                                results = []
                            st.session_state.ranked_candidates = results
                            st.session_state.rankings_generated = True
                            st.session_state.analysis_complete = True
                            
                            # VERIFY RANKING OUTPUT
                            logger.info("RANKED_CANDIDATES=%d", len(results))
                            if len(results) == 0:
                                funnel = st.session_state.get("funnel_metrics", {})
                                total_candidates = funnel.get("total", len(raw_candidates))
                                filtered_candidates = funnel.get("filtered", 0)
                                rejected_candidates = total_candidates - filtered_candidates
                                qualified_candidates = funnel.get("scored", 0)
                                logger.info(
                                    f"rejection_statistics: "
                                    f"total_candidates={total_candidates} "
                                    f"filtered_candidates={filtered_candidates} "
                                    f"rejected_candidates={rejected_candidates} "
                                    f"qualified_candidates={qualified_candidates}"
                                )
                            
                        except Exception as e:
                            logger.exception("ANALYSIS FAILED")
                            st.session_state.last_error = str(e)
                            st.session_state.last_analysis_error = str(e)
                            st.session_state.rankings_generated = False
                            st.session_state.analysis_complete = False
                        finally:
                            st.session_state.analysis_running = False
                            
                            # Clean up progress placeholders
                            progress_bar_placeholder.empty()
                            progress_text_placeholder.empty()
                            
                            # Rerun to refresh the page and show final results/errors
                            st.rerun()
            
            with col_btn2:
                if st.button("🔄 Clear & Reset", key="reset_analysis", use_container_width=True):
                    st.session_state.ranked_candidates = None
                    st.session_state.ranked_df = None
                    st.session_state.analysis_complete = False
                    st.session_state.rankings_generated = False
                    st.session_state.analysis_running = False
                    st.info("✅ Analysis reset")
                    st.rerun()

            ranked_count = len(st.session_state.get("ranked_candidates", [])) if st.session_state.get("ranked_candidates") else 0
            analysis_status = st.session_state.get("analysis_status")
            progress_value = getattr(analysis_status, "progress", 0.0) if analysis_status else 0.0
            progress_message = getattr(analysis_status, "message", "") if analysis_status else ""

            # Show debug panel if enabled
            if st.session_state.get("show_debug_panel", False):
                with st.expander("🔍 **Debug Panel - Analysis Status**", expanded=True):
                    debug_cols = st.columns(3)
                    with debug_cols[0]:
                        st.metric("Candidates Loaded", len(raw_candidates) if raw_candidates else 0)
                    with debug_cols[1]:
                        st.metric("Analysis Running", "Yes" if st.session_state.get("analysis_running") else "No")
                    with debug_cols[2]:
                        st.metric("Ranked Count", ranked_count)
                    
                    st.write("**Session State:**")
                    debug_state = {
                        "analysis_running": st.session_state.get("analysis_running", False),
                        "analysis_complete": st.session_state.get("analysis_complete", False),
                        "rankings_generated": st.session_state.get("rankings_generated", False),
                        "ranked_candidates_count": ranked_count,
                        "ranked_df_empty": st.session_state.get("ranked_df") is None,
                        "last_error": st.session_state.get("last_analysis_error", "None"),
                    }
                    for key, value in debug_state.items():
                        st.write(f"  - {key}: {value}")
                    
                    if progress_message:
                        st.write(f"**Progress:** {progress_message} ({progress_value*100:.1f}%)")
                    
                    if st.button("🔄 Force Rerun", key="force_rerun"):
                        st.session_state.analysis_running = False
                        st.session_state.analysis_complete = False
                        st.session_state.rankings_generated = False
                        st.session_state.last_error = None
                        st.session_state.last_analysis_error = None
                        st.session_state.analysis_last_heartbeat = None
                        st.rerun()

            # Status display with automatic updates
            if st.session_state.get("analysis_running"):
                st.info(f"⏳ Analysis is running... {progress_message}")
                if progress_value > 0:
                    st.progress(min(max(progress_value, 0.0), 1.0))
            elif st.session_state.get("analysis_complete"):
                if ranked_count > 0:
                    st.success(f"✅ Analysis completed successfully! Ranked {ranked_count} candidates.")
                    st.info(f"📊 Scroll down to see the rankings table.")
                else:
                    error_msg = st.session_state.get("last_analysis_error") or "No ranked candidates were produced."
                    st.error(f"❌ Analysis completed but no candidates were ranked. Error: {error_msg}")
            elif ranked_count > 0:
                st.success(f"✅ Rankings available: {ranked_count} candidates ranked.")
            else:
                st.info(f"ℹ️ **Status:** Click '🧠 Run Analysis' above to rank candidates.")

            # Analysis Diagnostic Panel
            if DEBUG_MODE or st.session_state.get("debug_mode", False):
                with st.expander("⚙️ Analysis Diagnostic Panel", expanded=True):
                    col_d1, col_d2, col_d3 = st.columns(3)
                    with col_d1:
                        st.metric("Analysis Running", "Yes" if st.session_state.get("analysis_running") else "No")
                        st.metric("Analysis Complete", "Yes" if st.session_state.get("analysis_complete") else "No")
                    with col_d2:
                        st.metric("Rankings Generated", "Yes" if st.session_state.get("rankings_generated") else "No")
                        st.metric("Candidates Ranked", f"{ranked_count:,}")
                    with col_d3:
                        last_hb = st.session_state.get("analysis_last_heartbeat")
                        if last_hb:
                            hb_str = pytime.strftime("%Y-%m-%d %H:%M:%S", pytime.localtime(last_hb))
                        else:
                            hb_str = "None"
                        st.metric("Last Heartbeat", hb_str)
                        
                        processed_cands = st.session_state.get("analysis_processed_count", 0)
                        st.metric("Candidates Processed", f"{processed_cands:,}")
                    
                    last_err = st.session_state.get("last_error") or st.session_state.get("last_analysis_error")
                    if last_err:
                        st.error(f"**Last Error:** {last_err}")
                    else:
                        st.success("**Last Error:** None")

            # Generate Rankings button - only show if analysis is complete but rankings not generated
            if st.session_state.get("analysis_complete") and not st.session_state.get("rankings_generated") and ranked_count > 0:
                if st.button("🏆 Generate Rankings", key="generate_rankings", type="primary"):
                    logger.info("DEBUG: Generate Rankings button clicked, ranked_count=%d", ranked_count)
                    with st.spinner("Generating rankings..."):
                        run_generate_rankings()
                        st.success("✅ Rankings generated successfully!")
                        st.rerun()
            
            # Regenerate Rankings button - show if rankings already exist
            if st.session_state.get("rankings_generated"):
                if st.button("🔄 Regenerate Rankings", key="regenerate_rankings"):
                    with st.spinner("Regenerating rankings..."):
                        run_generate_rankings()
                        st.success("✅ Rankings regenerated successfully!")
                        st.rerun()

            # Show rankings table immediately after analysis if rankings are available
            if st.session_state.get("ranked_candidates") is not None and len(st.session_state.get("ranked_candidates", [])) > 0:
                st.markdown("---")
                st.markdown("### 🏆 Candidate Rankings")
                
                df_ranked = pd.DataFrame(st.session_state.ranked_candidates)
                df_ranked["candidate_id"] = df_ranked["candidate_id"].astype(str)
                df_ranked["rank"] = pd.to_numeric(df_ranked["rank"], errors="coerce")
                
                # Prepare display dataframe with all requested columns
                display_data = []
                total_candidates = len(df_ranked)
                
                for _, row in df_ranked.iterrows():
                    final_score = float(row["final_score"]) if pd.notna(row.get("final_score")) else 0
                    rank = int(row["rank"]) if pd.notna(row["rank"]) else total_candidates + 1
                    
                    # Calculate percentile for relative positioning
                    percentile = (rank / total_candidates * 100) if total_candidates > 0 else 100
                    
                    # Dynamic rating based on rank position and score
                    if rank == 1:
                        rating = "⭐⭐⭐⭐⭐ #1 Rank"
                    elif rank <= 3 and final_score >= 80:
                        rating = "⭐⭐⭐⭐⭐ Excellent"
                    elif rank <= 10 and final_score >= 75:
                        rating = "⭐⭐⭐⭐⭐ Top Tier"
                    elif final_score >= 80:
                        rating = "⭐⭐⭐⭐⭐ Best"
                    elif rank <= 5:
                        rating = "⭐⭐⭐⭐ Strong"
                    elif final_score >= 70:
                        rating = "⭐⭐⭐⭐ Good"
                    elif rank <= 20:
                        rating = "⭐⭐⭐ Above Average"
                    elif final_score >= 60:
                        rating = "⭐⭐⭐ Average"
                    elif final_score >= 50:
                        rating = "⭐⭐ Below Average"
                    elif final_score >= 40:
                        rating = "⭐ Weak"
                    else:
                        rating = "⭐ Poor"
                    
                    # Relative score description
                    if percentile <= 10:
                        score_relative = "Top 10%"
                    elif percentile <= 25:
                        score_relative = "Top 25%"
                    elif percentile <= 50:
                        score_relative = "Top 50%"
                    elif percentile <= 75:
                        score_relative = "Above Average"
                    else:
                        score_relative = "Below Average"
                    
                    reasoning_text = row.get("reasoning") or "N/A"
                    if not isinstance(reasoning_text, str):
                        reasoning_text = str(reasoning_text)
                    if len(reasoning_text) > 200:
                        reasoning_text = reasoning_text[:200] + "..."
                    
                    from src.utils import get_candidate_company
                    comp = get_candidate_company(row)
                    comp_disp = "⚠ Company Not Available" if comp == "Unknown" else comp
                    display_data.append({
                        "Rank": rank,
                        "Candidate ID": row.get("candidate_id", "N/A"),
                        "Name": row.get("current_title") or row.get("current_role") or "Unknown",
                        "Company": comp_disp,
                        "Location": row.get("location") or "N/A",
                        "Experience (Yrs)": row.get("years_of_experience", "N/A"),
                        "Final Score": f"{round(final_score, 1)} ({score_relative})",
                        "Semantic Score": round(float(row["semantic_score"]), 1) if pd.notna(row.get("semantic_score")) else "N/A",
                        "Skill Score": round(float(row.get("skill_score", 0)), 1) if pd.notna(row.get("skill_score")) else "N/A",
                        "Experience Score": round(float(row.get("experience_score", 0)), 1) if pd.notna(row.get("experience_score")) else "N/A",
                        "Behavior Score": round(float(row.get("behavior_score", 0)), 1) if pd.notna(row.get("behavior_score")) else "N/A",
                        "Confidence": round(float(row.get("confidence_score", 0)), 1) if pd.notna(row.get("confidence_score")) else "N/A",
                        "Rating": rating,
                        "Recommendation": row.get("overall_recommendation") or "N/A",
                        "Reasoning": reasoning_text,
                    })
                
                df_display = pd.DataFrame(display_data)
                
                # Sort by rank
                df_display = df_display.sort_values(by="Rank", ascending=True)
                
                # Display the table with all columns - scores only, no progress bars
                st.dataframe(
                    df_display,
                    use_container_width=True,
                    height=600,
                    column_config={
                        "Rank": st.column_config.NumberColumn("Rank", format="%d"),
                        "Final Score": st.column_config.NumberColumn("Final Score", format="%.1f"),
                        "Semantic Score": st.column_config.NumberColumn("Semantic Score", format="%.1f"),
                        "Skill Score": st.column_config.NumberColumn("Skill Score", format="%.1f"),
                        "Experience Score": st.column_config.NumberColumn("Experience Score", format="%.1f"),
                        "Behavior Score": st.column_config.NumberColumn("Behavior Score", format="%.1f"),
                        "Confidence": st.column_config.NumberColumn("Confidence", format="%.1f"),
                        "Reasoning": st.column_config.TextColumn("Reasoning", width="large"),
                        "Recommendation": st.column_config.TextColumn("Recommendation", width="medium"),
                        "Company": st.column_config.TextColumn("Company", width="medium"),
                    }
                )
                
                # Add download button for rankings
                csv = df_display.to_csv(index=False)
                st.download_button(
                    label="📥 Download Rankings as CSV",
                    data=csv,
                    file_name=f"candidate_rankings_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}.csv",
                    mime="text/csv",
                    key="download_rankings"
                )

            if st.session_state.get("ranked_candidates") is not None:
                st.markdown("---")
                
                # Show job title if available
                job_intel = st.session_state.get("job_intel")
                if job_intel is not None:
                    seniority = getattr(job_intel, 'seniority_level', '') or ''
                    raw_text = getattr(job_intel, 'raw_text', '') or ''
                    job_display = (seniority or raw_text)[:100]
                    st.markdown(f"### 🧠 Candidate Search — {job_display}")
                else:
                    st.markdown("### 🧠 Candidate Search")
                
                df_ranked = pd.DataFrame(st.session_state.ranked_candidates)
                df_ranked["candidate_id"] = df_ranked["candidate_id"].astype(str)
                df_ranked["rank"] = df_ranked["rank"].astype(str)

                if "candidate_search_query" not in st.session_state:
                    st.session_state.candidate_search_query = ""
                if "candidate_search_result" not in st.session_state:
                    st.session_state.candidate_search_result = None
                if "candidate_search_not_found" not in st.session_state:
                    st.session_state.candidate_search_not_found = False

                with st.container(border=True):
                    st.markdown("<h4 style='margin-top: 0;'>🔍 Search Candidate</h4>", unsafe_allow_html=True)
                    st.markdown("<p style='color: #94a3b8; font-size: 0.9rem; margin-top: -10px; margin-bottom: 15px;'>Search by Rank Number or unique Candidate ID.</p>", unsafe_allow_html=True)
                    with st.form(key="candidate_search_form", clear_on_submit=False):
                        col_input, col_btn = st.columns([5, 1])
                        with col_input:
                            query = st.text_input(
                                "Search Input",
                                value=st.session_state.candidate_search_query,
                                placeholder="Enter rank number or candidate ID (e.g. 1, 25, CAND_0018499)...",
                                key="candidate_search_query",
                                label_visibility="collapsed"
                            )
                        with col_btn:
                            submitted = st.form_submit_button("Search 🔍", use_container_width=True, type="primary")

                if submitted:
                    st.session_state.candidate_search_not_found = False
                    st.session_state.candidate_search_result = None
                    search_value = str(st.session_state.candidate_search_query).strip()
                    if search_value:
                        with st.spinner("Searching candidate..."):
                            normalized = search_value.lstrip("#").strip()
                            candidate_match = None

                            if normalized.isdigit():
                                candidate_match = df_ranked[df_ranked["rank"] == normalized]
                            if candidate_match is None or candidate_match.empty:
                                candidate_match = df_ranked[df_ranked["candidate_id"].str.lower() == normalized.lower()]
                            if candidate_match is None or candidate_match.empty:
                                candidate_match = df_ranked[df_ranked["candidate_id"].str.lower().str.contains(normalized.lower(), na=False)]
                            if candidate_match is None or candidate_match.empty:
                                candidate_match = df_ranked[df_ranked["rank"].str.contains(normalized, na=False)]

                            if candidate_match is not None and not candidate_match.empty:
                                st.session_state.candidate_search_result = candidate_match.iloc[0].to_dict()
                            else:
                                st.session_state.candidate_search_not_found = True
                    else:
                        st.warning("Please enter a rank number or candidate ID to search.")

                if st.session_state.candidate_search_not_found:
                    st.error("Candidate Not Found. Please try a different rank or ID.")

                candidate = st.session_state.candidate_search_result
                if candidate is not None:
                    skills = candidate.get("normalized_skills") or candidate.get("skills") or []
                    if isinstance(skills, list) and skills:
                        skills = ", ".join(str(s) for s in skills[:10])
                    else:
                        skills = "N/A"
                    summary = candidate.get("resume_summary") or candidate.get("summary") or candidate.get("profile_summary") or "No summary available."
                    strengths = candidate.get("strengths") or []
                    if isinstance(strengths, list):
                        strengths = ", ".join(str(s) for s in strengths[:5])
                    recommendation_text = candidate.get("overall_recommendation") or candidate.get("recommendation") or "No recommendation available."
                    score = candidate.get("final_score") or candidate.get("confidence_score") or "N/A"
                    from src.utils import get_candidate_company
                    comp = get_candidate_company(candidate)
                    current_company = "⚠ Company Not Available" if comp == "Unknown" else comp
                    weaknesses = candidate.get("weaknesses") or candidate.get("weakness") or []

                    def _profile_row(label, value):
                        return f"<div style='margin-bottom: 8px; font-size: 0.95rem;'><strong style='color: #94a3b8;'>{label}:</strong> <span style='color: #f1f5f9; margin-left: 8px;'>{value}</span></div>"

                    def _format_list(value):
                        if isinstance(value, (list, tuple)):
                            return ", ".join(str(v) for v in value if v)
                        return str(value) if value is not None else "N/A"

                    def _recommendation_label(text):
                        text = str(text or "").strip().lower()
                        if any(k in text for k in ["perfect", "excellent", "strong", "ideal", "top pick", "best fit", "highly recommend"]):
                            return "Perfect Match"
                        if any(k in text for k in ["good", "great", "strong match", "high match", "solid fit"]):
                            return "Good Match"
                        if any(k in text for k in ["moderate", "consider", "review", "evaluate", "fair fit"]):
                            return "Moderate"
                        if any(k in text for k in ["hold", "wait", "pending", "not now"]):
                            return "Hold"
                        if any(k in text for k in ["poor", "weak", "low", "risk", "concern", "not recommended"]):
                            return "Poor Fit"
                        return "Review Candidate"

                    recommendation_label = _recommendation_label(recommendation_text)
                    weaknesses_text = _format_list(weaknesses)

                    badge_color_map = {
                        "Perfect Match": ("#10b981", "#10b9811a"),
                        "Good Match": ("#3b82f6", "#3b82f61a"),
                        "Moderate": ("#f59e0b", "#f59e0b1a"),
                        "Hold": ("#94a3b8", "#94a3b81a"),
                        "Poor Fit": ("#ef4444", "#ef44441a")
                    }
                    badge_color, badge_bg = badge_color_map.get(recommendation_label, ("#a855f7", "#a855f71a"))
                    
                    skills_list = [s.strip() for s in skills.split(",") if s.strip()] if skills != "N/A" else []
                    skills_html = " ".join([f"<span style='background-color: #1e293b; color: #cbd5e1; border: 1px solid #475569; font-size: 0.8rem; padding: 4px 10px; border-radius: 4px; font-weight: 500; margin-right: 5px; margin-bottom: 5px; display: inline-block;'>{s}</span>" for s in skills_list]) if skills_list else "<span style='color: #64748b; font-style: italic;'>No skills specified</span>"
                    
                    rank_val = candidate.get('rank', 'N/A')
                    cand_id_val = candidate.get('candidate_id', 'Unknown')
                    role_val = candidate.get("current_title") or candidate.get("current_role") or "Unknown"
                    exp_val = f"{candidate.get('years_of_experience', 'N/A')} Years"
                    loc_val = candidate.get("location") or "Unknown"
                    
                    profile_card_html = f"""<div style="background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%); border: 1px solid #334155; border-radius: 12px; padding: 25px; margin-bottom: 20px; box-shadow: 0 10px 15px -3px rgba(0,0,0,0.3);">
<div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #334155; padding-bottom: 15px; margin-bottom: 20px;">
<div>
<h3 style="margin: 0; color: #f8fafc; font-size: 1.5rem; font-weight: 700;">🏆 Rank #{rank_val}</h3>
<span style="color: #94a3b8; font-size: 0.85rem; font-family: monospace; display: block; margin-top: 4px;">Candidate ID: {cand_id_val}</span>
</div>
<span style="background-color: {badge_bg}; color: {badge_color}; border: 1px solid {badge_color}; padding: 6px 14px; border-radius: 9999px; font-weight: 600; font-size: 0.85rem; text-transform: uppercase; letter-spacing: 0.05em;">
{recommendation_label}
</span>
</div>
<div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 20px; margin-bottom: 20px;">
<div style="background-color: #0f172a55; border: 1px solid #33415555; padding: 12px; border-radius: 8px;">
<div style="color: #94a3b8; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.05em; font-weight: 600; margin-bottom: 4px;">💼 Current Role</div>
<div style="color: #f1f5f9; font-size: 1rem; font-weight: 500;">{role_val}</div>
</div>
<div style="background-color: #0f172a55; border: 1px solid #33415555; padding: 12px; border-radius: 8px;">
<div style="color: #94a3b8; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.05em; font-weight: 600; margin-bottom: 4px;">🏢 Working Now</div>
<div style="color: #f1f5f9; font-size: 1rem; font-weight: 500;">{current_company}</div>
</div>
<div style="background-color: #0f172a55; border: 1px solid #33415555; padding: 12px; border-radius: 8px;">
<div style="color: #94a3b8; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.05em; font-weight: 600; margin-bottom: 4px;">⏳ Experience</div>
<div style="color: #f1f5f9; font-size: 1rem; font-weight: 500;">{exp_val}</div>
</div>
<div style="background-color: #0f172a55; border: 1px solid #33415555; padding: 12px; border-radius: 8px;">
<div style="color: #94a3b8; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.05em; font-weight: 600; margin-bottom: 4px;">📍 Location</div>
<div style="color: #f1f5f9; font-size: 1rem; font-weight: 500;">{loc_val}</div>
</div>
</div>
<div style="background-color: #0f172a55; border: 1px solid #33415555; padding: 15px; border-radius: 8px;">
<div style="color: #94a3b8; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.05em; font-weight: 600; margin-bottom: 10px;">🛠️ Skills</div>
<div style="line-height: 1.6;">
{skills_html}
</div>
</div>
</div>"""
                    st.markdown(profile_card_html, unsafe_allow_html=True)

                    with st.expander("Show detailed candidate insights"):
                        st.markdown(_profile_row("Recommendation", recommendation_label), unsafe_allow_html=True)
                        st.markdown(_profile_row("Recommendation Notes", recommendation_text), unsafe_allow_html=True)
                        if strengths:
                            st.markdown(_profile_row("Strengths", strengths), unsafe_allow_html=True)
                        if weaknesses_text:
                            st.markdown(_profile_row("Weaknesses / Risks", weaknesses_text), unsafe_allow_html=True)
                            # Compute and display skill gaps and potential skills (emerging / transferable)
                            job_intel = st.session_state.get("job_intel")
                            try:
                                skill_gap = compute_skill_gap(candidate, job_intel) if job_intel else {}
                            except Exception:
                                skill_gap = {}

                            def _format_gap_list(lst):
                                if not lst:
                                    return "None"
                                if isinstance(lst, (list, tuple)):
                                    return ", ".join(str(x) for x in lst[:8])
                                return str(lst)

                            if skill_gap:
                                missing = _format_gap_list(skill_gap.get("missing", []))
                                transferable = _format_gap_list(skill_gap.get("transferable", []))
                                emerging = _format_gap_list(skill_gap.get("emerging", []))
                                coverage = skill_gap.get("coverage_percentage")
                                match_pct = skill_gap.get("match_percentage")

                                st.markdown(_profile_row("Skill Gaps (Missing)", missing), unsafe_allow_html=True)
                                if transferable and transferable != "None":
                                    st.markdown(_profile_row("Transferable Skills", transferable), unsafe_allow_html=True)
                                if emerging and emerging != "None":
                                    st.markdown(_profile_row("Potential / Emerging Skills", emerging), unsafe_allow_html=True)
                                if coverage is not None:
                                    st.markdown(_profile_row("Skill Coverage", f"{coverage}%"), unsafe_allow_html=True)
                                if match_pct is not None:
                                    st.markdown(_profile_row("Skill Match %", f"{match_pct}%"), unsafe_allow_html=True)
                        st.markdown(f"<div class='candidate-resume-summary'><strong>Resume Summary</strong><br>{summary}</div>", unsafe_allow_html=True)


    st.session_state.diagnostics_metrics["render_time"] = pytime.time() - t_render_start

    reads = _CACHE_STATS.get("reads", 0)
    hits = _CACHE_STATS.get("hits", 0)
    cache_hit_rate = f"{(hits / reads) * 100.0:.1f}%" if reads > 0 else "100.0%"

    # Analysis Diagnostics Panel
    if DEBUG_MODE or st.session_state.get("debug_mode", False):
        with st.expander("📊 Analysis Diagnostics", expanded=False):
            col1, col2, col3, col4 = st.columns(4)
            
            with col1:
                st.metric("Candidates Loaded", f"{st.session_state.candidates_count:,}")
            
            with col2:
                ranked_count = len(st.session_state.get("ranked_candidates") or [])
                st.metric("Candidates Ranked", f"{ranked_count:,}")
            
            with col3:
                analysis_status = st.session_state.get("analysis_status")
                if analysis_status and hasattr(analysis_status, 'complete') and analysis_status.complete:
                    st.metric("Analysis Status", "✅ Complete")
                elif st.session_state.get("analysis_running"):
                    st.metric("Analysis Status", "⏳ Running")
                else:
                    st.metric("Analysis Status", "⚪ Not Started")
            
            with col4:
                st.metric("Fast Mode", "ACTIVE" if st.session_state.enterprise_mode_enabled else "OFF")
            
            # Detailed analysis metrics
            st.markdown("---")
            col1, col2, col3 = st.columns(3)
            
            with col1:
                st.markdown("**Performance Metrics**")
                st.write(f"- Render Time: {st.session_state.diagnostics_metrics['render_time']*1000:.0f}ms")
                st.write(f"- Search Time: {st.session_state.diagnostics_metrics['search_time']*1000:.0f}ms")
                st.write(f"- Filter Time: {st.session_state.diagnostics_metrics['filter_time']*1000:.0f}ms")
                st.write(f"- Memory Usage: {st.session_state.diagnostics_metrics['memory_usage_mb']:.1f} MB")
            
            with col2:
                st.markdown("**Cache Performance**")
                st.write(f"- Cache Hit Rate: {cache_hit_rate}")
                st.write(f"- Cache Reads: {reads}")
                st.write(f"- Cache Hits: {hits}")
            
            with col3:
                st.markdown("**Analysis Details**")
                stage_timings = st.session_state.get("analysis_stage_timings", {})
                if stage_timings:
                    st.write("**Stage Timings:**")
                    for stage, timing in stage_timings.items():
                        if timing is not None and isinstance(timing, dict):
                            duration = timing.get('duration_ms', 0)
                            if duration:
                                st.write(f"- {stage}: {duration:.0f}ms")
                
                funnel_metrics = st.session_state.get("funnel_metrics", {})
                if funnel_metrics:
                    st.write("**Funnel Metrics:**")
                    st.write(f"- Total: {funnel_metrics.get('total', 0)}")
                    st.write(f"- Filtered: {funnel_metrics.get('filtered', 0)}")
                    st.write(f"- Retrieved: {funnel_metrics.get('retrieved', 0)}")
                    st.write(f"- Scored: {funnel_metrics.get('scored', 0)}")
                    st.write(f"- Reasoned: {funnel_metrics.get('reasoned', 0)}")
            
            # Data Quality Report
            if st.session_state.get("data_quality_report"):
                st.markdown("---")
                st.markdown("**Data Quality Report**")
                quality = st.session_state.data_quality_report
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric("Total Candidates", quality.get("total_candidates", 0))
                    st.metric("Valid Records", quality.get("normalized_candidates", 0))
                with col2:
                    st.metric("Invalid Records", quality.get("invalid_records", 0))
                    st.metric("Missing IDs", quality.get("missing_candidate_id", 0))
                with col3:
                    st.metric("Problem Rate", f"{quality.get('problem_rate_percent', 0):.1f}%")
                    if quality.get("problem_rate_percent", 0) > 10:
                        st.warning("⚠️ High problem rate detected")
            
            # Last Analysis Error
            if st.session_state.get("last_analysis_error"):
                st.markdown("---")
                st.error(f"**Last Analysis Error:** {st.session_state.last_analysis_error}")
            
            # Analysis Debug Info
            if st.session_state.get("analysis_debug"):
                st.markdown("---")
                st.markdown("**Analysis Debug Info**")
                debug = st.session_state.analysis_debug
                st.json(debug)

def calculate_candidate_quality_index(candidate):
    """Calculate Candidate Quality Index (CQI) - 0-100 score."""
    score = 0
    
    # Semantic Match (0-20 points)
    semantic_score = candidate.get('semantic_score', 0)
    score += (semantic_score / 100) * 20
    
    # Experience Match (0-15 points)
    experience_score = candidate.get('experience_score', 0)
    score += (experience_score / 100) * 15
    
    # Behavior Score (0-15 points)
    behavior_score = candidate.get('behavior_score', 0)
    score += (behavior_score / 100) * 15
    
    # Confidence Score (0-15 points)
    confidence_score = candidate.get('confidence_score', 0)
    score += (confidence_score / 100) * 15
    
    # Hiring Readiness (0-10 points)
    readiness_score = calculate_hiring_readiness_score(candidate)
    score += (readiness_score / 100) * 10
    
    # Skill Alignment (0-15 points)
    skills = candidate.get('normalized_skills', [])
    skill_score = min(len(skills) / 10, 1) * 15
    score += skill_score
    
    # Profile Completeness (0-10 points)
    completeness = 0
    if candidate.get('current_title'): completeness += 2
    from src.utils import get_candidate_company
    if get_candidate_company(candidate) != "Unknown": completeness += 2
    if candidate.get('location'): completeness += 2
    if candidate.get('years_of_experience', 0) > 0: completeness += 2
    if len(skills) > 0: completeness += 2
    score += completeness
    
    return min(score, 100)


def get_cqi_category(score):
    """Get CQI category based on score."""
    if score >= 90:
        return "Elite"
    elif score >= 80:
        return "Excellent"
    elif score >= 70:
        return "Strong"
    elif score >= 60:
        return "Good"
    elif score >= 50:
        return "Average"
    else:
        return "Weak"


def calculate_hiring_readiness_score(candidate):
    """Calculate hiring readiness score (0-100)."""
    score = 0
    
    # Open to work
    if candidate.get('open_to_work', False):
        score += 20
    
    # Notice period
    notice_period = candidate.get('notice_period_days', 999)
    if notice_period <= 30:
        score += 30
    elif notice_period <= 60:
        score += 20
    elif notice_period <= 90:
        score += 10
    
    # Response rate
    response_rate = candidate.get('response_rate', 0)
    score += (response_rate / 100) * 20
    
    # Profile completeness
    skills = candidate.get('normalized_skills', [])
    if len(skills) >= 5:
        score += 15
    elif len(skills) >= 3:
        score += 10
    
    # Experience match
    experience = candidate.get('years_of_experience', 0)
    if 2 <= experience <= 10:
        score += 15
    
    return min(score, 100)


def calculate_hiring_risk_scores():
    """Calculate hiring risk scores for all candidates."""
    risk_scores = []
    
    for candidate in st.session_state.lightweight_index:
        risk_score = 0
        risk_factors = []
        
        # Notice period risk
        notice_period = candidate.get('notice_period_days', 0)
        if notice_period > 90:
            risk_score += 30
            risk_factors.append(f"Long notice period ({notice_period} days)")
        elif notice_period > 60:
            risk_score += 15
            risk_factors.append(f"Moderate notice period ({notice_period} days)")
        
        # Response rate risk
        response_rate = candidate.get('response_rate', 0)
        if response_rate < 30:
            risk_score += 25
            risk_factors.append("Low recruiter response rate")
        elif response_rate < 50:
            risk_score += 10
            risk_factors.append("Moderate recruiter response rate")
        
        # Profile completeness risk
        skills = candidate.get('normalized_skills', [])
        if len(skills) < 3:
            risk_score += 20
            risk_factors.append("Limited skill information")
        
        # Experience risk
        experience = candidate.get('years_of_experience', 0)
        if experience < 1:
            risk_score += 15
            risk_factors.append("Very limited experience")
        
        # Determine risk category
        if risk_score >= 50:
            risk_category = "High Risk"
        elif risk_score >= 25:
            risk_category = "Medium Risk"
        else:
            risk_category = "Low Risk"
        
        risk_scores.append({
            'candidate_id': candidate.get('candidate_id', 'Unknown'),
            'risk_score': risk_score,
            'risk_category': risk_category,
            'risk_factors': risk_factors
        })
    
    return risk_scores


def calculate_executive_insights():
    """Calculate executive AI insights."""
    total_candidates = len(st.session_state.get("lightweight_index", []))
    
    # Candidate Quality Index
    ranked_candidates = st.session_state.get("ranked_candidates")
    if ranked_candidates and len(ranked_candidates) > 0:
        avg_score = sum(c.get('final_score', 0) for c in ranked_candidates) / len(ranked_candidates)
        candidate_quality_index = avg_score
    else:
        candidate_quality_index = 0
    
    # Talent Availability Score
    lightweight_index = st.session_state.get("lightweight_index", [])
    open_to_work = sum(1 for c in lightweight_index if c.get('open_to_work', False))
    talent_availability = (open_to_work / total_candidates * 100) if total_candidates > 0 else 0
    
    # Skill Supply Index
    dataset_stats = st.session_state.get("dataset_stats")
    if dataset_stats and isinstance(dataset_stats, dict) and dataset_stats.get("skill_frequency"):
        total_skills = len(dataset_stats["skill_frequency"])
        skill_supply_index = total_skills / total_candidates if total_candidates > 0 else 0
    else:
        skill_supply_index = 0
    
    # Market Competitiveness Score
    if ranked_candidates and len(ranked_candidates) > 0:
        high_scores = sum(1 for c in ranked_candidates if c.get('final_score', 0) > 70)
        market_competitiveness = (high_scores / len(ranked_candidates) * 100)
    else:
        market_competitiveness = 0
    
    # Leadership Availability Index
    leadership_candidates = sum(1 for c in lightweight_index if c.get('years_of_experience', 0) >= 10)
    leadership_availability = (leadership_candidates / total_candidates * 100) if total_candidates > 0 else 0
    
    # Hiring Readiness Index
    ready_candidates = sum(1 for c in lightweight_index if c.get('notice_period_days', 999) <= 30)
    hiring_readiness = (ready_candidates / total_candidates * 100) if total_candidates > 0 else 0
    
    return {
        'candidate_quality_index': candidate_quality_index,
        'talent_availability_score': talent_availability,
        'skill_supply_index': skill_supply_index,
        'market_competitiveness_score': market_competitiveness,
        'leadership_availability_index': leadership_availability,
        'hiring_readiness_index': hiring_readiness
    }


def calculate_talent_supply_intelligence():
    """Calculate talent supply intelligence indices."""
    if not st.session_state.lightweight_index:
        return {}
    
    total_candidates = len(st.session_state.lightweight_index)
    
    # Skill Availability Index
    dataset_stats = st.session_state.get("dataset_stats")
    if dataset_stats and dataset_stats.get("skill_frequency"):
        skill_freq = dataset_stats["skill_frequency"]
        skill_availability = len(skill_freq) / total_candidates if total_candidates > 0 else 0
    else:
        skill_availability = 0
    
    # Role Availability Index
    roles = set(c.get('current_title', '') for c in st.session_state.lightweight_index if c.get('current_title'))
    role_availability = len(roles) / total_candidates if total_candidates > 0 else 0
    
    # Location Availability Index
    locations = set(c.get('location', '') for c in st.session_state.lightweight_index if c.get('location'))
    location_availability = len(locations) / total_candidates if total_candidates > 0 else 0
    
    # Leadership Availability Index
    leadership_candidates = sum(1 for c in st.session_state.lightweight_index if c.get('years_of_experience', 0) >= 10)
    leadership_availability = (leadership_candidates / total_candidates * 100) if total_candidates > 0 else 0
    
    # Candidate Supply Score
    candidate_supply = total_candidates / 1000  # Normalized by 1000
    
    # Talent Density Score
    talent_density = (skill_availability + role_availability + location_availability) / 3
    
    # Recruiter Reachability Score
    open_to_work = sum(1 for c in st.session_state.lightweight_index if c.get('open_to_work', False))
    reachability = (open_to_work / total_candidates * 100) if total_candidates > 0 else 0
    
    # Market Readiness Score
    ready_candidates = sum(1 for c in st.session_state.lightweight_index if c.get('notice_period_days', 999) <= 30)
    market_readiness = (ready_candidates / total_candidates * 100) if total_candidates > 0 else 0
    
    return {
        'skill_availability_index': skill_availability * 100,
        'role_availability_index': role_availability * 100,
        'location_availability_index': location_availability * 100,
        'leadership_availability_index': leadership_availability,
        'candidate_supply_score': candidate_supply,
        'talent_density_score': talent_density * 100,
        'recruiter_reachability_score': reachability,
        'market_readiness_score': market_readiness
    }


def calculate_skill_scarcity_analysis():
    """Calculate skill scarcity analysis."""
    dataset_stats = st.session_state.get("dataset_stats")
    if not dataset_stats or not dataset_stats.get("skill_frequency"):
        return {}
    
    skill_freq = dataset_stats["skill_frequency"]
    total_candidates = len(st.session_state.lightweight_index)
    
    scarcity_analysis = {}
    
    for skill, count in skill_freq.items():
        # Scarcity Score (inverse of frequency)
        scarcity_score = (1 - (count / total_candidates)) * 100
        
        # Market Demand Score (based on skill importance)
        demand_score = 50  # Default, can be enhanced with JD analysis
        
        # Supply Score
        supply_score = (count / total_candidates) * 100
        
        # Competition Score
        competition_score = (count / total_candidates) * 100
        
        scarcity_analysis[skill] = {
            'scarcity_score': scarcity_score,
            'market_demand_score': demand_score,
            'supply_score': supply_score,
            'competition_score': competition_score
        }
    
    return scarcity_analysis


def generate_executive_ai_insights():
    """Generate AI-powered executive insights."""
    insights = []
    
    # Hiring Opportunities
    open_to_work = sum(1 for c in st.session_state.lightweight_index if c.get('open_to_work', False))
    if open_to_work > 100:
        insights.append({
            'type': 'opportunity',
            'title': f'{open_to_work} Candidates Open to Work',
            'description': 'Large pool of actively available candidates ready for immediate engagement.'
        })
    
    # Talent Risks
    risk_scores = calculate_hiring_risk_scores()
    high_risk = sum(1 for r in risk_scores if r['risk_category'] == 'High Risk')
    if high_risk > len(risk_scores) * 0.3:
        insights.append({
            'type': 'risk',
            'title': f'{high_risk} High-Risk Candidates',
            'description': 'Significant portion of candidates have hiring risks. Review notice periods and response rates.'
        })
    
    # Candidate Availability
    ready_candidates = sum(1 for c in st.session_state.lightweight_index if c.get('notice_period_days', 999) <= 30)
    if ready_candidates > 50:
        insights.append({
            'type': 'availability',
            'title': f'{ready_candidates} Ready to Join',
            'description': 'Strong pipeline of candidates available for immediate hiring.'
        })
    
    # Market Trends
    dataset_stats = st.session_state.get("dataset_stats")
    if dataset_stats and dataset_stats.get("skill_frequency"):
        top_skill = max(dataset_stats["skill_frequency"].items(), key=lambda x: x[1])
        insights.append({
            'type': 'trend',
            'title': f'Top Skill: {top_skill[0]}',
            'description': f'{top_skill[1]} candidates have this skill. Consider this in your hiring strategy.'
        })
    
    # Skill Shortages
    scarcity_analysis = calculate_skill_scarcity_analysis()
    rare_skills = [skill for skill, data in scarcity_analysis.items() if data['scarcity_score'] > 80]
    if rare_skills:
        insights.append({
            'type': 'shortage',
            'title': f'{len(rare_skills)} Rare Skills Identified',
            'description': f'Rare skills include: {", ".join(rare_skills[:3])}. These may require specialized sourcing.'
        })
    
    return insights


def calculate_recruiter_kpis():
    """Calculate recruiter productivity KPIs."""
    kpis = {}
    
    # Candidates Reviewed
    kpis['candidates_reviewed'] = len(st.session_state.lightweight_index)
    
    # Candidates Ranked
    if is_ranking_active():
        kpis['candidates_ranked'] = len(st.session_state.ranked_candidates)
    else:
        kpis['candidates_ranked'] = 0
    
    # Candidates Shortlisted
    total_shortlisted = sum(len(candidates) for candidates in st.session_state.shortlists.values())
    kpis['candidates_shortlisted'] = total_shortlisted
    
    # Candidates Contacted (simulated)
    kpis['candidates_contacted'] = total_shortlisted // 2  # Assume 50% of shortlisted are contacted
    
    # Response Rate (simulated)
    kpis['response_rate'] = 35.0  # Default industry average
    
    # Interview Conversion Rate (simulated)
    kpis['interview_conversion_rate'] = 25.0  # Default industry average
    
    # Offer Conversion Rate (simulated)
    kpis['offer_conversion_rate'] = 15.0  # Default industry average
    
    # Hiring Success Rate (simulated)
    kpis['hiring_success_rate'] = 10.0  # Default industry average
    
    # Average Time to Shortlist (simulated)
    kpis['avg_time_to_shortlist'] = 3.0  # Days
    
    # Average Time to Hire (simulated)
    kpis['avg_time_to_hire'] = 30.0  # Days
    
    return kpis


def generate_executive_summary():
    """Generate executive summary for boardroom presentations."""
    total_candidates = len(st.session_state.lightweight_index)
    executive_insights = calculate_executive_insights()
    talent_supply = calculate_talent_supply_intelligence()
    
    summary = f"""
# Executive Talent Intelligence Summary

## Talent Pool Overview
- **Total Candidates**: {total_candidates:,}
- **Open To Work**: {talent_supply.get('recruiter_reachability_score', 0):.1f}%
- **Leadership Availability**: {talent_supply.get('leadership_availability_index', 0):.1f}%
- **Market Readiness**: {talent_supply.get('market_readiness_score', 0):.1f}%

## Key Insights
"""
    
    for insight in executive_insights[:5]:
        summary += f"- **{insight['title']}**: {insight['description']}\n"
    
    summary += f"""
## Recommendations
- Focus on candidates with high hiring readiness scores
- Leverage talent pools for specialized skill sourcing
- Monitor skill scarcity trends for strategic hiring
- Use AI insights to optimize recruitment pipeline

## Performance Metrics
- Candidate Quality Index: {talent_supply.get('talent_density_score', 0):.1f}/100
- Talent Supply Score: {talent_supply.get('candidate_supply_score', 0):.1f}
- Recruiter Reachability: {talent_supply.get('recruiter_reachability_score', 0):.1f}%
"""
    
    return summary


def export_to_excel(data, filename="export.xlsx"):
    """Export data to Excel format with multiple sheets."""
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils.dataframe import dataframe_to_rows
        from io import BytesIO
        
        wb = openpyxl.Workbook()
        
        # Sheet 1: Candidate Rankings
        ranked_df = st.session_state.get("ranked_df")
        if ranked_df is not None and isinstance(ranked_df, pd.DataFrame) and not ranked_df.empty:
            ws1 = wb.active
            if ws1 is not None:
                ws1.title = "Rankings"
                for r in dataframe_to_rows(ranked_df, index=False, header=True):
                    ws1.append(r)
        
        # Sheet 2: Skills Analysis
        dataset_stats = st.session_state.get("dataset_stats")
        if dataset_stats and isinstance(dataset_stats, dict):
            ws2 = wb.create_sheet("Skills")
            skill_freq = dataset_stats.get("skill_frequency", {})
            if skill_freq:
                ws2.append(["Skill", "Count"])
                for skill, count in skill_freq.items():
                    ws2.append([skill, count])
        
        # Sheet 3: Insights
        executive_insights = calculate_executive_insights() or []
        if executive_insights:
            ws3 = wb.create_sheet("Insights")
            if ws3 is not None:
                ws3.append(["Type", "Title", "Description"])
                for insight in executive_insights:
                    if isinstance(insight, dict):
                        ws3.append([insight.get('type', ''), insight.get('title', ''), insight.get('description', '')])
        
        # Save to bytes
        output = BytesIO()
        wb.save(output)
        output.seek(0)
        return output.getvalue()
    except ImportError:
        return None


def export_to_json(data, filename="export.json"):
    """Export data to JSON format."""
    import json
    from io import BytesIO
    
    if is_ranking_active() and st.session_state.ranked_candidates:
        export_data = {
            "candidates": st.session_state.ranked_candidates,
            "job_intelligence": st.session_state.get("job_intel", {}),
            "funnel_metrics": st.session_state.get("funnel_metrics", {}),
            "export_date": str(pd.Timestamp.now())
        }
    else:
        export_data = {
            "candidates": st.session_state.lightweight_index,
            "export_date": str(pd.Timestamp.now())
        }
    
    output = BytesIO()
    output.write(json.dumps(export_data, indent=2, default=str).encode('utf-8'))
    output.seek(0)
    return output.getvalue()


def export_to_jsonl(data, filename="export.jsonl"):
    """Export data to JSONL format."""
    import json
    from io import BytesIO
    
    output = BytesIO()
    
    if is_ranking_active() and st.session_state.ranked_candidates:
        for candidate in st.session_state.ranked_candidates:
            output.write((json.dumps(candidate, default=str) + "\n").encode('utf-8'))
    else:
        for candidate in st.session_state.lightweight_index:
            output.write((json.dumps(candidate, default=str) + "\n").encode('utf-8'))
    
    output.seek(0)
    return output.getvalue()


def export_to_pdf(data, filename="export.pdf"):
    """Export data to PDF format."""
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.lib import colors
        from io import BytesIO
        
        output = BytesIO()
        doc = SimpleDocTemplate(output, pagesize=letter)
        styles = getSampleStyleSheet()
        story = []
        
        # Title
        story.append(Paragraph("Executive Talent Intelligence Report", styles['Title']))
        story.append(Spacer(1, 12))
        
        # Summary
        story.append(Paragraph("Executive Summary", styles['Heading2']))
        story.append(Spacer(1, 12))
        
        # Add data table if rankings exist
        if is_ranking_active() and st.session_state.ranked_df is not None:
            data_table = []
            headers = list(st.session_state.ranked_df.columns)[:10]
            data_table.append(headers)
            for _, row in st.session_state.ranked_df.head(20).iterrows():
                data_table.append([str(row.get(col, '')) for col in headers])
            
            table = Table(data_table)
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 14),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            story.append(table)
        
        doc.build(story)
        output.seek(0)
        return output.getvalue()
    except ImportError:
        return None


def render_virtualized_table(data, page_size=50, key_prefix="table"):
    """Render a virtualized table with pagination for large datasets."""
    total_items = len(data)
    total_pages = (total_items + page_size - 1) // page_size
    
    # Initialize page in session state
    page_key = f"{key_prefix}_page"
    if page_key not in st.session_state:
        st.session_state[page_key] = 1
    
    current_page = st.session_state.get(page_key, 1)
    current_page = max(1, min(current_page, total_pages if total_pages >= 1 else 1))
    st.session_state[page_key] = current_page
    
    # Page navigation
    col_page1, col_page2, col_page3 = st.columns([1, 2, 1])
    
    with col_page1:
        if st.button("⬅️ Previous", key=f"{key_prefix}_prev", disabled=current_page <= 1):
            st.session_state[page_key] = current_page - 1
            st.rerun()
    
    with col_page2:
        st.markdown(f"<div style='text-align: center; padding: 10px;'>Page {current_page} of {total_pages} ({total_items:,} total)</div>", unsafe_allow_html=True)
    
    with col_page3:
        if st.button("Next ➡️", key=f"{key_prefix}_next", disabled=current_page >= total_pages):
            st.session_state[page_key] = current_page + 1
            st.rerun()
    
    # Get current page data
    start_idx = (current_page - 1) * page_size
    end_idx = min(start_idx + page_size, total_items)
    page_data = data[start_idx:end_idx]
    
    return page_data


def build_search_indexes(lightweight_index):
    """Build search indexes for fast lookups."""
    if not lightweight_index:
        return {}
    
    indexes = {
        "candidate_id": {},
        "skill": {},
        "role": {},
        "location": {},
        "company": {}
    }
    
    for idx, candidate in enumerate(lightweight_index):
        # Candidate ID index
        candidate_id = candidate.get('candidate_id', f"candidate_{idx}")
        indexes["candidate_id"][candidate_id] = idx
        
        # Skill index
        for skill in candidate.get('normalized_skills', []):
            if skill not in indexes["skill"]:
                indexes["skill"][skill] = []
            indexes["skill"][skill].append(idx)
        
        # Role index
        role = candidate.get('current_title', '')
        if role:
            if role not in indexes["role"]:
                indexes["role"][role] = []
            indexes["role"][role].append(idx)
        
        # Location index
        location = candidate.get('location', '')
        if location:
            if location not in indexes["location"]:
                indexes["location"][location] = []
            indexes["location"][location].append(idx)
        
        # Company index
        company = candidate.get('current_company', '')
        if company:
            if company not in indexes["company"]:
                indexes["company"][company] = []
            indexes["company"][company].append(idx)
    
    return indexes


def optimize_session_state():
    """Optimize session state by removing unused data."""
    # Remove old rankings if new ones exist
    if st.session_state.get("ranked_candidates") and st.session_state.get("old_ranked_candidates"):
        if len(st.session_state.ranked_candidates) > 0:
            st.session_state.pop("old_ranked_candidates", None)
    
    # Remove temporary analysis data
    if st.session_state.get("analysis_complete"):
        st.session_state.pop("analysis_status", None)
    
    return True


# ==================================================
# V5.5 HELPER FUNCTIONS
# ==================================================

def process_copilot_query(prompt: str) -> str:
    """Process AI Copilot queries with intent understanding."""
    prompt_lower = prompt.lower()
    
    # Intent detection and response generation
    if "strongest" in prompt_lower or "top" in prompt_lower:
        if is_ranking_active() and st.session_state.ranked_candidates:
            top_candidates = st.session_state.ranked_candidates[:5]
            response = "Here are the strongest candidates:\n\n"
            from src.utils import get_candidate_company
            for idx, cand in enumerate(top_candidates):
                response += f"{idx+1}. **{cand.get('candidate_id', 'Unknown')}** - Score: {cand.get('final_score', 0):.1f}\n"
                comp = get_candidate_company(cand)
                comp_disp = "⚠ Company Not Available" if comp == "Unknown" else comp
                response += f"   - {cand.get('current_title', 'Unknown')} at {comp_disp}\n"
                response += f"   - Skills: {', '.join(cand.get('normalized_skills', [])[:3])}\n\n"
            return response
        else:
            return "Please generate AI rankings first to identify the strongest candidates."
    
    elif "hidden gems" in prompt_lower:
        if is_ranking_active():
            hidden_gems = [c for c in st.session_state.ranked_candidates if c.get('final_score', 0) > 70 and c.get('years_of_experience', 0) < 5]
            if hidden_gems:
                response = f"Found {len(hidden_gems)} hidden gems (high score, low experience):\n\n"
                for cand in hidden_gems[:5]:
                    response += f"- **{cand.get('candidate_id', 'Unknown')}** - Score: {cand.get('final_score', 0):.1f}, Experience: {cand.get('years_of_experience', 0)} years\n"
                return response
            else:
                return "No hidden gems found in current dataset."
        else:
            return "Please generate AI rankings first to identify hidden gems."
    
    elif "ready to join" in prompt_lower or "immediate" in prompt_lower:
        fast_joiners = [c for c in st.session_state.lightweight_index if c.get('notice_period_days', 999) <= 30]
        if fast_joiners:
            response = f"Found {len(fast_joiners)} candidates ready to join immediately (≤30 days notice):\n\n"
            for cand in fast_joiners[:5]:
                response += f"- **{cand.get('candidate_id', 'Unknown')}** - Notice: {cand.get('notice_period_days', 'N/A')} days\n"
            return response
        else:
            return "No candidates ready to join immediately found."
    
    elif "30-day" in prompt_lower or "30 day" in prompt_lower:
        fast_joiners = [c for c in st.session_state.lightweight_index if c.get('notice_period_days', 999) <= 30]
        response = f"Found {len(fast_joiners)} candidates with less than 30-day notice periods.\n\n"
        for cand in fast_joiners[:5]:
            response += f"- **{cand.get('candidate_id', 'Unknown')}** - Notice: {cand.get('notice_period_days', 'N/A')} days\n"
        return response
    
    elif "nlp" in prompt_lower:
        nlp_candidates = [c for c in st.session_state.lightweight_index if 'nlp' in ' '.join(c.get('normalized_skills', [])).lower()]
        if nlp_candidates:
            response = f"Found {len(nlp_candidates)} candidates with NLP experience:\n\n"
            for cand in nlp_candidates[:5]:
                response += f"- **{cand.get('candidate_id', 'Unknown')}** - {cand.get('current_title', 'Unknown')}\n"
            return response
        else:
            return "No candidates with NLP experience found."
    
    elif "vector search" in prompt_lower or "vector" in prompt_lower:
        vector_candidates = [c for c in st.session_state.lightweight_index if any('vector' in skill.lower() for skill in c.get('normalized_skills', []))]
        if vector_candidates:
            response = f"Found {len(vector_candidates)} candidates with Vector Search experience:\n\n"
            for cand in vector_candidates[:5]:
                response += f"- **{cand.get('candidate_id', 'Unknown')}** - {cand.get('current_title', 'Unknown')}\n"
            return response
        else:
            return "No candidates with Vector Search experience found."
    
    elif "faiss" in prompt_lower:
        faiss_candidates = [c for c in st.session_state.lightweight_index if any('faiss' in skill.lower() for skill in c.get('normalized_skills', []))]
        if faiss_candidates:
            response = f"Found {len(faiss_candidates)} candidates with FAISS experience:\n\n"
            for cand in faiss_candidates[:5]:
                response += f"- **{cand.get('candidate_id', 'Unknown')}** - {cand.get('current_title', 'Unknown')}\n"
            return response
        else:
            return "No candidates with FAISS experience found."
    
    elif "leadership" in prompt_lower:
        leadership_candidates = [c for c in st.session_state.lightweight_index if c.get('years_of_experience', 0) >= 10]
        if leadership_candidates:
            response = f"Found {len(leadership_candidates)} candidates with leadership experience (10+ years):\n\n"
            for cand in leadership_candidates[:5]:
                response += f"- **{cand.get('candidate_id', 'Unknown')}** - Experience: {cand.get('years_of_experience', 0)} years\n"
            return response
        else:
            return "No candidates with leadership experience found."
    
    elif "startup" in prompt_lower:
        from src.utils import get_candidate_company
        startup_candidates = [c for c in st.session_state.lightweight_index if 'startup' in get_candidate_company(c).lower()]
        if startup_candidates:
            response = f"Found {len(startup_candidates)} candidates from startup backgrounds:\n\n"
            for cand in startup_candidates[:5]:
                comp = get_candidate_company(cand)
                comp_disp = "⚠ Company Not Available" if comp == "Unknown" else comp
                response += f"- **{cand.get('candidate_id', 'Unknown')}** - {comp_disp}\n"
            return response
        else:
            return "No candidates from startup backgrounds found."
    
    elif "product" in prompt_lower:
        from src.utils import get_candidate_company
        product_candidates = [c for c in st.session_state.lightweight_index if 'product' in get_candidate_company(c).lower()]
        if product_candidates:
            response = f"Found {len(product_candidates)} candidates from product companies:\n\n"
            for cand in product_candidates[:5]:
                comp = get_candidate_company(cand)
                comp_disp = "⚠ Company Not Available" if comp == "Unknown" else comp
                response += f"- **{cand.get('candidate_id', 'Unknown')}** - {comp_disp}\n"
            return response
        else:
            return "No candidates from product companies found."
    
    elif "similar to" in prompt_lower:
        response = "To find similar candidates, please use the Talent Discovery section's 'Similar Candidates' feature, or specify which candidate you want to find similar talent for."
        return response
    
    elif "explain ranking" in prompt_lower or "why" in prompt_lower:
        if is_ranking_active():
            response = "Rankings are based on multiple factors:\n\n"
            response += "- **Semantic Score**: How well the candidate's profile matches the job description\n"
            response += "- **Experience Score**: Alignment of years of experience with requirements\n"
            response += "- **Skill Score**: Coverage of required skills\n"
            response += "- **Behavior Score**: Soft skills and cultural fit indicators\n"
            response += "- **Confidence Score**: Overall confidence in the match\n\n"
            response += "The final score is a weighted combination of these factors."
            return response
        else:
            return "Please generate AI rankings first to see ranking explanations."
    
    elif "recruiter notes" in prompt_lower or "notes" in prompt_lower:
        response = "To generate recruiter notes for a specific candidate, please select a candidate in the Candidate Explorer or Rankings section and use the note-taking feature."
        return response
    
    elif "interview questions" in prompt_lower:
        response = "To generate interview questions, please use the Interview Preparation Center and select a candidate."
        return response
    
    elif "outreach" in prompt_lower or "message" in prompt_lower:
        response = "To generate personalized outreach messages, please use the Outreach Studio and select a candidate."
        return response
    
    elif "shortlist" in prompt_lower:
        if st.session_state.shortlists:
            total_shortlisted = sum(len(candidates) for candidates in st.session_state.shortlists.values())
            response = f"Current shortlist status:\n\n"
            response += f"- Total shortlists: {len(st.session_state.shortlists)}\n"
            response += f"- Total shortlisted candidates: {total_shortlisted}\n\n"
            for shortlist_name, candidates in st.session_state.shortlists.items():
                response += f"- **{shortlist_name}**: {len(candidates)} candidates\n"
            return response
        else:
            return "No shortlists created yet."
    
    else:
        return "I can help you find candidates, explain rankings, generate insights, and more. Try asking about:\n\n- Strongest candidates\n- Hidden gems\n- Candidates ready to join\n- Candidates with specific skills (NLP, Vector Search, FAISS, etc.)\n- Leadership experience\n- Startup backgrounds\n- Ranking explanations\n- Shortlist status"


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        st.exception(e)
