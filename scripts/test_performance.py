import sys
import time
import json
from pathlib import Path
import re

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.data_loader import build_lightweight_index, get_lightweight_dataset_stats
from src.ranker import Ranker
from src.text_builder import build_job_intelligence


def generate_synthetic_jsonl(file_path: Path, count: int):
    """Generate count synthetic candidates and write them to file_path in JSONL format."""
    file_path.parent.mkdir(exist_ok=True, parents=True)
    roles = [
        "Software Engineer", "Senior ML Engineer", "Product Manager", "Data Scientist", 
        "Backend Developer", "Frontend Architect", "Civil Engineer", "Accountant"
    ]
    skills_pool = [
        ["python", "machine learning", "faiss", "pytorch"],
        ["java", "spring boot", "microservices", "kubernetes"],
        ["javascript", "react", "node.js", "typescript"],
        ["project management", "agile", "scrum", "product roadmap"],
        ["autocad", "site planning", "structural analysis", "civil engineering"],
        ["financial analysis", "audit", "tax preparation", "quickbooks"]
    ]
    
    with open(file_path, "w", encoding="utf-8") as f:
        for i in range(count):
            role = roles[i % len(roles)]
            skills = skills_pool[i % len(skills_pool)]
            record = {
                "candidate_id": f"cand_{i}",
                "profile_headline": f"{role} with {i % 15 + 1} years of experience",
                "summary": f"Passionate professional with experience in {', '.join(skills)}.",
                "current_role": role,
                "years_of_experience": i % 15 + 1,
                "skills": skills,
                "redrob_signals": {
                    "open_to_work_flag": (i % 3 == 0),
                    "notice_period_days": 15 if i % 4 == 0 else 30
                }
            }
            f.write(json.dumps(record) + "\n")


def run_benchmark():
    jd_text = """
    We are looking for a Senior Machine Learning Engineer with 5+ years of experience.
    Key skills: Python, Machine Learning, FAISS, PyTorch.
    Location: Remote / Hybrid.
    """
    
    # Warm up semantic engine to prevent model loading overhead from skewing the first run
    print("Warming up Semantic Engine...")
    from src.semantic_engine import SemanticEngine
    SemanticEngine().encode(["warmup"])
    
    temp_dir = Path("cache/benchmark")
    temp_dir.mkdir(exist_ok=True, parents=True)
    
    sizes = [1000, 10000, 50000]
    
    print("==================================================")
    print("ENTERPRISE PERFORMANCE BENCHMARK RUN")
    print("==================================================")
    
    for size in sizes:
        print(f"\n--- Benchmarking size: {size:,} Candidates ---")
        file_path = temp_dir / f"candidates_{size}.jsonl"
        
        # 1. Generation
        t0 = time.time()
        generate_synthetic_jsonl(file_path, size)
        t_gen = time.time() - t0
        print(f"Generated synthetic file in {t_gen:.2f}s")
        
        # 2. Ingestion & lightweight indexing (Phase 1 & 2)
        t0 = time.time()
        lightweight_index = build_lightweight_index(file_path)
        t_ingest = time.time() - t0
        print(f"Ingested and indexed: {t_ingest:.3f}s (Target: < {size/50000:.1f}s)")
        
        # 3. Stats calculation
        t0 = time.time()
        stats = get_lightweight_dataset_stats(lightweight_index)
        t_stats = time.time() - t0
        print(f"Computed stats: {t_stats:.3f}s")
        
        # 4. Search and Ranking (Retrieval-First Pipeline - Phases 3-5)
        ranker = Ranker()
        t0 = time.time()
        results = ranker.rank(
            jd_text=jd_text,
            candidates=lightweight_index,
            candidates_file_path=file_path,
            retrieval_limit=100,
            fast_mode=(size >= 50000)
        )
        t_rank = time.time() - t0
        
        print(f"Filtering & Vector Retrieval Time: {ranker.diagnostics['retrieval_time']}")
        print(f"Deep Scoring & AI Analysis Time: {ranker.diagnostics['analysis_time']}")
        print(f"Total Rank pipeline execution: {t_rank:.2f}s")
        
        # Validate target compliance
        if size == 1000:
            target = 3.0
        elif size == 10000:
            target = 8.0
        else: # 50000
            target = 15.0
            
        status = "PASSED" if t_rank < target else "FAILED"
        print(f"Compliance check for {size} candidates (Target: < {target}s): {status} ({t_rank:.2f}s)")
        
        # Clean up files
        try:
            file_path.unlink()
        except Exception:
            pass
            
    # Clean up directory
    try:
        temp_dir.rmdir()
    except Exception:
        pass


if __name__ == "__main__":
    run_benchmark()
