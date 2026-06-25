"""
Schema validation and normalization for candidate data.
Provides defensive handling for missing fields with safe defaults.
"""

import logging
from typing import Any, Dict, List, Optional
from src.utils import safe_get as utils_safe_get, safe_get_current_role, get_candidate_company

logger = logging.getLogger(__name__)


class CandidateSchemaValidator:
    """
    Validates and normalizes candidate data to prevent KeyError exceptions.
    Ensures all required fields have safe fallback values.
    """
    
    # Global diagnostics dictionary to track processing stats
    diagnostics = {
        "total_candidates": 0,
        "successfully_processed": 0,
        "skipped_candidates": 0,
        "missing_title_count": 0,
        "missing_skills_count": 0,
        "missing_experience_count": 0,
        "parsing_errors": []
    }
    
    @classmethod
    def reset_diagnostics(cls):
        cls.diagnostics = {
            "total_candidates": 0,
            "successfully_processed": 0,
            "skipped_candidates": 0,
            "missing_title_count": 0,
            "missing_skills_count": 0,
            "missing_experience_count": 0,
            "parsing_errors": []
        }

    # Required fields with their safe defaults
    REQUIRED_FIELDS = {
        "candidate_id": "",
        "current_title": "Unknown Role",
        "current_role": "Unknown Role",
        "role_title": "Unknown Role",
        "title": "Unknown Role",
        "position": "Unknown Role",
        "years_of_experience": 0,
        "experience_years": 0,
        "location": "Global / Unspecified",
        "country": None,
        "skills": [],
        "normalized_skills": [],
        "profile_headline": "Not Specified",
        "headline": "Not Specified",
        "education_tier": "Not Specified",
        "industry": "Not Specified",
        "open_to_work": False,
        "file_offset": 0,
        "redrob_signals": {},
        "behavior_details": {},
        "experience_details": {},
        "skill_details": {},
        "current_company": "Unknown",
        "company": "Unknown",
    }
    
    # Field name mappings for standardization
    FIELD_MAPPINGS = {
        "currentRole": "current_role",
        "currentTitle": "current_title",
        "job_title": "current_title",
        "jobTitle": "current_title",
        "role": "current_role",
        "position": "current_role",
        "experience_years": "years_of_experience",
        "experienceYears": "years_of_experience",
        "yoe": "years_of_experience",
        "yearsOfExperience": "years_of_experience",
        "career_history": "career_history",
        "careerHistory": "career_history",
        "work_experience": "career_history",
        "workExperience": "career_history",
    }
    
    @classmethod
    def validate_candidate(cls, candidate: Dict[str, Any], candidate_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Validate and normalize a single candidate record.
        
        Args:
            candidate: The candidate dictionary to validate
            candidate_id: Optional candidate ID for logging
            
        Returns:
            Normalized candidate dictionary with safe defaults for missing fields
        """
        cls.diagnostics["total_candidates"] += 1
        
        if not candidate:
            logger.error(f"Empty candidate record provided")
            cls.diagnostics["skipped_candidates"] += 1
            return {}
        
        cid = candidate_id or candidate.get("candidate_id") or candidate.get("id", "unknown")
        
        # Preserve all original candidate fields to retain AI metadata and extra attributes.
        normalized = dict(candidate) if isinstance(candidate, dict) else {}
        normalized["candidate_id"] = cid
        
        # 1. Title / Role check
        role = safe_get_current_role(candidate)
        if role == "Unknown Role":
            cls.diagnostics["missing_title_count"] += 1
        normalized["current_role"] = role
        normalized["current_title"] = role
        normalized["role_title"] = role
        normalized["title"] = role
        normalized["position"] = role
        
        # 2. Experience check
        yoe = safe_get(candidate, "years_of_experience")
        if yoe is None or yoe == 0:
            cls.diagnostics["missing_experience_count"] += 1
        try:
            yoe_val = float(yoe) if yoe is not None else 0.0
        except (TypeError, ValueError):
            yoe_val = 0.0
        normalized["years_of_experience"] = yoe_val
        normalized["experience_years"] = yoe_val
        
        # 3. Skills check
        skills = safe_get(candidate, "skills", [])
        if not skills:
            cls.diagnostics["missing_skills_count"] += 1
        normalized["skills"] = skills
        normalized["normalized_skills"] = [str(s).strip().lower() for s in skills if s]
        
        # 4. Profile Headline / Headline check
        headline = safe_get(candidate, "headline", "Not Specified")
        normalized["headline"] = headline
        normalized["profile_headline"] = headline
        
        # 5. Other optional fields
        normalized["summary"] = safe_get(candidate, "summary", "")
        normalized["location"] = safe_get(candidate, "location", "Global / Unspecified")
        normalized["country"] = safe_get(candidate, "country", None)
        normalized["education"] = safe_get(candidate, "education", [])
        normalized["career_history"] = safe_get(candidate, "career_history", [])
        normalized["certifications"] = safe_get(candidate, "certifications", [])
        normalized["languages"] = safe_get(candidate, "languages", [])
        normalized["education_tier"] = safe_get(candidate, "education_tier", "Not Specified")
        normalized["industry"] = safe_get(candidate, "industry", "Not Specified")
        normalized["open_to_work"] = safe_get(candidate, "open_to_work", False)
        normalized["file_offset"] = safe_get(candidate, "file_offset", 0)
        normalized["current_company"] = get_candidate_company(candidate)
        normalized["company"] = get_candidate_company(candidate)
        
        # Behavior / Redrob Signals
        signals = safe_get(candidate, "redrob_signals", {})
        if not isinstance(signals, dict):
            signals = {}
        
        # Populate signal subfields with default checks
        sig_notice = safe_get(signals, "notice_period_days", 30)
        sig_resp = safe_get(signals, "recruiter_response_rate", 0.5)
        sig_git = safe_get(signals, "github_activity_score", 30.0)
        sig_active = safe_get(signals, "last_active_date", None)
        
        signals["notice_period_days"] = sig_notice
        signals["recruiter_response_rate"] = sig_resp
        signals["github_activity_score"] = sig_git
        signals["last_active_date"] = sig_active
        
        normalized["redrob_signals"] = signals
        normalized["behavior_details"] = safe_get(candidate, "behavior_details", {})
        normalized["experience_details"] = safe_get(candidate, "experience_details", {})
        normalized["skill_details"] = safe_get(candidate, "skill_details", {})
        
        # Ensure any missing required fields get default
        for field, default_value in cls.REQUIRED_FIELDS.items():
            if field not in normalized:
                normalized[field] = default_value

        cls.diagnostics["successfully_processed"] += 1
        return normalized
    
    @classmethod
    def validate_candidates(cls, candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Validate and normalize a list of candidate records.
        """
        if not candidates:
            logger.warning("Empty candidate list provided for validation")
            return []
        
        normalized_candidates = []
        
        for idx, candidate in enumerate(candidates):
            try:
                cid = candidate.get("candidate_id") or candidate.get("id", f"index_{idx}")
                normalized = cls.validate_candidate(candidate, cid)
                normalized_candidates.append(normalized)
            except Exception as e:
                cls.diagnostics["skipped_candidates"] += 1
                err_msg = f"Candidate at index {idx}: {str(e)}"
                if err_msg not in cls.diagnostics["parsing_errors"]:
                    cls.diagnostics["parsing_errors"].append(err_msg)
                logger.error(f"Validation failed for candidate at index {idx}: {str(e)}")
                # Add a minimal safe record to prevent crashes
                normalized_candidates.append({
                    "candidate_id": candidate.get("candidate_id", f"unknown_{idx}"),
                    "current_title": "Unknown Role",
                    "current_role": "Unknown Role",
                    "years_of_experience": 0,
                    "location": "Global / Unspecified",
                    "skills": [],
                    "normalized_skills": [],
                })
        
        return normalized_candidates
    
    @classmethod
    def get_field_value(cls, candidate: Dict[str, Any], field: str, default: Any = None) -> Any:
        """
        Safely get a field value from a candidate with fallbacks.
        """
        return utils_safe_get(candidate, field, default)
    
    @classmethod
    def _get_alternative_field_names(cls, field: str) -> List[str]:
        """Get alternative field names for a given field."""
        return []
    
    @classmethod
    def log_missing_fields(cls, candidate: Dict[str, Any], candidate_id: Optional[str] = None) -> None:
        """
        Log missing fields for a candidate.
        """
        cid = candidate_id or candidate.get("candidate_id") or candidate.get("id", "unknown")
        role = safe_get_current_role(candidate)
        if role == "Unknown Role":
            logger.error(f"Missing current_title and current_role for candidate {cid} (no alternative found)")


def safe_get(candidate: Dict[str, Any], field: str, default: Any = None) -> Any:
    """
    Convenience function to safely get a field value from a candidate.
    
    Args:
        candidate: The candidate dictionary
        field: The field name to retrieve
        default: The default value if field is missing
        
    Returns:
        The field value or default
    """
    return utils_safe_get(candidate, field, default)


def normalize_candidate(candidate: Dict[str, Any], candidate_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Convenience function to normalize a candidate record.
    
    Args:
        candidate: The candidate dictionary to normalize
        candidate_id: Optional candidate ID for logging
        
    Returns:
        Normalized candidate dictionary
    """
    return CandidateSchemaValidator.validate_candidate(candidate, candidate_id)
