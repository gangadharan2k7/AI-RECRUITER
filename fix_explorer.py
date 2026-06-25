#!/usr/bin/env python
from pathlib import Path

p = Path("app.py")
text = p.read_text(encoding="utf-8")

# Find bad explorer heading
idx = text.find("Dataset Explorer")
print(f"Found at index: {idx}")
print(f"Surrounding text:\n{repr(text[idx-50:idx+50])}")

# Fix all occurrences 
old_bad_heading = 'st.markdown("## \ufffd Dataset Explorer")'
new_heading = 'st.markdown("## 📊 Dataset Explorer")'

if old_bad_heading in text:
    print(f"Found bad heading, replacing...")
    text = text.replace(old_bad_heading, new_heading)
    p.write_text(text, encoding="utf-8")
    print("Fixed!")
else:
    print(f"Bad heading not found with that exact string. Trying alternate approach...")
    # Try to fix the nav_sections line
    old_nav_line = '{"id": "explorer", "icon": "\ufffd", "label": "Dataset Explorer"}'
    new_nav_line = '{"id": "explorer", "icon": "🗂️", "label": "Dataset Explorer"}'
    
    if old_nav_line in text:
        text = text.replace(old_nav_line, new_nav_line)
        p.write_text(text, encoding="utf-8")
        print(f"Fixed nav line")

