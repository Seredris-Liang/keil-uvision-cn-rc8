"""使用已验证的本地原版离线构建或复核 µVision 中文资源。"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
from pathlib import Path

import pe_resources as pe
from catalog import CSV_PATH, read_catalog
import patch_hardcoded_pane_strings as panes

ORIGINAL_SHA256 = "428baf13d15e6760af1618def9c9815c97f0321cc5e459ec7adc4dde41c42f89"
RC8_SHA256 = panes.EXPECTED_OUTPUT_SHA256
RESOURCE_SHA256 = "cb907724e522df34aa33a3634509e104086d59d248e66e74feb0f29462129a5b"
ANSI_SHA256 = "609df24f4397e485c83bf5f3c6adb7fa3c3a8da8833e6518127bf9ee4ed95f96"

# 只调整有译文的静态标签。键为对话框和控件序号，值为 (左边界, 宽度)，单位 DLU。
LABELS = {
    (375, 51): (135, 50),  # ASM 文件
    (377, 14): (293, 23), (377, 15): (293, 23), (377, 17): (293, 23),
    (353, 12): (243, 34), (476, 10): (132, 30),
    (618, 1): (16, 30), (32725, 2): (8, 28),
    # 目标页内存区域的起始地址和大小
    (183, 31): (324, 36),
    **{(rid, i): bounds
       for rid, indices in [(142, (19, 20, 33, 34)), (183, (38, 40, 50, 51)), (483, (10, 11, 24, 25))]
       for i, bounds in zip(indices, [(70, 38), (121, 24), (269, 38), (320, 24)])},
    # Define / Undefine 标签与编辑框之间保留至少 1 DLU
    **{(rid, i): (7, 42) for rid in (173, 455, 459, 642) for i in ((24, 25) if rid == 455 else (1, 3))},
    **{(rid, i): (6, 42) for rid in (32734, 32736) for i in (1, 3)},
}
CODECS = {
    "STRING": (pe.parse_string_table, pe.serialize_string_table),
    "MENU": (pe.parse_menu_template, pe.serialize_menu_template),
    "DIALOG": (pe.parse_dialog_ast, pe.serialize_dialog_ast),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require_digest(data, expected, label):
    actual = digest(data)
    if actual != expected:
        raise ValueError(f"{label} SHA-256 不符，预期 {expected}，实际 {actual}")


def update_item(obj, key, original, chinese):
    if obj[key] != original:
        raise ValueError(f"原文不匹配 {original!r}，实际 {obj[key]!r}")
    obj[key] = chinese


def translate(obj, kind, rid, ref, row, *, legacy):
    original, chinese = row["Original"], row["Chinese"]
    if kind == "STRING":
        update_item(obj, int(ref) % 16, original, chinese)
    elif kind == "MENU":
        items = obj["items"]
        for i in map(int, ref.split("/")):
            if not items or i >= len(items):
                raise ValueError("菜单路径不存在")
            node = items[i]
            items = node["children"]
        if node["flags"] & 0x800:
            raise ValueError("不能翻译分隔符")
        update_item(node, "text", original, chinese)
    else:
        if ref == "title":
            title = obj["title"]
        else:
            i = int(ref[4:])
            if i >= len(obj["controls"]):
                raise ValueError("控件序号越界")
            ctl = obj["controls"][i]
            if ctl["window_class"]["display"] != row["CtlClass"] or str(ctl["id"]) != row["CtlID"]:
                raise ValueError("控件 ID 或类型不符")
            if not legacy and (rid, i) in LABELS:
                x, width = LABELS[rid, i]
                if row["CtlClass"] != "STATIC" or x + width > obj["header"]["rect"][2]:
                    raise ValueError("标签类型或边界有误")
                ctl["rect"][0], ctl["rect"][2] = x, width
            title = ctl["title"]
        if title["kind"] != "string":
            raise ValueError("不能翻译非文本标题")
        update_item(title, "value", original, chinese)
        title["display"] = chinese


def semantic(kind, obj):
    """比较重读结果，忽略变长文本导致的物理偏移和对齐填充。"""
    if kind == "MENU":
        return obj["version"], obj["header_offset"], obj["items"], obj["parse_note"]
    if kind == "DIALOG":
        for ctl in obj["controls"]:
            ctl.pop("offset")
            ctl.pop("pad_before")
    return obj


def render(blob, kind, rid, entries, *, legacy=False):
    parse, serialize = CODECS[kind]
    obj = parse(blob)
    if serialize(obj) != blob:
        raise ValueError(f"{kind} {rid} 无法无损重建")
    for ref, row in entries.items():
        try:
            translate(obj, kind, rid, ref, row, legacy=legacy)
        except ValueError as exc:
            raise ValueError(f"{kind} {rid}/{ref} {exc}") from exc
    payload = serialize(obj)
    if len(payload) > len(blob):
        raise ValueError(f"{kind} {rid} 资源超长 {len(payload)} > {len(blob)}")
    if semantic(kind, parse(payload)) != semantic(kind, obj):
        raise ValueError(f"{kind} {rid} 重新解码失败，结构或文本发生意外变化")
    return payload.ljust(len(blob), b"\0")


def build_resources(original, rows, *, legacy=False):
    require_digest(original, ORIGINAL_SHA256, "原版 UV4.exe")
    image = pe.PEFile(original)
    index = {(r["type_name"], r["name"], r["lang"]): r for r in pe.flatten_resources(image)}
    groups = defaultdict(dict)
    for (kind, rid, lang, ref), row in rows.items():
        groups[(kind, rid, lang)][ref] = row
    targets = []
    result = bytearray(original)
    for (kind, rid, lang), entries in sorted(groups.items()):
        r = index.get(("RT_" + kind, rid, lang))
        if not r or lang != 1033:
            raise ValueError(f"不支持的资源 {kind} {rid} {lang}")
        start = r["file_offset"]
        end = start + r["size"]
        if image.off2section(start) != ".rsrc" or image.off2section(end - 1) != ".rsrc":
            raise ValueError(f"{kind} {rid} 超出 .rsrc")
        result[start:end] = render(original[start:end], kind, rid, entries, legacy=legacy)
        targets.append({"resource_type": "RT_" + kind, "resource_id": rid, "lang": lang,
                        "item_refs": sorted(entries), "offset": start, "size": r["size"]})
    # 对所有未列入的字节逐段比对，包含 PE 头、非目标资源、证书表和节间空白。
    pos = changed = 0
    for target in sorted(targets, key=lambda t: t["offset"]):
        start = target["offset"]
        end = start + target["size"]
        if start < pos or original[pos:start] != result[pos:start]:
            raise ValueError("目标资源重叠或存在越界改动")
        changed += sum(a != b for a, b in zip(original[start:end], result[start:end]))
        pos = end
    if original[pos:] != result[pos:]:
        raise ValueError("末尾存在越界改动")
    manifest = {
        "version": 3, "original_sha256": ORIGINAL_SHA256, "patched_sha256": digest(result),
        "resource_changed_bytes": changed, "entries": len(rows),
        "labels": [] if legacy else [
            {"dialog": rid, "control": i, "x": x, "width": w}
            for (rid, i), (x, w) in LABELS.items() if ("DIALOG", rid, 1033, f"ctl:{i}") in rows
        ],
        "targets": targets,
    }
    return bytes(result), manifest


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--original", type=Path, help="官方 5.43.1.0 UV4.exe 或完整原版备份")
    ap.add_argument("--csv", type=Path, default=CSV_PATH, help="翻译表，默认使用仓库版本")
    ap.add_argument("--out-dir", type=Path, default=Path("output"), help="输出目录，拒绝覆盖")
    ap.add_argument("--ansi", action="store_true", help="另改 60 处 GBK 固定界面文字，适用于 CP936")
    ap.add_argument("--rc8", action="store_true", help="仅配合 RC8 历史 CSV，复现原发布版本")
    action = ap.add_mutually_exclusive_group()
    action.add_argument("--check", action="store_true", help="只检查翻译表，若提供原版则试构建，不写文件")
    action.add_argument("--verify", type=Path, help="重新构建并逐字节核验指定文件，不写文件")
    args = ap.parse_args()
    if not args.original and not args.check:
        ap.error("请提供 --original，或使用 --check 检查翻译表")
    try:
        rows = read_catalog(args.csv, legacy=args.rc8)
        counts = Counter(k[0] for k in rows)
        print(f"CSV {len(rows)} 条，{dict(counts)}")
        if not args.original:
            return
        output, report = build_resources(args.original.read_bytes(), rows, legacy=args.rc8)
        expected = panes.EXPECTED_INPUT_SHA256 if args.rc8 else RESOURCE_SHA256
        print(f"资源版 SHA-256 {digest(output)}")
        if not args.check or args.rc8:
            require_digest(output, expected, "资源版")
        if args.ansi:
            output, report["ansi"] = panes.apply_captions(output, legacy=args.rc8)
            expected = RC8_SHA256 if args.rc8 else ANSI_SHA256
            print(f"增强版 SHA-256 {digest(output)}")
        report["output_sha256"] = digest(output)
        if args.check and not args.rc8:
            if digest(output) != expected:
                print("试构建结果与固定版本不同，仅供校对，未写入文件。")
            return
        require_digest(output, expected, "输出")
        if args.verify:
            if args.verify.read_bytes() != output:
                raise ValueError(f"{args.verify} 与重建结果不一致")
            print(f"逐字节复核通过 {args.verify}")
        elif not args.check:
            stem = ("UV4_CN_RC8" if args.rc8 else "UV4_CN") + ("_ANSI" if args.ansi else "_RES")
            exe = args.out_dir / (stem + ".exe")
            panes.write_outputs(output, exe, exe.with_suffix(".json"), report)
            print(f"已生成 {exe} 与同名 JSON。修改后原厂数字签名失效。")
    except (OSError, csv.Error, ValueError) as exc:
        ap.exit(1, f"错误：{exc}\n")


if __name__ == "__main__":
    main()
