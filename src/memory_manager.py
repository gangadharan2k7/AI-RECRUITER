"""
Memory management system for AI Recruiter V4.1
Automatically manages memory usage for large datasets
Prevents memory explosion with 1M+ candidates
"""
import logging
import gc
import psutil
import time as pytime
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from collections import OrderedDict
import sys

logger = logging.getLogger(__name__)


@dataclass
class MemoryStats:
    """Memory usage statistics."""
    total_memory_mb: float
    used_memory_mb: float
    available_memory_mb: float
    process_memory_mb: float
    cache_memory_mb: float = 0.0
    object_count: int = 0


class MemoryManager:
    """
    Manages memory usage for large candidate datasets.
    Automatically releases unused objects and monitors memory consumption.
    """
    
    def __init__(self, max_memory_mb: Optional[float] = None):
        """
        Initialize memory manager.
        
        Args:
            max_memory_mb: Maximum memory to use in MB (default: 80% of available)
        """
        self.max_memory_mb = max_memory_mb or (psutil.virtual_memory().available * 0.8 / 1024 / 1024)
        self.cache: OrderedDict = OrderedDict()
        self.max_cache_size = 1000  # Maximum number of cached objects
        self.cache_memory_limit_mb = 500  # Maximum cache memory in MB
        self.object_registry: Dict[str, Any] = {}
        self.cleanup_callbacks: List[callable] = []
        
        logger.info(f"Memory manager initialized with max_memory_mb: {self.max_memory_mb:.2f}")
    
    def get_memory_stats(self) -> MemoryStats:
        """
        Get current memory usage statistics.
        
        Returns:
            MemoryStats object
        """
        mem = psutil.virtual_memory()
        process = psutil.Process()
        
        # Calculate cache memory (approximate)
        cache_memory = sys.getsizeof(self.cache) / 1024 / 1024
        
        return MemoryStats(
            total_memory_mb=mem.total / 1024 / 1024,
            used_memory_mb=mem.used / 1024 / 1024,
            available_memory_mb=mem.available / 1024 / 1024,
            process_memory_mb=process.memory_info().rss / 1024 / 1024,
            cache_memory_mb=cache_memory,
            object_count=len(self.object_registry)
        )
    
    def check_memory_pressure(self) -> bool:
        """
        Check if memory pressure is high.
        
        Returns:
            True if memory pressure is high
        """
        stats = self.get_memory_stats()
        memory_usage_ratio = stats.used_memory_mb / stats.total_memory_mb
        
        if memory_usage_ratio > 0.85:
            logger.warning(f"High memory pressure: {memory_usage_ratio:.2%}")
            return True
        
        if stats.process_memory_mb > self.max_memory_mb:
            logger.warning(f"Process memory limit exceeded: {stats.process_memory_mb:.2f}MB > {self.max_memory_mb:.2f}MB")
            return True
        
        return False
    
    def cleanup(self, aggressive: bool = False):
        """
        Clean up unused objects and free memory.
        
        Args:
            aggressive: If True, perform aggressive cleanup
        """
        logger.info("Starting memory cleanup...")
        
        # Clear least recently used cache entries
        if aggressive or len(self.cache) > self.max_cache_size:
            self._clear_cache(aggressive=aggressive)
        
        # Run cleanup callbacks
        for callback in self.cleanup_callbacks:
            try:
                callback()
            except Exception as e:
                logger.error(f"Cleanup callback failed: {e}")
        
        # Force garbage collection
        gc.collect()
        
        stats = self.get_memory_stats()
        logger.info(f"Memory cleanup complete. Process memory: {stats.process_memory_mb:.2f}MB")
    
    def _clear_cache(self, aggressive: bool = False):
        """Clear cache entries."""
        if aggressive:
            self.cache.clear()
            logger.info("Aggressive cache clear: all entries removed")
        else:
            # Remove 20% of cache
            remove_count = max(1, len(self.cache) // 5)
            for _ in range(remove_count):
                self.cache.popitem(last=False)
            logger.info(f"Cache clear: {remove_count} entries removed")
    
    def cache_object(self, key: str, obj: Any, size_mb: Optional[float] = None):
        """
        Cache an object with automatic eviction.
        
        Args:
            key: Cache key
            obj: Object to cache
            size_mb: Approximate size in MB (optional)
        """
        # Check cache size
        if len(self.cache) >= self.max_cache_size:
            self.cache.popitem(last=False)
        
        # Check cache memory
        if size_mb and self.get_memory_stats().cache_memory_mb + size_mb > self.cache_memory_limit_mb:
            self._clear_cache()
        
        self.cache[key] = obj
        self.cache.move_to_end(key)  # Mark as recently used
    
    def get_cached_object(self, key: str) -> Optional[Any]:
        """
        Get a cached object.
        
        Args:
            key: Cache key
            
        Returns:
            Cached object or None
        """
        obj = self.cache.get(key)
        if obj is not None:
            self.cache.move_to_end(key)  # Mark as recently used
        return obj
    
    def register_object(self, name: str, obj: Any):
        """
        Register an object for tracking.
        
        Args:
            name: Object name
            obj: Object to register
        """
        self.object_registry[name] = obj
    
    def unregister_object(self, name: str):
        """
        Unregister an object.
        
        Args:
            name: Object name
        """
        if name in self.object_registry:
            del self.object_registry[name]
    
    def release_object(self, name: str):
        """
        Release an object and free memory.
        
        Args:
            name: Object name
        """
        if name in self.object_registry:
            obj = self.object_registry[name]
            del self.object_registry[name]
            del obj
            gc.collect()
            logger.info(f"Released object: {name}")
    
    def add_cleanup_callback(self, callback: callable):
        """
        Add a cleanup callback.
        
        Args:
            callback: Function to call during cleanup
        """
        self.cleanup_callbacks.append(callback)
    
    def get_cache_hit_rate(self) -> float:
        """
        Get cache hit rate (placeholder for actual implementation).
        
        Returns:
            Cache hit rate (0.0 to 1.0)
        """
        # In a real implementation, this would track hits and misses
        return 0.0
    
    def monitor_memory(self, interval_seconds: int = 60):
        """
        Monitor memory usage periodically.
        
        Args:
            interval_seconds: Monitoring interval in seconds
        """
        def monitor_loop():
            while True:
                stats = self.get_memory_stats()
                logger.info(
                    f"Memory Monitor - Total: {stats.total_memory_mb:.2f}MB, "
                    f"Used: {stats.used_memory_mb:.2f}MB, "
                    f"Process: {stats.process_memory_mb:.2f}MB, "
                    f"Cache: {stats.cache_memory_mb:.2f}MB, "
                    f"Objects: {stats.object_count}"
                )
                
                if self.check_memory_pressure():
                    self.cleanup()
                
                pytime.sleep(interval_seconds)
        
        import threading
        monitor_thread = threading.Thread(target=monitor_loop, daemon=True)
        monitor_thread.start()
        logger.info(f"Memory monitor started (interval: {interval_seconds}s)")


# Global memory manager instance
_memory_manager = None


def get_memory_manager() -> MemoryManager:
    """Get the global memory manager instance."""
    global _memory_manager
    if _memory_manager is None:
        _memory_manager = MemoryManager()
    return _memory_manager
