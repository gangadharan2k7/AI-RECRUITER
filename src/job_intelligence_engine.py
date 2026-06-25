"""
Recruiter-Grade Job Understanding System.

Infers structured hiring intent from job descriptions using curated taxonomies
and semantic pattern matching — NOT naive keyword splitting.
"""

import re
from typing import Any, Dict, List, Optional, Set, Tuple

from src.utils import logger

# ---------------------------------------------------------------------------
# Curated taxonomies (canonical labels only — never raw JD fragments)
# ---------------------------------------------------------------------------

SENIORITY_RULES: List[Tuple[str, List[str], int]] = [
    ("Director", ["director", "vp of", "vice president", "head of engineering"], 90),
    ("Manager", ["engineering manager", "people manager", "manager,"], 85),
    ("Principal", ["principal engineer", "principal scientist", "principal "], 80),
    ("Staff", ["staff engineer", "staff software", "staff ml", "staff level"], 75),
    ("Lead", ["tech lead", "team lead", "lead engineer", "technical lead"], 70),
    ("Senior", ["senior engineer", "senior ml", "senior software", "sr.", "senior "], 65),
    ("Mid-Level", ["mid level", "mid-level", "intermediate", "3-5 years", "2-5 years"], 50),
    ("Junior", ["junior", "entry level", "associate engineer", "0-2 years"], 40),
    ("Intern", ["intern", "internship", "co-op", "co op"], 30),
]

COMPANY_TYPE_TAXONOMY: Dict[str, List[str]] = {
    "AI Startup": ["ai startup", "artificial intelligence startup", "genai startup", "ml startup"],
    "Product Company": ["product company", "product-led", "product team", "consumer product", "user-facing product"],
    "Service Company": ["consulting", "professional services", "services company", "agency", "outsourcing"],
    "Marketplace": ["marketplace", "two-sided marketplace", "platform marketplace"],
    "Enterprise": ["enterprise", "fortune 500", "large enterprise", "global enterprise"],
    "SaaS Company": ["saas", "b2b saas", "software as a service", "subscription software"],
    "HR-Tech Company": ["hr-tech", "hr tech", "hrtech", "recruitment tech", "recruiting platform", "talent platform"],
    "Talent Intelligence Platform": ["talent intelligence", "candidate matching platform", "recruiter search"],
    "Series-A Startup": ["series a", "series-a", "early stage startup", "seed stage"],
    "Startup": ["startup", "early-stage", "fast-growing startup", "founding team"],
}

INDUSTRY_TAXONOMY: Dict[str, List[str]] = {
    "Artificial Intelligence": ["artificial intelligence", " ai ", "ai-first", "ai powered"],
    "Machine Learning": ["machine learning", " ml ", "ml engineer", "deep learning"],
    "Recruitment Technology": ["recruitment technology", "recruiting technology", "recruitment tech"],
    "HR Technology": ["hr technology", "human resources technology", "hr-tech", "hr tech"],
    "Talent Intelligence": ["talent intelligence", "talent analytics", "workforce intelligence"],
    "Semantic Search": ["semantic search", "semantic matching", "semantic retrieval"],
    "Information Retrieval": ["information retrieval", "ir systems", "document retrieval"],
    "Recommendation Systems": ["recommendation system", "recommender system", "recommendation engine"],
    "Search Infrastructure": ["search infrastructure", "search platform", "search engine"],
    "Ranking Systems": ["ranking system", "learning to rank", "search ranking", "ranking infrastructure"],
    "Marketplace Technology": ["marketplace technology", "marketplace platform"],
}

REQUIRED_SKILL_TAXONOMY: Dict[str, List[str]] = {
    "Python": [r"\bpython\b"],
    "Information Retrieval": [r"information retrieval", r"\bretrieval\b"],
    "Dense Retrieval": [r"dense retrieval"],
    "Hybrid Retrieval": [r"hybrid retrieval", r"hybrid search"],
    "Semantic Search": [r"semantic search"],
    "Vector Search": [r"vector search"],
    "Ranking Systems": [r"ranking system", r"ranking systems", r"search ranking"],
    "Recommendation Systems": [r"recommendation system", r"recommender", r"recommendation engine"],
    "Learning To Rank": [r"learning to rank", r"\bltr\b"],
    "LLM Engineering": [r"llm engineering", r"large language model", r"\bllm\b", r"generative ai"],
    "Fine Tuning": [r"fine-tuning", r"fine tuning", r"finetuning"],
    "Production Machine Learning": [r"production ml", r"production machine learning", r"production deployment"],
    "Evaluation Frameworks": [r"evaluation framework", r"offline evaluation", r"online evaluation", r"evaluation frameworks"],
    "Search Infrastructure": [r"search infrastructure", r"search platform"],
    "A/B Testing": [r"a/b test", r"ab test", r"a\/b testing"],
}

TECHNOLOGY_TAXONOMY: Dict[str, List[str]] = {
    "Milvus": [r"\bmilvus\b"],
    "Pinecone": [r"\bpinecone\b"],
    "Weaviate": [r"\bweaviate\b"],
    "Qdrant": [r"\bqdrant\b"],
    "FAISS": [r"\bfaiss\b"],
    "Elasticsearch": [r"\belasticsearch\b"],
    "OpenSearch": [r"\bopensearch\b"],
    "LoRA": [r"\blora\b"],
    "QLoRA": [r"\bqlora\b"],
    "PEFT": [r"\bpeft\b"],
    "Sentence Transformers": [r"sentence transformer", r"sentence-transformer", r"sentence transformers"],
    "BGE": [r"\bbge\b"],
    "E5": [r"\be5\b"],
    "OpenAI Embeddings": [r"openai embedding", r"openai embeddings"],
}

EVALUATION_METRICS_TAXONOMY: Dict[str, List[str]] = {
    "NDCG": [r"\bndcg\b"],
    "MRR": [r"\bmrr\b"],
    "MAP": [r"\bmap\b", r"mean average precision"],
}

PREFERRED_SKILL_TAXONOMY: Dict[str, List[str]] = {
    "HR-Tech Experience": [r"hr-tech", r"hr tech", r"recruitment industry", r"talent acquisition"],
    "Marketplace Experience": [r"marketplace experience", r"marketplace background"],
    "Distributed Systems": [r"distributed systems"],
    "Inference Optimization": [r"inference optimization", r"model optimization", r"large scale inference", r"high throughput inference"],
    "Open Source Contributions": [r"open source", r"open-source", r"github contributions"],
    "Technical Leadership": [r"technical leadership", r"tech leadership"],
    "Mentoring": [r"mentoring", r"coach engineers", r"mentorship"],
    "Hiring Experience": [r"hiring experience", r"interviewing candidates", r"building hiring pipeline"],
}

ROLE_FOCUS_TAXONOMY: Dict[str, List[str]] = {
    "Candidate Matching": [r"candidate matching", r"candidate discovery", r"talent matching", r"match candidates"],
    "Recruiter Search Systems": [r"recruiter search", r"talent search", r"search candidates"],
    "Semantic Search": [r"semantic search"],
    "Hybrid Search": [r"hybrid search", r"hybrid retrieval"],
    "LLM Re-ranking": [r"llm re-rank", r"llm rerank", r"re-ranking with llm", r"re-ranking"],
    "Evaluation Infrastructure": [r"evaluation infrastructure", r"evaluation platform"],
    "Search Relevance": [r"search relevance", r"relevance engineering"],
    "Recommendation Systems": [r"recommendation system", r"recommender"],
    "Ranking Systems": [r"ranking system", r"search ranking"],
    "Recruiter Experience Optimization": [r"recruiter experience", r"recruiter workflow"],
}

BEHAVIORAL_TRAIT_TAXONOMY: Dict[str, List[str]] = {
    "Ownership": [r"ownership", r"own end-to-end", r"take ownership"],
    "Startup Mindset": [r"startup mindset", r"startup environment", r"0 to 1"],
    "Fast Execution": [r"fast execution", r"move fast", r"bias for action", r"ship quickly"],
    "Product Thinking": [r"product thinking", r"product-minded", r"customer obsessed"],
    "Bias Toward Shipping": [r"ship", r"deliver impact", r"production-ready"],
    "Technical Leadership": [r"technical leadership", r"lead technically"],
    "Strong Communication": [r"communication skills", r"strong communicator"],
    "Written Communication": [r"written communication", r"documentation", r"write clearly"],
    "Async Collaboration": [r"async", r"remote collaboration", r"distributed team"],
    "Problem Solving": [r"problem solving", r"analytical thinking"],
    "Data Driven Decision Making": [r"data-driven", r"data driven", r"metrics-driven"],
    "Mentoring": [r"mentor", r"mentoring", r"coach junior"],
    "Cross Functional Collaboration": [r"cross-functional", r"cross functional", r"stakeholder"],
    "Recruiter Empathy": [r"recruiter", r"hiring manager", r"talent team"],
}

HIRING_INTENT_TAXONOMY: Dict[str, List[str]] = {
    "Founding Team": [r"founding team", r"founding engineer", r"employee #", r"early hire"],
    "AI Organization Expansion": [r"ai organization", r"ai team expansion", r"build ai team"],
    "Team Growth": [r"team growth", r"growing the team", r"scale the team", r"expand team"],
    "Critical Business Role": [r"critical role", r"business critical", r"high impact role"],
    "Core Product Ownership": [r"core product", r"product ownership", r"own the product"],
    "Long-Term Hire": [r"long-term", r"long term", r"permanent role"],
    "Leadership Pipeline": [r"leadership pipeline", r"future leader", r"grow into lead"],
}

INDIA_LOCATIONS: List[str] = [
    "Noida", "Pune", "Mumbai", "Delhi NCR", "Delhi", "Gurgaon", "Gurugram",
    "Hyderabad", "Bangalore", "Bengaluru", "Chennai", "Kolkata", "India",
    "Remote India", "Work From Home",
]

GLOBAL_LOCATIONS: List[str] = [
    "Remote", "Hybrid", "On-site", "Onsite", "United States", "US", "UK", "Europe",
]

# Noise blocklist — reject if a "skill" matches these patterns
NOISE_PATTERNS = re.compile(
    r"^(some|we|ve|case|never|hit|after|used|the|and|or|with|for|you|your|our|"
    r"this|that|will|must|should|years?|yrs?|\d+|\d+\+?)$",
    re.IGNORECASE,
)


class JobIntelligence:
    """Structured recruiter-grade job understanding."""

    def __init__(
        self,
        raw_text: str,
        semantic_text: str,
        seniority_level: str,
        company_type: List[str],
        industry_signals: List[str],
        required_experience: Dict[str, int],
        required_skills: List[str],
        preferred_skills: List[str],
        locations: List[str],
        hiring_intent: List[str],
        role_focus: List[str],
        behavioral_traits: List[str],
        technologies: Optional[List[str]] = None,
        evaluation_metrics: Optional[List[str]] = None,
        similar_skills: Optional[List[str]] = None,
    ):
        self.raw_text = raw_text
        self.semantic_text = semantic_text
        self.seniority_level = seniority_level
        self.company_type = company_type
        self.industry_signals = industry_signals
        self.required_experience = required_experience
        self.required_skills = required_skills
        self.preferred_skills = preferred_skills
        self.locations = locations
        self.hiring_intent = hiring_intent
        self.role_focus = role_focus
        self.behavioral_traits = behavioral_traits
        self.technologies = technologies if technologies is not None else []
        self.evaluation_metrics = evaluation_metrics if evaluation_metrics is not None else []
        self.similar_skills = similar_skills if similar_skills is not None else []

    # --- Backward compatibility for downstream engines ---
    @property
    def required_experience_years(self) -> Optional[float]:
        return float(self.required_experience.get("min", 0)) or None

    @property
    def product_vs_services(self) -> str:
        types = [t.lower() for t in self.company_type]
        if any("service" in t for t in types):
            return "services"
        if any("product" in t or "saas" in t or "startup" in t for t in types):
            return "product"
        return "mixed"

    @property
    def location_signals(self) -> List[str]:
        return self.locations

    @property
    def behavior_expectations(self) -> List[str]:
        return self.behavioral_traits

    @property
    def hiring_intent_label(self) -> str:
        return self.hiring_intent[0] if self.hiring_intent else "Standard Hire"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "seniority_level": self.seniority_level,
            "company_type": self.company_type,
            "industry_signals": self.industry_signals,
            "required_experience": self.required_experience,
            "required_skills": self.required_skills,
            "preferred_skills": self.preferred_skills,
            "locations": self.locations,
            "hiring_intent": self.hiring_intent,
            "role_focus": self.role_focus,
            "behavioral_traits": self.behavioral_traits,
            "technologies": self.technologies,
            "evaluation_metrics": self.evaluation_metrics,
            "similar_skills": self.similar_skills,
        }


def build_job_intelligence(jd_text: str) -> JobIntelligence:
    """Analyze JD and return recruiter-grade structured intelligence."""
    raw = jd_text.strip()
    text_lower = raw.lower()

    seniority = _detect_seniority(text_lower)
    company_type = _match_taxonomy(text_lower, COMPANY_TYPE_TAXONOMY)
    industry = _match_taxonomy(text_lower, INDUSTRY_TAXONOMY)
    experience = _extract_experience_range(text_lower, seniority)

    required_section, preferred_section = _split_jd_sections(raw)
    req_text = (required_section + " " + raw).lower()
    pref_text = (preferred_section + " " + raw).lower()

    required_skills = _match_skill_taxonomy(req_text, REQUIRED_SKILL_TAXONOMY)
    preferred_skills = _match_skill_taxonomy(pref_text, PREFERRED_SKILL_TAXONOMY)

    # Infer additional required skills from role focus if core ML/search JD
    if not required_skills:
        required_skills = _match_skill_taxonomy(text_lower, REQUIRED_SKILL_TAXONOMY)

    # Preferred skills should not duplicate required
    preferred_skills = [s for s in preferred_skills if s not in required_skills]

    # Match additional categories
    technologies = _match_skill_taxonomy(text_lower, TECHNOLOGY_TAXONOMY)
    evaluation_metrics = _match_skill_taxonomy(text_lower, EVALUATION_METRICS_TAXONOMY)
    role_focus = _match_taxonomy(text_lower, ROLE_FOCUS_TAXONOMY)

    # Exclusions
    # strip role_focus_terms, tech_terms, and metrics_terms from required_skills and preferred_skills
    # and strip metrics_terms from technologies
    tech_terms_set = set(technologies)
    metrics_terms_set = set(evaluation_metrics)
    role_focus_terms_set = set(role_focus)

    # Strip metrics from technologies
    technologies = [t for t in technologies if t not in metrics_terms_set]

    # Strip tech, metrics, and role focus from required and preferred skills
    required_skills = [
        s for s in required_skills
        if s not in tech_terms_set and s not in metrics_terms_set and s not in role_focus_terms_set
    ]
    preferred_skills = [
        s for s in preferred_skills
        if s not in required_skills and s not in tech_terms_set and s not in metrics_terms_set and s not in role_focus_terms_set
    ]

    behavioral = _match_taxonomy(text_lower, BEHAVIORAL_TRAIT_TAXONOMY)
    locations = _extract_locations(raw)
    hiring_intent = _match_taxonomy(text_lower, HIRING_INTENT_TAXONOMY)

    if not hiring_intent:
        hiring_intent = _infer_default_hiring_intent(text_lower)

    semantic_text = _build_semantic_text(
        raw, seniority, company_type, required_skills,
        preferred_skills, role_focus, experience,
    )

    logger.info(
        "Job intelligence: seniority=%s, skills=%d required, %d preferred, locations=%s",
        seniority, len(required_skills), len(preferred_skills), locations[:3],
    )

    return JobIntelligence(
        raw_text=raw,
        semantic_text=semantic_text,
        seniority_level=seniority,
        company_type=company_type,
        industry_signals=industry,
        required_experience=experience,
        required_skills=required_skills,
        preferred_skills=preferred_skills,
        locations=locations,
        hiring_intent=hiring_intent,
        role_focus=role_focus,
        behavioral_traits=behavioral,
        technologies=technologies,
        evaluation_metrics=evaluation_metrics,
    )


def _detect_seniority(text_lower: str) -> str:
    """Detect seniority level from JD using weighted rules."""
    best_label = "Mid-Level"
    best_score = 0
    for label, patterns, weight in SENIORITY_RULES:
        hits = sum(1 for p in patterns if p in text_lower)
        score = hits * weight
        if score > best_score:
            best_score = score
            best_label = label

    # Combined senior/staff detection
    if "staff" in text_lower and "senior" in text_lower:
        return "Senior / Staff"
    if best_label in ("Staff", "Principal") and "senior" in text_lower:
        return f"Senior / {best_label}"
    return best_label


def _match_taxonomy(text_lower: str, taxonomy: Dict[str, List[str]]) -> List[str]:
    """Match JD text against a curated taxonomy; return canonical labels only."""
    matched = []
    for label, patterns in taxonomy.items():
        for pat in patterns:
            if pat.startswith(r"\b") or pat.startswith("("):
                if re.search(pat, text_lower, re.IGNORECASE):
                    matched.append(label)
                    break
            elif pat.lower() in text_lower:
                matched.append(label)
                break
    return matched


def _match_skill_taxonomy(text_lower: str, taxonomy: Dict[str, List[str]]) -> List[str]:
    """Match skills using regex patterns from curated taxonomy."""
    matched = []
    for label, patterns in taxonomy.items():
        for pat in patterns:
            try:
                if re.search(pat, text_lower, re.IGNORECASE):
                    if not NOISE_PATTERNS.match(label):
                        matched.append(label)
                    break
            except re.error:
                if pat.lower() in text_lower:
                    matched.append(label)
                    break
    return matched


def _split_jd_sections(raw: str) -> Tuple[str, str]:
    """Split JD into required vs preferred sections."""
    required = ""
    preferred = ""

    req_match = re.search(
        r"(?:required|must.?have|minimum|qualifications?|requirements?|"
        r"what you.ll need|you have)[:\s]*(.+?)(?="
        r"(?:nice to have|preferred|bonus|desired|optional|what we offer|"
        r"benefits|about us|who you are|responsibilities)|\Z)",
        raw, re.IGNORECASE | re.DOTALL,
    )
    if req_match:
        required = req_match.group(1)

    pref_match = re.search(
        r"(?:nice to have|preferred|bonus|desired|optional|good to have)[:\s]*"
        r"(.+?)(?=(?:what we offer|benefits|about us|responsibilities|\Z))",
        raw, re.IGNORECASE | re.DOTALL,
    )
    if pref_match:
        preferred = pref_match.group(1)

    return required, preferred


def _extract_experience_range(text_lower: str, seniority: str) -> Dict[str, int]:
    """Extract min/max/preferred years of experience."""
    exp_min, exp_max = 0, 0

    # Range: "5-9 years", "5 to 9 years"
    range_match = re.search(
        r"(\d+)\s*(?:to|-)\s*(\d+)\s*(?:\+?\s*)?(?:years?|yrs?)",
        text_lower,
    )
    if range_match:
        exp_min = int(range_match.group(1))
        exp_max = int(range_match.group(2))
    else:
        # Minimum: "5+ years", "at least 5 years"
        min_patterns = [
            r"(\d+)\+?\s*(?:years?|yrs?)\s*(?:of\s+)?(?:experience|exp)",
            r"(?:minimum|at least|min\.?)\s*(\d+)\s*(?:years?|yrs?)",
            r"experience\s*(?:of\s+)?(\d+)\+?\s*(?:years?|yrs?)",
        ]
        mins = []
        for pat in min_patterns:
            for m in re.finditer(pat, text_lower):
                mins.append(int(m.group(1)))
        if mins:
            exp_min = min(mins)
            exp_max = exp_min + 4  # default range width

    # Infer from seniority if no explicit years
    if exp_min == 0:
        seniority_defaults = {
            "Intern": (0, 1), "Junior": (0, 2), "Mid-Level": (2, 5),
            "Senior": (5, 9), "Senior / Staff": (5, 9), "Lead": (6, 10),
            "Staff": (7, 12), "Principal": (8, 15), "Manager": (8, 15),
            "Director": (10, 20),
        }
        for key, (lo, hi) in seniority_defaults.items():
            if key in seniority:
                exp_min, exp_max = lo, hi
                break
        if exp_min == 0:
            exp_min, exp_max = 3, 7

    preferred = (exp_min + exp_max) // 2 if exp_max > exp_min else exp_min + 2

    return {"min": exp_min, "max": exp_max, "preferred": preferred}


def _extract_locations(raw: str) -> List[str]:
    """Extract valid locations only — cities and work modes, never skills."""
    found: Set[str] = set()
    text_lower = raw.lower()

    for loc in INDIA_LOCATIONS + GLOBAL_LOCATIONS:
        if loc.lower() in text_lower:
            found.add(loc)

    # Pattern: "Location: Pune / Mumbai"
    loc_section = re.search(
        r"(?:location|locations|based in|offices? in|work from)[:\s]+"
        r"([A-Za-z\s,/\-]+?)(?:\.|\n|$)",
        raw, re.IGNORECASE,
    )
    if loc_section:
        for part in re.split(r"[,/|]", loc_section.group(1)):
            part = part.strip()
            if 2 < len(part) < 40 and not NOISE_PATTERNS.match(part):
                # Only add if it looks like a place name (capitalized word)
                if part[0].isupper() or part.lower() in ("remote", "hybrid"):
                    found.add(part)

    return sorted(found)[:8]


def _infer_default_hiring_intent(text_lower: str) -> List[str]:
    """Fallback hiring intent inference."""
    if any(t in text_lower for t in ["founding", "early engineer", "first ml"]):
        return ["Founding Team"]
    if any(t in text_lower for t in ["grow", "scale", "expand", "building team"]):
        return ["Team Growth"]
    if any(t in text_lower for t in ["own", "ownership", "core product"]):
        return ["Core Product Ownership"]
    return ["Team Growth"]


def _build_semantic_text(
    raw: str,
    seniority: str,
    company_type: List[str],
    required_skills: List[str],
    preferred_skills: List[str],
    role_focus: List[str],
    experience: Dict[str, int],
) -> str:
    """Build clean semantic representation for embedding — no noisy fragments."""
    parts = [
        f"Hiring for a {seniority} level role.",
        f"Experience range: {experience['min']}-{experience['max']} years.",
    ]
    if company_type:
        parts.append(f"Company type: {', '.join(company_type[:4])}.")
    if role_focus:
        parts.append(f"Role focus: {', '.join(role_focus[:6])}.")
    if required_skills:
        parts.append(f"Required skills: {', '.join(required_skills[:20])}.")
    if preferred_skills:
        parts.append(f"Preferred skills: {', '.join(preferred_skills[:10])}.")
    parts.append(raw[:10000])
    return " ".join(parts)
