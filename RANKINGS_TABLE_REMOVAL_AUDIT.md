# Rankings Table Removal Audit

This audit document details the components, functions, dead code, and UI elements removed to clean up the AI Recruiter interface by eliminating the redundant rankings table.

## Components Removed

- **Heading:** Removed the `### 📊 All Candidate Rankings` heading from the candidate search detail card block.
- **Dataframe Table:** Removed the secondary `st.dataframe()` call rendering the rankings list with columns: `rank`, `candidate_id`, `location`, `years_of_experience`, `semantic_score`, `final_score`, `confidence_score`, `overall_recommendation`, and `reasoning`.

---

## Dead Code Cleaned Up

- Removed local dataframe display configuration variable `display_columns` that was defined exclusively for mapping the table columns.
- Cleaned up numeric type casting and rounding routines (`pd.to_numeric()`) that preprocessed the score values for the table view.

---

## UI Sections Affected

- **Candidate Search Section:** The detailed profile view for searched candidates no longer contains a duplicate rankings grid underneath the insights expander. The detail view is now compact, clean, and focused solely on the selected candidate's profile metrics, strengths, weaknesses, and skill gaps.

---

## Pipeline Integrity Confirmation

- The backend ranking pipeline implemented in `src/ranker.py` and `app.py` remains completely unchanged.
- The primary rankings grid (`### 🏆 Candidate Rankings`) immediately following the run analysis button is preserved, along with the CSV export capability, search features, filters, and shortlisting functions.
