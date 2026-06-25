from pathlib import Path
p = Path("app.py")
t = p.read_text(encoding="utf-8")
t = t.replace('\ufffd', '📊')
p.write_text(t, encoding="utf-8")
print("Fixed")
