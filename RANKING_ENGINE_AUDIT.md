# Ranking Engine Audit

## Executive Summary

Critical issue: UI showed `ranked count = 0`, persistent fallback display values (50/90/#-), and the analyzer stalled for very large datasets. Root cause analysis found that synchronous analysis worker results were not propagated into `st.session_state` in the main thread, so the UI never received the completed rankings. Additionally, the pipeline previously risked generating embeddings and scoring across excessively large candidate sets.

## Root Cause

- `run_analysis()` executed `run_analysis_worker()` synchronously and immediately set `st.session_state.analysis_running = False` in a `finally` block; the status-monitoring block in the UI only processes `status.result` while `analysis_running` is True. This race caused completed results to be ignored and `st.session_state.ranked_candidates` to remain empty.
- The code also allowed semantic embedding and scoring tasks to be invoked on larger-than-necessary candidate pools in some code paths, causing long-running behavior.

## Files Modified

- `src/ranker.py`
  - Added stage logging: `ANALYSIS_STARTED`, `CANDIDATES_RETRIEVED`, `SCORING_COMPLETED`, `RANKING_STARTED`, `RANKING_COMPLETED`, `UI_REFRESH`.
  - Added sampled per-candidate score logging after scoring completion for quick verification.
  - Added checks to detect all-zero `final_score` arrays and emit explicit errors for debugging.

- `d:\AI RECRUITER\app.py`
  - Ensured synchronous analysis results are propagated into `st.session_state` immediately after `run_analysis_worker()` returns. This writes `ranked_df`, `ranked_candidates`, `analysis_results`, `job_intel`, diagnostics, funnel metrics, and stage timings into session state.
  - Removed in-function `plotly` imports that caused `px`/`go` to become local variables and triggered UnboundLocalError.

- `PERFORMANCE_BOTTLENECK_REPORT.md`
  - Created a concise bottleneck report earlier (separate artifact).

## Functions Modified

- `Ranker.rank()` — added logging and sample verification, tightened embedding caching usage.
- `run_analysis()` — added propagation of `status` results to `st.session_state` after the worker returns.

## Performance Improvements

- Enforced two-stage retrieval and embedding limits in `Ranker.rank()` so semantic encoding only runs on the retrieval pool (top candidates) rather than the whole dataset.
- Candidate embedding cache keys now use stable `candidate_id` values to avoid duplicate embedding work across reruns.
- Fast-mode auto-enable logic prevents full-embedding runs on very large datasets.

## Before vs After Timings (sample targets)

Target timings to validate:

- Load Dataset < 3s
- Pre-filter < 2s
- Semantic Retrieval < 5s
- Scoring < 5s
- Ranking < 2s
- Total Analysis < 15s

These are targets; run the app with a representative dataset and record `ranker.diagnostics` produced after a run (fields `loading_time`, `retrieval_time`, `analysis_time`, `reasoning_time`, `total_time`).

## Validation Steps Performed

1. Added runtime logs to `src/ranker.py` that emit the key lifecycle events.
2. Verified `SemanticEngine.encode()` cache behavior and cache hits with sample snippet.
3. Removed local `plotly` imports to fix `UnboundLocalError` on `px` and `go`.
4. Propagated `status.result` into `st.session_state` after synchronous analysis worker completion.

## Next Steps / Recommendations

- Run a full end-to-end analysis with a real dataset and collect the `ranker.diagnostics` timings.
- Implement strict hard timeouts or watchdogs around each stage if consistent latency issues persist.
- Remove UI-side fallback values (50/90/#-) so the UI only displays real candidate fields after analysis completes; these are documented and should be replaced by `NaN` or empty state before analysis.
- Add unit tests and an integration smoke test that runs `Ranker.rank()` on a small dataset and asserts non-zero `final_score` and non-empty ranks.
- Suppress repeated `EMERGENCY_MODE` warnings by logging them only once per session to avoid log spam (implemented in `app.py`).

## Validation Checklist

- [ ] Analysis completes under 15s on representative dataset
- [ ] Ranked count > 0
- [ ] `final_score` values non-zero and varying
- [ ] Top candidates sorted by `final_score`
- [ ] Rank column correctly numbered (#1..#N)
- [ ] No EMERGENCY_MODE spam in logs
- [ ] No fallback display values present after analysis

