"""
Data loading: Job Descriptions (.docx, .txt) and Candidate datasets (.jsonl).
"""

import json
import re
import os
import io
from io import BytesIO
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

import pandas as pd

from docx import Document

from src.utils import logger, PROJECT_ROOT, safe_get_current_role, safe_get
from src.schema_validator import CandidateSchemaValidator, normalize_candidate

# Expected candidate fields (flexible — extra fields allowed)
REQUIRED_CANDIDATE_FIELDS = ["candidate_id"]
EXPECTED_CANDIDATE_FIELDS = [
    "candidate_id",
    "profile_headline",
    "summary",
    "current_role",
    "years_of_experience",
    "career_history",
    "career_descriptions",
    "education",
    "skills",
    "certifications",
    "languages",
    "redrob_signals",
]

REQUIRED_SIGNAL_FIELDS = [
    "profile_completeness_score",
    "recruiter_response_rate",
    "github_activity_score",
    "search_appearance_30d",
    "saved_by_recruiters_30d",
    "interview_completion_rate",
    "offer_acceptance_rate",
    "open_to_work_flag",
    "notice_period_days",
    "last_active_date",
]


class DataLoadError(Exception):
    """Raised when data cannot be loaded or validated."""


def load_job_description(source: Union[str, Path, BytesIO, bytes]) -> str:
    """
    Load job description from file path, bytes, or BytesIO.
    Supports .docx and .txt formats.
    """
    try:
        logger.info("load_job_description received source of type: %s", type(source))
        if hasattr(source, "getvalue"):
            source = source.getvalue()
            
        if isinstance(source, (str, Path)):
            # Ensure source is not bytes before passing to Path
            if isinstance(source, bytes):
                raise DataLoadError(f"Cannot pass bytes to Path(). Use bytes directly or convert to string first.")
            path = Path(source)
            if not path.exists():
                raise DataLoadError(f"Job description file not found: {path}")
            suffix = path.suffix.lower()
            if suffix == ".docx":
                return _read_docx(path)
            if suffix in (".txt", ".text"):
                return _read_text(path)
            raise DataLoadError(f"Unsupported JD format: {suffix}. Use .docx or .txt")
        elif isinstance(source, bytes):
            if source[:2] == b"PK":
                return _read_docx_bytes(source)
            return source.decode("utf-8", errors="replace")
        elif isinstance(source, BytesIO):
            source.seek(0)
            # Try docx first (magic bytes PK)
            header = source.read(4)
            source.seek(0)
            if header[:2] == b"PK":
                return _read_docx_bytes(source.read())
            return source.read().decode("utf-8", errors="replace")
        else:
            raise DataLoadError(f"Unsupported source type: {type(source)}")
    except DataLoadError:
        raise
    except Exception as e:
        logger.exception("Failed to load job description")
        raise DataLoadError(f"Failed to load job description: {e}") from e


def _read_text(path: Path) -> str:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read().strip()


def _read_docx(path: Path) -> str:
    doc = Document(str(path))
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    return "\n".join(paragraphs)


def _read_docx_bytes(data: bytes) -> str:
    doc = Document(BytesIO(data))
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    return "\n".join(paragraphs)


def _parse_candidate_stream(stream) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Parse candidate records streaming line-by-line to minimize memory footprint."""
    candidates = []
    parse_errors = []
    
    for i, line_raw in enumerate(stream, start=1):
        if isinstance(line_raw, bytes):
            line = line_raw.decode("utf-8-sig", errors="replace").strip()
        else:
            line = line_raw.strip()
            
        if not line or line in ("[", "]", "},", "},"):
            continue
            
        # Strip trailing comma from pretty-printed array lines
        if line.endswith(","):
            line = line[:-1].strip()
            
        try:
            record = json.loads(line)
            if isinstance(record, dict):
                try:
                    normalized = _normalize_candidate(record)
                    candidates.append(normalized)
                except DataLoadError as e:
                    parse_errors.append(f"Line {i}: {e}")
            else:
                parse_errors.append(f"Line {i}: expected object, got {type(record).__name__}")
        except json.JSONDecodeError as e:
            # If early lines fail to parse, it might be a multi-line pretty-printed JSON array.
            # Fail fast to trigger the fallback whole-file parser.
            if i < 10 and not candidates:
                raise ValueError("Line-by-line parsing failed on early lines; probably multi-line JSON.")
            parse_errors.append(f"Line {i}: invalid JSON ({e.msg})")
            
    return candidates, parse_errors


def load_candidates(source: Union[str, Path, BytesIO, bytes, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """
    Load candidates from JSONL, JSON array, or wrapped JSON object.
    Accepts flexible schemas; each record needs a recognizable candidate id field.
    Uses memory-efficient streaming first, falling back to full parse if needed.
    """
    if isinstance(source, list):
        return source
    candidates: List[Dict[str, Any]] = []
    parse_errors: List[str] = []
    
    # 1) Try streaming line-by-line first (extremely memory efficient)
    try:
        if isinstance(source, (str, Path)):
            # Ensure source is not bytes before passing to Path
            if isinstance(source, bytes):
                raise DataLoadError(f"Cannot pass bytes to Path(). Use bytes directly or convert to string first.")
            path = Path(source)
            if not path.exists():
                raise DataLoadError(f"Candidate file not found: {path}")
            with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
                candidates, parse_errors = _parse_candidate_stream(f)
        elif isinstance(source, bytes):
            bio = BytesIO(source)
            candidates, parse_errors = _parse_candidate_stream(bio)
        elif hasattr(source, "read"):
            source.seek(0)
            candidates, parse_errors = _parse_candidate_stream(source)
            
        if candidates:
            if parse_errors:
                logger.warning("Skipped %d invalid records during load", len(parse_errors))
            logger.info("Loaded %d candidates via streaming", len(candidates))
            return candidates
    except Exception as stream_err:
        logger.debug("Streaming candidate parse failed: %s. Falling back to full text parse.", stream_err)
        candidates = []
        parse_errors = []

    # 2) Fallback to loading full text for complex/wrapped/nested JSON array documents
    try:
        raw_text = _read_candidate_source(source)
        records = _parse_candidate_records(raw_text, parse_errors)

        for i, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                parse_errors.append(f"Record {i}: expected object, got {type(record).__name__}")
                continue
            try:
                normalized = _normalize_candidate(record)
                candidates.append(normalized)
            except DataLoadError as e:
                parse_errors.append(f"Record {i}: {e}")

        if not candidates:
            detail = "; ".join(parse_errors[:5]) if parse_errors else "unknown format"
            raise DataLoadError(
                f"No valid candidates found in dataset. "
                f"Expected JSONL (one JSON object per line) or a JSON array of candidates. "
                f"Details: {detail}"
            )

        if parse_errors:
            logger.warning("Skipped %d invalid records during load", len(parse_errors))

        logger.info("Loaded %d candidates via fallback", len(candidates))
        return candidates

    except DataLoadError:
        raise
    except Exception as e:
        logger.exception("Failed to load candidates")
        raise DataLoadError(f"Failed to load candidates: {e}") from e


def _read_candidate_source(source: Union[str, Path, BytesIO, bytes]) -> str:
    """Read candidate file content as UTF-8 text."""
    if isinstance(source, (str, Path)):
        # Ensure source is not bytes before passing to Path
        if isinstance(source, bytes):
            raise DataLoadError(f"Cannot pass bytes to Path(). Use bytes directly or convert to string first.")
        path = Path(source)
        if not path.exists():
            raise DataLoadError(f"Candidate file not found: {path}")
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            return f.read()
    if isinstance(source, bytes):
        return source.decode("utf-8-sig", errors="replace")
    if isinstance(source, BytesIO):
        source.seek(0)
        return source.read().decode("utf-8-sig", errors="replace")
    raise DataLoadError(f"Unsupported source type: {type(source)}")


def _parse_candidate_records(raw_text: str, parse_errors: List[str]) -> List[Any]:
    """
    Parse candidate records from JSONL, JSON array, or wrapped object formats.
    """
    text = raw_text.strip()
    if not text:
        parse_errors.append("File is empty")
        return []

    # 1) Whole-file JSON (array or {"candidates": [...]} wrapper)
    try:
        parsed = json.loads(text)
        extracted = _extract_records_from_parsed_json(parsed)
        if extracted:
            logger.info("Parsed candidates as JSON document (%d records)", len(extracted))
            return extracted
    except json.JSONDecodeError:
        pass

    # 2) JSONL — one object per line
    records: List[Any] = []
    for i, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line or line in ("[", "]", "},", "},"):
            continue
        # Strip trailing comma from pretty-printed array lines
        if line.endswith(","):
            line = line[:-1].strip()
        try:
            record = json.loads(line)
            records.append(record)
        except json.JSONDecodeError as e:
            parse_errors.append(f"Line {i}: invalid JSON ({e.msg})")

    if records:
        logger.info("Parsed candidates as JSONL (%d records)", len(records))
        return records

    parse_errors.append("Could not parse as JSON array or JSONL")
    return []


def _extract_records_from_parsed_json(parsed: Any) -> List[Any]:
    """Extract candidate list from parsed JSON structures."""
    if isinstance(parsed, list):
        return parsed

    if isinstance(parsed, dict):
        # Direct wrapper keys used by various datasets
        for key in (
            "candidates",
            "data",
            "records",
            "results",
            "items",
            "profiles",
            "users",
        ):
            if key in parsed and isinstance(parsed[key], list):
                return parsed[key]

        # Single candidate object
        if _has_candidate_id(parsed):
            return [parsed]

    return []


def _has_candidate_id(record: Dict[str, Any]) -> bool:
    """Check if record has any recognized id field."""
    id_keys = (
        "candidate_id",
        "id",
        "candidateId",
        "candidateID",
        "user_id",
        "profile_id",
        "_id",
    )
    return any(record.get(k) not in (None, "") for k in id_keys)


def _extract_candidate_id(record: Dict[str, Any]) -> Optional[str]:
    """Extract candidate id from common field names."""
    for key in (
        "candidate_id",
        "id",
        "candidateId",
        "candidateID",
        "user_id",
        "profile_id",
        "_id",
    ):
        val = record.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    return None


def _flatten_record(record: Dict[str, Any]) -> Dict[str, Any]:
    """Merge nested profile/candidate objects into a single flat dict."""
    flat = dict(record)
    for nest_key in ("profile", "candidate", "professional", "professional_info", "metadata"):
        nested = record.get(nest_key)
        if isinstance(nested, dict):
            flat.update(nested)
    return flat


def _first_value(record: Dict[str, Any], *keys: str) -> Any:
    """Return first non-empty value for any of the given keys."""
    for key in keys:
        val = record.get(key)
        if val is None:
            continue
        if isinstance(val, str) and not val.strip():
            continue
        return val
    return None


def _parse_yoe(value: Any) -> Optional[float]:
    """Parse years of experience from numbers or strings like '7 years'."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if not text:
            return None
        match = re.search(r"(\d+(?:\.\d+)?)", text)
        if match:
            return float(match.group(1))
    return None


def _role_from_history_entry(entry: Any) -> str:
    """Extract job title from a career history entry."""
    if isinstance(entry, str):
        return entry.strip()
    if isinstance(entry, dict):
        return str(
            _first_value(
                entry,
                "title",
                "role",
                "job_title",
                "position",
                "designation",
                "current_role",
            )
            or ""
        ).strip()
    return ""


def _is_current_role_entry(entry: Any) -> bool:
    """Check if career history entry represents current role."""
    if not isinstance(entry, dict):
        return False
    if entry.get("is_current") or entry.get("current"):
        return True
    duration = str(entry.get("duration") or entry.get("period") or "").lower()
    end = str(entry.get("end_date") or entry.get("end") or "").lower()
    return "present" in duration or "current" in duration or end in ("present", "current", "")


def _company_from_history_entry(entry: Any) -> str:
    """Extract company name from a career history entry."""
    if isinstance(entry, str):
        return entry.strip()
    if isinstance(entry, dict):
        return str(
            _first_value(
                entry,
                "company",
                "employer",
                "organization",
                "org",
                "company_name",
            )
            or ""
        ).strip()
    return ""


def _location_from_history_entry(entry: Any) -> str:
    """Extract location from a career history entry."""
    if isinstance(entry, dict):
        loc = _first_value(
            entry,
            "location",
            "city",
            "country",
            "place",
        )
        if loc:
            return str(loc).strip()
    return ""


def _infer_current_company(career_history: List[Any], record: Dict[str, Any]) -> str:
    """Infer current company from explicit fields or career history."""
    explicit = _first_value(
        record,
        "current_company",
        "currentCompany",
        "company",
        "employer",
        "organization",
        "currentEmployer",
        "company_name",
    )
    if explicit:
        return str(explicit).strip()

    if not career_history:
        return ""

    for entry in career_history:
        if _is_current_role_entry(entry):
            company = _company_from_history_entry(entry)
            if company:
                return company

    return _company_from_history_entry(career_history[0])


def _infer_location_from_history(career_history: List[Any]) -> str:
    """Infer location from career history entries."""
    if not career_history:
        return ""

    for entry in career_history:
        if _is_current_role_entry(entry):
            location = _location_from_history_entry(entry)
            if location:
                return location

    location = _location_from_history_entry(career_history[0])
    return location


def _infer_current_role(career_history: List[Any], record: Dict[str, Any]) -> str:
    """Infer current role from explicit fields or career history."""
    explicit = _first_value(
        record,
        "current_role",
        "currentRole",
        "current_title",
        "currentTitle",
        "title",
        "job_title",
        "jobTitle",
        "position",
        "designation",
        "role",
    )
    if explicit:
        return str(explicit).strip()

    if not career_history:
        return ""

    for entry in career_history:
        if _is_current_role_entry(entry):
            role = _role_from_history_entry(entry)
            if role:
                return role

    return _role_from_history_entry(career_history[0])


def _infer_years_of_experience(record: Dict[str, Any], career_history: List[Any]) -> Optional[float]:
    """Infer years of experience from explicit fields or career history."""
    for key in (
        "years_of_experience",
        "yearsOfExperience",
        "yoe",
        "total_experience_years",
        "total_experience",
        "totalExperience",
        "experience_years",
        "experienceYears",
        "years_experience",
    ):
        parsed = _parse_yoe(record.get(key))
        if parsed is not None:
            return parsed

    # Sum years from career history entries if provided
    total = 0.0
    found = False
    for entry in career_history:
        if isinstance(entry, dict):
            for key in ("years", "duration_years", "experience_years"):
                parsed = _parse_yoe(entry.get(key))
                if parsed is not None:
                    total += parsed
                    found = True
                    break
    if found:
        return total

    return None


def _infer_profile_headline(
    record: Dict[str, Any], current_role: str, yoe: Optional[float]
) -> str:
    """Infer profile headline from explicit fields or role + experience."""
    headline = _first_value(
        record,
        "profile_headline",
        "profileHeadline",
        "headline",
        "professional_headline",
        "tagline",
    )
    if headline:
        return str(headline).strip()

    if current_role and yoe is not None:
        return f"{current_role} with {yoe:.1f} years of experience"
    if current_role:
        return current_role

    return ""


def clean_skills_list(skills: Any) -> List[str]:
    if not skills:
        return []
    if isinstance(skills, str):
        return [s.strip() for s in re.split(r"[,;|]", skills) if s.strip()]
    if isinstance(skills, dict):
        skills = list(skills.values())
        
    cleaned = []
    if isinstance(skills, list):
        for s in skills:
            if isinstance(s, dict):
                val = s.get("name") or s.get("skill") or s.get("title") or str(s)
                cleaned.append(str(val).strip())
            elif s is not None:
                cleaned.append(str(s).strip())
    return cleaned


def _normalize_candidate(record: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize candidate record with defaults for missing fields."""
    record = _flatten_record(record)
    cid = _extract_candidate_id(record)
    if not cid:
        raise DataLoadError(
            "missing candidate id (expected candidate_id, id, or candidateId)"
        )

    signals = record.get("redrob_signals") or record.get("signals") or {}
    if not isinstance(signals, dict):
        signals = {}

    # Some datasets flatten signal fields at the top level
    signal_keys = set(REQUIRED_SIGNAL_FIELDS)
    flat_signals = {k: record[k] for k in signal_keys if k in record}
    if flat_signals:
        signals = {**signals, **flat_signals}

    skills_raw = (
        record.get("skills")
        or record.get("skill_list")
        or record.get("technical_skills")
        or record.get("skillSet")
        or []
    )
    skills = clean_skills_list(skills_raw)

    career_history = (
        record.get("career_history")
        or record.get("careerHistory")
        or record.get("work_experience")
        or record.get("workExperience")
        or record.get("experience")
        or record.get("employment_history")
        or record.get("employmentHistory")
        or record.get("positions")
        or []
    )
    if isinstance(career_history, dict):
        career_history = list(career_history.values())

    current_role = _infer_current_role(career_history, record)
    current_company = _infer_current_company(career_history, record)
    yoe = _infer_years_of_experience(record, career_history)
    profile_headline = _infer_profile_headline(record, current_role, yoe)

    # Location mapping logic
    loc = record.get("location")
    country = record.get("country")
    loc = str(loc).strip() if loc is not None else ""
    country = str(country).strip() if country is not None else ""
    if loc.lower() in ("none", "null", ""):
        loc = ""
    if country.lower() in ("none", "null", ""):
        country = ""

    # If no explicit location, try to extract from career history
    if not loc:
        loc = _infer_location_from_history(career_history)

    if loc and country:
        location_str = f"{loc}, {country}"
    elif loc:
        location_str = loc
    elif country:
        location_str = country
    else:
        location_str = "Global / Unspecified"

    return {
        "candidate_id": cid,
        "profile_headline": profile_headline,
        "headline": profile_headline,
        "summary": str(
            _first_value(record, "summary", "bio", "about", "description", "profile_summary")
            or ""
        ),
        "current_role": current_role,
        "current_title": current_role,  # Alias for backward compatibility
        "current_company": current_company,
        "years_of_experience": yoe,
        "location": location_str,
        "country": country if country else None,
        "career_history": career_history,
        "career_descriptions": (
            record.get("career_descriptions")
            or record.get("careerDescriptions")
            or record.get("descriptions")
            or []
        ),
        "education": record.get("education") or record.get("educations") or [],
        "skills": skills,
        "certifications": record.get("certifications") or record.get("certs") or [],
        "languages": record.get("languages") or record.get("language") or [],
        "redrob_signals": _normalize_signals(signals),
    }


def _normalize_signals(signals: Dict[str, Any]) -> Dict[str, Any]:
    """Ensure all expected signal fields exist with sensible defaults."""
    defaults = {
        "profile_completeness_score": 50.0,
        "recruiter_response_rate": 0.5,
        "github_activity_score": 30.0,
        "search_appearance_30d": 0,
        "saved_by_recruiters_30d": 0,
        "interview_completion_rate": 0.5,
        "offer_acceptance_rate": 0.5,
        "open_to_work_flag": False,
        "notice_period_days": 30,
        "last_active_date": None,
    }
    result = {}
    for key, default in defaults.items():
        val = signals.get(key, default)
        result[key] = val
    return result


def validate_dataset(candidates: List[Dict[str, Any]]) -> Tuple[bool, List[str]]:
    """
    Validate candidate dataset quality.
    Returns (is_valid, list of warning messages).
    """
    warnings: List[str] = []
    if not candidates:
        return False, ["Dataset is empty"]

    ids = set()
    for c in candidates:
        cid = c.get("candidate_id", "")
        if cid in ids:
            warnings.append(f"Duplicate candidate_id: {cid}")
        ids.add(cid)

        if not c.get("summary") and not c.get("profile_headline"):
            warnings.append(f"Candidate {cid}: missing summary and headline")

        redrob_signals = c.get("redrob_signals", {})
        missing_signals = [
            f for f in REQUIRED_SIGNAL_FIELDS
            if redrob_signals.get(f) is None
        ]
        if missing_signals:
            warnings.append(
                f"Candidate {cid}: missing signals: {', '.join(missing_signals)}"
            )

    return True, warnings


def get_dataset_stats(candidates: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Return summary statistics for the candidate dataset."""
    n = len(candidates)
    with_skills = sum(1 for c in candidates if c.get("skills"))
    with_summary = sum(1 for c in candidates if c.get("summary"))
    yoe_values = [
        float(c.get("years_of_experience", 0))
        for c in candidates
        if c.get("years_of_experience") is not None
    ]
    open_to_work = sum(
        1 for c in candidates
        if c.get("redrob_signals", {}).get("open_to_work_flag")
    )

    return {
        "total_candidates": n,
        "with_skills": with_skills,
        "with_summary": with_summary,
        "avg_years_experience": round(sum(yoe_values) / len(yoe_values), 1) if yoe_values else 0,
        "open_to_work_count": open_to_work,
    }


def stream_candidates_in_chunks(
    source: Union[str, Path, BytesIO, bytes, List[Dict[str, Any]]],
    chunk_size: int = 10000
):
    """
    Yields candidate lists in chunks by streaming.
    If source is a list, slices it in-memory.
    If source is a file path/bytes, streams line-by-line to minimize RAM.
    """
    if isinstance(source, list):
        for i in range(0, len(source), chunk_size):
            yield source[i:i+chunk_size]
        return

    chunk = []
    
    # helper to process stream
    def iterate_stream(stream):
        nonlocal chunk
        for i, line_raw in enumerate(stream, start=1):
            if isinstance(line_raw, bytes):
                line = line_raw.decode("utf-8-sig", errors="replace").strip()
            else:
                line = line_raw.strip()
                
            if not line or line in ("[", "]", "},", "},"):
                continue
                
            # Strip trailing comma from pretty-printed array lines
            if line.endswith(","):
                line = line[:-1].strip()
                
            try:
                record = json.loads(line)
                if isinstance(record, dict):
                    normalized = _normalize_candidate(record)
                    chunk.append(normalized)
                    if len(chunk) >= chunk_size:
                        yield chunk
                        chunk = []
            except Exception:
                # If streaming fails, raise to trigger fallback
                raise ValueError("Line streaming failed")
                
    try:
        if isinstance(source, (str, Path)):
            # Ensure source is not bytes before passing to Path
            if isinstance(source, bytes):
                raise DataLoadError(f"Cannot pass bytes to Path(). Use bytes directly or convert to string first.")
            path = Path(source)
            if not path.exists():
                raise DataLoadError(f"Candidate file not found: {path}")
            with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
                yield from iterate_stream(f)
        elif isinstance(source, bytes):
            bio = BytesIO(source)
            yield from iterate_stream(bio)
        elif hasattr(source, "read"):
            source.seek(0)
            yield from iterate_stream(source)
            
        if chunk:
            yield chunk
    except Exception as e:
        logger.debug("Chunk streaming failed: %s. Falling back to whole-file load.", e)
        # Fallback: load all candidates using load_candidates, then chunk them
        all_candidates = load_candidates(source)
        for i in range(0, len(all_candidates), chunk_size):
            yield all_candidates[i:i+chunk_size]


def quick_count_candidates(file_path: Path) -> int:
    """Fast candidate count by line counting or tag occurrence scanning."""
    try:
        # Check first 100 bytes to see if it starts as a JSON array
        with open(file_path, "r", encoding="utf-8-sig", errors="replace") as f:
            first_chars = f.read(100).strip()
            
        if first_chars.startswith("["):
            # JSON Array: count "candidate_id" occurrences
            count = 0
            with open(file_path, 'rb') as f:
                for chunk in iter(lambda: f.read(4 * 1024 * 1024), b''):
                    count += chunk.count(b'"candidate_id"')
                    count += chunk.count(b"'candidate_id'")
            return count
        else:
            # JSONL: count lines
            count = 0
            with open(file_path, 'rb') as f:
                for chunk in iter(lambda: f.read(4 * 1024 * 1024), b''):
                    count += chunk.count(b'\n')
            if count == 0 and file_path.stat().st_size > 0:
                count = 1
            return count
    except Exception as e:
        logger.warning("Failed quick candidate count: %s. Falling back to 0", e)
        return 0


def convert_json_to_parquet(json_path: Path, parquet_path: Path) -> None:
    """Convert JSONL or JSON array candidate file to Parquet for fast reading."""
    import pandas as pd
    import pyarrow as pa
    import pyarrow.parquet as pq
    import json
    
    writer = None
    try:
        # Stream in chunks, serialize dict/list fields as JSON strings to guarantee schema consistency
        for chunk in stream_candidates_in_chunks(json_path, chunk_size=10000):
            if not chunk:
                continue
            df = pd.DataFrame(chunk)
            
            # Serialize complex structures
            for col in ["career_history", "career_descriptions", "education", "skills", "certifications", "languages", "redrob_signals"]:
                if col in df.columns:
                    df[col] = df[col].apply(lambda x: json.dumps(x) if x is not None else None)
            
            table = pa.Table.from_pandas(df)
            if writer is None:
                parquet_path.parent.mkdir(exist_ok=True, parents=True)
                writer = pq.ParquetWriter(str(parquet_path), table.schema, compression='snappy')
            writer.write_table(table)
    finally:
        if writer is not None:
            writer.close()


def get_cached_dataset_stats(
    source: Union[str, Path, BytesIO, bytes, List[Dict[str, Any]]],
    dataset_hash: str
) -> Dict[str, Any]:
    """
    Computes or retrieves cached candidate dataset analytics.
    Uses a 1000-record sample for instant loading of statistics.
    All caching is done in-memory.
    """
    from src.utils import load_cache, save_cache

    cached_stats = load_cache(f"stats_{dataset_hash}")
    if cached_stats is not None:
        return cached_stats
            
    # 1. Fast candidate count
    total_candidates = 0
    if isinstance(source, (str, Path)):
        # Ensure source is not bytes before passing to Path
        if isinstance(source, bytes):
            raise DataLoadError(f"Cannot pass bytes to Path(). Use bytes directly or convert to string first.")
        total_candidates = quick_count_candidates(Path(source))
    elif isinstance(source, list):
        total_candidates = len(source)
        
    # 2. Load sample (first 1000 records) to compute statistics
    sample_candidates = []
    for chunk in stream_candidates_in_chunks(source, chunk_size=1000):
        sample_candidates = chunk
        break
        
    sample_size = len(sample_candidates)
    if sample_size == 0:
        return {
            "total_candidates": 0,
            "with_skills": 0,
            "with_summary": 0,
            "avg_years_experience": 0.0,
            "open_to_work_count": 0,
            "skill_frequency": {},
            "top_skills": [],
            "candidate_locations": {},
            "industry_distribution": {},
        }
        
    if total_candidates == 0:
        total_candidates = sample_size
        
    # Extrapolate statistics from sample
    with_skills_sample = sum(1 for c in sample_candidates if c.get("skills"))
    with_summary_sample = sum(1 for c in sample_candidates if c.get("summary"))
    
    yoe_vals = [float(c.get("years_of_experience", 0)) for c in sample_candidates if c.get("years_of_experience") is not None]
    avg_yoe = round(sum(yoe_vals) / len(yoe_vals), 1) if yoe_vals else 0.0
    
    open_to_work_sample = sum(1 for c in sample_candidates if c.get("redrob_signals", {}).get("open_to_work_flag"))
    
    extrapolate_factor = total_candidates / sample_size
    with_skills = int(with_skills_sample * extrapolate_factor)
    with_summary = int(with_summary_sample * extrapolate_factor)
    open_to_work_count = int(open_to_work_sample * extrapolate_factor)
    
    skill_counts = {}
    location_counts = {}
    industry_counts = {}
    
    for c in sample_candidates:
        # skills
        skills = c.get("skills") or []
        for s in skills:
            s_clean = str(s).strip().title()
            skill_counts[s_clean] = skill_counts.get(s_clean, 0) + 1
            
        # locations
        candidate_text = (c.get("profile_headline") or "") + " " + (c.get("summary") or "")
        candidate_text_lower = candidate_text.lower()
        matched_locs = []
        for loc in ["Noida", "Pune", "Mumbai", "Hyderabad", "Bangalore", "Bengaluru", "Chennai", "Kolkata", "Remote", "Hybrid"]:
            if loc.lower() in candidate_text_lower:
                matched_locs.append(loc)
        if not matched_locs:
            matched_locs = ["Global / Unspecified"]
        for l in matched_locs:
            location_counts[l] = location_counts.get(l, 0) + 1
            
        # industries
        text_lower = candidate_text.lower()
        cand_industries = []
        if any(term in text_lower for term in ["ml", "ai", "machine learning", "deep learning", "neural"]):
            cand_industries.append("Machine Learning & AI")
        if any(term in text_lower for term in ["search", "retrieval", "recommender", "ranking"]):
            cand_industries.append("Search & Relevance")
        if any(term in text_lower for term in ["backend", "frontend", "api", "database", "infrastructure"]):
            cand_industries.append("Software Engineering")
        if not cand_industries:
            cand_industries.append("Technology")
        for ind in cand_industries:
            industry_counts[ind] = industry_counts.get(ind, 0) + 1
 
    # Scale frequency maps
    skill_counts = {k: int(v * extrapolate_factor) for k, v in skill_counts.items()}
    location_counts = {k: int(v * extrapolate_factor) for k, v in location_counts.items()}
    industry_counts = {k: int(v * extrapolate_factor) for k, v in industry_counts.items()}
    
    # Sort skills to get top 15
    sorted_skills = sorted(skill_counts.items(), key=lambda x: x[1], reverse=True)
    top_skills = [s[0] for s in sorted_skills[:15]]
    
    stats = {
        "total_candidates": total_candidates,
        "with_skills": with_skills,
        "with_summary": with_summary,
        "avg_years_experience": avg_yoe,
        "open_to_work_count": open_to_work_count,
        "skill_frequency": skill_counts,
        "top_skills": top_skills,
        "candidate_locations": location_counts,
        "industry_distribution": industry_counts,
    }
    
    save_cache(f"stats_{dataset_hash}", stats)
    return stats


def stream_json_array_file_like(f):
    """
    Streams JSON objects from a binary file-like object representing a JSON array.
    Uses codecs.getincrementaldecoder and JSONDecoder.raw_decode for parsing.
    """
    import codecs
    decoder = json.JSONDecoder()
    decoder_utf8 = codecs.getincrementaldecoder('utf-8-sig')()
    
    # Skip leading whitespace and '['
    b = f.read(1)
    while b and b.isspace():
        b = f.read(1)
    if b != b'[':
        f.seek(0)
        return
        
    buffer = ""
    chunk_size = 1024 * 1024  # 1MB chunks
    pos = 0
    
    while True:
        chunk_bytes = f.read(chunk_size)
        if not chunk_bytes:
            chunk = decoder_utf8.decode(b'', final=True)
            if chunk:
                buffer += chunk
            break
        chunk = decoder_utf8.decode(chunk_bytes, final=False)
        buffer += chunk
        
        while True:
            start = buffer.find('{', pos)
            if start == -1:
                buffer = buffer[pos:]
                pos = 0
                break
            try:
                obj, end = decoder.raw_decode(buffer, start)
                yield obj
                pos = end
            except json.JSONDecodeError:
                buffer = buffer[pos:]
                pos = 0
                break
                
    if buffer:
        while True:
            start = buffer.find('{', pos)
            if start == -1:
                break
            try:
                obj, end = decoder.raw_decode(buffer, start)
                yield obj
                pos = end
            except json.JSONDecodeError:
                break


import io

def detect_and_normalize_to_jsonl_bytes(source_bytes: bytes) -> Tuple[bytes, str, int]:
    """
    Detects format (JSONL vs JSON Array), normalizes to JSONL bytes (in-memory),
    and estimates the candidate record count.
    """
    # Strip BOM and whitespace to inspect the header
    header = source_bytes[:2000]
    header_str = header.decode("utf-8-sig", errors="replace").strip()
    
    is_json_array = header_str.startswith("[")
    
    if is_json_array:
        format_name = "JSON Array"
        # Convert JSON array to JSONL bytes using ijson
        import ijson
        f_in = io.BytesIO(source_bytes)
        f_out = io.BytesIO()
        count = 0
        try:
            for record in ijson.items(f_in, 'item'):
                line = json.dumps(record) + "\n"
                f_out.write(line.encode('utf-8'))
                count += 1
            jsonl_bytes = f_out.getvalue()
        except Exception as e:
            logger.warning("Failed to stream parse JSON array with ijson: %s. Falling back to whole-file parse.", e)
            f_in.seek(0)
            parsed = json.loads(source_bytes.decode('utf-8', errors='replace'))
            if isinstance(parsed, dict):
                # Search for lists
                for key in ("candidates", "data", "records", "results", "items", "profiles", "users"):
                    if key in parsed and isinstance(parsed[key], list):
                        parsed = parsed[key]
                        break
            if isinstance(parsed, list):
                f_out = io.BytesIO()
                count = len(parsed)
                for record in parsed:
                    line = json.dumps(record) + "\n"
                    f_out.write(line.encode('utf-8'))
                jsonl_bytes = f_out.getvalue()
            else:
                raise DataLoadError("Uploaded file is not a valid candidate JSON array or JSONL.")
    else:
        format_name = "JSONL"
        jsonl_bytes = source_bytes
        count = source_bytes.count(b'\n')
        if len(source_bytes) > 0 and not source_bytes.endswith(b'\n'):
            count += 1
            
    return jsonl_bytes, format_name, count


def save_uploaded_file_to_jsonl(uploaded_file, dest_path: Path) -> None:
    """
    Saves an uploaded file to a local JSONL file. If the uploaded file is a JSON array,
    it converts it to JSONL line-by-line to ensure uniform line-by-line stream-reading later.
    """
    dest_path.parent.mkdir(exist_ok=True, parents=True)
    uploaded_file.seek(0)
    content = uploaded_file.read()
    uploaded_file.seek(0)
    
    jsonl_bytes, _, _ = detect_and_normalize_to_jsonl_bytes(content)
    with open(dest_path, "wb") as out_f:
        out_f.write(jsonl_bytes)


def build_lightweight_index(
    source: Union[str, Path, bytes, io.BytesIO], 
    out_diagnostics: Optional[Dict[str, Any]] = None,
    progress_callback: Optional[Callable[[int], None]] = None
) -> List[Dict[str, Any]]:
    """
    Builds an in-memory lightweight candidate index from a JSONL source.
    To avoid RAM explosion, it reads the source bytes line-by-line, extracts
    only the lightweight fields, and records the line's byte offset.
    Supports diagnostics tracking and progress callback reporting.
    
    DEPRECATED: Use build_metadata_index() from index_builder.py for better performance
    with large datasets (100K+ candidates). This function is kept for backward compatibility.
    """
    # Initialize out_diagnostics safely if provided
    if out_diagnostics is not None:
        out_diagnostics.update({
            "status": "initialized",
            "format": "unknown",
            "valid_candidates": 0,
            "invalid_candidates": 0,
            "total_candidates": 0,
            "load_time": 0.0,
            "errors": [],
            "warnings": []
        })
    
    CandidateSchemaValidator.reset_diagnostics()
    lightweight_index = []
    records_read = 0
    valid_candidates = 0
    invalid_candidates = 0
    
    logger.info(f"build_lightweight_index: Starting to build index from source type: {type(source)}")
    logger.warning("build_lightweight_index is deprecated. Use build_metadata_index() from index_builder.py for better performance.")

    opened_file = None
    try:
        if isinstance(source, (str, Path)):
            opened_file = open(source, "rb")
            f = opened_file
        elif isinstance(source, bytes):
            f = io.BytesIO(source)
        elif hasattr(source, "getvalue"):
            f = io.BytesIO(source.getvalue())
        elif hasattr(source, "read"):
            source.seek(0)
            f = source
        else:
            raise DataLoadError(f"Unsupported source type: {type(source)}")

        offset = f.tell()
        line_bytes = f.readline()
        line_idx = 0
        
        while line_bytes:
            line_str = line_bytes.decode("utf-8-sig", errors="replace").strip()
            if not line_str or line_str in ("[", "]", "},", "},", "],"):
                offset = f.tell()
                line_bytes = f.readline()
                line_idx += 1
                continue

            records_read += 1
            parsed_successfully = False

            if line_str.startswith("{"):
                if line_str.endswith(","):
                    line_str = line_str[:-1].strip()
                try:
                    record = json.loads(line_str)
                    if isinstance(record, dict):
                        record = _flatten_record(record)
                        # Validate and normalize the record using schema validator
                        record = normalize_candidate(record, record.get("candidate_id", record.get("id", "unknown")))
                        
                        cid = _extract_candidate_id(record)
                        if cid:
                            parsed_successfully = True
                            valid_candidates += 1

                            career_history = record.get("career_history") or record.get("careerHistory") or record.get("work_experience") or record.get("positions") or []
                            if isinstance(career_history, dict):
                                career_history = list(career_history.values())
                            current_title = safe_get_current_role(record)
                            yoe = record.get("years_of_experience", 0)
                            
                            headline = record.get("profile_headline") or record.get("headline") or ""
                            summary = record.get("summary") or ""
                            candidate_text = f"{headline} {summary}".lower()
                            
                            # Location mapping logic
                            loc = record.get("location")
                            country = record.get("country")
                            loc = str(loc).strip() if loc is not None else ""
                            country = str(country).strip() if country is not None else ""
                            if loc.lower() in ("none", "null", ""):
                                loc = ""
                            if country.lower() in ("none", "null", ""):
                                country = ""

                            if loc and country:
                                matched_loc = f"{loc}, {country}"
                            elif loc:
                                matched_loc = loc
                            elif country:
                                matched_loc = country
                            else:
                                matched_loc = "Global / Unspecified"
                            
                            skills_raw = record.get("skills") or []
                            skills = clean_skills_list(skills_raw)
                            normalized_skills = [s.strip().lower() for s in skills if s]
                            
                            signals = record.get("redrob_signals") or record.get("signals") or {}
                            open_to_work = False
                            notice_period = 30
                            response_rate = 0.5
                            github_score = 30.0
                            if isinstance(signals, dict):
                                open_to_work = signals.get("open_to_work_flag", False)
                                notice_period = signals.get("notice_period_days", 30)
                                response_rate = signals.get("recruiter_response_rate", 0.5)
                                github_score = signals.get("github_activity_score", 30.0)
                            else:
                                open_to_work = record.get("open_to_work_flag", False)
                                notice_period = record.get("notice_period_days", 30)
                                response_rate = record.get("recruiter_response_rate", 0.5)
                                github_score = record.get("github_activity_score", 30.0)
                            
                            edu = record.get("education") or record.get("educations") or []
                            edu_tier = "General"
                            full_edu_text = ""
                            if isinstance(edu, list):
                                for entry in edu:
                                    if isinstance(entry, str):
                                        full_edu_text += " " + entry.lower()
                                    elif isinstance(entry, dict):
                                        full_edu_text += " " + str(entry.get("school", "")).lower()
                                        full_edu_text += " " + str(entry.get("degree", "")).lower()
                            elif isinstance(edu, str):
                                full_edu_text = edu.lower()
                            
                            t1_kws = ["iit", "indian institute of technology", "stanford", "mit", "massachusetts institute", "harvard", "yale", "princeton", "columbia", "cornell", "dartmouth", "brown", "university of pennsylvania", "oxford", "cambridge", "berkeley", "carnegie mellon", "cmu", "bits_pilani", "bits", "iim"]
                            t2_kws = ["iiit", "nit", "delhi technological university", "dtu", "nsut", "rvce", "pesit", "manipal", "srm", "vit", "state university", "university of", "college of"]
                            
                            for kw in t1_kws:
                                if kw in full_edu_text:
                                    edu_tier = "Tier 1 (Elite)"
                                    break
                            if edu_tier == "General":
                                for kw in t2_kws:
                                    if kw in full_edu_text:
                                        edu_tier = "Tier 2 (Reputed)"
                                        break
                                        
                            cand_industries = []
                            if any(term in candidate_text for term in ["ml", "ai", "machine learning", "deep learning", "neural"]):
                                cand_industries.append("Machine Learning & AI")
                            if any(term in candidate_text for term in ["search", "retrieval", "recommender", "ranking"]):
                                cand_industries.append("Search & Relevance")
                            if any(term in candidate_text for term in ["backend", "frontend", "api", "database", "infrastructure"]):
                                cand_industries.append("Software Engineering")
                            if not cand_industries:
                                cand_industries.append("Technology")
                            primary_industry = cand_industries[0]
                            
                            lightweight_index.append({
                                "candidate_id": cid,
                                "years_of_experience": yoe,
                                "current_title": current_title,
                                "current_role": current_title,
                                "location": matched_loc,
                                "country": country if country else None,
                                "headline": headline,
                                "summary": summary,
                                "normalized_skills": normalized_skills,
                                "open_to_work": open_to_work,
                                "open_to_work_flag": open_to_work,
                                "notice_period_days": notice_period,
                                "recruiter_response_rate": response_rate,
                                "response_rate": response_rate,
                                "github_activity_score": github_score,
                                "education_tier": edu_tier,
                                "industry": primary_industry,
                                "file_offset": offset,
                                "line_idx": line_idx,
                                "current_company": record.get("current_company", "Unknown"),
                                "company": record.get("company", "Unknown"),
                            })
                except Exception as e:
                    logger.warning(f"Error parsing line {line_idx}: {str(e)}")
                    CandidateSchemaValidator.diagnostics["skipped_candidates"] += 1
                    err_msg = f"Line {line_idx}: {str(e)}"
                    if err_msg not in CandidateSchemaValidator.diagnostics["parsing_errors"]:
                        CandidateSchemaValidator.diagnostics["parsing_errors"].append(err_msg)

            if not parsed_successfully:
                invalid_candidates += 1
            
            if progress_callback and valid_candidates > 0 and valid_candidates % 1000 == 0:
                progress_callback(valid_candidates)
                
            offset = f.tell()
            line_bytes = f.readline()
            line_idx += 1
                
        if out_diagnostics is not None:
            out_diagnostics["records_read"] = records_read
            out_diagnostics["valid_candidates"] = valid_candidates
            out_diagnostics["invalid_candidates"] = invalid_candidates
            for k, v in CandidateSchemaValidator.diagnostics.items():
                out_diagnostics[k] = v
    finally:
        if opened_file is not None:
            opened_file.close()
    
    logger.info(f"build_lightweight_index: Completed. Records read: {records_read}, Valid candidates: {valid_candidates}, Invalid candidates: {invalid_candidates}, Lightweight index length: {len(lightweight_index)}")
            
    return lightweight_index


def load_candidate_by_offset(source: Union[str, Path, bytes, io.BytesIO], offset: int) -> Dict[str, Any]:
    """
    Load a single candidate record from the JSONL source at the given byte offset.
    This is extremely fast and takes O(1) memory.
    """
    if isinstance(source, (str, Path)):
        with open(source, "rb") as f_in:
            f_in.seek(offset)
            line_bytes = f_in.readline()
    elif isinstance(source, bytes):
        f = io.BytesIO(source)
        f.seek(offset)
        line_bytes = f.readline()
    elif hasattr(source, "read"):
        source.seek(offset)
        line_bytes = source.readline()
    else:
        raise DataLoadError(f"Unsupported source type: {type(source)}")
        
    line = line_bytes.decode("utf-8-sig", errors="replace").strip()
    if line.endswith(","):
        line = line[:-1].strip()
    record = json.loads(line)
    return _normalize_candidate(record)


def get_lightweight_dataset_stats(lightweight_index: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Computes candidate dataset analytics from the lightweight in-memory index.
    This is extremely fast and takes O(1) memory since it does not load raw data.
    """
    total = len(lightweight_index)
    logger.info(f"get_lightweight_dataset_stats: Computing stats for lightweight_index with {total} candidates")
    if total == 0:
        return {
            "total_candidates": 0,
            "with_skills": 0,
            "with_summary": 0,
            "avg_years_experience": 0.0,
            "open_to_work_count": 0,
            "avg_notice_period": 0.0,
            "avg_response_rate": 0.0,
            "skill_frequency": {},
            "top_skills": [],
            "candidate_locations": {},
            "industry_distribution": {},
            "top_roles": [],
            "role_distribution": {},
        }
        
    with_skills = sum(1 for c in lightweight_index if c.get("normalized_skills"))
    with_summary = sum(1 for c in lightweight_index if c.get("current_title"))
    
    yoe_vals = [c.get("years_of_experience") for c in lightweight_index if c.get("years_of_experience") is not None]
    avg_yoe = round(sum(yoe_vals) / len(yoe_vals), 1) if yoe_vals else 0.0
    
    open_to_work_count = sum(1 for c in lightweight_index if c.get("open_to_work"))
    
    notice_vals = [c.get("notice_period_days") for c in lightweight_index if c.get("notice_period_days") is not None]
    avg_notice = round(sum(notice_vals) / len(notice_vals), 1) if notice_vals else 0.0
    
    resp_vals = [c.get("recruiter_response_rate") for c in lightweight_index if c.get("recruiter_response_rate") is not None]
    avg_resp = round(sum(resp_vals) / len(resp_vals), 2) if resp_vals else 0.0
    
    skill_counts = {}
    for c in lightweight_index:
        for s in c.get("normalized_skills", []):
            s_clean = s.strip().title()
            skill_counts[s_clean] = skill_counts.get(s_clean, 0) + 1
            
    location_counts = {}
    for c in lightweight_index:
        l = c.get("location", "Unknown")
        location_counts[l] = location_counts.get(l, 0) + 1
        
    sorted_skills = sorted(skill_counts.items(), key=lambda x: x[1], reverse=True)
    top_skills = [s[0] for s in sorted_skills[:15]]
    
    industry_counts = {}
    for c in lightweight_index:
        ind = c.get("industry", "Unknown")
        industry_counts[ind] = industry_counts.get(ind, 0) + 1
        
    role_counts = {}
    for c in lightweight_index:
        role = c.get("current_title", c.get("current_role", "Unknown")).strip().title()
        if role:
            role_counts[role] = role_counts.get(role, 0) + 1
            
    sorted_roles = sorted(role_counts.items(), key=lambda x: x[1], reverse=True)
    top_roles = [r[0] for r in sorted_roles[:15]]

    logger.info(f"get_lightweight_dataset_stats: Computed stats - total_candidates: {total}, with_skills: {with_skills}, with_summary: {with_summary}")
    
    return {
        "total_candidates": total,
        "with_skills": with_skills,
        "with_summary": with_summary,
        "avg_years_experience": avg_yoe,
        "open_to_work_count": open_to_work_count,
        "avg_notice_period": avg_notice,
        "avg_response_rate": avg_resp,
        "skill_frequency": skill_counts,
        "top_skills": top_skills,
        "candidate_locations": location_counts,
        "industry_distribution": industry_counts,
        "top_roles": top_roles,
        "role_distribution": role_counts,
    }


def candidates_to_dataframe(candidates: List[Dict[str, Any]]) -> pd.DataFrame:
    """
    Converts a list of candidate dictionaries (nested or flat) into a flattened pandas DataFrame.
    Maps raw profile fields to the flattened schema expected by the UI.
    """
    import pandas as pd
    rows = []
    for c in candidates:
        profile = c.get("profile", {}) if isinstance(c.get("profile"), dict) else {}
        
        cid = c.get("candidate_id") or c.get("id") or profile.get("candidate_id")
        current_role = safe_get_current_role(c)
        
        yoe = profile.get("years_of_experience")
        if yoe is None:
            yoe = c.get("years_of_experience")
            
        loc = profile.get("location") or c.get("location")
        country = profile.get("country") or c.get("country")
        loc = str(loc).strip() if loc is not None else ""
        country = str(country).strip() if country is not None else ""
        if loc.lower() in ("none", "null", ""):
            loc = ""
        if country.lower() in ("none", "null", ""):
            country = ""
            
        if loc and country:
            location_str = f"{loc}, {country}"
        elif loc:
            location_str = loc
        elif country:
            location_str = country
        else:
            location_str = "Global / Unspecified"

        headline = profile.get("headline") or c.get("profile_headline") or c.get("headline") or profile.get("profile_headline") or ""
        summary = profile.get("summary") or c.get("summary") or ""
        
        row = dict(c)
        row["candidate_id"] = cid
        row["current_role"] = current_role
        row["current_title"] = current_role
        row["years_of_experience"] = yoe
        row["location"] = location_str
        row["country"] = country if country else None
        row["headline"] = headline
        row["profile_headline"] = headline
        row["summary"] = summary
        
        rows.append(row)
        
    return pd.DataFrame(rows)



