# -*- coding: utf-8 -*-
"""RC6 第二阶段：原位汉化 .rdata 中未进入 RT_STRING 的 ANSI 界面名称。

所有替换都写在原字符串占用的字节范围内（含其原有 NUL 之前的空间），
不移动节区、不改变长度、不分配新空间。源字节与输入哈希均强校验。
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent / "src" / "keil-uvision-cn-main"
EXPECTED_INPUT_SHA256 = "40ea75156fe78e1d77007774a734755eda96956cd2aa80e83db1a67cfa9154ca"

# (文件偏移, 原版 ASCII, 中文). 每个偏移在原版及 RC5 中都必须精确匹配。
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

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--manifest", required=True)
    args = ap.parse_args()
    in_path = Path(args.input).resolve()
    data = in_path.read_bytes()
    sha_in = hashlib.sha256(data).hexdigest()
    if sha_in != EXPECTED_INPUT_SHA256:
        raise SystemExit(f"input SHA256 mismatch: {sha_in}")
    out = bytearray(data)
    records = []
    for offset, original, chinese in ENTRIES:
        src = original.encode("ascii")
        dst = chinese.encode("gbk")
        if b"\0" in dst:
            raise SystemExit(f"NUL in translation at {offset:#x}")
        if len(dst) > len(src):
            raise SystemExit(f"translation too long at {offset:#x}: {len(dst)} > {len(src)} ({chinese})")
        if data[offset:offset + len(src) + 1] != src + b"\0":
            raise SystemExit(f"source mismatch at {offset:#x}: {data[offset:offset+len(src)+1]!r}")
        # 保留原 NUL 分隔符；写入汉字与零填充，不触碰下一个字符串。
        out[offset:offset + len(src)] = dst + b"\0" * (len(src) - len(dst))
        records.append({
            "file_offset": f"0x{offset:x}", "original": original,
            "translation": chinese, "gbk_hex": dst.hex(" "),
            "original_bytes": len(src), "localized_bytes": len(dst),
            "slack_bytes": len(src) - len(dst),
        })
    assert len(out) == len(data)
    changed = [i for i, (a, b) in enumerate(zip(data, out)) if a != b]
    allowed = set()
    for offset, original, _ in ENTRIES:
        allowed.update(range(offset, offset + len(original)))
    if not set(changed) <= allowed:
        raise SystemExit("changed bytes escaped allowed ANSI caption slots")
    out_path = Path(args.output).resolve()
    out_path.write_bytes(out)
    out_sha = hashlib.sha256(out).hexdigest()
    manifest = {
        "description": "RC8: expanded resources + in-place ANSI pane, menu, dialog and configuration captions",
        "input_sha256": sha_in, "output_sha256": out_sha,
        "entries": len(records), "changed_byte_count": len(changed),
        "records": records,
    }
    Path(args.manifest).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"patched={len(records)} changed_bytes={len(changed)}")
    print(f"input_sha256={sha_in}")
    print(f"output_sha256={out_sha}")
    print(f"output={out_path}")

if __name__ == "__main__":
    main()
