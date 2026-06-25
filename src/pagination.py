"""
Pagination and virtual scrolling system for AI Recruiter V4.1
Optimizes candidate explorer for 100K+ candidates
Never renders all rows - only visible window
"""
import logging
from typing import List, Dict, Optional, Any
from dataclasses import dataclass
import time as pytime

logger = logging.getLogger(__name__)


@dataclass
class Page:
    """A page of candidates."""
    page_number: int
    page_size: int
    candidates: List[Dict[str, Any]]
    total_candidates: int
    total_pages: int
    has_next: bool
    has_previous: bool


class Paginator:
    """
    Efficient pagination system for large datasets.
    Only loads and renders visible pages.
    """
    
    def __init__(
        self,
        candidates: List[Dict[str, Any]],
        page_size: int = 50
    ):
        """
        Initialize paginator.
        
        Args:
            candidates: Full list of candidates
            page_size: Number of candidates per page
        """
        self.candidates = candidates
        self.page_size = page_size
        self.total_candidates = len(candidates)
        self.total_pages = (self.total_candidates + page_size - 1) // page_size
        
        logger.info(f"Paginator initialized: {self.total_candidates:,} candidates, {self.total_pages} pages (page_size={page_size})")
    
    def get_page(self, page_number: int) -> Page:
        """
        Get a specific page of candidates.
        
        Args:
            page_number: Page number (1-indexed)
            
        Returns:
            Page object
        """
        if page_number < 1:
            page_number = 1
        if page_number > self.total_pages:
            page_number = self.total_pages
        
        start_idx = (page_number - 1) * self.page_size
        end_idx = start_idx + self.page_size
        
        page_candidates = self.candidates[start_idx:end_idx]
        
        return Page(
            page_number=page_number,
            page_size=self.page_size,
            candidates=page_candidates,
            total_candidates=self.total_candidates,
            total_pages=self.total_pages,
            has_next=page_number < self.total_pages,
            has_previous=page_number > 1
        )
    
    def get_page_by_offset(self, offset: int) -> Page:
        """
        Get page by candidate offset.
        
        Args:
            offset: Candidate offset (0-indexed)
            
        Returns:
            Page object
        """
        page_number = (offset // self.page_size) + 1
        return self.get_page(page_number)
    
    def get_candidate_range(self, start_idx: int, end_idx: int) -> List[Dict[str, Any]]:
        """
        Get a range of candidates by index.
        
        Args:
            start_idx: Start index (0-indexed)
            end_idx: End index (0-indexed, exclusive)
            
        Returns:
            List of candidates
        """
        return self.candidates[start_idx:end_idx]
    
    def search_pages(self, query: str, search_func: callable) -> List[int]:
        """
        Search for pages containing matching candidates.
        
        Args:
            query: Search query
            search_func: Function to check if candidate matches query
            
        Returns:
            List of page numbers with matches
        """
        matching_pages = set()
        
        for idx, candidate in enumerate(self.candidates):
            if search_func(candidate, query):
                page_number = (idx // self.page_size) + 1
                matching_pages.add(page_number)
        
        return sorted(list(matching_pages))


class VirtualScroller:
    """
    Virtual scrolling system for rendering only visible candidates.
    Optimized for 100K+ candidates.
    """
    
    def __init__(
        self,
        candidates: List[Dict[str, Any]],
        row_height: int = 80,
        visible_rows: int = 10
    ):
        """
        Initialize virtual scroller.
        
        Args:
            candidates: Full list of candidates
            row_height: Height of each row in pixels
            visible_rows: Number of visible rows
        """
        self.candidates = candidates
        self.row_height = row_height
        self.visible_rows = visible_rows
        self.total_candidates = len(candidates)
        self.total_height = self.total_candidates * row_height
        self.buffer_rows = 5  # Number of rows to render above/below visible area
        
        logger.info(f"Virtual scroller initialized: {self.total_candidates:,} candidates, total_height={self.total_height}px")
    
    def get_visible_range(self, scroll_offset: int) -> tuple:
        """
        Get the range of visible candidates based on scroll offset.
        
        Args:
            scroll_offset: Current scroll offset in pixels
            
        Returns:
            Tuple of (start_idx, end_idx) for visible candidates
        """
        start_idx = max(0, scroll_offset // self.row_height - self.buffer_rows)
        end_idx = min(
            self.total_candidates,
            start_idx + self.visible_rows + 2 * self.buffer_rows
        )
        
        return start_idx, end_idx
    
    def get_visible_candidates(self, scroll_offset: int) -> List[Dict[str, Any]]:
        """
        Get candidates currently visible in the viewport.
        
        Args:
            scroll_offset: Current scroll offset in pixels
            
        Returns:
            List of visible candidates
        """
        start_idx, end_idx = self.get_visible_range(scroll_offset)
        return self.candidates[start_idx:end_idx]
    
    def get_render_info(self, scroll_offset: int) -> Dict[str, Any]:
        """
        Get rendering information for the virtual scroller.
        
        Args:
            scroll_offset: Current scroll offset in pixels
            
        Returns:
            Dictionary with rendering information
        """
        start_idx, end_idx = self.get_visible_range(scroll_offset)
        
        return {
            'start_idx': start_idx,
            'end_idx': end_idx,
            'visible_candidates': self.candidates[start_idx:end_idx],
            'total_candidates': self.total_candidates,
            'total_height': self.total_height,
            'row_height': self.row_height,
            'scroll_offset': scroll_offset,
            'offset_before': start_idx * self.row_height,
            'offset_after': (self.total_candidates - end_idx) * self.row_height
        }


class LazyCandidateLoader:
    """
    Lazy loading system for candidate details.
    Only loads full candidate profiles when requested.
    """
    
    def __init__(self, metadata_index, source):
        """
        Initialize lazy candidate loader.
        
        Args:
            metadata_index: CandidateMetadataIndex from index_builder.py
            source: JSONL file path or bytes
        """
        self.metadata_index = metadata_index
        self.source = source
        self.loaded_candidates: Dict[str, Dict[str, Any]] = {}
        self.max_loaded = 100  # Maximum number of full candidates to keep in memory
        
        logger.info("Lazy candidate loader initialized")
    
    def load_candidate(self, candidate_id: str) -> Optional[Dict[str, Any]]:
        """
        Load a full candidate profile by ID.
        
        Args:
            candidate_id: Candidate ID
            
        Returns:
            Full candidate dictionary or None
        """
        # Check cache first
        if candidate_id in self.loaded_candidates:
            return self.loaded_candidates[candidate_id]
        
        # Find candidate in metadata index
        try:
            idx = self.metadata_index.candidate_ids.index(candidate_id)
        except ValueError:
            logger.warning(f"Candidate not found in metadata index: {candidate_id}")
            return None
        
        # Get file offset
        offset = self.metadata_index.file_offsets[idx]
        
        # Load from file
        from src.index_builder import load_candidate_by_offset
        candidate = load_candidate_by_offset(self.source, offset)
        
        if candidate:
            # Cache the candidate
            self._cache_candidate(candidate_id, candidate)
        
        return candidate
    
    def load_candidates_batch(self, candidate_ids: List[str]) -> Dict[str, Dict[str, Any]]:
        """
        Load multiple candidates in batch.
        
        Args:
            candidate_ids: List of candidate IDs
            
        Returns:
            Dictionary mapping candidate IDs to candidate dictionaries
        """
        results = {}
        
        for candidate_id in candidate_ids:
            candidate = self.load_candidate(candidate_id)
            if candidate:
                results[candidate_id] = candidate
        
        return results
    
    def _cache_candidate(self, candidate_id: str, candidate: Dict[str, Any]):
        """
        Cache a candidate with automatic eviction.
        
        Args:
            candidate_id: Candidate ID
            candidate: Candidate dictionary
        """
        # Evict oldest if cache is full
        if len(self.loaded_candidates) >= self.max_loaded:
            # Simple FIFO eviction
            oldest_id = next(iter(self.loaded_candidates))
            del self.loaded_candidates[oldest_id]
        
        self.loaded_candidates[candidate_id] = candidate
    
    def clear_cache(self):
        """Clear the candidate cache."""
        self.loaded_candidates.clear()
        logger.info("Candidate cache cleared")
    
    def get_cache_stats(self) -> Dict[str, int]:
        """
        Get cache statistics.
        
        Returns:
            Dictionary with cache statistics
        """
        return {
            'cached_candidates': len(self.loaded_candidates),
            'max_loaded': self.max_loaded,
            'cache_utilization': len(self.loaded_candidates) / self.max_loaded
        }
