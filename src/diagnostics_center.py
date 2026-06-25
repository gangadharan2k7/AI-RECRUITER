"""
Diagnostics center for AI Recruiter V4.1
Shows performance metrics and system health
"""
import logging
import psutil
import time as pytime
from typing import Dict, Any, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class SystemMetrics:
    """System performance metrics."""
    candidate_count: int = 0
    memory_usage_mb: float = 0.0
    memory_available_mb: float = 0.0
    cpu_usage_percent: float = 0.0
    filter_time_ms: float = 0.0
    search_time_ms: float = 0.0
    analysis_time_ms: float = 0.0
    cache_hit_rate: float = 0.0
    fast_mode_enabled: bool = False
    embedding_count: int = 0
    faiss_index_size_mb: float = 0.0
    object_count: int = 0


class DiagnosticsCenter:
    """
    Central diagnostics system for monitoring performance.
    Provides real-time metrics and system health information.
    """
    
    def __init__(self):
        """Initialize diagnostics center."""
        self.metrics_history: list = []
        self.max_history = 100
        self.start_time = pytime.time()
        
        logger.info("Diagnostics center initialized")
    
    def collect_metrics(self, session_state: Dict[str, Any]) -> SystemMetrics:
        """
        Collect current system metrics.
        
        Args:
            session_state: Streamlit session state
            
        Returns:
            SystemMetrics object
        """
        # Memory metrics
        process = psutil.Process()
        memory_info = process.memory_info()
        memory_usage_mb = memory_info.rss / 1024 / 1024
        memory_available_mb = psutil.virtual_memory().available / 1024 / 1024
        
        # CPU metrics
        cpu_usage_percent = psutil.cpu_percent(interval=0.1)
        
        # Candidate count
        candidate_count = session_state.get("candidates_count", 0)
        
        # Timing metrics
        diagnostics_metrics = session_state.get("diagnostics_metrics", {})
        filter_time_ms = diagnostics_metrics.get("filter_time", 0.0) * 1000
        search_time_ms = diagnostics_metrics.get("search_time", 0.0) * 1000
        analysis_time_ms = diagnostics_metrics.get("ranking_time", 0.0) * 1000
        
        # Cache metrics
        cache_hit_rate = 0.0
        if "memory_manager" in session_state:
            cache_hit_rate = session_state.memory_manager.get_cache_hit_rate()
        
        # Fast mode status
        fast_mode_enabled = session_state.get("enterprise_mode_enabled", False)
        
        # Object count (placeholder)
        object_count = 0
        
        metrics = SystemMetrics(
            candidate_count=candidate_count,
            memory_usage_mb=memory_usage_mb,
            memory_available_mb=memory_available_mb,
            cpu_usage_percent=cpu_usage_percent,
            filter_time_ms=filter_time_ms,
            search_time_ms=search_time_ms,
            analysis_time_ms=analysis_time_ms,
            cache_hit_rate=cache_hit_rate,
            fast_mode_enabled=fast_mode_enabled,
            embedding_count=0,  # Placeholder
            faiss_index_size_mb=0.0,  # Placeholder
            object_count=object_count
        )
        
        # Add to history
        self.metrics_history.append({
            'timestamp': pytime.time(),
            'metrics': metrics
        })
        
        # Trim history
        if len(self.metrics_history) > self.max_history:
            self.metrics_history.pop(0)
        
        return metrics
    
    def get_metrics_summary(self) -> Dict[str, Any]:
        """
        Get summary of metrics history.
        
        Returns:
            Dictionary with metrics summary
        """
        if not self.metrics_history:
            return {}
        
        # Calculate averages
        avg_memory = sum(m['metrics'].memory_usage_mb for m in self.metrics_history) / len(self.metrics_history)
        avg_cpu = sum(m['metrics'].cpu_usage_percent for m in self.metrics_history) / len(self.metrics_history)
        avg_filter_time = sum(m['metrics'].filter_time_ms for m in self.metrics_history) / len(self.metrics_history)
        avg_search_time = sum(m['metrics'].search_time_ms for m in self.metrics_history) / len(self.metrics_history)
        
        return {
            'uptime_seconds': pytime.time() - self.start_time,
            'samples_collected': len(self.metrics_history),
            'avg_memory_usage_mb': avg_memory,
            'avg_cpu_usage_percent': avg_cpu,
            'avg_filter_time_ms': avg_filter_time,
            'avg_search_time_ms': avg_search_time,
            'current_candidate_count': self.metrics_history[-1]['metrics'].candidate_count if self.metrics_history else 0
        }
    
    def get_performance_report(self) -> str:
        """
        Generate human-readable performance report.
        
        Returns:
            Performance report string
        """
        if not self.metrics_history:
            return "No metrics collected yet."
        
        latest = self.metrics_history[-1]['metrics']
        summary = self.get_metrics_summary()
        
        report = f"""
# Performance Report

## System Overview
- **Uptime:** {summary['uptime_seconds']:.1f} seconds
- **Samples Collected:** {summary['samples_collected']}

## Current Metrics
- **Candidate Count:** {latest.candidate_count:,}
- **Memory Usage:** {latest.memory_usage_mb:.2f} MB
- **Memory Available:** {latest.memory_available_mb:.2f} MB
- **CPU Usage:** {latest.cpu_usage_percent:.1f}%
- **Fast Mode:** {'Enabled' if latest.fast_mode_enabled else 'Disabled'}

## Performance Metrics
- **Filter Time:** {latest.filter_time_ms:.2f} ms
- **Search Time:** {latest.search_time_ms:.2f} ms
- **Analysis Time:** {latest.analysis_time_ms:.2f} ms
- **Cache Hit Rate:** {latest.cache_hit_rate:.2%}

## Averages
- **Avg Memory Usage:** {summary['avg_memory_usage_mb']:.2f} MB
- **Avg CPU Usage:** {summary['avg_cpu_usage_percent']:.1f}%
- **Avg Filter Time:** {summary['avg_filter_time_ms']:.2f} ms
- **Avg Search Time:** {summary['avg_search_time_ms']:.2f} ms
"""
        return report
    
    def check_performance_health(self) -> Dict[str, Any]:
        """
        Check if system performance is healthy.
        
        Returns:
            Dictionary with health status
        """
        if not self.metrics_history:
            return {'status': 'unknown', 'issues': []}
        
        latest = self.metrics_history[-1]['metrics']
        issues = []
        
        # Check memory
        if latest.memory_usage_mb > 4000:  # 4GB threshold
            issues.append("High memory usage")
        
        # Check CPU
        if latest.cpu_usage_percent > 80:
            issues.append("High CPU usage")
        
        # Check filter time
        if latest.filter_time_ms > 500:
            issues.append("Slow filter performance")
        
        # Check search time
        if latest.search_time_ms > 200:
            issues.append("Slow search performance")
        
        status = "healthy" if not issues else "degraded"
        
        return {
            'status': status,
            'issues': issues,
            'metrics': latest
        }


# Global diagnostics center instance
_diagnostics_center = None


def get_diagnostics_center() -> DiagnosticsCenter:
    """Get the global diagnostics center instance."""
    global _diagnostics_center
    if _diagnostics_center is None:
        _diagnostics_center = DiagnosticsCenter()
    return _diagnostics_center
