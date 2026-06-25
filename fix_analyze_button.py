#!/usr/bin/env python
"""
Script to fix Analyze Candidates button visibility and workflow state management
"""
import re

def fix_analyze_button():
    with open('app.py', 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Fix the Analyze Candidates button to always be visible and enable correctly
    # Change from single candidate analysis to batch analysis
    pattern = r'with col_bar3:\s+if st\.button\("🧠 Analyze Candidate", disabled=not both_uploaded, use_container_width=True\):'
    
    replacement = r'''with col_bar3:
        # Analyze Candidates button - always visible, enables when both files uploaded
        analyze_disabled = not both_uploaded
        if st.button("🧠 Analyze Candidates", disabled=analyze_disabled, type="secondary", use_container_width=True):'''
    
    content = re.sub(pattern, replacement, content, flags=re.DOTALL)
    
    with open('app.py', 'w', encoding='utf-8') as f:
        f.write(content)
    
    print("Analyze Candidates button fixed successfully")

if __name__ == "__main__":
    fix_analyze_button()
