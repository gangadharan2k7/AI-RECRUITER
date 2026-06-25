"""
Enterprise-grade index builder for AI Recruiter V4.1
Optimized for 100K, 250K, 500K, and 1M+ candidate datasets
"""
import io
import json
import logging
from pathlib import Path
from typing import Dict, List, Any, Optional, Union, Set
from collections import defaultdict
import pandas as pd
from dataclasses import dataclass, field
from src.utils import safe_float, safe_int, safe_get_current_role, safe_get, get_candidate_company

logger = logging.getLogger(__name__)


@dataclass
class CandidateMetadataIndex:
    """
    Lightweight metadata index for fast filtering and search.
    Stores only essential fields in memory for instant access.
    """
    # Core metadata
    candidate_ids: List[str] = field(default_factory=list)
    roles: List[str] = field(default_factory=list)
    locations: List[str] = field(default_factory=list)
    companies: List[str] = field(default_factory=list)
    industries: List[str] = field(default_factory=list)
    skills: List[Set[str]] = field(default_factory=list)
    
    # Numeric fields for filtering
    years_of_experience: List[float] = field(default_factory=list)
    notice_periods: List[int] = field(default_factory=list)
    response_rates: List[float] = field(default_factory=list)
    github_scores: List[float] = field(default_factory=list)
    
    # Boolean flags
    open_to_work: List[bool] = field(default_factory=list)
    
    # Education tiers
    education_tiers: List[str] = field(default_factory=list)
    
    # File offsets for lazy loading full profiles
    file_offsets: List[int] = field(default_factory=list)
    line_indices: List[int] = field(default_factory=list)
    
    # Inverted indexes for fast search
    role_index: Dict[str, Set[int]] = field(default_factory=lambda: defaultdict(set))
    skill_index: Dict[str, Set[int]] = field(default_factory=lambda: defaultdict(set))
    location_index: Dict[str, Set[int]] = field(default_factory=lambda: defaultdict(set))
    company_index: Dict[str, Set[int]] = field(default_factory=lambda: defaultdict(set))
    industry_index: Dict[str, Set[int]] = field(default_factory=lambda: defaultdict(set))
    
    # Metadata
    total_candidates: int = 0
    build_time_ms: float = 0.0
    
    def to_dataframe(self) -> pd.DataFrame:
        """Convert metadata index to pandas DataFrame for vectorized filtering."""
        return pd.DataFrame({
            'candidate_id': self.candidate_ids,
            'role': self.roles,
            'location': self.locations,
            'company': self.companies,
            'industry': self.industries,
            'years_of_experience': self.years_of_experience,
            'notice_period': self.notice_periods,
            'response_rate': self.response_rates,
            'github_score': self.github_scores,
            'open_to_work': self.open_to_work,
            'education_tier': self.education_tiers,
            'file_offset': self.file_offsets,
            'line_idx': self.line_indices
        })
    
    def to_lightweight_list(self) -> List[Dict[str, Any]]:
        """
        Convert metadata index to lightweight list of candidate dictionaries.
        Returns only essential fields for UI rendering and search indexing.
        Does NOT load full candidate payloads or generate embeddings.
        
        Returns:
            List of lightweight candidate dictionaries
        """
        lightweight_candidates = []
        
        for i in range(self.total_candidates):
            candidate = {
                'candidate_id': self.candidate_ids[i],
                'current_title': self.roles[i],
                'current_role': self.roles[i],
                'location': self.locations[i],
                'current_company': self.companies[i],
                'company': self.companies[i],
                'industry': self.industries[i],
                'years_of_experience': self.years_of_experience[i],
                'normalized_skills': list(self.skills[i]) if i < len(self.skills) else [],
                'skills': list(self.skills[i]) if i < len(self.skills) else [],
                'open_to_work': self.open_to_work[i] if i < len(self.open_to_work) else False,
                'open_to_work_flag': self.open_to_work[i] if i < len(self.open_to_work) else False,
                'notice_period_days': self.notice_periods[i] if i < len(self.notice_periods) else 30,
                'recruiter_response_rate': self.response_rates[i] if i < len(self.response_rates) else 0.5,
                'response_rate': self.response_rates[i] if i < len(self.response_rates) else 0.5,
                'github_activity_score': self.github_scores[i] if i < len(self.github_scores) else 30.0,
                'education_tier': self.education_tiers[i] if i < len(self.education_tiers) else "General",
                'file_offset': self.file_offsets[i] if i < len(self.file_offsets) else 0,
                'line_idx': self.line_indices[i] if i < len(self.line_indices) else 0
            }
            lightweight_candidates.append(candidate)
        
        return lightweight_candidates
    
    def get_candidates_by_role(self, role_query: str) -> Set[int]:
        """Get candidate indices matching a role query."""
        role_lower = role_query.lower()
        matching_indices = set()
        for role, indices in self.role_index.items():
            if role_lower in role.lower():
                matching_indices.update(indices)
        return matching_indices
    
    def get_candidates_by_skill(self, skill_query: str) -> Set[int]:
        """Get candidate indices matching a skill query."""
        skill_lower = skill_query.lower()
        matching_indices = set()
        for skill, indices in self.skill_index.items():
            if skill_lower in skill.lower():
                matching_indices.update(indices)
        return matching_indices
    
    def get_candidates_by_location(self, location_query: str) -> Set[int]:
        """Get candidate indices matching a location query."""
        location_lower = location_query.lower()
        matching_indices = set()
        for location, indices in self.location_index.items():
            if location_lower in location.lower():
                matching_indices.update(indices)
        return matching_indices


def build_metadata_index(
    source: Union[str, Path, bytes, io.BytesIO],
    progress_callback: Optional[callable] = None
) -> CandidateMetadataIndex:
    """
    Build a lightweight metadata index from JSONL source.
    Uses streaming parsing to handle 1M+ candidates without memory explosion.
    
    Args:
        source: JSONL file path or bytes
        progress_callback: Optional callback for progress updates
        
    Returns:
        CandidateMetadataIndex with all metadata
    """
    import time as pytime
    
    index = CandidateMetadataIndex()
    t_start = pytime.time()
    
    # Open file
    if isinstance(source, (str, Path)):
        f = open(source, "rb")
    elif isinstance(source, bytes):
        f = io.BytesIO(source)
    elif hasattr(source, "getvalue"):
        f = io.BytesIO(source.getvalue())
    elif hasattr(source, "read"):
        source.seek(0)
        f = source
    else:
        raise ValueError(f"Unsupported source type: {type(source)}")
    
    try:
        line_idx = 0
        while True:
            offset = f.tell()
            line_bytes = f.readline()
            if not line_bytes:
                break
            
            line_str = line_bytes.decode("utf-8-sig", errors="replace").strip()
            if not line_str or line_str in ("[", "]", "},", "},", "],"):
                line_idx += 1
                continue
            
            try:
                record = json.loads(line_str)
                if not isinstance(record, dict):
                    line_idx += 1
                    continue
                
                # Extract essential fields
                cid = record.get("candidate_id") or record.get("id", f"unknown_{line_idx}")
                role = safe_get_current_role(record)
                location = safe_get(record, "location", "Global / Unspecified") or "Global / Unspecified"
                company = get_candidate_company(record)
                
                # Extract skills
                skills_raw = record.get("normalized_skills") or record.get("skills") or safe_get(record, "skills", []) or []
                if isinstance(skills_raw, str):
                    skills_raw = [skills_raw]
                skills_set = set()
                for skill in skills_raw:
                    if isinstance(skill, dict):
                        skill = skill.get("name") or skill.get("skill") or skill.get("label")
                    if skill:
                        skills_set.add(str(skill).lower().strip())
                
                # Extract industry from text
                headline = record.get("profile_headline") or record.get("headline", "")
                summary = record.get("summary", "")
                candidate_text = f"{headline} {summary}".lower()
                
                industry = "Technology"
                if any(term in candidate_text for term in ["ml", "ai", "machine learning", "deep learning", "neural"]):
                    industry = "Machine Learning & AI"
                elif any(term in candidate_text for term in ["search", "retrieval", "recommender", "ranking"]):
                    industry = "Search & Relevance"
                elif any(term in candidate_text for term in ["backend", "frontend", "api", "database", "infrastructure"]):
                    industry = "Software Engineering"
                
                # Extract numeric fields
                yoe = safe_float(safe_get(record, "years_of_experience", 0), 0.0)
                notice = safe_int(record.get("notice_period_days", 30), 30)
                response = safe_float(record.get("recruiter_response_rate", 0.5), 0.5)
                github = safe_float(record.get("github_activity_score", 30.0), 30.0)
                
                # Extract signals
                signals = record.get("redrob_signals") or record.get("signals") or {}
                if isinstance(signals, dict):
                    open_to_work = bool(signals.get("open_to_work_flag", False))
                    notice = safe_int(signals.get("notice_period_days", notice), notice)
                    response = safe_float(signals.get("recruiter_response_rate", response), response)
                    github = safe_float(signals.get("github_activity_score", github), github)
                else:
                    open_to_work = bool(record.get("open_to_work_flag", False))
                
                # Extract education tier
                edu = record.get("education") or record.get("educations") or []
                edu_tier = "General"
                if isinstance(edu, list):
                    edu_text = " ".join(str(e).lower() for e in edu)
                    t1_kws = ["iit", "indian institute of technology", "stanford", "mit", "massachusetts institute", "harvard", "yale", "princeton", "columbia", "cornell", "dartmouth", "brown", "university of pennsylvania", "oxford", "cambridge", "berkeley", "carnegie mellon", "cmu", "bits_pilani", "bits", "iim"]
                    t2_kws = ["iiit", "nit", "delhi technological university", "dtu", "nsut", "rvce", "pesit", "manipal", "srm", "vit", "state university", "university of", "college of"]
                    for kw in t1_kws:
                        if kw in edu_text:
                            edu_tier = "Tier 1 (Elite)"
                            break
                    if edu_tier == "General":
                        for kw in t2_kws:
                            if kw in edu_text:
                                edu_tier = "Tier 2 (Reputed)"
                                break
                
                # Add to index
                idx = index.total_candidates
                index.candidate_ids.append(cid)
                index.roles.append(role)
                index.locations.append(location)
                index.companies.append(company)
                index.industries.append(industry)
                index.skills.append(skills_set)
                index.years_of_experience.append(yoe)
                index.notice_periods.append(notice)
                index.response_rates.append(response)
                index.github_scores.append(github)
                index.open_to_work.append(open_to_work)
                index.education_tiers.append(edu_tier)
                index.file_offsets.append(offset)
                index.line_indices.append(line_idx)
                
                # Update inverted indexes
                role_lower = role.lower()
                index.role_index[role_lower].add(idx)
                for skill in skills_set:
                    index.skill_index[skill].add(idx)
                location_lower = location.lower()
                index.location_index[location_lower].add(idx)
                company_lower = company.lower()
                index.company_index[company_lower].add(idx)
                index.industry_index[industry.lower()].add(idx)
                
                index.total_candidates += 1
                
                # Progress callback
                if progress_callback and index.total_candidates % 1000 == 0:
                    progress_callback(index.total_candidates)
                
                line_idx += 1
                
            except json.JSONDecodeError:
                line_idx += 1
                continue
            except Exception as e:
                logger.warning(f"Error parsing line {line_idx}: {e}")
                line_idx += 1
                continue
    
    finally:
        if hasattr(f, 'close'):
            f.close()
    
    index.build_time_ms = (pytime.time() - t_start) * 1000
    logger.info(f"Metadata index built: {index.total_candidates:,} candidates in {index.build_time_ms:.2f}ms")
    
    return index


def load_candidate_by_offset(
    source: Union[str, Path, bytes, io.BytesIO],
    offset: int
) -> Optional[Dict[str, Any]]:
    """
    Load a single candidate record by file offset.
    Used for lazy loading full candidate profiles.
    
    Args:
        source: JSONL file path or bytes
        offset: Byte offset in the file
        
    Returns:
        Candidate dictionary or None if not found
    """
    if isinstance(source, (str, Path)):
        f = open(source, "rb")
    elif isinstance(source, bytes):
        f = io.BytesIO(source)
    elif hasattr(source, "getvalue"):
        f = io.BytesIO(source.getvalue())
    elif hasattr(source, "read"):
        source.seek(0)
        f = source
    else:
        raise ValueError(f"Unsupported source type: {type(source)}")
    
    try:
        f.seek(offset)
        line_bytes = f.readline()
        if not line_bytes:
            return None
        
        line_str = line_bytes.decode("utf-8-sig", errors="replace").strip()
        if not line_str or line_str in ("[", "]", "},", "},", "],"):
            return None
        
        record = json.loads(line_str)
        if isinstance(record, dict):
            return record
        return None
    finally:
        if hasattr(f, 'close'):
            f.close()
