# -*- coding: utf-8 -*-
"""将 RC8 对话框增补合并进 CSV；与原始资源逐项交叉校验。"""
from __future__ import annotations
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent / "src" / "keil-uvision-cn-main"
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(HERE))
import extract_resources as er
import text_validators as tv
from rc4_dialogs import DIALOGS

CSV = REPO / "translations" / "keil_translation.csv"
with CSV.open("r", encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f)
    fields = reader.fieldnames
    rows = list(reader)
existing = {}
for i, r in enumerate(rows):
    if r["ResourceType"] == "DIALOG":
        existing[(int(r["ResourceID"]), int(r["LANGID"]), r["ItemRef"])] = i

data = (REPO / "backup" / "UV4_5.43.1.0_ORIGINAL.exe").read_bytes()
pe = er.PEFile(data)
index = {(x["type_name"], x["name"], x["lang"]): (x["file_offset"], x["size"])
         for x in er.flatten_resources(pe)}

def orig_text(c):
    return c["window_class"].get("display"), c["title"].get("value")

errors = []
added = updated = 0
for rid, mapping in sorted(DIALOGS.items()):
    off, size = index[("RT_DIALOG", rid, 1033)]
    ast = er.parse_dialog_ast(data[off:off + size])
    for ref, zh in mapping.items():
        if ref == "title":
            if ast["title"]["kind"] != "string":
                errors.append((rid, ref, "title not string")); continue
            orig = ast["title"]["value"]
            cid = ""
            cls = ""
        else:
            idx = int(ref.split(":", 1)[1])
            c = ast["controls"][idx]
            cls, orig = orig_text(c)
            if c["title"]["kind"] != "string" or cls not in ("BUTTON", "STATIC") or not orig:
                errors.append((rid, ref, "not translatable", cls, orig)); continue
            cid = str(c["id"])
        problems = tv.check_entry(orig, zh, "RC8 对话框汉化")
        if problems:
            errors.append((rid, ref, orig, zh, problems)); continue
        key = (rid, 1033, ref)
        row = {
            "ResourceType": "DIALOG", "ResourceID": str(rid), "ItemRef": ref,
            "CtlID": cid, "CtlClass": cls, "LANGID": "1033",
            "Original": orig, "Chinese": zh, "Status": "DONE",
            "Notes": "RC8 对话框与属性页补全",
        }
        if key in existing:
            old = rows[existing[key]]
            if old["Original"] != orig or old["CtlID"] != cid or old["CtlClass"] != cls:
                errors.append((rid, ref, "existing row metadata mismatch", old["Original"], orig)); continue
            rows[existing[key]] = row; updated += 1
        else:
            rows.append(row); existing[key] = len(rows) - 1; added += 1
if errors:
    print("VALIDATION FAILED", len(errors))
    for e in errors: print(e)
    raise SystemExit(1)
with CSV.open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader(); w.writerows(rows)
print(f"dialog edits requested={sum(len(x) for x in DIALOGS.values())} added={added} updated={updated} total rows={len(rows)}")
