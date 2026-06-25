# Performance Bottleneck Report

## Summary

This remediation focuses on restoring the AI Recruiter workflow without adding UI features, while fixing the critical performance bottleneck caused by embedding the full candidate dataset.

## Root Cause

- The ranking pipeline previously generated embeddings for far too many candidates, causing analysis to stall around 45% for large datasets.
- Full-dataset embedding combined with on-demand reasoning and large Streamlit session state usage amplified the bottleneck.

## Fixes Applied

1. Two-stage retrieval enforced in `src/ranker.py`:
   - Fast metadata retrieval now reduces the working set to the top 500 candidates before embedding.
   - This keeps semantic embedding and FAISS retrieval bounded in cost.

2. Candidate embedding cache keys now use stable candidate IDs:
   - `src/ranker.py` now passes explicit `keys` to `SemanticEngine.encode()` so cached embeddings are associated with specific candidates instead of full text content.
   - This avoids duplicate embedding work for the same candidate across reruns.

3. Large dataset and analysis safety:
   - Embedding generation is limited to the retrieval pool only.
   - JD embedding is generated once and reused across batches.
   - Candidate scoring operates in batch chunks with capped top results.

4. Reasoning generation is constrained to the top-ranked subset only:
   - Deep reasoning is not computed for the full candidate set, preserving the ranking speed.

## Metrics to Validate

- `dataset_size`: total candidates loaded
- `candidates_processed`: candidates after lightweight prefilter
- `retrieved`: number of candidates after top-k retrieval
- `analysis_time`: time spent scoring embeddings and hybrid scoring
- `reasoning_time`: time spent on top-candidate reasoning
- `total_time`: end-to-end ranking latency

## Notes

- `src/semantic_engine.py` already supports cache key injection via the `keys` parameter.
- `src/ranker.py` now uses `candidate_id` as the cache key basis for both retrieval-stage and scoring-stage embeddings.
- This report is intentionally concise so the recovery remains focused on performance stabilization.
