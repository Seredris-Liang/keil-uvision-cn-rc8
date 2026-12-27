# -*- coding: utf-8 -*-
"""可选第二阶段：原位汉化 .rdata 中未进入 RT_STRING 的 ANSI 界面名称。

所有替换都写在原字符串占用的字节范围内（含其原有 NUL 之前的空间），
不移动节区、不改变长度、不分配新空间。源字节与输入哈希均强校验。
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

from catalog import validate_text

EXPECTED_INPUT_SHA256 = "40ea75156fe78e1d77007774a734755eda96956cd2aa80e83db1a67cfa9154ca"

# (文件偏移, 原版 ASCII, 中文). 每个偏移在资源版中都必须精确匹配。
ENTRIES = [
    (0x7CF0D0, "Instruction Trace", "指令跟踪"),
    (0x7CF0E4, "Logic Analyzer", "逻辑分析仪"),
    (0x7CF15C, "UART #3", "串口 #3"),
    (0x7CF164, "Debug (printf) Viewer", "调试 (printf) 查看器"),
    (0x7CF17C, "Symbols Window", "符号窗口"),
    (0x7CF18C, "Trace Overview", "跟踪概览"),
    (0x7CF19C, "Performance Analyzer", "性能分析器"),
    (0x7CF1B4, "Code Coverage", "代码覆盖"),
    (0x7CF1C4, "UART #1", "串口 #1"),
    (0x7CF1CC, "UART #2", "串口 #2"),
    (0x7CF20C, "System Analyzer", "系统分析器"),
    (0x7CF23C, "Project", "工程"),
    (0x7CF244, "Books", "书籍"),
    (0x7CF24C, "Functions", "函数"),
    (0x7CF258, "Templates", "模板"),
    (0x7CF264, "No valid tool path found. Failed to launch help.", "未找到有效的工具路径，无法启动帮助。"),
    (0x7CF2AC, "Help File not found", "未找到帮助文件"),
    (0x7CF2C0, "Watch Windows", "观察窗口"),
    (0x7CF2D0, "Memory Windows", "内存窗口"),
    (0x7CF2E0, "Serial Windows", "串口窗口"),
    (0x7CF300, "Source Browser", "源浏览器"),
    (0x7CF310, "Build Output", "编译输出"),
    (0x7CF320, "Find Output", "查找输出"),
    (0x7CF32C, "Project Windows", "工程窗口"),
    (0x7CF33C, "Update Windows", "更新窗口"),
    (0x7CF360, "Symbols", "符号"),
    (0x7CF368, "Watch %d", "观察 %d"),
    (0x7CF374, "Analysis Windows", "分析窗口"),
    (0x7CF39C, "Trace Windows", "跟踪窗口"),
    (0x7CF3AC, "System Viewer Windows", "系统查看器窗口"),
    (0x7CF3C4, "Disassembly", "反汇编"),
    (0x7CF3E4, "All References", "所有引用"),
    (0x7CF3F4, "Find In Files", "文件中查找"),
    (0x7CF404, "Trace Exceptions", "跟踪异常"),
    (0x7CF418, "Memory %d", "内存 %d"),
    (0x7CF424, "Call Stack + Locals", "调用栈 + 局部变量"),
    (0x7CF438, "UART #%d", "串口 #%d"),
    (0x7CF444, "Loading Files ...", "正在加载文件..."),
    (0x7CF458, "Workspace", "工作区"),
    (0x7CF550, "Configuration", "配置"),
    (0x7CF6F0, "Executable is outdated, continue ?", "可执行文件已过时，是否继续？"),
    (0x7CF7C8, "<Unknown DLL>", "<未知 DLL>"),
    (0x7BF71C, "Recent Files", "最近文件"),
    (0x7BF798, "Currently Open Files", "当前打开的文件"),
    (0x795120, "Build Output Window", "编译输出窗口"),
    # RC8：Configuration 属性页内由程序运行时写入的 ANSI 标签
    (0x7F84CC, "User Keywords:", "用户关键字:"),
    (0x7F7EE4, "Templates:", "模板:"),
    # RC8：颜色和字体页内独立存放的窗口/元素显示名（只改展示槽位）
    (0x794C00, "All Editors", "所有编辑器"),
    (0x794D48, "Disassembly Window", "反汇编窗口"),
    (0x794E90, "Memory Window", "内存窗口"),
    (0x794FD8, "Debug Command Window", "调试命令窗口"),
    (0x795268, "UART #1 Window", "串口 1 窗口"),
    (0x7953B0, "UART #2 Window", "串口 2 窗口"),
    (0x7954F8, "UART #3 Window", "串口 3 窗口"),
    (0x795640, "Debug (printf) Viewer", "调试(printf)查看器"),
    (0x795788, "Logic Analyzer", "逻辑分析仪"),
    (0x7D860C, "Text Selection", "文本选择"),
    (0x7D861C, "Right Margin", "右边距"),
    (0x7D8644, "Caret Line", "插入符行"),
    # 编码下拉框中单独存放的默认显示值；不修改 Smart/None 等可能参与配置匹配的结构化数据。
    (0x7C3AB0, "Encode in ANSI", "ANSI 编码"),
]


EXPECTED_OUTPUT_SHA256 = "178466e5a82fb78bb23eb1d41ec406bcb69154ba4eaf3290f31b8c922b0e4a2f"
CURRENT_CAPTIONS = {0x7CF310: "构建输出", 0x795120: "构建输出窗口"}


def apply_captions(data, *, legacy=False):
    """调用方已验证完整资源版 SHA-256。对照原文、结尾 NUL、槽位范围逐条替换。"""
    from pe_resources import PEFile

    image = PEFile(data)
    out = bytearray(data)
    records, occupied = [], set()
    changed = 0
    for offset, original, chinese in ENTRIES:
        if not legacy:
            chinese = CURRENT_CAPTIONS.get(offset, chinese)
        validate_text(original, chinese)
        src, dst = original.encode("ascii"), chinese.encode("gbk")
        end = offset + len(src)
        slot = range(offset, end + 1)
        if (image.off2section(offset) != ".rdata" or image.off2section(end) != ".rdata"
                or occupied.intersection(slot) or len(dst) > len(src)):
            raise ValueError(f"ANSI 槽位越界、重叠或译文过长 {offset:#x}")
        if data[offset:end + 1] != src + b"\0":
            raise ValueError(f"ANSI 原文或结束符不匹配 {offset:#x}")
        occupied.update(slot)
        padded = dst.ljust(len(src), b"\0")
        out[offset:end] = padded
        changed += sum(a != b for a, b in zip(src, padded))
        records.append({
            "file_offset": f"0x{offset:x}", "original": original,
            "translation": chinese, "gbk_hex": dst.hex(" "),
            "original_bytes": len(src), "localized_bytes": len(dst),
            "slack_bytes": len(src) - len(dst),
        })
    return bytes(out), {
        "description": ("RC8" if legacy else "Local") + ": expanded resources + in-place ANSI pane, menu, dialog and configuration captions",
        "input_sha256": hashlib.sha256(data).hexdigest(),
        "output_sha256": hashlib.sha256(out).hexdigest(),
        "entries": len(records), "changed_byte_count": changed, "records": records,
    }


def write_outputs(exe, target, manifest, report):
    """用独占创建避免覆盖任何已有文件（包括输入、硬链接和历史清单）。"""
    if target.name.lower() == "uv4.exe" or manifest.suffix.lower() != ".json":
        raise ValueError("不能生成 UV4.exe，且清单必须使用 .json 后缀")
    payload = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    created = []
    try:
        for path, content in ((manifest, payload), (target, exe)):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as f:
                created.append(path)
                f.write(content)
    except BaseException:
        for path in created:
            path.unlink(missing_ok=True)
        raise


def main():
    ap = argparse.ArgumentParser(description="仅用于复现历史 RC8。新版请用 build.py --ansi")
    ap.add_argument("--input", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    args = ap.parse_args()
    try:
        data = args.input.read_bytes()
        if hashlib.sha256(data).hexdigest() != EXPECTED_INPUT_SHA256:
            raise ValueError("仅接受历史 RC8 资源版输入")
        out, report = apply_captions(data, legacy=True)
        if report["output_sha256"] != EXPECTED_OUTPUT_SHA256:
            raise ValueError("输出与 RC8 历史哈希不一致")
        write_outputs(out, args.output, args.manifest, report)
        print(f"RC8 SHA-256 {report['output_sha256']}")
    except (OSError, ValueError) as exc:
        ap.exit(1, f"错误：{exc}\n")


if __name__ == "__main__":
    main()
