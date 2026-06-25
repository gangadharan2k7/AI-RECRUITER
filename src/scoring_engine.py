"""
Scoring engines: Experience, Behavioral, Skill, and Hybrid composite scoring.
"""

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from src.text_builder import JobIntelligence, get_candidate_full_text
from src.dashboard_utils import get_clean_skill_name
from src.utils import (
    days_since,
    ensure_list,
    normalize_score,
    parse_date,
    safe_bool,
    safe_float,
    safe_int,
    SKILL_CLUSTERS,
    logger,
    safe_get,
    safe_get_current_role,
)

# Experience domain signals (semantic clusters, not exact keywords)
EXPERIENCE_DOMAINS = {
    "production_deployment": [
        "production", "deployment", "serving", "deployed", "production ml",
        "model serving", "real-time inference", "scalable",
    ],
    "recommendation_search_ranking": [
        "recommendation", "ranking", "search", "retrieval", "relevance",
        "learning to rank", "recommender", "feed ranking",
    ],
    "ml_platform": [
        "ml platform", "mlops", "ml infrastructure", "feature store",
        "training pipeline", "kubeflow", "model pipeline",
    ],
    "retrieval_systems": [
        "retrieval", "vector search", "semantic search", "hybrid retrieval",
        "dense retrieval", "passage retrieval", "rag",
    ],
    "llm_engineering": [
        "llm", "large language model", "gpt", "transformer", "fine-tuning",
        "prompt engineering", "generative ai", "foundation model",
    ],
    "evaluation_framework": [
        "evaluation", "a/b test", "experimentation", "offline evaluation",
        "ndcg", "mrr", "metrics framework", "model evaluation",
    ],
}

BONUS_DOMAINS = {
    "embeddings": ["embeddings", "sentence transformer", "vector embedding"],
    "search": ["search", "information retrieval", "search engine"],
    "ranking": ["ranking", "learning to rank", "ltr"],
    "hybrid_retrieval": ["hybrid retrieval", "dense sparse", "hybrid search"],
    "recommendation_systems": ["recommendation system", "recommender"],
    "vector_databases": ["vector database", "pinecone", "faiss", "hnsw"],
    "evaluation_metrics": ["ndcg", "mrr", "precision", "recall", "auc"],
    "ab_testing": ["a/b test", "ab test", "experimentation platform"],
}

PRODUCT_COMPANY_SIGNALS = [
    "google", "meta", "facebook", "amazon", "netflix", "uber", "airbnb",
    "spotify", "linkedin", "microsoft", "apple", "stripe", "shopify",
    "startup", "series", "product", "saas", "b2c", "consumer",
]


class ExperienceScorer:
    """Score candidates on experience depth, growth, and domain fit."""

    def score(
        self,
        candidate: Dict[str, Any],
        job_intel: JobIntelligence,
    ) -> Tuple[float, Dict[str, Any]]:
        """Return experience score (0-100) and breakdown."""
        full_text = get_candidate_full_text(candidate)
        yoe = safe_float(safe_get(candidate, "years_of_experience"), 0.0)

        yoe_score = self._score_years_of_experience(
            yoe,
            job_intel.required_experience_years,
            getattr(job_intel, "required_experience", None),
        )
        growth_score = self._score_career_growth(candidate)
        leadership_score = self._score_leadership(full_text, candidate)
        product_score = self._score_product_experience(
            full_text, candidate, job_intel.product_vs_services
        )
        domain_scores = self._score_domain_experience(full_text)
        bonus_score = self._score_bonus_domains(full_text)

        # Weighted combination
        raw = (
            0.25 * yoe_score
            + 0.15 * growth_score
            + 0.15 * leadership_score
            + 0.15 * product_score
            + 0.30 * domain_scores
            + 0.10 * bonus_score
        )
        final = float(np.clip(raw, 0, 100))

        breakdown = {
            "years_of_experience": round(yoe, 1),
            "yoe_score": round(yoe_score, 1),
            "career_growth_score": round(growth_score, 1),
            "leadership_score": round(leadership_score, 1),
            "product_experience_score": round(product_score, 1),
            "domain_experience_score": round(domain_scores, 1),
            "bonus_domain_score": round(bonus_score, 1),
            "matched_domains": [
                k for k, v in self._get_domain_matches(full_text).items() if v > 0
            ],
        }
        return final, breakdown

    def _score_years_of_experience(
        self, yoe: float, required: Optional[float], exp_range: Optional[Dict[str, int]] = None
    ) -> float:
        exp_min = exp_range.get("min") if exp_range else None
        exp_max = exp_range.get("max") if exp_range else None
        target = required or (float(exp_min) if exp_min else None)

        if exp_min and exp_max and exp_min > 0:
            if exp_min <= yoe <= exp_max:
                return min(100.0, 75.0 + (yoe - exp_min) / max(exp_max - exp_min, 1) * 25.0)
            if yoe >= exp_min:
                excess = yoe - exp_max
                return max(55.0, 85.0 - excess * 5)
            ratio = yoe / exp_min
            return max(20.0, ratio * 65.0)

        if target is None or target <= 0:
            return normalize_score(yoe, 0, 15)
        if yoe >= target:
            excess = min(yoe - target, target)
            return min(100.0, 70.0 + (excess / target) * 30.0)
        ratio = yoe / target
        return max(20.0, ratio * 70.0)

    def _score_career_growth(self, candidate: Dict[str, Any]) -> float:
        history = ensure_list(safe_get(candidate, "career_history"))
        if len(history) < 2:
            return 50.0

        seniority_ranks = {
            "intern": 1, "junior": 2, "associate": 2,
            "engineer": 3, "senior": 4, "staff": 5,
            "principal": 6, "lead": 5, "manager": 5,
            "director": 7, "head": 7, "vp": 8,
        }

        ranks = []
        for entry in history:
            if isinstance(entry, dict):
                title = (entry.get("title") or entry.get("role") or "").lower()
            else:
                title = str(entry).lower()
            rank = 3
            for key, val in seniority_ranks.items():
                if key in title:
                    rank = max(rank, val)
            ranks.append(rank)

        if len(ranks) >= 2:
            growth = ranks[-1] - ranks[0]
            return normalize_score(growth + 3, 0, 6)
        return 50.0

    def _score_leadership(self, full_text: str, candidate: Dict[str, Any]) -> float:
        leadership_terms = SKILL_CLUSTERS.get("leadership", [])
        hits = sum(1 for t in leadership_terms if t in full_text)
        role_val = safe_get_current_role(candidate)
        if isinstance(role_val, dict):
            role_val = role_val.get("title") or role_val.get("role") or role_val.get("name") or str(role_val)
        title = str(role_val or "").lower()
        title_hits = sum(1 for t in leadership_terms if t in title)
        return min(100.0, (hits * 12 + title_hits * 20))

    def _score_product_experience(
        self, full_text: str, candidate: Dict[str, Any], product_preference: str
    ) -> float:
        hits = sum(1 for s in PRODUCT_COMPANY_SIGNALS if s in full_text)
        for entry in ensure_list(safe_get(candidate, "career_history")):
            if isinstance(entry, dict):
                company = (entry.get("company") or "").lower()
                hits += sum(1 for s in PRODUCT_COMPANY_SIGNALS if s in company)
        multiplier = 15.0 if product_preference == "product" else 12.0
        return min(100.0, hits * multiplier)

    def _get_domain_matches(self, full_text: str) -> Dict[str, float]:
        matches = {}
        for domain, terms in EXPERIENCE_DOMAINS.items():
            hits = sum(1 for t in terms if t in full_text)
            matches[domain] = min(100.0, hits * 25.0)
        return matches

    def _score_domain_experience(self, full_text: str) -> float:
        matches = self._get_domain_matches(full_text)
        if not matches:
            return 30.0
        return float(np.mean(list(matches.values())))

    def _score_bonus_domains(self, full_text: str) -> float:
        hits = 0
        for terms in BONUS_DOMAINS.values():
            if any(t in full_text for t in terms):
                hits += 1
        return min(100.0, hits * 15.0)


class BehavioralScorer:
    """Score candidates using redrob_signals for engagement and availability."""

    def score(self, candidate: Dict[str, Any]) -> Tuple[float, Dict[str, Any]]:
        """Return behavior score (0-100) and breakdown."""
        signals = safe_get(candidate, "redrob_signals") or {}

        completeness = safe_float(signals.get("profile_completeness_score"), 50.0)
        response_rate = safe_float(signals.get("recruiter_response_rate"), 0.5)
        github = safe_float(signals.get("github_activity_score"), 30.0)
        search_app = safe_int(signals.get("search_appearance_30d"), 0)
        saved = safe_int(signals.get("saved_by_recruiters_30d"), 0)
        interview_rate = safe_float(signals.get("interview_completion_rate"), 0.5)
        offer_rate = safe_float(signals.get("offer_acceptance_rate"), 0.5)
        open_to_work = safe_bool(signals.get("open_to_work_flag"), False)
        notice_days = safe_int(signals.get("notice_period_days"), 30)
        last_active = parse_date(signals.get("last_active_date"))

        availability = self._compute_availability_score(
            open_to_work, notice_days, last_active
        )
        engagement = self._compute_engagement_score(
            response_rate, github, search_app, saved, interview_rate, offer_rate
        )

        # Penalties
        inactive_penalty = self._inactive_penalty(last_active)
        notice_penalty = self._notice_penalty(notice_days)
        response_penalty = max(0, (0.3 - response_rate) * 50)

        raw = (
            0.20 * completeness
            + 0.35 * availability
            + 0.35 * engagement
            - inactive_penalty
            - notice_penalty
            - response_penalty
        )
        final = float(np.clip(raw, 0, 100))

        breakdown = {
            "profile_completeness_score": round(completeness, 1),
            "availability_score": round(availability, 1),
            "engagement_score": round(engagement, 1),
            "open_to_work": open_to_work,
            "notice_period_days": notice_days,
            "days_since_active": days_since(last_active),
            "inactive_penalty": round(inactive_penalty, 1),
            "notice_penalty": round(notice_penalty, 1),
            "recruiter_response_rate": round(response_rate, 2),
            "github_activity_score": round(github, 1),
            "interview_completion_rate": round(interview_rate, 2),
        }
        return final, breakdown

    def _compute_availability_score(
        self,
        open_to_work: bool,
        notice_days: int,
        last_active: Optional[Any],
    ) -> float:
        score = 40.0
        if open_to_work:
            score += 30.0
        if notice_days <= 0:
            score += 20.0
        elif notice_days <= 15:
            score += 15.0
        elif notice_days <= 30:
            score += 8.0
        elif notice_days > 60:
            score -= 15.0

        days = days_since(last_active)
        if days is not None:
            if days <= 7:
                score += 15.0
            elif days <= 30:
                score += 8.0
            elif days > 90:
                score -= 20.0
            elif days > 60:
                score -= 10.0
        return float(np.clip(score, 0, 100))

    def _compute_engagement_score(
        self,
        response_rate: float,
        github: float,
        search_app: int,
        saved: int,
        interview_rate: float,
        offer_rate: float,
    ) -> float:
        return float(np.clip(
            response_rate * 30
            + normalize_score(github, 0, 100) * 0.15
            + normalize_score(search_app, 0, 50) * 0.15
            + normalize_score(saved, 0, 20) * 0.15
            + interview_rate * 20
            + offer_rate * 10,
            0, 100,
        ))

    def _inactive_penalty(self, last_active: Optional[Any]) -> float:
        days = days_since(parse_date(last_active))
        if days is None:
            return 10.0
        if days > 180:
            return 25.0
        if days > 90:
            return 15.0
        if days > 60:
            return 8.0
        return 0.0

    def _notice_penalty(self, notice_days: int) -> float:
        if notice_days > 90:
            return 20.0
        if notice_days > 60:
            return 12.0
        if notice_days > 45:
            return 6.0
        return 0.0


class SkillScorer:
    """Semantic and structural skill matching — not keyword-only."""

    def __init__(self, semantic_engine=None):
        self._semantic = semantic_engine

    def score(
        self,
        candidate: Dict[str, Any],
        job_intel: JobIntelligence,
        semantic_skill_score: Optional[float] = None,
    ) -> Tuple[float, Dict[str, Any]]:
        """Return skill score (0-100) and detailed skill analysis."""
        full_text = get_candidate_full_text(candidate)
        candidate_skills = [get_clean_skill_name(s).lower() for s in ensure_list(safe_get(candidate, "skills"))]

        required = job_intel.required_skills
        preferred = job_intel.preferred_skills

        core_analysis = self._analyze_skill_set(candidate_skills, full_text, required, weight=1.0)
        preferred_analysis = self._analyze_skill_set(
            candidate_skills, full_text, preferred, weight=0.5
        )
        adjacent = self._find_adjacent_skills(candidate_skills, full_text, required)
        gaps = self._find_skill_gaps(candidate_skills, full_text, required)
        transferable = self._find_transferable_skills(candidate_skills, full_text, required)

        structural_score = (
            core_analysis["match_ratio"] * 60
            + preferred_analysis["match_ratio"] * 20
            + min(len(adjacent) * 8, 20)
        )

        if semantic_skill_score is not None:
            final = 0.6 * semantic_skill_score + 0.4 * min(structural_score, 100)
        else:
            final = min(structural_score, 100)

        breakdown = {
            "core_skills_matched": core_analysis["matched"],
            "core_skills_missing": gaps,
            "adjacent_skills": adjacent,
            "transferable_skills": transferable,
            "preferred_matched": preferred_analysis["matched"],
            "skill_strength": core_analysis["strength"],
            "semantic_skill_score": round(semantic_skill_score or 0, 1),
            "structural_skill_score": round(min(structural_score, 100), 1),
        }
        return float(np.clip(final, 0, 100)), breakdown

    def _analyze_skill_set(
        self,
        candidate_skills: List[str],
        full_text: str,
        target_skills: List[str],
        weight: float,
    ) -> Dict[str, Any]:
        if not target_skills:
            return {"matched": [], "match_ratio": 0.5, "strength": "moderate"}

        matched = []
        for skill in target_skills:
            skill_lower = skill.lower()
            if self._skill_present(skill_lower, candidate_skills, full_text):
                matched.append(skill)

        ratio = len(matched) / len(target_skills)
        strength = "strong" if ratio >= 0.7 else "moderate" if ratio >= 0.4 else "weak"
        return {"matched": matched, "match_ratio": ratio, "strength": strength}

    def _skill_present(
        self, skill: str, candidate_skills: List[str], full_text: str
    ) -> bool:
        # Direct skill list match
        if any(skill in cs or cs in skill for cs in candidate_skills):
            return True
        # Cluster-based semantic adjacency
        for cluster_name, terms in SKILL_CLUSTERS.items():
            cluster_match = skill in cluster_name or any(t in skill for t in terms)
            if cluster_match:
                if any(t in full_text for t in terms):
                    return True
                if any(any(t in cs for t in terms) for cs in candidate_skills):
                    return True
        # Substring in full profile text
        if len(skill) > 3 and skill in full_text:
            return True
        return False

    def _find_adjacent_skills(
        self, candidate_skills: List[str], full_text: str, required: List[str]
    ) -> List[str]:
        adjacent = []
        for skill in required:
            skill_lower = skill.lower()
            for cluster_name, terms in SKILL_CLUSTERS.items():
                if skill_lower in cluster_name or any(t in skill_lower for t in terms):
                    for t in terms:
                        if t in full_text and t not in skill_lower:
                            adjacent.append(t)
        return list(set(adjacent))[:10]

    def _find_skill_gaps(
        self, candidate_skills: List[str], full_text: str, required: List[str]
    ) -> List[str]:
        gaps = []
        for skill in required:
            if not self._skill_present(skill.lower(), candidate_skills, full_text):
                gaps.append(skill)
        return gaps[:10]

    def _find_transferable_skills(
        self, candidate_skills: List[str], full_text: str, required: List[str]
    ) -> List[str]:
        transferable_map = {
            "retrieval": ["search", "information retrieval", "nlp"],
            "ranking": ["ml", "machine learning", "data science"],
            "recommendation": ["ml", "personalization", "data mining"],
            "llm": ["nlp", "deep learning", "transformers"],
            "ml platform": ["devops", "infrastructure", "backend"],
        }
        found = []
        for skill in required:
            skill_lower = skill.lower()
            for key, transfers in transferable_map.items():
                if key in skill_lower:
                    for t in transfers:
                        if t in full_text or any(t in cs for cs in candidate_skills):
                            found.append(f"{t} (transferable to {skill})")
        return list(set(found))[:8]


class HybridScorer:
    """Combine all scoring dimensions into final hybrid score."""

    WEIGHTS = {
        "semantic": 0.50,
        "behavior": 0.20,
        "experience": 0.20,
        "skill": 0.10,
    }

    def __init__(self):
        self.experience_scorer = ExperienceScorer()
        self.behavior_scorer = BehavioralScorer()
        self.skill_scorer = SkillScorer()

    def score_candidate(
        self,
        candidate: Dict[str, Any],
        job_intel: JobIntelligence,
        semantic_score: float,
        semantic_skill_score: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Compute full hybrid score with breakdown for one candidate."""
        exp_score, exp_breakdown = self.experience_scorer.score(candidate, job_intel)
        beh_score, beh_breakdown = self.behavior_scorer.score(candidate)
        skl_score, skl_breakdown = self.skill_scorer.score(
            candidate, job_intel, semantic_skill_score
        )

        final = (
            self.WEIGHTS["semantic"] * semantic_score
            + self.WEIGHTS["behavior"] * beh_score
            + self.WEIGHTS["experience"] * exp_score
            + self.WEIGHTS["skill"] * skl_score
        )

        return {
            "semantic_score": round(semantic_score, 2),
            "behavior_score": round(beh_score, 2),
            "experience_score": round(exp_score, 2),
            "skill_score": round(skl_score, 2),
            "final_score": round(final, 2),
            "score_breakdown": {
                "semantic": round(semantic_score, 2),
                "behavior": round(beh_score, 2),
                "experience": round(exp_score, 2),
                "skill": round(skl_score, 2),
                "weights": self.WEIGHTS,
            },
            "experience_details": exp_breakdown,
            "behavior_details": beh_breakdown,
            "skill_details": skl_breakdown,
        }
