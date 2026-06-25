"""
Ranking engine: orchestrates all intelligence modules to rank candidates.
"""

from typing import Any, Callable, Dict, List, Optional

import pandas as pd
from tqdm import tqdm

from src.data_loader import validate_dataset
from src.reasoning_engine import ReasoningEngine
from src.scoring_engine import HybridScorer
from src.semantic_engine import SemanticEngine, build_jd_skills_text
from src.text_builder import build_candidate_narrative, build_job_intelligence
from src.utils import logger, OUTPUTS_DIR


class Ranker:
    """
    Main orchestrator: JD understanding → candidate narratives →
    semantic matching → experience/behavior/skill scoring → ranking.
    """

    def __init__(
        self,
        semantic_engine: Optional[SemanticEngine] = None,
        progress_callback: Optional[Callable[[str, float], None]] = None,
    ):
        self.semantic_engine = semantic_engine or SemanticEngine()
        self.hybrid_scorer = HybridScorer()
        self.reasoning_engine = ReasoningEngine()
        self.progress_callback = progress_callback

    def _report(self, message: str, progress: float = 0.0):
        logger.info("%s (%.0f%%)", message, progress * 100)
        if self.progress_callback:
            self.progress_callback(message, progress)

    def _filter_candidates_tfidf(
        self,
        jd_text: str,
        candidates: List[Dict[str, Any]],
        narratives: List[str],
        top_k: int = 2000,
    ) -> tuple[List[Dict[str, Any]], List[str], List[int]]:
        """Quickly retrieve the top K candidates using TF-IDF cosine similarity."""
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity as sklearn_cosine_similarity
        import numpy as np

        corpus = [jd_text] + narratives
        vectorizer = TfidfVectorizer(stop_words="english")
        tfidf_matrix = vectorizer.fit_transform(corpus)

        jd_vector = tfidf_matrix[0]
        candidate_vectors = tfidf_matrix[1:]

        similarities = sklearn_cosine_similarity(candidate_vectors, jd_vector).flatten()
        top_indices = np.argsort(similarities)[::-1][:top_k]
        top_indices_list = top_indices.tolist()

        filtered_candidates = [candidates[i] for i in top_indices_list]
        filtered_narratives = [narratives[i] for i in top_indices_list]

        return filtered_candidates, filtered_narratives, top_indices_list

    def rank(
        self,
        jd_text: str,
        candidates: List[Dict[str, Any]],
        top_n: Optional[int] = None,
    ) -> pd.DataFrame:
        """
        Full ranking pipeline.
        Returns DataFrame with ranks, scores, reasoning, and all breakdowns.
        """
        self._report("Validating dataset...", 0.05)
        is_valid, warnings = validate_dataset(candidates)
        for w in warnings[:5]:
            logger.warning(w)
        if not is_valid:
            raise ValueError("Invalid candidate dataset")

        self._report("Analyzing job description...", 0.10)
        job_intel = build_job_intelligence(jd_text)
        logger.info("Job intelligence: seniority=%s, intent=%s", 
                    job_intel.seniority_level, job_intel.hiring_intent)

        self._report("Building candidate narratives...", 0.15)
        narratives = [build_candidate_narrative(c) for c in candidates]

        # Two-stage ranking filter for large datasets to maximize speed on CPU
        total_candidates = len(candidates)
        max_semantic_candidates = 2000
        if total_candidates > max_semantic_candidates:
            self._report(f"Filtering top {max_semantic_candidates} candidates via fast TF-IDF...", 0.20)
            candidates, narratives, _ = self._filter_candidates_tfidf(
                jd_text, candidates, narratives, top_k=max_semantic_candidates
            )
            logger.info("Two-stage filter: kept top %d of %d candidates", len(candidates), total_candidates)

        candidate_ids = [c["candidate_id"] for c in candidates]

        self._report("Computing semantic similarity...", 0.25)
        semantic_scores, _ = self.semantic_engine.score_candidates(
            job_intel.semantic_text,
            narratives,
            show_progress=len(candidates) > 50,
        )

        self._report("Computing skill semantic scores...", 0.40)
        jd_skills_text = build_jd_skills_text(
            job_intel.required_skills,
            job_intel.preferred_skills,
            jd_text,
        )
        skill_texts = [
            " ".join(str(s) for s in c.get("skills", [])) + " " + narratives[i]
            for i, c in enumerate(candidates)
        ]
        semantic_skill_scores = self.semantic_engine.score_skill_semantic(
            jd_skills_text, skill_texts
        )

        self._report("Scoring candidates (experience, behavior, skills)...", 0.55)
        results: List[Dict[str, Any]] = []

        iterator = enumerate(candidates)
        if len(candidates) > 20:
            iterator = tqdm(
                list(iterator),
                desc="Scoring candidates",
                unit="candidate",
            )

        for i, candidate in iterator:
            sem_score = float(semantic_scores[i]) if len(semantic_scores) > i else 50.0
            sem_skill = float(semantic_skill_scores[i]) if len(semantic_skill_scores) > i else None

            hybrid = self.hybrid_scorer.score_candidate(
                candidate,
                job_intel,
                sem_score,
                sem_skill,
            )

            row = {
                "candidate_id": candidate["candidate_id"],
                "profile_headline": candidate.get("profile_headline", ""),
                "current_role": candidate.get("current_role", ""),
                "years_of_experience": candidate.get("years_of_experience"),
                "semantic_score": hybrid["semantic_score"],
                "behavior_score": hybrid["behavior_score"],
                "experience_score": hybrid["experience_score"],
                "skill_score": hybrid["skill_score"],
                "final_score": hybrid["final_score"],
                "score_breakdown": hybrid["score_breakdown"],
                "experience_details": hybrid["experience_details"],
                "behavior_details": hybrid["behavior_details"],
                "skill_details": hybrid["skill_details"],
                "narrative": narratives[i],
                "skills": candidate.get("skills", []),
                "redrob_signals": candidate.get("redrob_signals", {}),
                "_candidate": candidate,
                "_hybrid": hybrid,
            }
            results.append(row)

        self._report("Generating rankings and reasoning...", 0.80)
        df = pd.DataFrame(results)
        df = df.sort_values("final_score", ascending=False).reset_index(drop=True)
        df["rank"] = range(1, len(df) + 1)

        total = len(df)
        reasoning_rows = []
        for idx in df.index:
            rank = int(df.at[idx, "rank"])
            candidate = df.at[idx, "_candidate"]
            hybrid = df.at[idx, "_hybrid"]
            reasoning_pkg = self.reasoning_engine.generate(
                candidate,
                job_intel,
                hybrid,
                rank,
                total,
            )
            reasoning_rows.append(reasoning_pkg)

        reasoning_df = pd.DataFrame(reasoning_rows)
        for col in reasoning_df.columns:
            df[col] = reasoning_df[col].values

        # Clean internal columns
        df = df.drop(columns=["_candidate", "_hybrid"], errors="ignore")

        if top_n:
            df = df.head(top_n)

        self._report("Ranking complete!", 1.0)
        self._job_intel = job_intel
        self._ranked_df = df
        return df

    @property
    def job_intelligence(self) -> Optional[Any]:
        return getattr(self, "_job_intel", None)

    @property
    def ranked_results(self) -> Optional[pd.DataFrame]:
        return getattr(self, "_ranked_df", None)

    def save_default_output(self, df: pd.DataFrame) -> str:
        """Save ranked candidates to outputs/ranked_candidates.csv."""
        from src.exporter import export_ranked_csv
        path = OUTPUTS_DIR / "ranked_candidates.csv"
        export_ranked_csv(df, path)
        return str(path)
