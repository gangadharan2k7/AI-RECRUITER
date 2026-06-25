"""
Shared utilities: logging, normalization, caching, and helpers.
"""

import hashlib
import json
import logging
import os
import pickle
from datetime import datetime, date
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import numpy as np

# Project root (parent of src/)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
CACHE_DIR = PROJECT_ROOT / ".cache"

OUTPUTS_DIR.mkdir(exist_ok=True)
CACHE_DIR.mkdir(exist_ok=True)


def setup_logging(name: str = "ai_recruiter", level: int = logging.INFO) -> logging.Logger:
    """Configure and return a module logger."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(name)s | %(levelname)s | %(message)s")
        )
        logger.addHandler(handler)
        logger.setLevel(level)
    return logger


logger = setup_logging()


def normalize_score(value, min_val: float = 0.0, max_val: float = 100.0):
    """Clamp and normalize value(s) to 0-100 range. Accepts scalars or numpy arrays."""
    if max_val == min_val:
        result = 50.0
    else:
        normalized = (value - min_val) / (max_val - min_val) * 100.0
        result = np.clip(normalized, 0.0, 100.0)
    if isinstance(result, np.ndarray):
        return result.astype(float)
    return float(result)


def safe_float(value: Any, default: float = 0.0) -> float:
    """Safely convert value to float."""
    try:
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def safe_int(value: Any, default: int = 0) -> int:
    """Safely convert value to int."""
    try:
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return default
        return int(float(value))
    except (TypeError, ValueError):
        return default


def safe_bool(value: Any, default: bool = False) -> bool:
    """Safely convert value to bool."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.lower() in ("true", "1", "yes", "y")
    return default


def parse_date(value: Any) -> Optional[date]:
    """Parse date from string or datetime."""
    if value is None:
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, datetime):
        return value.date()
    try:
        return datetime.strptime(str(value).strip()[:10], "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def days_since(date_val: Optional[date], reference: Optional[date] = None) -> Optional[int]:
    """Return days between date_val and reference (default today)."""
    if date_val is None:
        return None
    ref = reference or date.today()
    return (ref - date_val).days


def text_hash(text: str) -> str:
    """Generate SHA256 hash for cache keys."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _safe_cache_key(key: str) -> str:
    """Sanitize cache key for filesystem (Windows-safe)."""
    return key.replace("/", "_").replace("\\", "_").replace(":", "_")


import sqlite3

def _init_sqlite_db():
    db_path = CACHE_DIR / "embeddings_cache.db"
    try:
        with sqlite3.connect(db_path, timeout=30.0) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value BLOB)"
            )
            conn.commit()
    except Exception as e:
        logger.warning("Failed to initialize SQLite cache database: %s", e)

# Initialize database on import
_init_sqlite_db()


def load_cache(cache_key: str) -> Optional[Any]:
    """Load pickled object from SQLite cache in a thread-safe manner."""
    db_path = CACHE_DIR / "embeddings_cache.db"
    try:
        with sqlite3.connect(db_path, timeout=30.0) as conn:
            cursor = conn.execute("SELECT value FROM cache WHERE key = ?", (cache_key,))
            row = cursor.fetchone()
            if row:
                return pickle.loads(row[0])
    except Exception as e:
        logger.warning("Cache load failed for %s: %s", cache_key, e)
    return None


def save_cache(cache_key: str, data: Any) -> None:
    """Save object to SQLite cache in a thread-safe manner."""
    db_path = CACHE_DIR / "embeddings_cache.db"
    try:
        serialized = pickle.dumps(data)
        with sqlite3.connect(db_path, timeout=30.0) as conn:
            conn.execute("INSERT OR REPLACE INTO cache (key, value) VALUES (?, ?)", (cache_key, serialized))
            conn.commit()
    except Exception as e:
        logger.warning("Cache save failed for %s: %s", cache_key, e)


def save_cache_many(pairs: List[tuple[str, Any]]) -> None:
    """Save multiple objects to SQLite cache in a thread-safe manner."""
    if not pairs:
        return
    db_path = CACHE_DIR / "embeddings_cache.db"
    try:
        serialized_pairs = [(key, pickle.dumps(val)) for key, val in pairs]
        with sqlite3.connect(db_path, timeout=30.0) as conn:
            conn.executemany("INSERT OR REPLACE INTO cache (key, value) VALUES (?, ?)", serialized_pairs)
            conn.commit()
    except Exception as e:
        logger.warning("Cache save_many failed: %s", e)


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Compute cosine similarity between two vectors."""
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))


def batch_cosine_similarity(matrix: np.ndarray, vector: np.ndarray) -> np.ndarray:
    """Compute cosine similarity between each row in matrix and vector."""
    norms = np.linalg.norm(matrix, axis=1)
    v_norm = np.linalg.norm(vector)
    if v_norm == 0:
        return np.zeros(len(matrix))
    dots = matrix @ vector
    denom = norms * v_norm
    denom = np.where(denom == 0, 1e-10, denom)
    return dots / denom


def ensure_list(value: Any) -> List[Any]:
    """Ensure value is a list."""
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def flatten_text(parts: List[str]) -> str:
    """Join non-empty text parts with spaces."""
    return " ".join(p.strip() for p in parts if p and str(p).strip())


def get_nested(d: Dict, *keys, default=None) -> Any:
    """Safely get nested dictionary values."""
    current = d
    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key, default)
        if current is None:
            return default
    return current


# Semantic skill clusters for adjacent/transferable matching (not keyword-only)
SKILL_CLUSTERS: Dict[str, List[str]] = {
    "retrieval": [
        "retrieval", "vector search", "semantic search", "search relevance",
        "information retrieval", "hybrid retrieval", "dense retrieval",
        "sparse retrieval", "reranking", "passage retrieval",
    ],
    "ranking": [
        "ranking", "search ranking", "learning to rank", "ltr", "relevance",
        "ranking systems", "search relevance engineering", "re-ranking",
    ],
    "recommendation": [
        "recommendation", "recommender", "personalization", "collaborative filtering",
        "recommendation systems", "feed ranking", "content discovery",
    ],
    "embeddings": [
        "embeddings", "sentence transformers", "vector embeddings",
        "representation learning", "embedding models", "semantic encoding",
    ],
    "ml_platform": [
        "ml platform", "ml infrastructure", "mlops", "model serving",
        "feature store", "training pipeline", "model deployment", "kubeflow",
    ],
    "production_ml": [
        "production ml", "production deployment", "model deployment",
        "serving infrastructure", "real-time inference", "batch inference",
        "production systems", "scalable ml",
    ],
    "llm": [
        "llm", "large language model", "gpt", "transformer", "fine-tuning",
        "prompt engineering", "rag", "retrieval augmented generation",
        "generative ai", "foundation models",
    ],
    "evaluation": [
        "evaluation", "a/b testing", "experimentation", "offline evaluation",
        "online evaluation", "metrics", "ndcg", "mrr", "precision", "recall",
        "evaluation framework", "model evaluation",
    ],
    "vector_db": [
        "vector database", "pinecone", "faiss", "annoy", "hnsw",
        "approximate nearest neighbor", "vector store", "elasticsearch vector",
    ],
    "leadership": [
        "lead", "leading", "manager", "director", "head of", "principal",
        "staff engineer", "tech lead", "team lead", "mentor",
    ],
}

# Seniority signals from JD text
SENIORITY_PATTERNS: Dict[str, List[str]] = {
    "junior": ["junior", "entry level", "associate", "0-2 years", "1-2 years"],
    "mid": ["mid level", "intermediate", "3-5 years", "2-5 years"],
    "senior": ["senior", "sr.", "5+ years", "5-8 years", "experienced"],
    "staff": ["staff", "principal", "lead", "8+ years", "10+ years"],
    "executive": ["director", "vp", "head of", "chief", "executive"],
}

# Product vs services company signals
PRODUCT_SIGNALS = [
    "product company", "consumer product", "saas", "b2c", "b2b product",
    "user-facing", "scale", "millions of users", "growth stage",
]
SERVICES_SIGNALS = [
    "consulting", "agency", "services", "client-facing", "implementation",
    "professional services", "outsourcing",
]
