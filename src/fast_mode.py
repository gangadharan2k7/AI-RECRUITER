"""
Fast Mode 2.0 for AI Recruiter V4.1
Automatically activates for >500K candidates
Uses multi-stage pipeline to analyze large datasets efficiently
"""
import logging
from typing import List, Dict, Optional, Tuple
import time as pytime

logger = logging.getLogger(__name__)


class FastModePipeline:
    """
    Multi-stage pipeline for analyzing large datasets efficiently.
    Activates automatically when candidate_count > 500,000.
    
    Pipeline:
    500,000 Candidates
    ↓ JD Pre-filter
    50,000 Candidates
    ↓ FAISS Retrieval
    10,000 Candidates
    ↓ Deep Analysis
    2,500 Candidates
    ↓ Final Ranking
    """
    
    def __init__(self, candidate_count: int):
        """
        Initialize Fast Mode pipeline.
        
        Args:
            candidate_count: Total number of candidates
        """
        self.candidate_count = candidate_count
        self.fast_mode_enabled = candidate_count > 500000
        self.pipeline_stages = []
        self.stage_results = {}
        
        if self.fast_mode_enabled:
            logger.info(f"⚡ Fast Mode 2.0 Enabled for {candidate_count:,} candidates")
        else:
            logger.info(f"Standard Mode for {candidate_count:,} candidates")
    
    def should_use_fast_mode(self) -> bool:
        """Check if Fast Mode should be used."""
        return self.fast_mode_enabled
    
    def get_pipeline_config(self) -> Dict[str, any]:
        """
        Get pipeline configuration based on dataset size.
        
        Returns:
            Dictionary with pipeline configuration
        """
        if self.candidate_count <= 500000:
            # Small dataset - standard pipeline
            return {
                'mode': 'standard',
                'jd_prefilter_ratio': 1.0,  # No pre-filtering
                'retrieval_limit': self.candidate_count,
                'deep_analysis_limit': self.candidate_count,
                'final_ranking_limit': self.candidate_count
            }
        elif self.candidate_count <= 1000000:
            # Medium dataset - moderate pre-filtering
            return {
                'mode': 'fast',
                'jd_prefilter_ratio': 0.05,  # Keep 5%
                'retrieval_limit': 50000,
                'deep_analysis_limit': 10000,
                'final_ranking_limit': 5000
            }
        elif self.candidate_count <= 2500000:
            # Large dataset - aggressive pre-filtering
            return {
                'mode': 'fast',
                'jd_prefilter_ratio': 0.03,  # Keep 3%
                'retrieval_limit': 75000,
                'deep_analysis_limit': 10000,
                'final_ranking_limit': 3000
            }
        else:
            # Very large dataset - maximum pre-filtering
            return {
                'mode': 'fast',
                'jd_prefilter_ratio': 0.02,  # Keep 2%
                'retrieval_limit': 50000,
                'deep_analysis_limit': 7500,
                'final_ranking_limit': 2500
            }
    
    def execute_stage(
        self,
        stage_name: str,
        stage_func: callable,
        *args,
        **kwargs
    ) -> any:
        """
        Execute a pipeline stage with timing and logging.
        
        Args:
            stage_name: Name of the stage
            stage_func: Function to execute
            *args: Arguments to pass to stage_func
            **kwargs: Keyword arguments to pass to stage_func
            
        Returns:
            Result of stage_func
        """
        t_start = pytime.time()
        logger.info(f"Fast Mode Stage: {stage_name} - Starting")
        
        try:
            result = stage_func(*args, **kwargs)
            elapsed_ms = (pytime.time() - t_start) * 1000
            logger.info(f"Fast Mode Stage: {stage_name} - Completed in {elapsed_ms:.2f}ms")
            
            self.stage_results[stage_name] = {
                'success': True,
                'elapsed_ms': elapsed_ms,
                'result_count': len(result) if hasattr(result, '__len__') else 1
            }
            
            return result
        except Exception as e:
            elapsed_ms = (pytime.time() - t_start) * 1000
            logger.error(f"Fast Mode Stage: {stage_name} - Failed after {elapsed_ms:.2f}ms: {e}")
            
            self.stage_results[stage_name] = {
                'success': False,
                'elapsed_ms': elapsed_ms,
                'error': str(e)
            }
            
            raise
    
    def get_stage_results(self) -> Dict[str, Dict[str, any]]:
        """Get results of all executed stages."""
        return self.stage_results
    
    def get_pipeline_summary(self) -> str:
        """Get a summary of the pipeline execution."""
        if not self.stage_results:
            return "No stages executed yet"
        
        summary = f"Fast Mode Pipeline Summary ({self.candidate_count:,} candidates):\n"
        total_time = 0
        
        for stage_name, result in self.stage_results.items():
            status = "✅" if result['success'] else "❌"
            elapsed = result['elapsed_ms']
            total_time += elapsed
            
            if result['success']:
                count = result.get('result_count', 'N/A')
                summary += f"{status} {stage_name}: {elapsed:.2f}ms ({count} candidates)\n"
            else:
                summary += f"{status} {stage_name}: {elapsed:.2f}ms (FAILED)\n"
        
        summary += f"\nTotal Pipeline Time: {total_time:.2f}ms"
        return summary


def jd_prefilter(
    candidates: List[Dict],
    job_intel: Dict,
    limit: int
) -> List[Dict]:
    """
    Pre-filter candidates based on JD requirements using lightweight criteria.
    This is a fast lexical filter to reduce the candidate pool before expensive operations.
    
    Args:
        candidates: List of candidate dictionaries
        job_intel: Job intelligence dictionary
        limit: Maximum number of candidates to return
        
    Returns:
        Filtered list of candidates
    """
    import time as pytime
    t_start = pytime.time()
    
    # Extract JD requirements
    required_skills = set(job_intel.get('required_skills', []))
    preferred_skills = set(job_intel.get('preferred_skills', []))
    min_yoe = job_intel.get('min_years_experience', 0)
    required_locations = job_intel.get('required_locations', [])
    
    # Score candidates based on lightweight criteria
    scored_candidates = []
    
    for candidate in candidates:
        score = 0.0
        
        # Skills match (lightweight - just check presence)
        candidate_skills = set(candidate.get('normalized_skills', []))
        skill_match = len(candidate_skills & required_skills)
        score += skill_match * 10
        
        # Preferred skills
        preferred_match = len(candidate_skills & preferred_skills)
        score += preferred_match * 5
        
        # Years of experience
        yoe = candidate.get('years_of_experience', 0)
        if yoe >= min_yoe:
            score += min(yoe - min_yoe, 10) * 2
        
        # Location match
        location = candidate.get('location', '').lower()
        if required_locations:
            for req_loc in required_locations:
                if req_loc.lower() in location:
                    score += 5
                    break
        
        scored_candidates.append((score, candidate))
    
    # Sort by score and take top N
    scored_candidates.sort(key=lambda x: x[0], reverse=True)
    filtered = [c for score, c in scored_candidates[:limit]]
    
    elapsed_ms = (pytime.time() - t_start) * 1000
    logger.info(f"JD Pre-filter: {len(candidates)} → {len(filtered)} candidates in {elapsed_ms:.2f}ms")
    
    return filtered
