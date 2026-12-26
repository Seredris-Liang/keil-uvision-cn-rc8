# -*- coding: utf-8 -*-
"""把 RC4 菜单增补合并进 CSV（可重复执行，已有路径不覆盖）。"""
from __future__ import annotations
import csv
import os
import shutil
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPO = ROOT / "src" / "keil-uvision-cn-main"
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(HERE))
import extract_resources as er
import text_validators as tv
from rc4_menu_translations import MENU

CSV = REPO / "translations" / "keil_translation.csv"
ORIG_BACKUP = HERE / "keil_translation_v1.0.csv"
if not ORIG_BACKUP.exists():
    shutil.copyfile(CSV, ORIG_BACKUP)
with ORIG_BACKUP.open("r", encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f)
    fields = reader.fieldnames
    rows = list(reader)

data = (ROOT / "src" / "keil-uvision-cn-main" / "backup" / "UV4_5.43.1.0_ORIGINAL.exe").read_bytes()
pe = er.PEFile(data)
idx = {(x["type_name"], x["name"], x["lang"]): (x["file_offset"], x["size"])
       for x in er.flatten_resources(pe)}
covered = {(r["ResourceType"], int(r["ResourceID"]), int(r["LANGID"]), r["ItemRef"])
           for r in rows if r["ResourceType"] == "MENU"}

INTERNAL_ROOTS = {
    "ShortcutList Menu", "Context", "DbWinMenu", "LaWinMenu", "SerwCtx",
    "PAContext", "MemTabMenu", "Edt", "EdvMen", "Wanum", "Popups",
    "TemplateViewMenu", "TabbedPaneViewMenu", "TabGroupMenu",
    "FunctionViewMenu", "BookViewMenu", "PeripheralWizardMenu", "SymContext",
    "Menu Item 1", "Menu Item 2", "Bullshit!", "Serial Mode",
}


def walk(items, prefix=""):
    for i, n in enumerate(items or []):
        p = (prefix + "/" if prefix else "") + str(i)
        yield p, n
        yield from walk(n.get("children"), p)


added, skipped = 0, []
for rid in sorted({k[1] for k in idx if k[0] == "RT_MENU" and k[2] == 1033}):
    off, size = idx[("RT_MENU", rid, 1033)]
    parsed = er.parse_menu_template(data[off:off + size])
    for path, node in walk(parsed["items"]):
        if node["flags"] & 0x800:
            continue
        text = node["text"]
        if text in INTERNAL_ROOTS or text not in MENU:
            continue
        key = ("MENU", rid, 1033, path)
        if key in covered:
            continue
        zh = MENU[text]
        problems = tv.check_entry(text, zh, "RC4 增补菜单汉化")
        if problems:
            skipped.append((rid, path, text, zh, problems))
            continue
        rows.append({
            "ResourceType": "MENU", "ResourceID": str(rid), "ItemRef": path,
            "CtlID": "", "CtlClass": "", "LANGID": "1033",
            "Original": text, "Chinese": zh, "Status": "DONE",
            "Notes": "RC4 增补菜单汉化",
        })
        covered.add(key)
        added += 1

if skipped:
    print("VALIDATION FAILED")
    for item in skipped:
        print(item)
    raise SystemExit(1)

with CSV.open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    w.writerows(rows)
print(f"menu rows added={added}, total CSV rows={len(rows)}")
