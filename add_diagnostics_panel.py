#!/usr/bin/env python
"""
Script to add dataset diagnostics panel to app.py
"""
import re

def add_diagnostics_panel():
    with open('app.py', 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Find the ingestion summary section and add diagnostics panel after it
    pattern = r'(st\.success\(f"✅ Loaded \{stats\[.total_candidates.\]:,\} Candidates\."\))'
    replacement = r'\1\n                    \n                    # Dataset Diagnostics Panel\n                    st.markdown("---")\n                    st.markdown("### 🔍 Dataset Diagnostics")\n                    \n                    col_diag1, col_diag2 = st.columns(2)\n                    with col_diag1:\n                        st.markdown("#### 📊 Format Detection")\n                        st.metric("Detected Format", format_detected)\n                        st.metric("Estimated Records", f"{est_record_count:,}")\n                        st.metric("File Size", f"{len(cand_bytes) / (1024*1024):.2f} MB")\n                    \n                    with col_diag2:\n                        st.markdown("#### ✅ Validation Results")\n                        st.metric("Valid Candidates", f"{diagnostics.get(\"valid_candidates\", 0):,}")\n                        st.metric("Invalid Candidates", f"{diagnostics.get(\"invalid_candidates\", 0):,}")\n                        st.metric("Parsing Errors", len(diagnostics.get("parsing_errors", [])))\n                    \n                    # Show first 5 parsed candidates\n                    st.markdown("#### 📋 First 5 Parsed Candidates")\n                    for i, c in enumerate(lightweight_index[:5]):\n                        with st.expander(f"Candidate {i+1}: {c[\"candidate_id\"]}"):\n                            st.json(c)\n                    \n                    # Show parsing errors if any\n                    if diagnostics.get("parsing_errors"):\n                        st.markdown("#### ⚠️ Parsing Errors")\n                        for err in diagnostics["parsing_errors"][:10]:\n                            st.warning(err)'
    
    content = re.sub(pattern, replacement, content)
    
    with open('app.py', 'w', encoding='utf-8') as f:
        f.write(content)
    
    print("Dataset diagnostics panel added to app.py successfully")

if __name__ == "__main__":
    add_diagnostics_panel()
