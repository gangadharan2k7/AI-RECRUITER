"""
Enterprise-grade search engine for AI Recruiter V4.1
Optimized for 100K, 250K, 500K, and 1M+ candidate datasets
"""
import logging
from typing import Dict, List, Set, Optional, Tuple
from collections import defaultdict
from dataclasses import dataclass
import re as regex
from difflib import SequenceMatcher
import time as pytime

logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    """Search result with relevance score."""
    candidate_id: str
    score: float
    matched_fields: List[str]


class FuzzySearchEngine:
    """
    Fuzzy search engine with autocomplete and search suggestions.
    Uses inverted indexes for sub-200ms search performance.
    """
    
    def __init__(self, metadata_index):
        """
        Initialize search engine with metadata index.
        
        Args:
            metadata_index: CandidateMetadataIndex from index_builder.py
        """
        t_start = pytime.time()
        
        self.metadata_index = metadata_index
        self.recent_searches: List[str] = []
        self.max_recent_searches = 10
        
        # Build autocomplete index
        self.autocomplete_index = self._build_autocomplete_index()
        
        t_end = pytime.time()
        logger.info(f"FuzzySearchEngine initialized in {(t_end - t_start) * 1000:.2f}ms")
    
    def _build_autocomplete_index(self) -> Dict[str, Set[int]]:
        """Build autocomplete index from metadata."""
        index = defaultdict(set)
        
        # Index roles - limit to first 3 characters for performance
        for idx, role in enumerate(self.metadata_index.roles):
            for word in role.lower().split():
                # Only index prefixes up to 3 characters
                for i in range(min(3, len(word))):
                    prefix = word[:i+1]
                    index[f"role:{prefix}"].add(idx)
        
        # Index skills - limit to first 3 characters for performance
        for idx, skills in enumerate(self.metadata_index.skills):
            for skill in skills:
                for word in skill.split():
                    # Only index prefixes up to 3 characters
                    for i in range(min(3, len(word))):
                        prefix = word[:i+1]
                        index[f"skill:{prefix}"].add(idx)
        
        # Index locations - limit to first 3 characters for performance
        for idx, location in enumerate(self.metadata_index.locations):
            for word in location.lower().split():
                # Only index prefixes up to 3 characters
                for i in range(min(3, len(word))):
                    prefix = word[:i+1]
                    index[f"location:{prefix}"].add(idx)
        
        return index
    
    def search(
        self,
        query: str,
        fields: Optional[List[str]] = None,
        fuzzy: bool = True,
        limit: int = 100
    ) -> List[SearchResult]:
        """
        Search candidates by query.
        
        Args:
            query: Search query string
            fields: Fields to search (default: all)
            fuzzy: Enable fuzzy matching
            limit: Maximum results to return
            
        Returns:
            List of SearchResult objects
        """
        t_start = pytime.time()
        
        if not query or not query.strip():
            return []
        
        query = query.strip().lower()
        fields = fields or ["role", "skills", "location", "company", "industry"]
        
        # Add to recent searches
        self._add_recent_search(query)
        
        # Get matching indices
        matching_indices = set()
        
        if fuzzy:
            # Fuzzy search with similarity scoring
            for field in fields:
                field_indices = self._fuzzy_search_field(query, field)
                matching_indices.update(field_indices)
        else:
            # Exact search
            for field in fields:
                field_indices = self._exact_search_field(query, field)
                matching_indices.update(field_indices)
        
        # Score results
        results = []
        for idx in matching_indices:
            score = self._calculate_relevance(query, idx, fields)
            if score > 0:
                results.append(SearchResult(
                    candidate_id=self.metadata_index.candidate_ids[idx],
                    score=score,
                    matched_fields=self._get_matched_fields(query, idx, fields)
                ))
        
        # Sort by score and limit
        results.sort(key=lambda x: x.score, reverse=True)
        results = results[:limit]
        
        elapsed_ms = (pytime.time() - t_start) * 1000
        logger.info(f"Search completed: {len(results)} results in {elapsed_ms:.2f}ms")
        
        return results
    
    def _fuzzy_search_field(self, query: str, field: str) -> Set[int]:
        """Fuzzy search within a specific field."""
        matching_indices = set()
        
        if field == "role":
            for role, indices in self.metadata_index.role_index.items():
                if self._fuzzy_match(query, role):
                    matching_indices.update(indices)
        
        elif field == "skills":
            for skill, indices in self.metadata_index.skill_index.items():
                if self._fuzzy_match(query, skill):
                    matching_indices.update(indices)
        
        elif field == "location":
            for location, indices in self.metadata_index.location_index.items():
                if self._fuzzy_match(query, location):
                    matching_indices.update(indices)
        
        elif field == "company":
            for company, indices in self.metadata_index.company_index.items():
                if self._fuzzy_match(query, company):
                    matching_indices.update(indices)
        
        elif field == "industry":
            for industry, indices in self.metadata_index.industry_index.items():
                if self._fuzzy_match(query, industry):
                    matching_indices.update(indices)
        
        return matching_indices
    
    def _exact_search_field(self, query: str, field: str) -> Set[int]:
        """Exact search within a specific field."""
        matching_indices = set()
        
        if field == "role":
            for role, indices in self.metadata_index.role_index.items():
                if query in role.lower():
                    matching_indices.update(indices)
        
        elif field == "skills":
            for skill, indices in self.metadata_index.skill_index.items():
                if query in skill.lower():
                    matching_indices.update(indices)
        
        elif field == "location":
            for location, indices in self.metadata_index.location_index.items():
                if query in location.lower():
                    matching_indices.update(indices)
        
        elif field == "company":
            for company, indices in self.metadata_index.company_index.items():
                if query in company.lower():
                    matching_indices.update(indices)
        
        elif field == "industry":
            for industry, indices in self.metadata_index.industry_index.items():
                if query in industry.lower():
                    matching_indices.update(indices)
        
        return matching_indices
    
    def _fuzzy_match(self, query: str, target: str, threshold: float = 0.6) -> bool:
        """Check if query fuzzily matches target."""
        return SequenceMatcher(None, query.lower(), target.lower()).ratio() >= threshold
    
    def _calculate_relevance(self, query: str, idx: int, fields: List[str]) -> float:
        """Calculate relevance score for a candidate."""
        score = 0.0
        query_lower = query.lower()
        
        # Role match (highest weight)
        if "role" in fields:
            role = self.metadata_index.roles[idx].lower()
            if query_lower in role:
                score += 1.0
            elif self._fuzzy_match(query_lower, role):
                score += 0.7
        
        # Skills match
        if "skills" in fields:
            skills = self.metadata_index.skills[idx]
            for skill in skills:
                if query_lower in skill:
                    score += 0.5
                elif self._fuzzy_match(query_lower, skill):
                    score += 0.3
        
        # Location match
        if "location" in fields:
            location = self.metadata_index.locations[idx].lower()
            if query_lower in location:
                score += 0.4
            elif self._fuzzy_match(query_lower, location):
                score += 0.2
        
        # Company match
        if "company" in fields:
            company = self.metadata_index.companies[idx].lower()
            if query_lower in company:
                score += 0.3
            elif self._fuzzy_match(query_lower, company):
                score += 0.15
        
        # Industry match
        if "industry" in fields:
            industry = self.metadata_index.industries[idx].lower()
            if query_lower in industry:
                score += 0.2
            elif self._fuzzy_match(query_lower, industry):
                score += 0.1
        
        return score
    
    def _get_matched_fields(self, query: str, idx: int, fields: List[str]) -> List[str]:
        """Get list of fields that matched the query."""
        matched = []
        query_lower = query.lower()
        
        if "role" in fields and query_lower in self.metadata_index.roles[idx].lower():
            matched.append("role")
        
        if "skills" in fields:
            for skill in self.metadata_index.skills[idx]:
                if query_lower in skill.lower():
                    matched.append("skills")
                    break
        
        if "location" in fields and query_lower in self.metadata_index.locations[idx].lower():
            matched.append("location")
        
        if "company" in fields and query_lower in self.metadata_index.companies[idx].lower():
            matched.append("company")
        
        if "industry" in fields and query_lower in self.metadata_index.industries[idx].lower():
            matched.append("industry")
        
        return matched
    
    def autocomplete(self, prefix: str, limit: int = 10) -> List[str]:
        """
        Get autocomplete suggestions for a prefix.
        
        Args:
            prefix: Search prefix
            limit: Maximum suggestions to return
            
        Returns:
            List of suggestion strings
        """
        if not prefix or len(prefix) < 2:
            return []
        
        prefix = prefix.lower()
        suggestions = set()
        
        # Search autocomplete index
        for key, indices in self.autocomplete_index.items():
            if key.startswith(prefix):
                field, word = key.split(":", 1)
                suggestions.add(f"{field}:{word}")
        
        # Also search in actual values
        for role in self.metadata_index.roles[:1000]:  # Limit for performance
            if prefix in role.lower():
                suggestions.add(role)
        
        for location in self.metadata_index.locations[:1000]:
            if prefix in location.lower():
                suggestions.add(location)
        
        return sorted(list(suggestions), key=lambda x: len(x))[:limit]
    
    def get_search_suggestions(self, query: str, limit: int = 5) -> List[str]:
        """
        Get search suggestions based on query.
        
        Args:
            query: Current search query
            limit: Maximum suggestions to return
            
        Returns:
            List of suggestion strings
        """
        if not query:
            return self.recent_searches[:limit]
        
        suggestions = []
        
        # Suggest from recent searches
        for recent in self.recent_searches:
            if query.lower() in recent.lower():
                suggestions.append(recent)
        
        # Suggest from autocomplete
        autocomplete_results = self.autocomplete(query, limit - len(suggestions))
        suggestions.extend(autocomplete_results)
        
        return suggestions[:limit]
    
    def _add_recent_search(self, query: str):
        """Add query to recent searches."""
        if query in self.recent_searches:
            self.recent_searches.remove(query)
        self.recent_searches.insert(0, query)
        if len(self.recent_searches) > self.max_recent_searches:
            self.recent_searches.pop()
