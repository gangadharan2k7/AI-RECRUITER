# UI Dataflow Audit

## Issue

The candidate explorer and filtering UI were using `filtered_list` derived from `get_candidate_source_list()`, which returned raw `lightweight_index` or `candidates` before ranked results were taken into account.

This caused the UI to display unranked/raw candidate data even after `Ranker.rank()` completed and populated `st.session_state.ranked_candidates`.

## Fixes Applied

1. `app.py` — `get_candidate_source_list()`
   - Now returns `st.session_state.ranked_candidates` first when available.
   - Falls back to `st.session_state.analysis_results` next.
   - Uses raw source only when no ranked/analysis results exist.

2. `app.py` — `run_analysis()`
   - Ensures `status.result` sets both `st.session_state.ranked_candidates` and `st.session_state.analysis_results`.
   - Adds logging of top-5 ranked preview records after analysis completes.

3. `app.py` — `prepare_candidate_lists()` / filter conversion path
   - Logs selected source list name and length before filtering.
   - Preserves ranking metadata for filtered results whenever ranked or analysis-based source lists are used.

## Result

- Candidate Explorer should now show ranked candidate records when ranking is active.
- UI filtering will preserve `rank`, `final_score`, and related metadata for candidates selected from ranked or analysis result sources.
- Additional logging has been added to trace source selection and top ranked records.
