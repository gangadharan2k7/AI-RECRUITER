"""
Semantic matching engine using sentence-transformers/all-MiniLM-L6-v2.
Batch embedding generation with caching.
"""

from typing import Dict, List, Optional, Tuple

import numpy as np
from tqdm import tqdm

from src.utils import (
    batch_cosine_similarity,
    cosine_similarity,
    load_cache,
    save_cache,
    save_cache_many,
    text_hash,
    normalize_score,
    logger,
)

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_BATCH_SIZE = 32


class SemanticEngine:
    """Generate embeddings and compute semantic similarity scores."""

    def __init__(self, model_name: str = MODEL_NAME, batch_size: int = DEFAULT_BATCH_SIZE):
        self.model_name = model_name
        self.batch_size = batch_size
        self._model = None

    def _load_model(self):
        if self._model is None:
            logger.info("Loading sentence transformer model: %s", self.model_name)
            import torch
            # 20 cores can cause massive thread contention. Set threads to 4 for optimal CPU execution.
            torch.set_num_threads(4)
            logger.info("PyTorch CPU threads configured to 4 to maximize core efficiency")
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)
            logger.info("Model loaded successfully")
        return self._model

    def encode(
        self,
        texts: List[str],
        show_progress: bool = True,
        use_cache: bool = True,
    ) -> np.ndarray:
        """
        Generate embeddings for a list of texts with batching and SQLite caching.
        Returns ndarray of shape (n_texts, embedding_dim).
        """
        if not texts:
            return np.array([])

        model = self._load_model()
        import torch

        embeddings_list: List[Optional[np.ndarray]] = [None] * len(texts)
        texts_to_encode: List[str] = []
        indices_to_encode: List[int] = []

        # 1) Check cache first
        for i, text in enumerate(texts):
            key = f"emb_{self.model_name}_{text_hash(text)}"
            if use_cache:
                cached = load_cache(key)
                if cached is not None:
                    embeddings_list[i] = cached
                    continue
            texts_to_encode.append(text)
            indices_to_encode.append(i)

        # 2) Encode missing texts in a single batch call (relying on model's internal PyTorch/C++ batching)
        if texts_to_encode:
            with torch.inference_mode():
                batch_emb = model.encode(
                    texts_to_encode,
                    batch_size=self.batch_size,
                    show_progress_bar=show_progress,
                    convert_to_numpy=True,
                    normalize_embeddings=True,
                )
            
            # 3) Update results and cache in bulk
            cache_pairs = []
            for idx, emb in zip(indices_to_encode, batch_emb):
                embeddings_list[idx] = emb
                if use_cache:
                    key = f"emb_{self.model_name}_{text_hash(texts[idx])}"
                    cache_pairs.append((key, emb))
            
            if cache_pairs:
                save_cache_many(cache_pairs)

        result = np.array(embeddings_list)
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
    ) -> np.ndarray:
        """Semantic similarity between JD skills context and candidate skill profiles."""
        if not candidate_skills_texts:
            return np.array([])
        jd_emb = self.encode_single(jd_skills_text)
        cand_embs = self.encode(candidate_skills_texts, show_progress=False)
        similarities = batch_cosine_similarity(cand_embs, jd_emb)
        return normalize_score(similarities, min_val=-0.2, max_val=1.0)


def build_jd_skills_text(required_skills: List[str], preferred_skills: List[str], jd_text: str) -> str:
    """Build semantic text for skill matching."""
    parts = []
    if required_skills:
        parts.append(f"Required technical skills and competencies: {', '.join(required_skills)}.")
    if preferred_skills:
        parts.append(f"Preferred skills: {', '.join(preferred_skills)}.")
    parts.append(jd_text[:2000])
    return " ".join(parts)
