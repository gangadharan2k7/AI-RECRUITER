# Smoke Test Results

## Summary
- Test executed: `scripts/smoke_test_ranker.py`
- Dataset: 1 job description (`sample_data/job_description.txt`) and 50 synthetic candidates.
- Purpose: standalone non-Streamlit ranking pipeline validation for retrieval, scoring, ranking, and reasoning.
- Outcome: PASS

## Execution
- Command: `python scripts/smoke_test_ranker.py`
- Total elapsed time: 17.76 seconds
- Ranked candidates: 50
- Ranked CSV output: `outputs/smoke_test_rankings.csv`

## Diagnostics
- `dataset_size`: 50
- `candidates_processed`: 50
- `filtered_candidates`: 0
- `device`: CPU
- `faiss_status`: Active (In-Memory ANN)
- `cache_status`: Memory-Only (Session Local)
- `loading_time`: 0.03s
- `retrieval_time`: 0.31s
- `analysis_time`: 3.30s
- `reasoning_time`: 0.16s
- `total_time`: 17.31s
- `memory_usage`: 737.8 MB

## Validation Checks
- Output row count is non-zero: 50 rows.
- Candidate IDs are unique.
- Rank values are sequential from 1 to 50.
- `final_score` values are present for all rows.
- Top candidate has a positive score (>0).
- Top score is greater than or equal to the second-best score.

## Top 10 Ranked Candidates
| Rank | Candidate ID | Final Score | Recommendation |
| --- | --- | --- | --- |
| 1 | SMOKE-009 | 59.62 | Selected — Senior ML Engineer with 11.0 years of experience. Demonstrates meaningful alignment with the role requirements and possesses strong engineering fundamentals. Recruiter review is recommended to further evaluate retrieval systems and ranking systems. Recommendation should be validated through recruiter review. |
| 2 | SMOKE-049 | 57.92 | Selected — Senior ML Engineer with 3.0 years of experience. Demonstrates meaningful alignment with the role requirements and possesses strong engineering fundamentals. Recruiter review is recommended to further evaluate retrieval systems and ranking systems. Recommendation should be validated through recruiter review. |
| 3 | SMOKE-034 | 54.55 | Selected — Machine Learning Engineer with 12.0 years of experience. Demonstrates meaningful alignment with the role requirements and possesses strong engineering fundamentals. Recruiter review is recommended to further evaluate retrieval systems, ranking systems, and active open-source contributions. Recommendation should be validated through recruiter review. |
| 4 | SMOKE-029 | 54.40 | Selected — Backend Engineer with 7.0 years of experience. Demonstrates meaningful alignment with the role requirements and possesses strong engineering fundamentals. Recruiter review is recommended to further evaluate retrieval systems, ranking systems, and active open-source contributions. Moderate confidence recommendation. |
| 5 | SMOKE-007 | 53.96 | Selected — Search Engineer with 9.0 years of experience. Demonstrates meaningful alignment with the role requirements and possesses strong engineering fundamentals. Recruiter review is recommended to further evaluate ranking systems and Python programming. Moderate confidence recommendation. |
| 6 | SMOKE-039 | 53.86 | Selected — Search Engineer with 5.0 years of experience. Demonstrates meaningful alignment with the role requirements and possesses strong engineering fundamentals. Recruiter review is recommended to further evaluate retrieval systems and ranking systems. Moderate confidence recommendation. |
| 7 | SMOKE-017 | 52.61 | Selected — Senior ML Engineer with 7.0 years of experience. Demonstrates meaningful alignment with the role requirements and possesses strong engineering fundamentals. Recruiter review is recommended to further evaluate Python programming and active open-source contributions. Recommendation should be validated through recruiter review. |
| 8 | SMOKE-015 | 52.33 | Selected — Search Engineer with 5.0 years of experience. Demonstrates meaningful alignment with the role requirements and possesses strong engineering fundamentals. Recruiter review is recommended to further evaluate ranking systems, kubernetes, and docker. Moderate confidence recommendation. |
| 9 | SMOKE-031 | 52.20 | Selected — Search Engineer with 9.0 years of experience. Demonstrates meaningful alignment with the role requirements and possesses strong engineering fundamentals. Recruiter review is recommended to further evaluate ranking systems, vector databases, and Python programming. Moderate confidence recommendation. |
| 10 | SMOKE-047 | 51.95 | Selected — Search Engineer with 13.0 years of experience. Demonstrates meaningful alignment with the role requirements and possesses strong engineering fundamentals. Recruiter review is recommended to further evaluate ranking systems, Python programming, and active open-source contributions. Recommendation should be validated through recruiter review. |

## Notes
- The smoke test confirms the pipeline returns a ranked DataFrame with valid `final_score` values and stable ranks.
- This test bypasses Streamlit and exercises the production ranking flow in `src/ranker.py`.
- The model load step is the largest time contributor on the first run.
