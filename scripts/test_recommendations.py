import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.data_loader import load_job_description, load_candidates
from src.ranker import Ranker

jd = load_job_description("sample_data/job_description.txt")
candidates = load_candidates("sample_data/candidates.jsonl")
results = Ranker().rank(jd, candidates)
for _, r in results.iterrows():
    print(f"#{r['rank']} {r['candidate_id']} ({r['final_score']:.1f})")
    print(f"   {r['overall_recommendation']}")
    print()
