"""Standalone smoke test for the AI Recruiter ranking pipeline.

This script runs a non-Streamlit end-to-end ranking validation using one
job description and 50 synthetic candidate profiles.
"""

import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.data_loader import load_job_description
from src.ranker import Ranker


def generate_synthetic_candidates(count: int) -> List[Dict[str, Any]]:
    roles = [
        "Senior ML Engineer",
        "Machine Learning Engineer",
        "Data Scientist",
        "Software Engineer",
        "Backend Engineer",
        "AI Researcher",
        "Search Engineer",
        "Recommendation Systems Engineer",
    ]
    skill_sets = [
        ["python", "machine learning", "pytorch", "faiss"],
        ["python", "data engineering", "spark", "airflow"],
        ["nlp", "transformers", "llm", "huggingface"],
        ["search", "retrieval", "ranking", "semantic search"],
        ["kubernetes", "docker", "mlops", "production"]
    ]
    locations = ["Remote", "Hybrid", "US", "Europe"]

    candidates = []
    companies = ["Google", "Microsoft", "Meta", "Amazon", "Infosys", "Wipro", "TCS", "Accenture"]
    for i in range(count):
        role = roles[i % len(roles)]
        skills = skill_sets[i % len(skill_sets)]
        experience_years = 3 + (i % 12)
        location = locations[i % len(locations)]
        open_to_work = i % 2 == 0
        comp_name = companies[i % len(companies)]

        cand_data = {
            "candidate_id": f"SMOKE-{i+1:03d}",
            "profile_headline": f"{role} with {experience_years} years of experience",
            "summary": f"Experienced {role} with a strong background in {', '.join(skills)}.",
            "current_role": role,
            "years_of_experience": float(experience_years),
            "career_descriptions": [
                f"Skilled in {', '.join(skills)} with practical AI and system deployments."
            ],
            "education": [
                {"degree": "MS Computer Science", "institution": "Tech University", "year": "2020"}
            ],
            "skills": skills,
            "location": location,
            "redrob_signals": {
                "profile_completeness_score": 85 + (i % 15),
                "recruiter_response_rate": 0.5 + ((i % 5) * 0.1),
                "github_activity_score": 40 + ((i % 6) * 10),
                "search_appearance_30d": 10 + (i % 20),
                "saved_by_recruiters_30d": 1 + (i % 8),
                "interview_completion_rate": 0.6 + ((i % 4) * 0.1),
                "offer_acceptance_rate": 0.6 + ((i % 4) * 0.1),
                "open_to_work_flag": open_to_work,
                "notice_period_days": 15 if i % 3 == 0 else 30,
                "last_active_date": "2025-06-15"
            }
        }

        # Distribute company information across different keys for testing fallback resolving logic
        if i % 5 == 0:
            cand_data["current_company"] = comp_name
        elif i % 5 == 1:
            cand_data["company"] = comp_name
        elif i % 5 == 2:
            cand_data["company_name"] = comp_name
        elif i % 5 == 3:
            cand_data["currentEmployer"] = comp_name
        else:
            cand_data["organization"] = comp_name

        # Also populate career history
        cand_data["career_history"] = [
            {
                "title": role,
                "company": comp_name,
                "duration": "2022-Present",
                "description": f"Working on {', '.join(skills)} and productionizing ML systems."
            }
        ]

        candidates.append(cand_data)

    return candidates


def main() -> int:
    jd_path = ROOT / "sample_data" / "job_description.txt"
    if not jd_path.exists():
        raise FileNotFoundError(f"Job description not found: {jd_path}")

    jd_text = load_job_description(str(jd_path))
    candidates = generate_synthetic_candidates(50)

    ranker = Ranker()
    start_time = time.time()
    results = ranker.rank(
        jd_text=jd_text,
        candidates=candidates,
        top_n=50,
        retrieval_limit=50,
    )
    elapsed = time.time() - start_time

    results_path = ROOT / "outputs" / "smoke_test_rankings.csv"
    results_path.parent.mkdir(exist_ok=True, parents=True)
    results.to_csv(results_path, index=False)

    print("SMOKE TEST RESULTS")
    print("------------------")
    print(f"Candidates provided: {len(candidates)}")
    print(f"Candidates ranked:   {len(results)}")
    print(f"Elapsed time:        {elapsed:.2f}s")
    print(f"Diagnostics:         {ranker.diagnostics}")
    print(f"Saved ranked CSV:    {results_path}")
    print("")

    # Validation checks
    assert len(results) > 0, "Smoke test failed: no ranked rows returned"
    assert results["candidate_id"].is_unique, "Smoke test failed: duplicate candidate_id values in output"
    assert sorted(results["rank"].tolist()) == list(range(1, len(results) + 1)), "Smoke test failed: rank values are not sequential"
    assert results["final_score"].notna().all(), "Smoke test failed: some final_score values are missing"
    assert results["final_score"].max() > 0, "Smoke test failed: top candidate final score is zero"
    if len(results) > 1:
        assert results.iloc[0]["final_score"] >= results.iloc[1]["final_score"], "Smoke test failed: top score is not highest"

    print("PASS: Basic smoke test completed successfully.")
    print("Top 10 ranked candidates:")
    print(results[["rank", "candidate_id", "final_score", "overall_recommendation"]].head(10).to_string(index=False))
    print("")

    # --- Source Data Validation Logging for the first 20 candidates ---
    print("VALIDATE SOURCE DATA: FIRST 20 CANDIDATES")
    print("-----------------------------------------")
    from src.schema_validator import normalize_candidate
    from src.utils import get_candidate_company
    
    # Map ranked by ID for lookup
    ranked_by_id = {row["candidate_id"]: row for _, row in results.iterrows()}
    
    mismatches = 0
    for c in candidates[:20]:
        cid = c["candidate_id"]
        
        # Determine raw company using key priority
        raw_comp = (
            c.get("current_company")
            or c.get("company")
            or c.get("company_name")
            or c.get("currentEmployer")
            or c.get("organization")
            or "Unknown"
        )
        
        norm_c = normalize_candidate(c, cid)
        norm_comp = get_candidate_company(norm_c)
        
        ranked_c = ranked_by_id.get(cid, {})
        ranked_comp = get_candidate_company(ranked_c)
        
        print(f"{cid}")
        print(f"Raw: {raw_comp}")
        print(f"Normalized: {norm_comp}")
        print(f"Ranked: {ranked_comp}")
        print("")
        
        if raw_comp != norm_comp or norm_comp != ranked_comp:
            mismatches += 1
            print(f"❌ MISMATCH for {cid}: Raw={raw_comp}, Normalized={norm_comp}, Ranked={ranked_comp}")
            
    assert mismatches == 0, f"Smoke test failed: {mismatches} company mapping mismatches detected!"
    
    # --- Add validate_company_mapping() diagnostic test ---
    def validate_company_mapping(raw_list, ranked_df):
        total_raw = len(raw_list)
        raw_with_company = 0
        raw_missing_company = 0
        
        for c in raw_list:
            comp = get_candidate_company(c)
            if comp != "Unknown":
                raw_with_company += 1
            else:
                raw_missing_company += 1
                
        ranked_list = ranked_df.to_dict(orient="records")
        total_ranked = len(ranked_list)
        ranked_with_company = 0
        ranked_missing_company = 0
        
        for c in ranked_list:
            comp = get_candidate_company(c)
            if comp != "Unknown":
                ranked_with_company += 1
            else:
                ranked_missing_company += 1
                
        preserved_count = 0
        # Map raw by ID
        raw_company_map = {rc["candidate_id"]: get_candidate_company(rc) for rc in raw_list}
        for rc in ranked_list:
            cid = rc["candidate_id"]
            raw_c_company = raw_company_map.get(cid, "Unknown")
            ranked_c_company = get_candidate_company(rc)
            if raw_c_company != "Unknown" and ranked_c_company == raw_c_company:
                preserved_count += 1
                
        preservation_rate = (preserved_count / raw_with_company) if raw_with_company > 0 else 1.0
        
        print("DIAGNOSTIC TEST: validate_company_mapping()")
        print("------------------------------------------")
        print(f"Total dataset candidates:           {total_raw}")
        print(f"Candidates with company field:      {raw_with_company}")
        print(f"Candidates missing company field:   {raw_missing_company}")
        print(f"Ranked candidates with company:     {ranked_with_company}")
        print(f"Ranked candidates missing company:  {ranked_missing_company}")
        print(f"Preservation rate:                  {preservation_rate * 100:.2f}%")
        print("")
        
        return preservation_rate
        
    preservation = validate_company_mapping(candidates, results)
    assert preservation >= 0.95, f"Preservation rate {preservation * 100:.2f}% is below 95% threshold!"
    print("PASS: company field preservation validation passed successfully!")
    
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
