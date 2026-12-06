# checks that governance files exist and have required columns / sections

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTER = ROOT / "governance" / "risk-register.csv"
POLICY = ROOT / "governance" / "ai-governance-policy.md"

REQUIRED_COLUMNS = {"Risk ID", "Risk Description", "Likelihood", "Impact",
                    "Risk Level", "Mitigation Strategy", "Responsible Owner"}
LEVELS = {"Low", "Medium", "High"}
REQUIRED_SECTIONS = ["Purpose and Scope", "Data Protection", "Human Oversight",
                     "Transparency", "Audit Logging", "Incident Reporting"]

errors = []

if not REGISTER.is_file():
    errors.append(f"missing {REGISTER.relative_to(ROOT)}")
else:
    rows = list(csv.DictReader(REGISTER.open(encoding="utf-8")))
    missing = REQUIRED_COLUMNS - set(rows[0].keys() if rows else [])
    if missing:
        errors.append(f"risk register lacks columns: {sorted(missing)}")
    if len(rows) < 5:
        errors.append(f"risk register has {len(rows)} risks, need >= 5")
    for r in rows:
        for col in ("Likelihood", "Impact", "Risk Level"):
            if r.get(col) not in LEVELS:
                errors.append(f"{r.get('Risk ID')}: {col}={r.get(col)!r} not in {sorted(LEVELS)}")

if not POLICY.is_file():
    errors.append(f"missing {POLICY.relative_to(ROOT)}")
else:
    text = POLICY.read_text(encoding="utf-8")
    for s in REQUIRED_SECTIONS:
        if s not in text:
            errors.append(f"policy lacks section '{s}'")

if errors:
    print("Governance artifact check FAILED:")
    for e in errors:
        print("  -", e)
    sys.exit(1)
print("Governance artifacts OK")
