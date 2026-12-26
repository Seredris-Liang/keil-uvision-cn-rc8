# -*- coding: utf-8 -*-
"""把 RC4 字符串增补合并进 CSV，并用资源原版逐项校验。"""
from __future__ import annotations
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent / "src" / "keil-uvision-cn-main"
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(HERE))
import text_validators as tv
from rc4_strings_core import STRINGS as CORE
from rc4_strings_tooltips import STRINGS as TIPS
from rc4_strings_more import STRINGS as MORE

translations = {**CORE, **TIPS, **MORE}
if len(CORE) + len(TIPS) + len(MORE) != len(translations):
    raise SystemExit("duplicate IDs across translation maps")
inventory = json.loads((HERE / "english_strings_1033.json").read_text(encoding="utf-8"))
by_id = {x["id"]: x for x in inventory}

CSV = REPO / "translations" / "keil_translation.csv"
with CSV.open("r", encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f)
    fields = reader.fieldnames
    rows = list(reader)
existing = {}
for i, r in enumerate(rows):
    if r["ResourceType"] == "STRING":
        existing[(int(r["ResourceID"]), int(r["ItemRef"]))] = i

errors = []
added = updated = 0
for sid in sorted(translations):
    zh = translations[sid]
    src = by_id.get(sid)
    if src is None:
        errors.append((sid, "unknown id", zh))
        continue
    problems = tv.check_entry(src["text"], zh, "RC4 增补汉化")
    if problems:
        errors.append((sid, src["text"], zh, problems))
        continue
    key = (src["block"], sid)
    row = {
        "ResourceType": "STRING", "ResourceID": str(src["block"]), "ItemRef": str(sid),
        "CtlID": "", "CtlClass": "", "LANGID": "1033",
        "Original": src["text"], "Chinese": zh, "Status": "DONE",
        "Notes": "RC4 增补汉化",
    }
    if key in existing:
        old = rows[existing[key]]
        if old["Original"] != src["text"]:
            errors.append((sid, "existing Original mismatch", old["Original"], src["text"]))
            continue
        rows[existing[key]] = row
        updated += 1
    else:
        rows.append(row)
        existing[key] = len(rows) - 1
        added += 1

if errors:
    print("VALIDATION FAILED:", len(errors))
    for e in errors[:40]:
        print(e)
    raise SystemExit(1)

with CSV.open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    w.writerows(rows)
print(f"requested={len(translations)} strings added={added} updated={updated} total rows={len(rows)}")
