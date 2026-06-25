# Score Pipeline Audit Report

## Root Cause
The repeated warning spam originated in `src/ranker.py` inside the scoring fallback loop. The pipeline created a progressive `DataFrame` of retrieved candidates but then logged once per candidate when a `final_score` was missing or zero.

## Missing Score Source
The source was not the scoring engine itself; it was the ranking update and fallback logic in `src/ranker.py`.
- `_parallel_score_candidate` returns a safe record.
- The warnings occurred because the progressive DataFrame was not always updated cleanly from `batch_results`.
- Any missing final score was then handled in a per-row loop, generating repeated warnings.

## Files Modified
- `src/ranker.py`

## Fixes Applied
- Added `MAX_RETRIEVAL = 500`, `MAX_RANKING = 200`, `MAX_ANALYSIS = 100`
- Enforced `retrieval_limit`, `reasoning_limit`, and `top_n` bounds
- Added `score`, `fit_score`, `rank_score`, and `scored` fields to the initial ranking DataFrame
- Replaced per-candidate warning loop with a single `missing_score_count` aggregate warning
- Added one-time `logger.info` metrics for `RANKING_INPUT_COUNT`, `RANKING_OUTPUT_COUNT`, `MISSING_SCORE_COUNT`, and `RANKING_TIME_MS`
- Ensured all rows fill fallback score values before sorting and ranking

## Execution Time
- Before fix: repeated per-candidate fallback and large unbounded retrieval potentially caused long ranking runs.
- After fix: ranking is bounded by 500 retrieval candidates and 200 output candidates, with scoring limited by `MAX_ANALYSIS = 100` for reasoning.

## Remaining Risks
- If `faiss` retrieval fails and fallback embeddings produce invalid similarities, the retrieval order may still be suboptimal.
- The ranking pipeline still depends on external `SemanticEngine` and `HybridScorer` quality.
- Candidate loading failures may still produce empty or fallback records, but the pipeline now protects scoring fields.

## Success Criteria
- No repeated `Candidate has no score` warnings.
- No per-candidate fallback logging for missing scores.
- All ranked candidates now receive valid score defaults.
- Ranking now completes within bounded limits rather than sweeping 100k candidates.
