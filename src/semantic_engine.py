"""
Semantic matching engine using sentence-transformers/all-MiniLM-L6-v2.
Batch embedding generation with caching.
"""

from typing import Dict, List, Optional, Tuple

import numpy as np
from tqdm import tqdm

from src.embedding_cache import get_embedding_cache
from src.utils import (
    batch_cosine_similarity,
    cosine_similarity,
    load_cache,
    save_cache,
    text_hash,
    normalize_score,
    logger,
)

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_BATCH_SIZE = 256


_LOADED_MODELS = {}
_embedding_cache = get_embedding_cache()


class SemanticEngine:
    """Generate embeddings and compute semantic similarity scores."""

    def __init__(self, model_name: str = MODEL_NAME, batch_size: int = DEFAULT_BATCH_SIZE):
        self.model_name = model_name
        self.batch_size = batch_size
        self._model = None

    def _load_model(self):
        global _LOADED_MODELS
        if self._model is None:
            if self.model_name not in _LOADED_MODELS:
                import torch
                device = "cuda" if torch.cuda.is_available() else "cpu"
                logger.info("Loading sentence transformer model on %s: %s", device, self.model_name)
                from sentence_transformers import SentenceTransformer
                _LOADED_MODELS[self.model_name] = SentenceTransformer(self.model_name, device=device)
                logger.info("Model loaded successfully")
            self._model = _LOADED_MODELS[self.model_name]
        return self._model

    @property
    def device(self) -> str:
        if self._model is not None:
            return str(self._model.device)
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"


    def encode(
        self,
        texts: List[str],
        show_progress: bool = True,
        use_cache: bool = True,
        batch_size: Optional[int] = None,
        keys: Optional[List[str]] = None,
    ) -> np.ndarray:
        """
        Generate embeddings for a list of texts with batching and caching.
        Returns ndarray of shape (n_texts, embedding_dim).
        Enhanced with better error handling and performance optimizations.
        """
        if not texts:
            return np.array([])

        model = self._load_model()
        embeddings_list: List[Optional[np.ndarray]] = [None] * len(texts)
        texts_to_encode: List[str] = []
        indices_to_encode: List[int] = []

        for i, text in enumerate(texts):
            key_source = keys[i] if keys and len(keys) > i and keys[i] else text
            cache_key = f"emb_{self.model_name}_{text_hash(str(key_source))}"
            if use_cache:
                cached = _embedding_cache.get(cache_key)
                if cached is not None:
                    embeddings_list[i] = cached
                    continue
            texts_to_encode.append(text)
            indices_to_encode.append(i)

        b_size = batch_size or self.batch_size

        if texts_to_encode:
            iterator = range(0, len(texts_to_encode), b_size)
            if show_progress and len(texts_to_encode) > b_size:
                iterator = tqdm(
                    iterator,
                    desc="Generating embeddings",
                    unit="batch",
                )

            for start in iterator:
                batch_texts = texts_to_encode[start:start + b_size]
                batch_indices = indices_to_encode[start:start + b_size]
                
                try:
                    batch_emb = model.encode(
                        batch_texts,
                        show_progress_bar=False,
                        convert_to_numpy=True,
                        normalize_embeddings=True,
                        batch_size=b_size,
                    )
                    
                    for idx, emb in zip(batch_indices, batch_emb):
                        embeddings_list[idx] = emb
                        if use_cache:
                            cache_key = f"emb_{self.model_name}_{text_hash(str(keys[idx]) if keys and len(keys) > idx and keys[idx] else texts[idx])}"
                            _embedding_cache.set(cache_key, emb)
                            
                except Exception as e:
                    logger.error(f"Batch embedding generation failed for batch starting at {start}: {e}")
                    # Fallback: generate zero embeddings for failed batch
                    fallback_emb = np.zeros((len(batch_texts), 384), dtype=np.float32)
                    for idx, emb in zip(batch_indices, fallback_emb):
                        embeddings_list[idx] = emb

        result = np.array(embeddings_list, dtype=np.float32)
        return result

    def encode_single(self, text: str, use_cache: bool = True) -> np.ndarray:
        """Encode a single text string."""
        return self.encode([text], show_progress=False, use_cache=use_cache)[0]

    def similarity(self, text_a: str, text_b: str) -> float:
        """Cosine similarity between two texts."""
        emb_a, emb_b = self.encode([text_a, text_b], show_progress=False)
        return cosine_similarity(emb_a, emb_b)

    def score_candidates(
        self,
        jd_semantic_text: str,
        candidate_narratives: List[str],
        show_progress: bool = True,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Score all candidates against job description.
        Returns (semantic_scores_0_100, jd_embedding).
        """
        jd_emb = self.encode_single(jd_semantic_text)
        candidate_embs = self.encode(candidate_narratives, show_progress=show_progress)

        if len(candidate_embs) == 0:
            return np.array([]), jd_emb

        similarities = batch_cosine_similarity(candidate_embs, jd_emb)
        # Cosine similarity for normalized embeddings is in [-1, 1]; map to 0-100
        scores = normalize_score(similarities, min_val=-0.2, max_val=1.0)
        return scores, jd_emb

    def score_skill_semantic(
        self,
        jd_skills_text: str,
        candidate_skills_texts: List[str],
        jd_skills_emb: Optional[np.ndarray] = None,
    ) -> np.ndarray:
        """Semantic similarity between JD skills context and candidate skill profiles."""
        if not candidate_skills_texts:
            return np.array([])
        if jd_skills_emb is None:
            jd_skills_emb = self.encode_single(jd_skills_text)
        cand_embs = self.encode(candidate_skills_texts, show_progress=False)
        similarities = batch_cosine_similarity(cand_embs, jd_skills_emb)
        return normalize_score(similarities, min_val=-0.2, max_val=1.0)


def build_jd_skills_text(required_skills: List[str], preferred_skills: List[str], jd_text: str) -> str:
    """Build semantic text for skill matching."""
    parts = []
    if required_skills:
        parts.append(f"Required technical skills and competencies: {', '.join(required_skills)}.")
    if preferred_skills:
        parts.append(f"Preferred skills: {', '.join(preferred_skills)}.")
    parts.append(jd_text[:10000])
    return " ".join(parts)

