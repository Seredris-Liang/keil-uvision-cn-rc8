"""将本仓库的译文补入另一份同格式 CSV。默认保留已有译文。"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

from catalog import FIELDS, read_catalog


def merge(base, additions, kind=None, update=False):
    result = base.copy()
    added = updated = kept = 0
    for key, row in additions.items():
        if kind and key[0] != kind:
            continue
        prior = base.get(key)
        if prior is None:
            added += 1
        else:
            if any(prior[field] != row[field] for field in ("Original", "CtlID", "CtlClass")):
                raise ValueError(f"{key} 原文或控件信息冲突")
            if prior["Chinese"] == row["Chinese"]:
                continue
            if not update:
                kept += 1
                continue
            updated += 1
        result[key] = row
    return result, added, updated, kept


def main(kind=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", type=Path, required=True, help="待增补的翻译表")
    ap.add_argument("--output", type=Path, help="仅可写入新文件，省略时只预览统计")
    ap.add_argument("--update", action="store_true", help="冲突的译文采用本仓库版本")
    args = ap.parse_args()
    try:
        base = read_catalog(args.base, legacy=True)
        rows, added, updated, kept = merge(base, read_catalog(), kind, args.update)
        print(f"新增 {added}，更新 {updated}，保留不同译文 {kept}，共 {len(rows)} 条")
        if args.output:
            if args.output.suffix.lower() != ".csv":
                raise ValueError("输出应为 .csv 文件")
            with args.output.open("x", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows.values())
    except (csv.Error, OSError, ValueError) as exc:
        ap.exit(1, f"错误：{exc}\n")


if __name__ == "__main__":
    main()
