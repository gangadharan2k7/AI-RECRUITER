"""
Shared utilities: logging, normalization, caching, and helpers.
"""

import hashlib
import json
import logging
import os
import pickle
from datetime import datetime, date
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import numpy as np

# Project root (parent of src/)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUTS_DIR = PROJECT_ROOT / "outputs"

OUTPUTS_DIR.mkdir(exist_ok=True)


def setup_logging(name: str = "ai_recruiter", level: int = logging.INFO) -> logging.Logger:
    """Configure and return a module logger."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(name)s | %(levelname)s | %(message)s")
        )
        logger.addHandler(handler)
        logger.setLevel(level)
    return logger


logger = setup_logging()


def normalize_score(value, min_val: float = 0.0, max_val: float = 100.0):
    """Clamp and normalize value(s) to 0-100 range. Accepts scalars or numpy arrays."""
    if max_val == min_val:
        result = 50.0
    else:
        normalized = (value - min_val) / (max_val - min_val) * 100.0
        result = np.clip(normalized, 0.0, 100.0)
    if isinstance(result, np.ndarray):
        return result.astype(float)
    return float(result)


def safe_float(value: Any, default: float = 0.0) -> float:
    """Safely convert value to float."""
    try:
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def safe_int(value: Any, default: int = 0) -> int:
    """Safely convert value to int."""
    try:
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return default
        return int(float(value))
    except (TypeError, ValueError):
        return default


def safe_bool(value: Any, default: bool = False) -> bool:
    """Safely convert value to bool."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.lower() in ("true", "1", "yes", "y")
    return default


def parse_date(value: Any) -> Optional[date]:
    """Parse date from string or datetime."""
    if value is None:
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, datetime):
        return value.date()
    try:
        return datetime.strptime(str(value).strip()[:10], "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def days_since(date_val: Optional[date], reference: Optional[date] = None) -> Optional[int]:
    """Return days between date_val and reference (default today)."""
    if date_val is None:
        return None
    ref = reference or date.today()
    return (ref - date_val).days


def text_hash(text: str) -> str:
    """Generate SHA256 hash for cache keys."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


_GLOBAL_MEM_CACHE = {}

def get_session_cache() -> dict:
    """Get the session-specific cache dictionary. Falls back to a global dictionary if Streamlit is not active."""
    try:
        import streamlit as st
        # Check if streamlit runtime is active and session_state is accessible
        if st.runtime.exists():
            session_cache = st.session_state.get("_session_cache")
            if not isinstance(session_cache, dict):
                session_cache = {}
                setattr(st.session_state, "_session_cache", session_cache)
            return session_cache
    except Exception:
        pass
    return _GLOBAL_MEM_CACHE


_CACHE_STATS = {"hits": 0, "reads": 0}


def load_cache(cache_key: str) -> Optional[Any]:
    """Load object from in-memory cache."""
    cache = get_session_cache()
    _CACHE_STATS["reads"] += 1
    val = cache.get(cache_key)
    if val is not None:
        _CACHE_STATS["hits"] += 1
    return val


def save_cache(cache_key: str, data: Any) -> None:
    """Save object to in-memory cache."""
    cache = get_session_cache()
    cache[cache_key] = data


def enforce_memory_limits(current_jd_hash: Optional[str] = None, current_cand_hash: Optional[str] = None):
    """
    Keeps only the current JD, latest candidate dataset, and latest ranking results
    to prevent RAM accumulation, especially if system RAM usage is high.
    """
    import gc
    try:
        cache = get_session_cache()
        # Collect all keys to delete
        keys_to_delete = []
        for key in list(cache.keys()):
            # Keep current JD embedding
            if current_jd_hash and "jd_" in key and current_jd_hash not in key:
                keys_to_delete.append(key)
            # Keep current candidate embeddings
            elif current_cand_hash and "faiss_" in key and current_cand_hash not in key:
                keys_to_delete.append(key)
            elif current_cand_hash and "cand_list_" in key and current_cand_hash not in key:
                keys_to_delete.append(key)
            elif current_cand_hash and "stats_" in key and current_cand_hash not in key:
                keys_to_delete.append(key)
        
        for k in keys_to_delete:
            cache.pop(k, None)
            
        # Check system RAM usage via psutil if available
        try:
            import psutil
            if psutil.virtual_memory().percent > 85.0:
                # Clear all individual candidate embeddings from cache if RAM is low
                for key in list(cache.keys()):
                    if "emb_cand_" in key:
                        cache.pop(key, None)
        except Exception:
            pass
            
        gc.collect()
    except Exception:
        pass


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Compute cosine similarity between two vectors."""
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))


def batch_cosine_similarity(matrix: np.ndarray, vector: np.ndarray) -> np.ndarray:
    """Compute cosine similarity between each row in matrix and vector."""
    norms = np.linalg.norm(matrix, axis=1)
    v_norm = np.linalg.norm(vector)
    if v_norm == 0:
        return np.zeros(len(matrix))
    dots = matrix @ vector
    denom = norms * v_norm
    denom = np.where(denom == 0, 1e-10, denom)
    return dots / denom


def ensure_list(value: Any) -> List[Any]:
    """Ensure value is a list."""
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def flatten_text(parts: List[str]) -> str:
    """Join non-empty text parts with spaces."""
    return " ".join(p.strip() for p in parts if p and str(p).strip())


def get_nested(d: Dict, *keys, default=None) -> Any:
    """Safely get nested dictionary values."""
    current = d
    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key, default)
        if current is None:
            return default
    return current


def safe_get(candidate: Dict[str, Any], field: str, default: Any = None) -> Any:
    """
    Safely retrieves a field value from a candidate dictionary, checking:
    1. Direct candidate[field]
    2. candidate["profile"][field] (if profile is a dict)
    3. Alternative field names at top-level or under profile
    """
    if not isinstance(candidate, dict):
        return default
        
    # Define alternatives mapping
    alternatives = {
        "current_role": ["current_title", "currentRole", "currentTitle", "role_title", "title", "position", "job_title", "currentTitle", "jobTitle", "designation", "role"],
        "current_title": ["current_role", "currentRole", "currentTitle", "role_title", "title", "position", "job_title", "currentTitle", "jobTitle", "designation", "role"],
        "headline": ["profile_headline", "profileHeadline", "summary", "profile_summary", "about", "bio"],
        "profile_headline": ["headline", "profileHeadline", "summary", "profile_summary", "about", "bio"],
        "summary": ["profile_summary", "bio", "about", "description"],
        "location": ["country", "region", "city"],
        "country": ["location", "region"],
        "years_of_experience": ["experience_years", "yoe", "experienceYears", "yearsOfExperience", "total_experience_years", "total_experience", "totalExperience", "years_experience"],
        "skills": ["normalized_skills", "skill_tags", "skillTags", "skill_list", "technical_skills", "skillSet"],
        "education": ["educations", "academic", "academics", "schools", "degrees"],
        "career_history": ["careerHistory", "work_experience", "workExperience", "positions", "employment_history", "employmentHistory", "experience"],
        "certifications": ["certs", "certification", "licenses"],
        "languages": ["language", "langs"],
        "redrob_signals": ["signals", "behavior_details"],
        "notice_period_days": ["notice_period", "notice", "noticeDays"],
        "recruiter_response_rate": ["response_rate", "responseRate", "recruiter_response"],
        "github_activity_score": ["github_score", "githubScore", "github_activity"],
        "last_active_date": ["last_active", "lastActive", "lastActiveDate"]
    }
    
    # List of keys to check in order: field name, then its alternatives
    keys_to_try = [field] + alternatives.get(field, [])
    
    # 1. Try checking top-level candidate keys
    for key in keys_to_try:
        val = candidate.get(key)
        if val is not None and val != "":
            if isinstance(val, str) and val.lower() in ("none", "null", "undefined"):
                continue
            return val
            
    # 2. Try checking candidate["profile"] nested keys
    profile = candidate.get("profile")
    if isinstance(profile, dict):
        for key in keys_to_try:
            val = profile.get(key)
            if val is not None and val != "":
                if isinstance(val, str) and val.lower() in ("none", "null", "undefined"):
                    continue
                return val
                
    # 3. Try checking candidate["redrob_signals"] nested keys
    signals = candidate.get("redrob_signals") or candidate.get("signals")
    if isinstance(signals, dict):
        for key in keys_to_try:
            val = signals.get(key)
            if val is not None and val != "":
                if isinstance(val, str) and val.lower() in ("none", "null", "undefined"):
                    continue
                return val

    # List fields
    list_fields = {"skills", "education", "career_history", "certifications", "languages"}
    if field in list_fields:
        return [] if default is None else default
        
    # Dict fields
    dict_fields = {"redrob_signals", "behavior_details", "experience_details", "skill_details"}
    if field in dict_fields:
        return {} if default is None else default

    # Default values for special fields if requested
    if default is None:
        if field in ("years_of_experience", "experience_years"):
            return 0
        if field == "location":
            return "Global / Unspecified"
        if field in ("current_role", "current_title"):
            return "Unknown Role"
            
    return default


def safe_get_current_role(candidate: Dict[str, Any]) -> str:
    """
    Safely resolves the current role of a candidate.
    Resolves in order:
    1. profile.current_title
    2. profile.headline
    3. career_history current role
    4. career_history latest title
    5. candidate.current_role / candidate.current_title / etc.
    6. "Unknown Role"
    """
    if not isinstance(candidate, dict):
        return "Unknown Role"
    
    # 1. profile.current_title
    profile = candidate.get("profile")
    if isinstance(profile, dict):
        val = profile.get("current_title") or profile.get("currentRole") or profile.get("current_role")
        if val and not (isinstance(val, str) and val.lower() in ("none", "null", "undefined", "")):
            return str(val).strip()
            
    # 2. profile.headline
    if isinstance(profile, dict):
        val = profile.get("headline") or profile.get("profile_headline") or profile.get("profileHeadline")
        if val and not (isinstance(val, str) and val.lower() in ("none", "null", "undefined", "")):
            return str(val).strip()
            
    # career history check
    career_history = candidate.get("career_history") or candidate.get("careerHistory") or candidate.get("work_experience") or candidate.get("workExperience") or candidate.get("positions")
    if isinstance(career_history, dict):
        career_history = list(career_history.values())
        
    if isinstance(career_history, list) and career_history:
        # 3. career_history current role
        for entry in career_history:
            if isinstance(entry, dict):
                is_current = entry.get("is_current") or entry.get("current")
                duration = str(entry.get("duration") or entry.get("period") or "").lower()
                end = str(entry.get("end_date") or entry.get("end") or "").lower()
                if is_current or "present" in duration or "current" in duration or end in ("present", "current"):
                    title = entry.get("title") or entry.get("role") or entry.get("job_title") or entry.get("position") or entry.get("designation")
                    if title and not (isinstance(title, str) and title.lower() in ("none", "null", "undefined", "")):
                        return str(title).strip()
                        
        # 4. career_history latest title
        for entry in career_history:
            if isinstance(entry, dict):
                title = entry.get("title") or entry.get("role") or entry.get("job_title") or entry.get("position") or entry.get("designation")
                if title and not (isinstance(title, str) and title.lower() in ("none", "null", "undefined", "")):
                    return str(title).strip()
            elif isinstance(entry, str) and entry.strip():
                if not entry.lower() in ("none", "null", "undefined", ""):
                    return entry.strip()

    # 5. candidate.current_role
    for key in ("current_role", "currentRole", "current_title", "currentTitle", "title", "job_title", "jobTitle", "position", "designation", "role"):
        val = candidate.get(key)
        if val and not (isinstance(val, str) and val.lower() in ("none", "null", "undefined", "")):
            return str(val).strip()

    # 6. "Unknown Role"
    return "Unknown Role"


def get_candidate_company(candidate: Any) -> str:
    """
    Safely extract company name from candidate record.
    Supports multiple dataset formats including nested experience, profile, and direct fields.
    """
    if candidate is None:
        return "Unknown"
        
    if hasattr(candidate, "empty"):
        if candidate.empty:
            return "Unknown"
    else:
        if not candidate:
            return "Unknown"

    possible_fields = [
        "current_company",
        "company",
        "currentCompany",
        "employer",
        "organization",
        "company_name",
        "currentEmployer"
    ]

    if isinstance(candidate, dict) or hasattr(candidate, "get"):
        # 1. Direct fields check
        for field in possible_fields:
            try:
                value = candidate.get(field)
                if value is not None:
                    # check for pandas/numpy nan
                    if hasattr(value, "isna") and value.isna():
                        continue
                    if isinstance(value, float) and np.isnan(value):
                        continue
                    val_str = str(value).strip()
                    if val_str.lower() not in ("none", "null", "undefined", "", "nan"):
                        return val_str
            except Exception:
                pass

        # 2. Check nested experience blocks
        try:
            experiences = candidate.get("experience", []) or candidate.get("career_history", []) or candidate.get("careerHistory", []) or candidate.get("work_experience", []) or candidate.get("workExperience", []) or candidate.get("positions", [])
            if isinstance(experiences, dict):
                experiences = list(experiences.values())
            if experiences and isinstance(experiences, list):
                for exp in experiences:
                    if isinstance(exp, dict):
                        is_current = exp.get("is_current") or exp.get("current")
                        duration = str(exp.get("duration") or exp.get("period") or "").lower()
                        end = str(exp.get("end_date") or exp.get("end") or "").lower()
                        if is_current or "present" in duration or "current" in duration or end in ("present", "current"):
                            company = exp.get("company") or exp.get("company_name") or exp.get("organization") or exp.get("employer")
                            if company:
                                val_str = str(company).strip()
                                if val_str.lower() not in ("none", "null", "undefined", "", "nan"):
                                    return val_str
                first = experiences[0]
                if isinstance(first, dict):
                    company = first.get("company") or first.get("company_name") or first.get("organization") or first.get("employer")
                    if company:
                        val_str = str(company).strip()
                        if val_str.lower() not in ("none", "null", "undefined", "", "nan"):
                            return val_str
        except Exception:
            pass

        # 3. Check profile nested block
        try:
            profile = candidate.get("profile")
            if isinstance(profile, dict):
                for field in possible_fields:
                    value = profile.get(field)
                    if value is not None:
                        val_str = str(value).strip()
                        if val_str.lower() not in ("none", "null", "undefined", "", "nan"):
                            return val_str
                exp = profile.get("experience", []) or profile.get("career_history", [])
                if isinstance(exp, dict):
                    exp = list(exp.values())
                if exp and isinstance(exp, list):
                    for entry in exp:
                        if isinstance(entry, dict):
                            is_current = entry.get("is_current") or entry.get("current")
                            duration = str(entry.get("duration") or entry.get("period") or "").lower()
                            end = str(entry.get("end_date") or entry.get("end") or "").lower()
                            if is_current or "present" in duration or "current" in duration or end in ("present", "current"):
                                company = entry.get("company") or entry.get("company_name") or entry.get("organization") or entry.get("employer")
                                if company:
                                    val_str = str(company).strip()
                                    if val_str.lower() not in ("none", "null", "undefined", "", "nan"):
                                        return val_str
                    first = exp[0]
                    if isinstance(first, dict):
                        company = first.get("company") or first.get("company_name") or first.get("organization") or first.get("employer")
                        if company:
                            val_str = str(company).strip()
                            if val_str.lower() not in ("none", "null", "undefined", "", "nan"):
                                return val_str
        except Exception:
            pass

    return "Unknown"


# Semantic skill clusters for adjacent/transferable matching (not keyword-only)

SKILL_CLUSTERS: Dict[str, List[str]] = {
    "retrieval": [
        "retrieval", "vector search", "semantic search", "search relevance",
        "information retrieval", "hybrid retrieval", "dense retrieval",
        "sparse retrieval", "reranking", "passage retrieval",
    ],
    "ranking": [
        "ranking", "search ranking", "learning to rank", "ltr", "relevance",
        "ranking systems", "search relevance engineering", "re-ranking",
    ],
    "recommendation": [
        "recommendation", "recommender", "personalization", "collaborative filtering",
        "recommendation systems", "feed ranking", "content discovery",
    ],
    "embeddings": [
        "embeddings", "sentence transformers", "vector embeddings",
        "representation learning", "embedding models", "semantic encoding",
    ],
    "ml_platform": [
        "ml platform", "ml infrastructure", "mlops", "model serving",
        "feature store", "training pipeline", "model deployment", "kubeflow",
    ],
    "production_ml": [
        "production ml", "production deployment", "model deployment",
        "serving infrastructure", "real-time inference", "batch inference",
        "production systems", "scalable ml",
    ],
    "llm": [
        "llm", "large language model", "gpt", "transformer", "fine-tuning",
        "prompt engineering", "rag", "retrieval augmented generation",
        "generative ai", "foundation models",
    ],
    "evaluation": [
        "evaluation", "a/b testing", "experimentation", "offline evaluation",
        "online evaluation", "metrics", "ndcg", "mrr", "precision", "recall",
        "evaluation framework", "model evaluation",
    ],
    "vector_db": [
        "vector database", "pinecone", "faiss", "annoy", "hnsw",
        "approximate nearest neighbor", "vector store", "elasticsearch vector",
    ],
    "leadership": [
        "lead", "leading", "manager", "director", "head of", "principal",
        "staff engineer", "tech lead", "team lead", "mentor",
    ],
}

# Seniority signals from JD text
SENIORITY_PATTERNS: Dict[str, List[str]] = {
    "junior": ["junior", "entry level", "associate", "0-2 years", "1-2 years"],
    "mid": ["mid level", "intermediate", "3-5 years", "2-5 years"],
    "senior": ["senior", "sr.", "5+ years", "5-8 years", "experienced"],
    "staff": ["staff", "principal", "lead", "8+ years", "10+ years"],
    "executive": ["director", "vp", "head of", "chief", "executive"],
}

# Product vs services company signals
PRODUCT_SIGNALS = [
    "product company", "consumer product", "saas", "b2c", "b2b product",
    "user-facing", "scale", "millions of users", "growth stage",
]
SERVICES_SIGNALS = [
    "consulting", "agency", "services", "client-facing", "implementation",
    "professional services", "outsourcing",
]

__all__ = [
    "get_candidate_company"
]


