"""
Text building: Job Intelligence (delegated) and Candidate Narrative generation.
"""

from typing import Any, Dict, List

from src.job_intelligence_engine import JobIntelligence, build_job_intelligence
from src.utils import flatten_text, ensure_list, safe_get, safe_get_current_role
from src.dashboard_utils import get_clean_skill_name

# Re-export for backward compatibility
__all__ = ["JobIntelligence", "build_job_intelligence", "build_candidate_narrative", "get_candidate_full_text"]


def build_candidate_narrative(candidate: Dict[str, Any]) -> str:
    """
    Build a rich candidate narrative for semantic embedding.
    Combines all profile signals into a coherent recruiter-style summary.
    """
    parts: List[str] = []

    headline = str(safe_get(candidate, "headline", ""))
    current_role = safe_get_current_role(candidate)
    yoe = safe_get(candidate, "years_of_experience")

    if headline:
        parts.append(headline.strip())
    elif current_role:
        if yoe is not None:
            parts.append(f"{current_role} with {yoe} years of experience.")
        else:
            parts.append(current_role)
    elif yoe is not None:
        parts.append(f"Professional with {yoe} years of experience.")

    summary = safe_get(candidate, "summary", "")
    if summary:
        parts.append(summary.strip())

    career_history = ensure_list(safe_get(candidate, "career_history"))
    career_parts = []
    for entry in career_history[:5]:
        if isinstance(entry, dict):
            title = entry.get("title") or entry.get("role") or ""
            company = entry.get("company") or ""
            desc = entry.get("description") or ""
            duration = entry.get("duration") or ""
            segment = flatten_text([title, f"at {company}" if company else "", duration, desc])
            if segment:
                career_parts.append(segment)
        elif isinstance(entry, str):
            career_parts.append(entry)
    if career_parts:
        parts.append("Career history: " + "; ".join(career_parts))

    for desc in ensure_list(safe_get(candidate, "career_descriptions"))[:3]:
        if desc:
            parts.append(str(desc))

    skills = safe_get(candidate, "skills") or []
    if skills:
        skill_strs = [get_clean_skill_name(s) for s in skills[:30]]
        parts.append(f"Technical skills: {', '.join(skill_strs)}.")

    education = ensure_list(safe_get(candidate, "education"))
    edu_parts = []
    for edu in education[:3]:
        if isinstance(edu, dict):
            edu_parts.append(
                flatten_text([
                    edu.get("degree"),
                    edu.get("institution") or edu.get("school"),
                    str(edu.get("year") or ""),
                ])
            )
        elif isinstance(edu, str):
            edu_parts.append(edu)
    if edu_parts:
        parts.append(f"Education: {'; '.join(edu_parts)}.")

    certs = safe_get(candidate, "certifications") or []
    if certs:
        parts.append(f"Certifications: {', '.join(str(c) for c in certs[:10])}.")

    langs = safe_get(candidate, "languages") or []
    if langs:
        parts.append(f"Languages: {', '.join(str(l) for l in langs)}.")

    signals = safe_get(candidate, "redrob_signals") or {}
    behavior_context = []
    if signals.get("open_to_work_flag"):
        behavior_context.append("currently open to new opportunities")
    notice = signals.get("notice_period_days")
    if notice is not None and notice <= 15:
        behavior_context.append(f"available within {notice} days notice")
    if signals.get("github_activity_score", 0) > 60:
        behavior_context.append("active open-source contributor")
    if behavior_context:
        parts.append("Availability: " + ", ".join(behavior_context) + ".")

    narrative = flatten_text(parts)
    if not narrative:
        narrative = f"Candidate {safe_get(candidate, 'candidate_id', 'unknown')}"
    return narrative[:5000]


def get_candidate_full_text(candidate: Dict[str, Any]) -> str:
    """Return all searchable text from a candidate for skill/experience analysis."""
    chunks = [
        safe_get(candidate, "headline", ""),
        safe_get(candidate, "summary", ""),
        safe_get_current_role(candidate),
        " ".join(get_clean_skill_name(s) for s in safe_get(candidate, "skills", [])),
    ]
    for entry in ensure_list(safe_get(candidate, "career_history")):
        if isinstance(entry, dict):
            chunks.extend([
                str(entry.get("title", "")),
                str(entry.get("company", "")),
                str(entry.get("description", "")),
            ])
    for desc in ensure_list(candidate.get("career_descriptions")):
        chunks.append(str(desc))
    return flatten_text(chunks).lower()
