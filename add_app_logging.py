#!/usr/bin/env python
"""
Script to add comprehensive logging to app.py for candidate loading audit
"""
import re

def add_logging_to_app():
    with open('app.py', 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Add logging after candidate file upload
    pattern1 = r'(cand_file = st\.file_uploader\("Upload Candidates \(\.jsonl or \.json\)", type=\["jsonl", "json"\]\)\s+if cand_file is not None:\s+try:\s+cand_bytes = cand_file\.read\(\)\s+jsonl_bytes, format_detected, est_record_count = detect_and_normalize_to_jsonl_bytes\(cand_bytes\))'
    replacement1 = r'\1\n                    logger.info(f"UPLOAD: File uploaded, bytes length: {len(cand_bytes)}, format_detected: {format_detected}, est_record_count: {est_record_count}")'
    content = re.sub(pattern1, replacement1, content)
    
    # Add logging after lightweight_index is built
    pattern2 = r'(lightweight_index = build_lightweight_index\(jsonl_bytes, out_diagnostics=diagnostics\)\s+save_cache\(f"lightweight_index_\{dataset_hash\}", lightweight_index\)\s+save_cache\(f"diagnostics_\{dataset_hash\}", diagnostics\))'
    replacement2 = r'\1\n                    logger.info(f"UPLOAD: lightweight_index built, length: {len(lightweight_index)}, diagnostics: {diagnostics}")'
    content = re.sub(pattern2, replacement2, content)
    
    # Add logging after session state is set
    pattern3 = r'(st\.session_state\.candidates_count = stats\[.total_candidates.\]\s+st\.session_state\.enterprise_mode_enabled = \(stats\[.total_candidates.\] > 50000\))'
    replacement3 = r'\1\n                    logger.info(f"UPLOAD: Session state set - candidates_count: {st.session_state.candidates_count}, enterprise_mode: {st.session_state.enterprise_mode_enabled}")'
    content = re.sub(pattern3, replacement3, content)
    
    # Add logging after stats are computed
    pattern4 = r'(stats = get_lightweight_dataset_stats\(lightweight_index\)\s+st\.session_state\.dataset_stats = stats)'
    replacement4 = r'\1\n                    logger.info(f"UPLOAD: Stats computed - total_candidates: {stats[\"total_candidates\"]}, with_skills: {stats.get(\"with_skills\", 0)}")'
    content = re.sub(pattern4, replacement4, content)
    
    with open('app.py', 'w', encoding='utf-8') as f:
        f.write(content)
    
    print("Logging added to app.py successfully")

if __name__ == "__main__":
    add_logging_to_app()
