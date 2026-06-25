"""
Chart caching and lazy rendering system for AI Recruiter V4.1
Optimizes chart generation for large datasets
Generates charts only when tab opens
"""
import logging
import hashlib
import json
from typing import Dict, Any, Optional, List
import time as pytime

logger = logging.getLogger(__name__)


class ChartCache:
    """
    Cache system for chart data and Plotly figures.
    Prevents repeated chart generation.
    """
    
    def __init__(self, max_entries: int = 50):
        """
        Initialize chart cache.
        
        Args:
            max_entries: Maximum number of charts to cache
        """
        self.cache: Dict[str, Dict[str, Any]] = {}
        self.max_entries = max_entries
        self.hit_count = 0
        self.miss_count = 0
        
        logger.info(f"Chart cache initialized with max_entries: {max_entries}")
    
    def _generate_key(self, chart_type: str, data_hash: str, params: Dict[str, Any]) -> str:
        """
        Generate cache key for a chart.
        
        Args:
            chart_type: Type of chart (e.g., "experience_distribution")
            data_hash: Hash of the data used
            params: Chart parameters
            
        Returns:
            Cache key string
        """
        params_str = json.dumps(params, sort_keys=True)
        key_str = f"{chart_type}:{data_hash}:{params_str}"
        return hashlib.md5(key_str.encode()).hexdigest()
    
    def get(self, chart_type: str, data: Any, params: Dict[str, Any]) -> Optional[Any]:
        """
        Get cached chart.
        
        Args:
            chart_type: Type of chart
            data: Data used for the chart
            params: Chart parameters
            
        Returns:
            Cached chart or None
        """
        data_hash = self._hash_data(data)
        key = self._generate_key(chart_type, data_hash, params)
        
        if key in self.cache:
            self.hit_count += 1
            logger.info(f"Chart cache hit: {chart_type} (hit_rate: {self.get_hit_rate():.2%})")
            return self.cache[key]['figure']
        
        self.miss_count += 1
        return None
    
    def set(self, chart_type: str, data: Any, params: Dict[str, Any], figure: Any):
        """
        Cache a chart.
        
        Args:
            chart_type: Type of chart
            data: Data used for the chart
            params: Chart parameters
            figure: Plotly figure to cache
        """
        data_hash = self._hash_data(data)
        key = self._generate_key(chart_type, data_hash, params)
        
        # Evict oldest if cache is full
        if len(self.cache) >= self.max_entries:
            oldest_key = next(iter(self.cache))
            del self.cache[oldest_key]
            logger.info(f"Chart cache evicted: {oldest_key}")
        
        self.cache[key] = {
            'figure': figure,
            'chart_type': chart_type,
            'timestamp': pytime.time(),
            'data_hash': data_hash,
            'params': params
        }
        
        logger.info(f"Chart cached: {chart_type} (cache_size: {len(self.cache)})")
    
    def _hash_data(self, data: Any) -> str:
        """
        Generate hash for data.
        
        Args:
            data: Data to hash
            
        Returns:
            Hash string
        """
        if isinstance(data, (list, dict)):
            data_str = json.dumps(data, sort_keys=True)
        else:
            data_str = str(data)
        return hashlib.md5(data_str.encode()).hexdigest()
    
    def invalidate(self, chart_type: Optional[str] = None):
        """
        Invalidate cached charts.
        
        Args:
            chart_type: Specific chart type to invalidate, or None for all
        """
        if chart_type is None:
            self.cache.clear()
            logger.info("Chart cache cleared: all charts")
        else:
            keys_to_remove = [k for k, v in self.cache.items() if v['chart_type'] == chart_type]
            for key in keys_to_remove:
                del self.cache[key]
            logger.info(f"Chart cache cleared: {chart_type} ({len(keys_to_remove)} entries)")
    
    def get_hit_rate(self) -> float:
        """
        Get cache hit rate.
        
        Returns:
            Hit rate (0.0 to 1.0)
        """
        total = self.hit_count + self.miss_count
        if total == 0:
            return 0.0
        return self.hit_count / total
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics.
        
        Returns:
            Dictionary with cache statistics
        """
        return {
            'cache_size': len(self.cache),
            'max_entries': self.max_entries,
            'hit_count': self.hit_count,
            'miss_count': self.miss_count,
            'hit_rate': self.get_hit_rate(),
            'utilization': len(self.cache) / self.max_entries
        }


class LazyChartRenderer:
    """
    Lazy chart renderer that only generates charts when needed.
    Prevents unnecessary chart generation during page loads.
    """
    
    def __init__(self, chart_cache: Optional[ChartCache] = None):
        """
        Initialize lazy chart renderer.
        
        Args:
            chart_cache: ChartCache instance (creates new if None)
        """
        self.chart_cache = chart_cache or ChartCache()
        self.pending_charts: Dict[str, callable] = {}
        
        logger.info("Lazy chart renderer initialized")
    
    def register_chart(self, chart_id: str, chart_func: callable):
        """
        Register a chart function for lazy rendering.
        
        Args:
            chart_id: Unique identifier for the chart
            chart_func: Function to generate the chart
        """
        self.pending_charts[chart_id] = chart_func
        logger.info(f"Chart registered: {chart_id}")
    
    def render_chart(self, chart_id: str, *args, **kwargs) -> Any:
        """
        Render a chart (generates if not cached).
        
        Args:
            chart_id: Chart identifier
            *args: Arguments to pass to chart function
            **kwargs: Keyword arguments to pass to chart function
            
        Returns:
            Plotly figure
        """
        # Check cache first
        cached = self.chart_cache.get(chart_id, args, kwargs)
        if cached is not None:
            return cached
        
        # Generate chart
        if chart_id not in self.pending_charts:
            logger.warning(f"Chart not registered: {chart_id}")
            return None
        
        chart_func = self.pending_charts[chart_id]
        figure = chart_func(*args, **kwargs)
        
        # Cache the result
        self.chart_cache.set(chart_id, args, kwargs, figure)
        
        return figure
    
    def render_charts_batch(self, chart_ids: List[str], *args, **kwargs) -> Dict[str, Any]:
        """
        Render multiple charts in batch.
        
        Args:
            chart_ids: List of chart identifiers
            *args: Arguments to pass to chart functions
            **kwargs: Keyword arguments to pass to chart functions
            
        Returns:
            Dictionary mapping chart IDs to figures
        """
        results = {}
        for chart_id in chart_ids:
            results[chart_id] = self.render_chart(chart_id, *args, **kwargs)
        return results
    
    def invalidate_chart(self, chart_id: str):
        """
        Invalidate a specific chart.
        
        Args:
            chart_id: Chart identifier
        """
        self.chart_cache.invalidate(chart_id)
        logger.info(f"Chart invalidated: {chart_id}")
    
    def invalidate_all(self):
        """Invalidate all cached charts."""
        self.chart_cache.invalidate()
        logger.info("All charts invalidated")


# Global chart cache instance
_chart_cache = None
_lazy_renderer = None


def get_chart_cache() -> ChartCache:
    """Get the global chart cache instance."""
    global _chart_cache
    if _chart_cache is None:
        _chart_cache = ChartCache()
    return _chart_cache


def get_lazy_renderer() -> LazyChartRenderer:
    """Get the global lazy chart renderer instance."""
    global _lazy_renderer
    if _lazy_renderer is None:
        _lazy_renderer = LazyChartRenderer(get_chart_cache())
    return _lazy_renderer
