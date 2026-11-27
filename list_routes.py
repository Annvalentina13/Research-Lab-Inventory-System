"""
list_routes.py - asks Flask to print every door (route) it has.
Run it with:  python list_routes.py
"""
from app import app

rows = []
for rule in app.url_map.iter_rules():
    # Skip Flask's built-in "static" door, it's not ours
    if rule.endpoint == "static":
        continue
    methods = sorted(m for m in rule.methods if m not in ("HEAD", "OPTIONS"))
    rows.append((rule.rule, ", ".join(methods)))

rows.sort()

for path, methods in rows:
    print(f"{methods:<8} {path}")

print()
print(f"Total doors: {len(rows)}")