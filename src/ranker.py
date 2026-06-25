"""
Ranking engine: orchestrates all intelligence modules to rank candidates at scale using a retrieval-first architecture.
"""

from typing import Any, Callable, Dict, List, Optional, Tuple, Union
from pathlib import Path
import os
import re
import json
import numpy as np
import time as pytime
import hashlib
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
from tqdm import tqdm

from src.data_loader import (
    build_lightweight_index,
    load_candidate_by_offset,
)
from src.schema_validator import CandidateSchemaValidator
from src.reasoning_engine import ReasoningEngine
from src.scoring_engine import HybridScorer
from src.semantic_engine import SemanticEngine, build_jd_skills_text
from src.text_builder import build_candidate_narrative, build_job_intelligence
from src.utils import logger, OUTPUTS_DIR, PROJECT_ROOT, text_hash, batch_cosine_similarity, normalize_score, load_cache, save_cache, safe_get, safe_get_current_role, safe_float, safe_int, safe_bool

MAX_RETRIEVAL = 5000
MAX_RANKING = 5000
MAX_ANALYSIS = 5000


# --- Serializable Parallel Execution Helpers ---

def _parallel_build_narrative(candidate: Dict[str, Any]) -> str:
    from src.text_builder import build_candidate_narrative
    return build_candidate_narrative(candidate)


def _parallel_score_candidate(args: Tuple[Dict[str, Any], Any, float, Optional[float]]) -> Dict[str, Any]:
    candidate, job_intel, sem_score, sem_skill_score = args
    from src.scoring_engine import HybridScorer
    from src.text_builder import build_candidate_narrative
    from src.utils import safe_get_current_role, get_candidate_company
    scorer = HybridScorer()
    try:
        hybrid = scorer.score_candidate(
            candidate,
            job_intel,
            sem_score,
            sem_skill_score,
        )
        return {
            "candidate_id": candidate.get("candidate_id", "unknown"),
            "profile_headline": candidate.get("profile_headline", ""),
            "current_role": safe_get_current_role(candidate),
            "years_of_experience": candidate.get("years_of_experience"),
            "current_company": get_candidate_company(candidate),
            "company": get_candidate_company(candidate),
            "semantic_score": hybrid["semantic_score"],
            "behavior_score": hybrid["behavior_score"],
            "experience_score": hybrid["experience_score"],
            "skill_score": hybrid["skill_score"],
            "final_score": hybrid["final_score"],
            "score_breakdown": hybrid,
            "experience_details": hybrid["experience_details"],
            "behavior_details": hybrid["behavior_details"],
            "skill_details": hybrid["skill_details"],
            "narrative": build_candidate_narrative(candidate),
            "skills": candidate.get("skills", []),
            "redrob_signals": candidate.get("redrob_signals", {}),
            "_candidate": candidate,
            "_hybrid": hybrid,
        }
    except Exception as e:
        logger.error(f"Error scoring candidate {candidate.get('candidate_id', 'unknown')}: {e}")
        # Return a safe, minimal score entry so pipeline doesn't crash
        return {
            "candidate_id": candidate.get("candidate_id", "unknown"),
            "profile_headline": candidate.get("profile_headline", "Error processing profile"),
            "current_role": safe_get_current_role(candidate),
            "years_of_experience": candidate.get("years_of_experience", 0),
            "current_company": get_candidate_company(candidate),
            "company": get_candidate_company(candidate),
            "semantic_score": 0.0,
            "behavior_score": 0.0,
            "experience_score": 0.0,
            "skill_score": 0.0,
            "final_score": 0.0,
            "score_breakdown": {},
            "experience_details": {},
            "behavior_details": {},
            "skill_details": {},
            "narrative": "",
            "skills": [],
            "redrob_signals": {},
            "_candidate": candidate,
            "_hybrid": {},
        }


def _parallel_generate_reasoning(args: Tuple[Dict[str, Any], Any, Dict[str, Any], int, int]) -> Dict[str, Any]:
    candidate, job_intel, hybrid, rank, total = args
    from src.reasoning_engine import ReasoningEngine
    engine = ReasoningEngine()
    try:
        return engine.generate(
            candidate,
            job_intel,
            hybrid,
            rank,
            total,
        )
    except Exception as e:
        logger.error(f"Error generating reasoning for candidate {candidate.get('candidate_id', 'unknown') if candidate else 'unknown'}: {e}")
        return {
            "reasoning": f"An error occurred while generating deep insights: {str(e)}",
            "strengths": [],
            "potential_risks": [],
            "skill_gaps": [],
            "overall_recommendation": "Ready for evaluation. Select candidate to view details.",
            "confidence_score": 50.0,
        }


# --- Worker Scaling Helper ---

def get_dynamic_workers(task_size: int) -> int:
    import multiprocessing
    try:
        cpu_count = multiprocessing.cpu_count()
    except Exception:
        cpu_count = 4
    if task_size < 50:
        return min(4, cpu_count)
    elif task_size < 500:
        return min(8, cpu_count * 2)
    else:
        return min(16, cpu_count * 4)


def compute_dataset_hash(candidates: Union[List[Dict[str, Any]], str, Path]) -> str:
    if isinstance(candidates, (str, Path)):
        # Ensure candidates is not bytes before passing to Path
        if isinstance(candidates, bytes):
            raise ValueError(f"Cannot pass bytes to Path(). Use bytes directly or convert to string first.")
        p = Path(candidates)
        if p.exists():
            return f"{p.name}_{p.stat().st_size}_{p.stat().st_mtime}"
    h = hashlib.sha256()
    if isinstance(candidates, list):
        for c in candidates[:1000]:
            h.update(str(c.get("candidate_id", "")).encode())
        h.update(str(len(candidates)).encode())
    else:
        h.update(str(candidates).encode())
    return h.hexdigest()[:16]


# --- Lightweight Pre-filtering Helper ---

def pre_filter_lightweight_candidates(
    lightweight_index: List[Dict[str, Any]],
    job_intel: Any,
    open_to_work_only: bool = False,
    min_yoe: Optional[float] = None,
    max_yoe: Optional[float] = None,
) -> Tuple[List[Dict[str, Any]], int]:
    """
    Fast pre-filtering on lightweight index to remove obvious mismatches.
    """
    filtered = []
    removed_count = 0

    jd_text_lower = job_intel.raw_text.lower()
    
    # Required Experience range from job_intel
    exp_min = job_intel.required_experience.get("min", 0)
    exp_max = job_intel.required_experience.get("max", 0)
    
    # Override with manual filters if present
    if min_yoe is not None:
        exp_min = max(exp_min, min_yoe)
    if max_yoe is not None:
        exp_max = min(exp_max, max_yoe) if exp_max > 0 else max_yoe

    # Role check helpers
    is_tech_role = any(
        term in jd_text_lower
        for term in ["ml", "ai", "machine learning", "software", "developer", "engineer", "data science", "retrieval", "search", "ranking", "recommender"]
    )
    non_tech_blocklist = [
        "marketing", "sales", "finance", "hr", "human resources", "recruiter", "talent acquisition",
        "accountant", "accounting", "auditor", "salesperson", "telemarketer", "product marketer"
    ]
    tech_allowlist = [
        "engineer", "developer", "programmer", "coder", "scientist", "analyst", "tech", "ml", "ai", "data", "software"
    ]

    is_civil_engineer = "civil" in jd_text_lower and "engineer" in jd_text_lower
    is_accountant = "accountant" in jd_text_lower or "accounting" in jd_text_lower

    # Location matching
    jd_locs = [loc.lower() for loc in (getattr(job_intel, "locations", []) or [])]
    has_remote_allowance = any("remote" in loc or "hybrid" in loc or "anywhere" in loc for loc in jd_locs) or not jd_locs

    for c in lightweight_index:
        cid = c.get("candidate_id", "unknown")
        role = safe_get_current_role(c)
        if role == "Unknown Role":
            logger.error(f"Missing current_title and current_role for candidate {cid} in pre-filter")
            CandidateSchemaValidator.log_missing_fields(c, cid)
        
        # 1. Open to Work Filter
        if open_to_work_only and not c.get("open_to_work", False):
            removed_count += 1
            continue
            
        # 2. Experience Check
        yoe = c.get("years_of_experience")
        if yoe is not None:
            if exp_min > 0 and yoe < max(1.0, exp_min - 3):
                removed_count += 1
                continue
            if exp_max > 0 and yoe > exp_max + 12:
                removed_count += 1
                continue

        # 3. Role / Title Relevance Check
        title = role.lower()
        if title:
            if is_tech_role:
                has_blocklist = any(b in title for b in non_tech_blocklist)
                has_allowlist = any(a in title for a in tech_allowlist)
                if has_blocklist and not has_allowlist:
                    removed_count += 1
                    continue
            if is_civil_engineer:
                if not any(t in title for t in ["civil", "construction", "architect", "site"]):
                    removed_count += 1
                    continue
            if is_accountant:
                if not any(t in title for t in ["account", "finance", "audit", "tax"]):
                    removed_count += 1
                    continue

        # 4. Location Check
        if jd_locs and not has_remote_allowance:
            c_loc = c.get("location", "").lower()
            if not any(loc in c_loc for loc in jd_locs) and c_loc != "remote" and c_loc != "hybrid":
                removed_count += 1
                continue

        filtered.append(c)

    return filtered, removed_count


# --- Main Ranker Class ---

class Ranker:
    """
    Enterprise orchestrator with memory-only caching, pre-filtering,
    and approximate nearest-neighbor retrieval via FAISS.
    """

    def __init__(
        self,
        semantic_engine: Optional[SemanticEngine] = None,
        progress_callback: Optional[Callable[[str, float], None]] = None,
    ):
        self.semantic_engine = semantic_engine or SemanticEngine()
        self.hybrid_scorer = HybridScorer()
        self.reasoning_engine = ReasoningEngine()
        self.progress_callback = progress_callback
        self.diagnostics = {}
        self.funnel_metrics = {
            "total": 0,
            "filtered": 0,
            "retrieved": 0,
            "scored": 0,
            "reasoned": 0
        }
        self.stage_timings = {}
        self._last_stage = None
        self._last_stage_start = None

    def _report(self, message: str, progress: float = 0.0):
        now = pytime.time()
        if self._last_stage is not None and self._last_stage_start is not None:
            duration_ms = (now - self._last_stage_start) * 1000
            self.stage_timings[self._last_stage] = {
                "start_ms": self._last_stage_start,
                "end_ms": now,
                "duration_ms": duration_ms,
            }
            logger.info("STAGE_END %s %.2fms", self._last_stage, duration_ms)

        self._last_stage = message
        self._last_stage_start = now
        self.stage_timings.setdefault(message, {
            "start_ms": now,
            "end_ms": None,
            "duration_ms": None,
        })
        logger.info("STAGE_START %s", message)
        logger.info("%s (%.0f%%)", message, progress * 100)
        if self.progress_callback:
            self.progress_callback(message, progress)

    def rank(
        self,
        jd_text: str,
        candidates: Union[List[Dict[str, Any]], str, Path],
        candidates_file_path: Optional[Union[str, Path]] = None,
        top_n: Optional[int] = None,
        vector_search_limit: int = 10000,
        retrieval_limit: int = 1000,
        fast_mode: bool = False,
        open_to_work_only: bool = False,
        min_yoe: Optional[float] = None,
        max_yoe: Optional[float] = None,
    ) -> pd.DataFrame:
        """
        Retrieval-First ranking pipeline matching the 7 progress stages:
        1. Loading Candidates...
        2. Extracting Job Intelligence...
        3. Building Candidate Profiles...
        4. Generating Embeddings...
        5. Retrieving Top Candidates...
        6. Scoring Candidates...
        7. Generating Rankings...
        """
        import gc
        start_total = pytime.time()
        analysis_start_time = start_total
        last_heartbeat_time = start_total
        processed_count = 0

        # O(1) Candidate lookup dictionary
        candidates_by_id = {}
        if isinstance(candidates, list):
            for c in candidates:
                if isinstance(c, dict) and c.get("candidate_id"):
                    candidates_by_id[str(c["candidate_id"])] = c
        
        # --- Stage 1: Loading Candidates... ---
        self._report("Loading Candidates...", 0.10)
        dataset_hash = compute_dataset_hash(candidates)
        jd_hash = text_hash(jd_text)
        
        # Enforce memory limits to clear out-of-session items
        from src.utils import enforce_memory_limits
        enforce_memory_limits(current_jd_hash=jd_hash, current_cand_hash=dataset_hash)

        # --- Stage 2: Extracting Job Intelligence... ---
        self._report("Extracting Job Intelligence...", 0.20)
        stage_start = pytime.time()
        job_intel = build_job_intelligence(jd_text)
        self._job_intel = job_intel
        logger.info("JD_PARSED")
        logger.info(f"STAGE_COMPLETE: JD_PARSED {pytime.time() - stage_start:.2f}s")

        # --- Stage 3: Building Candidate Profiles... ---
        self._report("Building Candidate Profiles...", 0.35)
        t_load_start = pytime.time()
        
        # Handle different candidates formats (lightweight index list vs raw data vs path)
        if isinstance(candidates, (str, Path)):
            # Ensure candidates is not bytes before passing to Path
            if isinstance(candidates, bytes):
                raise ValueError(f"Cannot pass bytes to Path(). Use bytes directly or convert to string first.")
            candidates_file_path = Path(candidates)
            lightweight_index = build_lightweight_index(candidates_file_path)
            total_loaded = len(lightweight_index)
        elif isinstance(candidates, list):
            if not candidates:
                lightweight_index = []
                total_loaded = 0
            elif "file_offset" in candidates[0]:
                lightweight_index = candidates
                total_loaded = len(lightweight_index)
            else:
                # List of full dicts: convert to lightweight index and write to temp file
                total_loaded = len(candidates)
                if not candidates_file_path:
                    candidates_file_path = PROJECT_ROOT / "cache" / "temp_candidates.jsonl"
                    candidates_file_path.parent.mkdir(exist_ok=True)
                    with open(candidates_file_path, "w", encoding="utf-8") as f:
                        for c in candidates:
                            f.write(json.dumps(c) + "\n")
                
                source_input = candidates_file_path
                if isinstance(source_input, (str, Path)):
                    # Ensure source_input is not bytes before passing to Path
                    if isinstance(source_input, bytes):
                        raise ValueError(f"Cannot pass bytes to Path(). Use bytes directly or convert to string first.")
                    source_input = Path(source_input)
                lightweight_index = build_lightweight_index(source_input)
        else:
            # Fallback
            source_input = candidates_file_path
            if isinstance(source_input, (str, Path)):
                # Ensure source_input is not bytes before passing to Path
                if isinstance(source_input, bytes):
                    raise ValueError(f"Cannot pass bytes to Path(). Use bytes directly or convert to string first.")
                source_input = Path(source_input)
            lightweight_index = build_lightweight_index(source_input)
            total_loaded = len(lightweight_index)

        # Perform pre-filtering
        filtered_lightweight, total_filtered = pre_filter_lightweight_candidates(
            lightweight_index, job_intel, open_to_work_only, min_yoe, max_yoe
        )
        loading_time = pytime.time() - t_load_start
        
        self.funnel_metrics["total"] = total_loaded
        self.funnel_metrics["filtered"] = len(filtered_lightweight)

        # Build O(1) lightweight index dictionary
        lightweight_by_id = {}
        for c in lightweight_index:
            if isinstance(c, dict) and c.get("candidate_id"):
                lightweight_by_id[str(c["candidate_id"])] = c

        if not filtered_lightweight:
            self._report("Ranking complete!", 1.0)
            now = pytime.time()
            if self._last_stage is not None and self._last_stage_start is not None:
                duration_ms = (now - self._last_stage_start) * 1000
                self.stage_timings[self._last_stage] = {
                    "start_ms": self._last_stage_start,
                    "end_ms": now,
                    "duration_ms": duration_ms,
                }
                logger.info("STAGE_END %s %.2fms", self._last_stage, duration_ms)
            empty_df = pd.DataFrame(columns=[
                "candidate_id", "profile_headline", "current_role", "years_of_experience",
                "semantic_score", "behavior_score", "experience_score", "skill_score",
                "final_score", "reasoning", "strengths", "potential_risks", "skill_gaps",
                "overall_recommendation", "confidence_score"
            ])
            self._ranked_df = empty_df
            return empty_df

# --- Stage 4: Fast metadata retrieval ---
        if len(filtered_lightweight) > 5000:
            jd_req_skills = {s.lower().strip() for s in job_intel.required_skills}
            jd_pref_skills = {s.lower().strip() for s in job_intel.preferred_skills}
            jd_title_words = {w for w in re.findall(r'\w+', job_intel.seniority_level.lower() + " " + job_intel.raw_text.split('\n')[0].lower()) if len(w) > 2}
            
            for c in filtered_lightweight:
                cid = c.get("candidate_id", "unknown")
                role = safe_get_current_role(c)
                if role == "Unknown Role":
                    logger.warning(f"Missing current_title/current_role for candidate {cid} during retrieval scoring")
                
                skills_set = set(c.get("normalized_skills", []))
                skill_overlap = len(skills_set.intersection(jd_req_skills)) * 3.0
                skill_overlap += len(skills_set.intersection(jd_pref_skills)) * 1.5
                
                title_match = 0.0
                c_title_words = set(re.findall(r'\w+', str(role).lower()))
                if c_title_words.intersection(jd_title_words):
                    title_match = 5.0
                
                experience_score = safe_float(c.get("years_of_experience"), 0.0)
                location_score = 0.0
                preferred_locations = [loc.lower() for loc in getattr(job_intel, "locations", []) or []]
                if preferred_locations and isinstance(c.get("location"), str):
                    loc = c.get("location", "").lower()
                    if any(pref in loc for pref in preferred_locations):
                        location_score = 2.0
                
                c["location_score"] = location_score * 10.0 if isinstance(location_score, (int, float)) else 0.0
                c["retrieval_score"] = skill_overlap + title_match + min(experience_score, 10.0) * 0.2 + location_score
            
            filtered_lightweight.sort(key=lambda x: x.get("retrieval_score", 0.0), reverse=True)
            retrieval_pool = filtered_lightweight[:500]
            logger.info("TWO_STAGE_RETRIEVAL: reduced from %d to top %d candidates", len(filtered_lightweight), len(retrieval_pool))
        else:
            retrieval_pool = filtered_lightweight

        if pytime.time() - analysis_start_time > 300.0:
            raise TimeoutError("Analysis timeout")

        logger.info("RETRIEVAL_STARTED")
        retrieval_stage_start = pytime.time()

        # --- Stage 4: Generating Embeddings only for top candidates ---
        self._report("Generating Embeddings...", 0.45)
        retrieval_texts = [f"{safe_get_current_role(c)} | Skills: {', '.join(c.get('normalized_skills', []))}" for c in retrieval_pool]
        retrieval_keys = [str(c.get("candidate_id", f"candidate_{i}")) for i, c in enumerate(retrieval_pool)]
        
        # Enhanced embedding generation with retry mechanism and error handling
        retrieval_embs = None
        max_retries = 3
        retry_delay = 1
        
        for attempt in range(max_retries):
            try:
                logger.info(f"Embedding generation attempt {attempt + 1}/{max_retries} for {len(retrieval_texts)} top candidates")
                retrieval_embs = self.semantic_engine.encode(
                    retrieval_texts,
                    show_progress=False,
                    use_cache=True,
                    keys=retrieval_keys,
                )
                
                if retrieval_embs is not None and len(retrieval_embs) == len(retrieval_texts):
                    logger.info(f"Successfully generated embeddings for {len(retrieval_embs)} candidates")
                    break
                else:
                    logger.warning(f"Embedding generation returned unexpected shape: {retrieval_embs.shape if retrieval_embs is not None else 'None'}")
                    if attempt < max_retries - 1:
                        pytime.sleep(retry_delay)
                        retry_delay *= 2
            except Exception as e:
                logger.error(f"Embedding generation attempt {attempt + 1} failed: {str(e)}")
                if attempt < max_retries - 1:
                    pytime.sleep(retry_delay)
                    retry_delay *= 2
                else:
                    logger.error("All embedding generation attempts failed. Using fallback embeddings.")
                    # Fallback: generate zero embeddings
                    retrieval_embs = np.zeros((len(retrieval_texts), 384), dtype=np.float32)
        
        # JD embedding with retry
        jd_emb = None
        for attempt in range(max_retries):
            try:
                jd_emb = self.semantic_engine.encode_single(job_intel.semantic_text)
                if jd_emb is not None:
                    break
            except Exception as e:
                logger.error(f"JD embedding generation attempt {attempt + 1} failed: {str(e)}")
                if attempt < max_retries - 1:
                    pytime.sleep(retry_delay)
                else:
                    # JD embedding generation failed. Using fallback.
                    jd_emb = np.zeros(384, dtype=np.float32)
        
        # --- Stage 5: Retrieving Top Candidates... ---
        self._report("Retrieving Top Candidates...", 0.60)
        t_retrieval_start = pytime.time()
        
        # Apply safety limits
        retrieval_limit = min(retrieval_limit, MAX_RETRIEVAL)
        reasoning_limit = min(MAX_ANALYSIS, len(filtered_lightweight))
        top_n = min(top_n if top_n is not None else MAX_RANKING, MAX_RANKING)
        
        top_k = min(len(retrieval_pool), retrieval_limit)

        try:
            import faiss
            embedding_dim = retrieval_embs.shape[1]
            index = faiss.IndexFlatIP(embedding_dim)
            index.add(retrieval_embs.astype('float32'))
            D, I = index.search(jd_emb.reshape(1, -1).astype('float32'), top_k)
            top_indices = [idx for idx in I[0].tolist() if idx >= 0]
        except Exception as faiss_err:
            logger.warning("FAISS retrieval failed: %s. Falling back to NumPy.", faiss_err)
            similarities = batch_cosine_similarity(retrieval_embs, jd_emb)
            top_indices = np.argsort(similarities)[::-1][:top_k].tolist()

        top_lightweight = [retrieval_pool[idx] for idx in top_indices]
        retrieval_time = pytime.time() - t_retrieval_start
        
        self.funnel_metrics["retrieved"] = len(top_lightweight)
        logger.info("RETRIEVAL_COMPLETE")
        logger.info(f"STAGE_COMPLETE: RETRIEVAL_COMPLETE {pytime.time() - retrieval_stage_start:.2f}s")

        # Create base placeholder DataFrame immediately for progressive updates
        initial_rows = []
        for idx, c in enumerate(top_lightweight):
            # Log missing fields during DataFrame creation
            cid = c.get("candidate_id", f"index_{idx}")
            role = safe_get_current_role(c)
            if role == "Unknown Role":
                logger.warning(f"Missing current_title/current_role for candidate {cid} during DataFrame creation")
                CandidateSchemaValidator.log_missing_fields(c, cid)
            
            # Generate fallback headline if missing
            headline = c.get("profile_headline") or c.get("headline") or f"{role} with {c.get('years_of_experience', 0) or 0} years experience"
            
            # Generate fallback recommendation based on available data
            yoe = c.get("years_of_experience", 0)
            skills_count = len(c.get("normalized_skills", []))
            if yoe >= 5 and skills_count >= 5:
                fallback_rec = "Strong Match - Experienced candidate with solid skill set"
            elif yoe >= 3 and skills_count >= 3:
                fallback_rec = "Good Match - Qualified candidate with relevant experience"
            elif yoe >= 1 and skills_count >= 2:
                fallback_rec = "Consider - Potential candidate requiring further evaluation"
            else:
                fallback_rec = "Ready for evaluation - Select candidate to view detailed AI insights"
            
            from src.utils import get_candidate_company
            initial_rows.append({
                "candidate_id": c.get("candidate_id", ""),
                "profile_headline": headline,
                "current_role": role,
                "years_of_experience": c.get("years_of_experience", 0),
                "location": c.get("location", "Global / Unspecified"),
                "location_score": float(c.get("location_score", 0.0) or 0.0),
                "education_tier": c.get("education_tier", "Not Specified"),
                "industry": c.get("industry", "Not Specified"),
                "current_company": get_candidate_company(c),
                "company": get_candidate_company(c),
                "semantic_score": 0.0,
                "behavior_score": 0.0,
                "experience_score": 0.0,
                "skill_score": 0.0,
                "final_score": 0.0,
                "score": 0.0,
                "fit_score": 0.0,
                "rank_score": 0.0,
                "scored": False,
                "rank": idx + 1,
                "overall_recommendation": fallback_rec,
                "reasoning": "Scoring in progress...",
                "strengths": [],
                "potential_risks": [],
                "skill_gaps": [],
                "confidence_score": 50.0,
                "file_offset": c.get("file_offset", 0),
                "normalized_skills": c.get("normalized_skills", []),
                "score_breakdown": {},
                "experience_details": {},
                "behavior_details": {},
                "skill_details": {},
                "skills": [],
                "redrob_signals": {},
                "narrative": ""
            })
        self._ranked_df = pd.DataFrame(initial_rows)
        row_by_cid = {
            self._ranked_df.at[idx, "candidate_id"]: idx
            for idx in self._ranked_df.index
        }
        # --- Stage 6: Scoring Candidates... ---
        logger.info("SCORING_STARTED")
        scoring_stage_start = pytime.time()
        self._report("Scoring Candidates...", 0.80)
        t_analysis_start = pytime.time()
        batch_size = 100
        num_workers = get_dynamic_workers(batch_size)  # Initialize workers for later use

        # Pre-compute JD skills embedding once
        jd_skills_text = build_jd_skills_text(
            job_intel.required_skills,
            job_intel.preferred_skills,
            jd_text,
        )
        jd_skills_emb = self.semantic_engine.encode_single(jd_skills_text)
        
        for start_idx in range(0, len(top_lightweight), batch_size):
            # Check timeout
            if pytime.time() - analysis_start_time > 300.0:
                raise TimeoutError("Analysis timeout")

            # Check heartbeat
            if pytime.time() - last_heartbeat_time >= 5.0:
                logger.info(f"ANALYSIS_HEARTBEAT: processed={processed_count}")
                last_heartbeat_time = pytime.time()

            batch_cands = top_lightweight[start_idx:start_idx + batch_size]
            
            # Lazy load profiles for this batch using O(1) candidate lookup map
            batch_full = []
            for c in batch_cands:
                try:
                    if candidates_file_path:
                        source_input = candidates_file_path
                        if isinstance(source_input, (str, Path)):
                            # Ensure source_input is not bytes before passing to Path
                            if isinstance(source_input, bytes):
                                raise ValueError(f"Cannot pass bytes to Path(). Use bytes directly or convert to string first.")
                            source_input = Path(source_input)
                        fc = load_candidate_by_offset(source_input, c.get("file_offset", 0))
                    else:
                        fc = candidates_by_id.get(str(c.get("candidate_id")), c)
                    batch_full.append(fc)
                except Exception as e:
                    logger.error(f"Error loading candidate {c.get('candidate_id', 'unknown')}: {e}")
                    batch_full.append(c)

            # Build narratives
            num_workers = get_dynamic_workers(len(batch_full))
            if len(batch_full) > 20:
                with ThreadPoolExecutor(max_workers=num_workers) as executor:
                    batch_narratives = list(executor.map(_parallel_build_narrative, batch_full))
            else:
                batch_narratives = [build_candidate_narrative(fc) for fc in batch_full]

            # Generate full embeddings
            batch_keys = [str(fc.get("candidate_id", f"candidate_{i}")) for i, fc in enumerate(batch_full)]
            batch_full_embs = self.semantic_engine.encode(
                batch_narratives,
                show_progress=False,
                use_cache=True,
                keys=batch_keys,
            )

            # Compute semantic scores
            batch_similarities = batch_cosine_similarity(batch_full_embs, jd_emb)
            batch_semantic_scores = normalize_score(batch_similarities, min_val=-0.2, max_val=1.0)

            # Compute semantic skill scores using pre-computed JD skills embedding
            batch_skill_texts = [
                " ".join(str(s) for s in fc.get("skills", [])) + " " + batch_narratives[i]
                for i, fc in enumerate(batch_full)
            ]
            batch_skill_scores = self.semantic_engine.score_skill_semantic(
                jd_skills_text, batch_skill_texts, jd_skills_emb=jd_skills_emb
            )

            # Build score args and score in parallel
            score_args = []
            for i, fc in enumerate(batch_full):
                sem_score = float(batch_semantic_scores[i]) if len(batch_semantic_scores) > i else 50.0
                sem_skill = float(batch_skill_scores[i]) if len(batch_skill_scores) > i else None
                score_args.append((fc, job_intel, sem_score, sem_skill))

            if len(batch_full) > 20:
                with ThreadPoolExecutor(max_workers=num_workers) as executor:
                    batch_results = list(executor.map(_parallel_score_candidate, score_args))
            else:
                batch_results = [_parallel_score_candidate(args) for args in score_args]

            # Update master DataFrame
            missing_update_rows = 0
            for r in batch_results:
                cid = r["candidate_id"]
                idx = row_by_cid.get(cid)
                if idx is not None:
                    self._ranked_df.at[idx, "semantic_score"] = r["semantic_score"]
                    self._ranked_df.at[idx, "behavior_score"] = r["behavior_score"]
                    self._ranked_df.at[idx, "experience_score"] = r["experience_score"]
                    self._ranked_df.at[idx, "skill_score"] = r["skill_score"]
                    self._ranked_df.at[idx, "final_score"] = r["final_score"]
                    self._ranked_df.at[idx, "score"] = r.get("final_score", 0.0)
                    self._ranked_df.at[idx, "fit_score"] = r.get("final_score", 0.0)
                    self._ranked_df.at[idx, "rank_score"] = r.get("final_score", 0.0)
                    self._ranked_df.at[idx, "score_breakdown"] = r["score_breakdown"]
                    self._ranked_df.at[idx, "experience_details"] = r["experience_details"]
                    self._ranked_df.at[idx, "behavior_details"] = r["behavior_details"]
                    self._ranked_df.at[idx, "skill_details"] = r["skill_details"]
                    self._ranked_df.at[idx, "location_score"] = float(r.get("location_score", self._ranked_df.at[idx, "location_score"]))
                    self._ranked_df.at[idx, "narrative"] = r["narrative"]
                    self._ranked_df.at[idx, "skills"] = r["skills"]
                    self._ranked_df.at[idx, "redrob_signals"] = r["redrob_signals"]
                    self._ranked_df.at[idx, "current_company"] = r.get("current_company", self._ranked_df.at[idx, "current_company"])
                    self._ranked_df.at[idx, "company"] = r.get("company", self._ranked_df.at[idx, "company"])
                    self._ranked_df.at[idx, "scored"] = True
                else:
                    missing_update_rows += 1

            if missing_update_rows > 0:
                logger.warning(
                    f"{missing_update_rows} scoring results could not be mapped to ranked rows"
                )

            processed_count += len(batch_full)
            logger.info(f"PROCESSED {processed_count}/{len(top_lightweight)}")
            try:
                import streamlit as st
                st.session_state.analysis_last_heartbeat = pytime.time()
                st.session_state.analysis_processed_count = processed_count
            except Exception:
                pass
            logger.info(f"Heartbeat: {processed_count}")

        # Capture pre-sort ranking order for smoke testing and validation
        self._pre_sort_df = self._ranked_df.copy()

        missing_score_count = int((self._ranked_df["scored"] == False).sum())
        for idx in self._ranked_df.index:
            if not self._ranked_df.at[idx, "scored"]:
                self._ranked_df.at[idx, "semantic_score"] = 0.0
                self._ranked_df.at[idx, "behavior_score"] = 0.0
                self._ranked_df.at[idx, "experience_score"] = 0.0
                self._ranked_df.at[idx, "skill_score"] = 0.0
                self._ranked_df.at[idx, "final_score"] = 0.0
                self._ranked_df.at[idx, "score"] = 0.0
                self._ranked_df.at[idx, "fit_score"] = 0.0
                self._ranked_df.at[idx, "rank_score"] = 0.0

        if missing_score_count > 0:
            logger.warning(
                f"{missing_score_count} candidates missing scores after scoring"
            )

        self._ranked_df["semantic_score"] = self._ranked_df["semantic_score"].fillna(0.0)
        self._ranked_df["behavior_score"] = self._ranked_df["behavior_score"].fillna(0.0)
        self._ranked_df["experience_score"] = self._ranked_df["experience_score"].fillna(0.0)
        self._ranked_df["skill_score"] = self._ranked_df["skill_score"].fillna(0.0)
        self._ranked_df["final_score"] = self._ranked_df["final_score"].fillna(0.0)
        self._ranked_df["score"] = self._ranked_df["score"].fillna(0.0)
        self._ranked_df["fit_score"] = self._ranked_df["fit_score"].fillna(0.0)
        self._ranked_df["rank_score"] = self._ranked_df["rank_score"].fillna(0.0)

        # Sort and rank dataframe once after the entire loop completes
        self._ranked_df = self._ranked_df.sort_values("final_score", ascending=False).reset_index(drop=True)
        self._ranked_df["rank"] = range(1, len(self._ranked_df) + 1)

        analysis_time = pytime.time() - t_analysis_start
        scoring_time_ms = analysis_time * 1000
        self.funnel_metrics["scored"] = len(self._ranked_df)
        logger.info("SCORING_COMPLETE")
        logger.info(f"STAGE_COMPLETE: SCORING_COMPLETE {analysis_time:.2f}s")
        logger.info(
            "RANKING_INPUT_COUNT=%d RANKING_OUTPUT_COUNT=%d MISSING_SCORE_COUNT=%d RANKING_TIME_MS=%.1f",
            len(top_lightweight),
            len(self._ranked_df),
            missing_score_count,
            scoring_time_ms,
        )

        # --- Stage 7: Generating Rankings... ---
        logger.info("RANKING_STARTED")
        ranking_stage_start = pytime.time()
        self._report("Generating Rankings...", 0.95)
        t_reason_start = pytime.time()
        
        # Pre-populate detailed reasoning ONLY for top candidates (Safety Check)
        reasoning_args = []
        for idx in self._ranked_df.index[:reasoning_limit]:
            # Check timeout
            if pytime.time() - analysis_start_time > 300.0:
                raise TimeoutError("Analysis timeout")

            rank = int(self._ranked_df.at[idx, "rank"])
            cid = self._ranked_df.at[idx, "candidate_id"]
            
            try:
                if candidates_file_path:
                    c_index_entry = lightweight_by_id.get(str(cid), None)
                    if c_index_entry:
                        source_input = candidates_file_path
                        if isinstance(source_input, (str, Path)):
                            # Ensure source_input is not bytes before passing to Path
                            if isinstance(source_input, bytes):
                                raise ValueError(f"Cannot pass bytes to Path(). Use bytes directly or convert to string first.")
                            source_input = Path(source_input)
                        candidate_full = load_candidate_by_offset(source_input, c_index_entry["file_offset"])
                    else:
                        candidate_full = self._ranked_df.at[idx, "score_breakdown"]
                else:
                    candidate_full = candidates_by_id.get(str(cid), None)
            except Exception as e:
                logger.error(f"Error loading full profile for candidate {cid} during reasoning: {e}")
                candidate_full = None
                
            hybrid = self._ranked_df.at[idx, "score_breakdown"]
            reasoning_args.append((candidate_full, job_intel, hybrid, rank, len(self._ranked_df)))

        if reasoning_args:
            if len(reasoning_args) > 2:
                with ThreadPoolExecutor(max_workers=num_workers) as executor:
                    reasoning_results = list(executor.map(_parallel_generate_reasoning, reasoning_args))
            else:
                reasoning_results = [_parallel_generate_reasoning(args) for args in reasoning_args]
        else:
            reasoning_results = []
            
        self.funnel_metrics["reasoned"] = len(reasoning_results)

        # Fill detailed reasoning
        reasoning_fields = ["reasoning", "strengths", "potential_risks", "skill_gaps", "overall_recommendation", "confidence_score"]
        for i, args in enumerate(reasoning_args):
            idx = i
            res = reasoning_results[i]
            for field in reasoning_fields:
                self._ranked_df.at[idx, field] = res[field]

        # Fill default placeholders for remaining candidates (to be enriched lazily on UI click)
        for idx in self._ranked_df.index:
            rank = int(self._ranked_df.at[idx, "rank"])
            final_score = self._ranked_df.at[idx, "final_score"]
            
            # Ensure all candidates have recommendations
            if pd.isna(self._ranked_df.at[idx, "overall_recommendation"]) or self._ranked_df.at[idx, "overall_recommendation"] == "":
                if final_score >= 70:
                    self._ranked_df.at[idx, "overall_recommendation"] = "Strong Match - High potential candidate"
                elif final_score >= 50:
                    self._ranked_df.at[idx, "overall_recommendation"] = "Good Match - Qualified candidate"
                elif final_score >= 30:
                    self._ranked_df.at[idx, "overall_recommendation"] = "Consider - Potential candidate"
                else:
                    self._ranked_df.at[idx, "overall_recommendation"] = "Ready for evaluation. Select candidate to view detailed AI insights."
            
            # Ensure all candidates have reasoning text
            if pd.isna(self._ranked_df.at[idx, "reasoning"]) or self._ranked_df.at[idx, "reasoning"] == "":
                self._ranked_df.at[idx, "reasoning"] = "Pending deep intelligence generation. Select this candidate in the details panel to generate explanations."
            
            # Ensure all candidates have confidence score
            if pd.isna(self._ranked_df.at[idx, "confidence_score"]):
                self._ranked_df.at[idx, "confidence_score"] = round(final_score, 1)
            
            if rank > reasoning_limit:
                self._ranked_df.at[idx, "overall_recommendation"] = "Ready for evaluation. Select candidate to view detailed AI insights."
                self._ranked_df.at[idx, "reasoning"] = "Pending deep intelligence generation. Select this candidate in the details panel to generate explanations."
                self._ranked_df.at[idx, "confidence_score"] = round(final_score, 1)

        if top_n:
            self._ranked_df = self._ranked_df.head(top_n)

        reasoning_time = pytime.time() - t_reason_start
        logger.info("RANKING_COMPLETE")
        logger.info(f"STAGE_COMPLETE: RANKING_COMPLETE {reasoning_time:.2f}s")
        total_time = pytime.time() - start_total

        # Set up Diagnostics metrics
        try:
            import psutil
            process = psutil.Process(os.getpid())
            mem_usage = f"{process.memory_info().rss / (1024 * 1024):.1f} MB"
        except Exception:
            mem_usage = "N/A"

        self.diagnostics = {
            "dataset_size": total_loaded,
            "candidates_processed": len(filtered_lightweight),
            "filtered_candidates": total_filtered,
            "device": self.semantic_engine.device.upper(),
            "faiss_status": "Active (In-Memory ANN)",
            "cache_status": "Memory-Only (Session Local)",
            "loading_time": f"{loading_time:.2f}s",
            "retrieval_time": f"{retrieval_time:.2f}s",
            "analysis_time": f"{analysis_time:.2f}s",
            "reasoning_time": f"{reasoning_time:.2f}s",
            "total_time": f"{total_time:.2f}s",
            "memory_usage": mem_usage,
        }

        self._report("Ranking complete!", 1.0)
        
        gc.collect()
        return self._ranked_df

    @property
    def job_intelligence(self) -> Optional[Any]:
        return getattr(self, "_job_intel", None)

    @property
    def ranked_results(self) -> Optional[pd.DataFrame]:
        return getattr(self, "_ranked_df", None)

    def save_default_output(self, df: pd.DataFrame) -> str:
        """Save ranked candidates to outputs/ranked_candidates.csv."""
        from src.exporter import export_ranked_csv
        path = OUTPUTS_DIR / "ranked_candidates.csv"
        export_ranked_csv(df, path)
        return str(path)
