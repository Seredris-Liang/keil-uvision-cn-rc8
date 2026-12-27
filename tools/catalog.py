"""翻译表读写和无须安装 Keil 的静态校验。"""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

CSV_PATH = Path(__file__).resolve().parents[1] / "translations" / "keil_translation.csv"
FIELDS = "ResourceType ResourceID ItemRef CtlID CtlClass LANGID Original Chinese Status Notes".split()
REFS = {"STRING": r"[0-9]+", "MENU": r"[0-9]+(?:/[0-9]+)*", "DIALOG": r"title|ctl:[0-9]+"}
# printf、MFC %Ts、FormatMessage 的 %1、%2!s!，以及单独显示的百分号。
FORMAT = re.compile(
    r"%(?:%|[-+ #0]*(?:[0-9]+|\*)?(?:\.(?:[0-9]+|\*))?"
    r"(?:hh|h|ll|l|L|q|j|z|t|I64|I32|I|T)?[diouxXeEfFgGaAcCsSpn]"
    r"|[1-9][0-9]*(?:![^!\n]+!)?)?|\$[A-Za-z_]+"
)


def mnemonics(text):
    keys = re.findall(r"&(.)|&$", text.replace("&&", ""), re.DOTALL)
    if any(not key.isascii() or not key.isalnum() for key in keys):
        raise ValueError(f"助记键格式有误 {text!r}")
    return [key.upper() for key in keys]


def validate_text(original, chinese, *, legacy=False):
    if not original.strip() or not chinese.strip() or "\0" in original + chinese:
        raise ValueError("文本为空或包含 NUL")
    if FORMAT.findall(original) != FORMAT.findall(chinese):
        raise ValueError("格式占位符不一致")
    before, after = original.split("\n"), chinese.split("\n")
    if [bool(s) for s in before] != [bool(s) for s in after]:
        raise ValueError("换行或空段不一致")
    if any(a.split("\t")[1:] != b.split("\t")[1:] for a, b in zip(before, after)):
        raise ValueError("快捷键不一致")
    if "|" in original + chinese:
        a, b = original.split("|"), chinese.split("|")
        if len(a) != len(b) or a[1::2] != b[1::2] or original.endswith("||") != chinese.endswith("||"):
            raise ValueError("文件筛选器不一致")
    a, b = mnemonics(original), mnemonics(chinese)
    if len(a) != len(b) or (not legacy and a != b):
        raise ValueError(f"助记键不一致 {a} → {b}")


def validate_row(row, *, legacy=False):
    if None in row or None in row.values() or row["Status"] != "DONE" or row["LANGID"] != "1033":
        raise ValueError("需要列数正确、LANGID=1033、Status=DONE 的记录")
    kind, rid, ref = row["ResourceType"], row["ResourceID"], row["ItemRef"]
    if kind not in REFS or not re.fullmatch(REFS[kind], ref) or not re.fullmatch(r"[1-9][0-9]*", rid):
        raise ValueError("资源类型、编号或条目路径有误")
    if any(len(n) > 1 and n.startswith("0") for n in re.findall("[0-9]+", ref)):
        raise ValueError("条目编号不能包含前导零")
    if kind == "STRING" and int(ref) // 16 + 1 != int(rid):
        raise ValueError("字符串 ID 与块号不符")
    if ref.startswith("ctl:"):
        if row["CtlClass"] not in ("BUTTON", "STATIC") or not re.fullmatch("[0-9]+", row["CtlID"]):
            raise ValueError("控件类型或 ID 有误")
    elif row["CtlClass"] or row["CtlID"]:
        raise ValueError("非控件条目不应填写控件信息")
    validate_text(row["Original"], row["Chinese"], legacy=legacy)
    return kind, int(rid), int(row["LANGID"]), ref


def read_catalog(path=CSV_PATH, *, legacy=False):
    # 该原版的多行资源全用 LF。处理 Windows Git checkout 导致的字段内 CRLF。
    text = path.read_text(encoding="utf-8-sig")
    reader = csv.DictReader(io.StringIO(text), strict=True)
    if reader.fieldnames != FIELDS:
        raise ValueError(f"{path} 表头不匹配")
    rows = {}
    for row in reader:
        try:
            key = validate_row(row, legacy=legacy)
            if key in rows:
                raise ValueError(f"重复资源键 {key}")
            rows[key] = row
        except ValueError as exc:
            raise ValueError(f"{path}:{reader.line_num} {row.get('ItemRef')} {exc}") from exc
    if not rows:
        raise ValueError("翻译表为空")
    return rows
