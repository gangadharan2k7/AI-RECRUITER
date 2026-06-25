"""
Batch embedding generation with caching and parallel processing
Optimized for AI Recruiter V4.1
"""
import logging
import hashlib
import numpy as np
from typing import Dict, List, Any, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
import time as pytime

logger = logging.getLogger(__name__)


@dataclass
class EmbeddingCacheEntry:
    """Cache entry for embeddings."""
    embedding: np.ndarray
    timestamp: float
    size_bytes: int


class EmbeddingCache:
    """
    Cache system for embeddings with automatic eviction.
    Prevents duplicate embedding generation.
    """
    
    def __init__(self, max_size_mb: float = 500.0):
        """
        Initialize embedding cache.
        
        Args:
            max_size_mb: Maximum cache size in MB
        """
        self.cache: Dict[str, EmbeddingCacheEntry] = {}
        self.max_size_mb = max_size_mb
        self.current_size_mb = 0.0
        self.hit_count = 0
        self.miss_count = 0
        
        logger.info(f"Embedding cache initialized with max_size_mb: {max_size_mb}")
    
    def _generate_key(self, text: str) -> str:
        """Generate cache key from text."""
        return hashlib.md5(text.encode()).hexdigest()
    
    def get(self, text: str) -> Optional[np.ndarray]:
        """
        Get cached embedding.
        
        Args:
            text: Text to get embedding for
            
        Returns:
            Cached embedding or None
        """
        key = self._generate_key(text)
        
        if key in self.cache:
            self.hit_count += 1
            logger.info(f"Embedding cache hit (hit_rate: {self.get_hit_rate():.2%})")
            return self.cache[key].embedding
        
        self.miss_count += 1
        return None
    
    def set(self, text: str, embedding: np.ndarray):
        """
        Cache an embedding.
        
        Args:
            text: Text the embedding represents
            embedding: Embedding numpy array
        """
        key = self._generate_key(text)
        size_bytes = embedding.nbytes
        size_mb = size_bytes / (1024 * 1024)
        
        # Evict entries if needed
        while self.current_size_mb + size_mb > self.max_size_mb and self.cache:
            self._evict_oldest()
        
        self.cache[key] = EmbeddingCacheEntry(
            embedding=embedding,
            timestamp=pytime.time(),
            size_bytes=size_bytes
        )
        self.current_size_mb += size_mb
        
        logger.info(f"Embedding cached: {size_mb:.2f}MB (total: {self.current_size_mb:.2f}MB)")
    
    def _evict_oldest(self):
        """Evict oldest cache entry."""
        oldest_key = min(self.cache.items(), key=lambda x: x[1].timestamp)[0]
        entry = self.cache[oldest_key]
        self.current_size_mb -= entry.size_bytes / (1024 * 1024)
        del self.cache[oldest_key]
        logger.info(f"Embedding cache evicted: {oldest_key[:8]}...")
    
    def invalidate(self):
        """Clear all cached embeddings."""
        self.cache.clear()
        self.current_size_mb = 0.0
        logger.info("Embedding cache cleared")
    
    def get_hit_rate(self) -> float:
        """Get cache hit rate."""
        total = self.hit_count + self.miss_count
        if total == 0:
            return 0.0
        return self.hit_count / total
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        return {
            'cache_size_mb': self.current_size_mb,
            'max_size_mb': self.max_size_mb,
            'entries': len(self.cache),
            'hit_count': self.hit_count,
            'miss_count': self.miss_count,
            'hit_rate': self.get_hit_rate(),
            'utilization': self.current_size_mb / self.max_size_mb
        }


class BatchEmbeddingGenerator:
    """
    Batch embedding generator with parallel processing.
    Optimized for large-scale embedding generation.
    """
    
    def __init__(
        self,
        semantic_engine,
        cache: Optional[EmbeddingCache] = None,
        batch_size: int = 32,
        max_workers: int = 4
    ):
        """
        Initialize batch embedding generator.
        
        Args:
            semantic_engine: SemanticEngine instance
            cache: EmbeddingCache instance (creates new if None)
            batch_size: Batch size for embedding generation
            max_workers: Maximum number of parallel workers
        """
        self.semantic_engine = semantic_engine
        self.cache = cache or EmbeddingCache()
        self.batch_size = batch_size
        self.max_workers = max_workers
        
        logger.info(f"Batch embedding generator initialized: batch_size={batch_size}, max_workers={max_workers}")
    
    def generate_embeddings(
        self,
        texts: List[str],
        show_progress: bool = True,
        use_cache: bool = True
    ) -> np.ndarray:
        """
        Generate embeddings for a list of texts.
        
        Args:
            texts: List of texts to embed
            show_progress: Whether to show progress
            use_cache: Whether to use cache
            
        Returns:
            Numpy array of embeddings
        """
        t_start = pytime.time()
        embeddings = []
        cache_hits = 0
        cache_misses = 0
        
        # Check cache first
        if use_cache:
            for text in texts:
                cached = self.cache.get(text)
                if cached is not None:
                    embeddings.append(cached)
                    cache_hits += 1
                else:
                    embeddings.append(None)
                    cache_misses += 1
            
            logger.info(f"Cache check: {cache_hits} hits, {cache_misses} misses")
        
        # Generate embeddings for uncached texts
        uncached_indices = [i for i, emb in enumerate(embeddings) if emb is None]
        uncached_texts = [texts[i] for i in uncached_indices]
        
        if uncached_texts:
            # Process in batches
            new_embeddings = self._generate_batch(uncached_texts, show_progress)
            
            # Update embeddings and cache
            for idx, text, emb in zip(uncached_indices, uncached_texts, new_embeddings):
                embeddings[idx] = emb
                if use_cache:
                    self.cache.set(text, emb)
        
        # Convert to numpy array
        embeddings_array = np.array(embeddings)
        
        elapsed_ms = (pytime.time() - t_start) * 1000
        logger.info(f"Generated {len(texts)} embeddings in {elapsed_ms:.2f}ms (cache_hits: {cache_hits})")
        
        return embeddings_array
    
    def _generate_batch(self, texts: List[str], show_progress: bool) -> List[np.ndarray]:
        """
        Generate embeddings in batches with parallel processing.
        
        Args:
            texts: List of texts to embed
            show_progress: Whether to show progress
            
        Returns:
            List of embeddings
        """
        embeddings = []
        
        # Split into batches
        batches = [texts[i:i + self.batch_size] for i in range(0, len(texts), self.batch_size)]
        
        for batch_idx, batch in enumerate(batches):
            if show_progress:
                progress = (batch_idx / len(batches)) * 100
                logger.info(f"Embedding generation progress: {progress:.1f}%")
            
            # Generate embeddings for batch
            batch_embeddings = self.semantic_engine.encode(batch, show_progress=False, use_cache=False)
            
            # Handle single embedding case
            if batch_embeddings.ndim == 1:
                batch_embeddings = batch_embeddings.reshape(1, -1)
            
            embeddings.extend(batch_embeddings.tolist())
        
        return [np.array(emb) for emb in embeddings]
    
    def generate_embeddings_parallel(
        self,
        texts: List[str],
        show_progress: bool = True,
        use_cache: bool = True
    ) -> np.ndarray:
        """
        Generate embeddings with parallel processing.
        
        Args:
            texts: List of texts to embed
            show_progress: Whether to show progress
            use_cache: Whether to use cache
            
        Returns:
            Numpy array of embeddings
        """
        t_start = pytime.time()
        embeddings = [None] * len(texts)
        cache_hits = 0
        cache_misses = 0
        
        # Check cache first
        if use_cache:
            for i, text in enumerate(texts):
                cached = self.cache.get(text)
                if cached is not None:
                    embeddings[i] = cached
                    cache_hits += 1
                else:
                    cache_misses += 1
            
            logger.info(f"Cache check: {cache_hits} hits, {cache_misses} misses")
        
        # Generate embeddings for uncached texts in parallel
        uncached_indices = [i for i, emb in enumerate(embeddings) if emb is None]
        uncached_texts = [texts[i] for i in uncached_indices]
        
        if uncached_texts:
            # Split into batches for parallel processing
            batches = [uncached_texts[i:i + self.batch_size] for i in range(0, len(uncached_texts), self.batch_size)]
            
            with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                futures = {}
                for batch_idx, batch in enumerate(batches):
                    future = executor.submit(self.semantic_engine.encode, batch, False, False)
                    futures[future] = (batch_idx, batch)
                
                for future in as_completed(futures):
                    batch_idx, batch = futures[future]
                    try:
                        batch_embeddings = future.result()
                        
                        # Handle single embedding case
                        if batch_embeddings.ndim == 1:
                            batch_embeddings = batch_embeddings.reshape(1, -1)
                        
                        # Update embeddings
                        start_idx = batch_idx * self.batch_size
                        for i, emb in enumerate(batch_embeddings):
                            global_idx = uncached_indices[start_idx + i]
                            embeddings[global_idx] = emb
                            
                            # Cache the embedding
                            if use_cache:
                                self.cache.set(batch[i], emb)
                        
                        if show_progress:
                            progress = (batch_idx + 1) / len(batches) * 100
                            logger.info(f"Parallel embedding generation progress: {progress:.1f}%")
                    
                    except Exception as e:
                        logger.error(f"Failed to generate embeddings for batch {batch_idx}: {e}")
        
        # Convert to numpy array
        embeddings_array = np.array(embeddings)
        
        elapsed_ms = (pytime.time() - t_start) * 1000
        logger.info(f"Generated {len(texts)} embeddings in parallel in {elapsed_ms:.2f}ms (cache_hits: {cache_hits})")
        
        return embeddings_array
    
    def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        return self.cache.get_stats()


# Global embedding cache instance
_embedding_cache = None
_batch_generator = None


def get_embedding_cache(max_size_mb: float = 500.0) -> EmbeddingCache:
    """Get the global embedding cache instance."""
    global _embedding_cache
    if _embedding_cache is None:
        _embedding_cache = EmbeddingCache(max_size_mb=max_size_mb)
    return _embedding_cache


def get_batch_generator(semantic_engine, cache: Optional[EmbeddingCache] = None) -> BatchEmbeddingGenerator:
    """Get the global batch embedding generator instance."""
    global _batch_generator
    if _batch_generator is None:
        _batch_generator = BatchEmbeddingGenerator(semantic_engine, cache)
    return _batch_generator
