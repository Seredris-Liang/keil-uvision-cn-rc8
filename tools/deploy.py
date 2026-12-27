"""检查、安装或还原指定的 UV4.exe。默认只读，所有写入都要求有可验证的原版。"""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
from contextlib import contextmanager

from build import RESOURCE_SHA256, ANSI_SHA256, ORIGINAL_SHA256, RC8_SHA256


def _check_path(path: Path) -> None:
    # 先检查原始路径。先 resolve 会掩盖链接、目录联接和其他重解析点。
    path = path.absolute()
    for part in (*reversed(path.parents), path):
        if os.name == "nt" and (":" in part.name or part.name.endswith((" ", ".")) and part.name != ".."):
            raise ValueError(f"路径包含数据流或不规范的文件名：{part}")
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"拒绝链接或重解析点：{part}")
        if part == path and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
            raise ValueError(f"需要无硬链接的普通文件：{part}")


def _sha256(path: Path) -> str:
    _check_path(path)
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _require_idle(target: Path) -> None:
    """独占方式尝试打开现有文件，不截断、不结束进程。"""
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    open_file = kernel.CreateFileW
    open_file.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                          wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    open_file.restype = wintypes.HANDLE
    # GENERIC_READ | GENERIC_WRITE, no sharing, OPEN_EXISTING
    handle = open_file(str(target), 0xC0000000, 0, None, 3, 0, None)
    if handle == wintypes.HANDLE(-1).value:
        error = ctypes.WinError(ctypes.get_last_error())
        raise OSError(f"无法独占访问 {target}，请关闭 µVision 并检查写入权限。{error}")
    kernel.CloseHandle(wintypes.HANDLE(handle))


@contextmanager
def _stage(source: Path, destination: Path, expected: str):
    """同目录内分阶段写入，防止跨卷替换或留下写到一半的程序。"""
    tmp = tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".uv4-", delete=False)
    staged = Path(tmp.name)
    try:
        with tmp, source.open("rb") as data:
            shutil.copyfileobj(data, tmp)
            tmp.flush()
            os.fsync(tmp.fileno())
        if _sha256(staged) != expected:
            raise ValueError(f"写入校验失败，请检查来源文件是否已改变：{source}")
        yield staged
    finally:
        staged.unlink(missing_ok=True)


def deploy(action: str, target: Path, backup: Path | None = None, source: Path | None = None) -> None:
    if not target.is_absolute() or target.name.casefold() != "uv4.exe":
        raise ValueError("--target 必须是 UV4.exe 的绝对路径")
    if action not in ("status", "install", "restore"):
        raise ValueError(f"未知操作：{action}")
    if action != "status" and backup is None:
        raise ValueError("安装和恢复都需要用 --backup 指定原版备份文件")
    if (action == "install") != (source is not None):
        raise ValueError("仅 install 需要且必须指定 --source")

    paths = [p for p in (target, backup, source) if p is not None]
    for path in paths:
        _check_path(path)
    if len({p.resolve() for p in paths}) != len(paths):
        raise ValueError("目标、备份、安装源必须是不同的文件")

    known = {ORIGINAL_SHA256: "原版", RC8_SHA256: "历史 RC8",
             RESOURCE_SHA256: "资源版", ANSI_SHA256: "资源与 ANSI 版"}
    current = _sha256(target)
    print(f"{target}  {known.get(current, '未知版本')}  SHA-256 {current}")
    if current not in known:
        raise ValueError("目标哈希未知，请勿覆盖")
    if backup is not None:
        if backup.exists():
            if _sha256(backup) != ORIGINAL_SHA256:
                raise ValueError(f"备份与原版不符，拒绝覆盖：{backup}")
            print(f"原版备份校验通过：{backup}")
        elif action == "restore" or (action == "install" and current != ORIGINAL_SHA256):
            raise ValueError("缺少原版备份，不能从汉化程序生成原版")
        else:
            print(f"尚无备份：{backup}")
    if action == "status":
        return

    if action == "install":
        wanted = _sha256(source)
        if wanted not in (RESOURCE_SHA256, ANSI_SHA256):
            raise ValueError("安装源与当前构建的两种汉化版本均不匹配")
        if os.name == "nt" and wanted == ANSI_SHA256:
            import ctypes
            acp = ctypes.windll.kernel32.GetACP()
            if acp != 936:
                print(f"提示：当前 Windows ANSI 代码页为 {acp}，增强版的 GBK 文本可能乱码。", file=sys.stderr)
    else:
        source, wanted = backup, ORIGINAL_SHA256
    if current == wanted:
        print("版本已匹配，未写入。")
        return

    _require_idle(target)
    if not backup.exists():
        backup.parent.mkdir(parents=True, exist_ok=True)
        _check_path(backup)
        with _stage(target, backup, ORIGINAL_SHA256) as staged:
            # Windows rename 在目的文件已存在时失败，绝不使用 replace 覆盖备份。
            if os.name == "nt":
                staged.rename(backup)
            else:
                os.link(staged, backup)
        print(f"已备份原版：{backup}")

    with _stage(source, target, wanted) as staged:
        if _sha256(backup) != ORIGINAL_SHA256 or _sha256(target) != current:
            raise ValueError("备份或目标在部署期间发生变化，停止替换")
        _require_idle(target)
        os.replace(staged, target)
    if _sha256(target) != wanted:
        raise ValueError(f"替换后校验失败，请保留原版备份：{backup}")
    print(f"已完成并校验：{known[wanted]}  SHA-256 {wanted}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", choices=("status", "install", "restore"), default="status")
    parser.add_argument("--target", type=Path, required=True, help="安装目录中 UV4.exe 的绝对路径")
    parser.add_argument("--backup", type=Path, help="原版备份文件路径，安装与恢复必填")
    parser.add_argument("--source", type=Path, help="本地构建的汉化程序，仅 install 使用")
    args = parser.parse_args(argv)
    try:
        deploy(args.action, args.target, args.backup, args.source)
    except (OSError, ValueError) as exc:
        print(f"操作失败：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
