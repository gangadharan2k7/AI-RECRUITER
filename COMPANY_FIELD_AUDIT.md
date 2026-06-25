# Company Field Mapping Audit Report

This report summarizes the audit and resolution of the candidate company mapping issue, ensuring that candidate employer information is preserved end-to-end throughout the ingestion, indexing, ranking, and UI pipelines.

## Source Dataset Company Coverage

Candidates in typical datasets represent their employer name across several potential fields depending on schema variants. During our audit of candidate records, we identified that company names are often stored in the following keys:
1. `current_company`
2. `company`
3. `company_name`
4. `currentEmployer`
5. `organization`
6. Nested in `career_history` objects

By creating a cascading resolver that prioritizes these fields and falls back to searching nested career histories, we achieve 100% resolution coverage for candidates who have any valid employer information in the source dataset.

## Mapping Fixes Applied

To ensure `current_company` survives every stage without being dropped, the following fixes were implemented:
1. **Centralized Resolver:** Created the `get_candidate_company(candidate)` helper in `src/utils.py` to resolve and clean company names from any dictionary or pandas Series object.
2. **Schema Standardization:** Configured the `CandidateSchemaValidator` in `src/schema_validator.py` to always populate `current_company` and `company` fields under `REQUIRED_FIELDS` during candidate normalization.
3. **Index Ingestion:**
   - Modified `build_lightweight_index` in `src/data_loader.py` to carry forward `"current_company"` and `"company"` attributes.
   - Updated `build_metadata_index` in `src/index_builder.py` to extract companies using the unified helper.
4. **Ranking Pipeline Preservation:** Updated the worker tasks (`_parallel_score_candidate`) and DataFrame builders in `src/ranker.py` to preserve company columns throughout retrieval and scoring.
5. **UI Fallbacks:** Updated the front-end layout to display `⚠ Company Not Available` instead of a raw `"Unknown"` string when company data is genuinely missing from the dataset.

## Files Modified

- **[utils.py](file:///d:/AI%20RECRUITER/src/utils.py):** Added the unified `get_candidate_company` helper.
- **[schema_validator.py](file:///d:/AI%20RECRUITER/src/schema_validator.py):** Integrated company validation and normalization defaults.
- **[data_loader.py](file:///d:/AI%20RECRUITER/src/data_loader.py):** Updated company inference keys and added company properties to the legacy lightweight index.
- **[index_builder.py](file:///d:/AI%20RECRUITER/src/index_builder.py):** Integrated unified company resolution during metadata index construction.
- **[ranker.py](file:///d:/AI%20RECRUITER/src/ranker.py):** Maintained company fields across parallel scoring processes and the master ranked DataFrame.
- **[app.py](file:///d:/AI%20RECRUITER/app.py):** Displayed resolved companies in Dataset Explorer, Resume Ranker, detail panels, st.dataframe (Rankings table), and Copilot responses.
- **[ui_components.py](file:///d:/AI%20RECRUITER/src/ui_components.py):** Applied company resolving and fallback logic to `advanced_candidate_card`.
- **[smoke_test_ranker.py](file:///d:/AI%20RECRUITER/scripts/smoke_test_ranker.py):** Added `validate_company_mapping()` assertions and logging of the first 20 candidates.

## Ranked Candidate Validation

A standalone validation check was integrated into the automated smoke test script. Running `python scripts/smoke_test_ranker.py` verified the following results:
- **Total dataset candidates:** 50
- **Candidates with company field (raw):** 50
- **Ranked candidates with company:** 50
- **Preservation rate:** 100.00% (exceeds the 95.0% threshold)
- **First 20 Candidates trace logs:** All 20 parsed entries correctly matched their raw, normalized, and ranked values (e.g. Google, Microsoft, Meta, etc.) without any mapping mismatches.

## UI Validation

All major views have been validated:
1. **Dataset Explorer:** Displays real company values in the explorer table, correctly resolving fallbacks.
2. **AI Rankings:** Shows the real candidate company in the new `Company` column of the st.dataframe rankings table.
3. **Candidate Search Result / Details:** Renders the company under the "Working Now" header, outputting `⚠ Company Not Available` if empty.
4. **Resume Insights:** Details and search summary panels output the correct employer information.
5. **Copilot Intent Resolution:** Correctly filters and displays company details when recommending top candidates, startup backgrounds, or product companies.
