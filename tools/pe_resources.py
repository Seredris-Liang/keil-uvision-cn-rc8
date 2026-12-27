"""µVision UI 资源编解码。仅在确认原版 SHA-256 后使用。

摘自 LINboss666/keil-uvision-cn 的 scripts/extract_resources.py
bc4a6a34127b3b04a3eb6ff6fac66b6be108c80d，MIT，见根目录 LICENSE。
保留 PE 节表、资源树和三种 UI 模板，去除命令行、扫描及报告功能。
"""

from __future__ import annotations

import struct


RESOURCE_TYPE_NAMES = {
    1: "RT_CURSOR", 2: "RT_BITMAP", 3: "RT_ICON", 4: "RT_MENU",
    5: "RT_DIALOG", 6: "RT_STRING", 7: "RT_FONTDIR", 8: "RT_FONT",
    9: "RT_ACCELERATOR", 10: "RT_RCDATA", 11: "RT_MESSAGETABLE",
    12: "RT_GROUP_CURSOR", 14: "RT_GROUP_ICON", 16: "RT_VERSION",
    23: "RT_HTML", 24: "RT_MANIFEST",
}


CONTROL_CLASS_ATOMS = {
    0x80: "BUTTON", 0x81: "EDIT", 0x82: "STATIC",
    0x83: "LISTBOX", 0x84: "SCROLLBAR", 0x85: "COMBOBOX",
}


def decode_utf16z(buf: bytes, pos: int):
    """读取 null 结尾的 UTF-16LE 字符串。返回 (text, 越过终止符之后的位置)。"""
    n = len(buf)
    end = pos
    while end + 1 < n and not (buf[end] == 0 and buf[end + 1] == 0):
        end += 2
    text = buf[pos:end].decode("utf-16le", errors="replace")
    return text, min(end + 2, n)


class Section:
    __slots__ = ("name", "vsize", "vaddr", "rawsize", "rawptr", "chars")


class PEFile:
    def __init__(self, data: bytes):
        self.data = data
        if data[:2] != b"MZ":
            raise ValueError("不是 MZ/PE 文件")
        (e_lfanew,) = struct.unpack_from("<I", data, 0x3C)
        if data[e_lfanew:e_lfanew + 4] != b"PE\x00\x00":
            raise ValueError("缺少 PE 签名")
        coff = e_lfanew + 4
        (self.machine, self.num_sections, self.timestamp, _, _,
         opt_size, self.characteristics) = struct.unpack_from("<HHIIIHH", data, coff)
        opt = coff + 20
        (self.magic,) = struct.unpack_from("<H", data, opt)
        if self.magic == 0x10B:
            self.arch = "PE32 (32 位)"
            nrvas_ofs, dd_ofs = opt + 92, opt + 96
            (self.image_base,) = struct.unpack_from("<I", data, opt + 28)
        elif self.magic == 0x20B:
            self.arch = "PE32+ (64 位)"
            nrvas_ofs, dd_ofs = opt + 108, opt + 112
            (self.image_base,) = struct.unpack_from("<Q", data, opt + 24)
        else:
            raise ValueError(f"未知 OptionalHeader magic: 0x{self.magic:X}")
        (self.entry_rva,) = struct.unpack_from("<I", data, opt + 16)
        (self.subsystem,) = struct.unpack_from("<H", data, opt + 68)
        (self.dll_chars,) = struct.unpack_from("<H", data, opt + 70)
        (self.checksum,) = struct.unpack_from("<I", data, opt + 64)
        (nrvas,) = struct.unpack_from("<I", data, nrvas_ofs)
        nrvas = min(nrvas, 16)
        self.data_dirs = []
        for i in range(nrvas):
            rva, size = struct.unpack_from("<II", data, dd_ofs + 8 * i)
            self.data_dirs.append((rva, size))

        self.sections = []
        sec_ofs = opt + opt_size
        for i in range(self.num_sections):
            (name, vsize, vaddr, rawsize, rawptr, _pr, _pl, _nr, _nl,
             chars) = struct.unpack_from("<8sIIIIIIHHI", data, sec_ofs + 40 * i)
            s = Section()
            s.name = name.rstrip(b"\x00").decode("ascii", "replace")
            s.vsize, s.vaddr, s.rawsize, s.rawptr, s.chars = vsize, vaddr, rawsize, rawptr, chars
            self.sections.append(s)

    # -- 帮助函数 ----------------------------------------------------------

    def rva2off(self, rva: int):
        for s in self.sections:
            if s.vaddr <= rva < s.vaddr + max(s.vsize, s.rawsize):
                d = rva - s.vaddr
                if d < s.rawsize:
                    return s.rawptr + d
                return None
        return None

    def off2section(self, off: int) -> str:
        for s in self.sections:
            if s.rawsize and s.rawptr <= off < s.rawptr + s.rawsize:
                return s.name
        first_raw = min((s.rawptr for s in self.sections if s.rawsize), default=0)
        if off < first_raw:
            return "PE-header"
        return "overlay(节表之外)"


def walk_resource_dir(data: bytes, base: int, off: int, depth: int = 0):
    if depth > 8:
        return []
    _chars, _ts = struct.unpack_from("<II", data, off)
    nnamed, nid = struct.unpack_from("<HH", data, off + 12)
    entries = []
    for i in range(nnamed + nid):
        name_f, off_f = struct.unpack_from("<II", data, off + 16 + 8 * i)
        if name_f & 0x80000000:
            so = base + (name_f & 0x7FFFFFFF)
            if so + 2 > len(data):
                key = ("name", "?")
            else:
                (slen,) = struct.unpack_from("<H", data, so)
                key = ("name", data[so + 2: so + 2 + 2 * slen].decode("utf-16le", "replace"))
        else:
            key = ("id", name_f & 0xFFFF)
        if off_f & 0x80000000:
            entries.append((key, walk_resource_dir(data, base, base + (off_f & 0x7FFFFFFF), depth + 1), None))
        else:
            drva, dsize, _cp, _res = struct.unpack_from("<IIII", data, base + off_f)
            entries.append((key, None, (drva, dsize)))
    return entries


def flatten_resources(pe: PEFile):
    """返回资源条目列表: dict(type/type_name/name/lang/rva/size/file_offset)"""
    if len(pe.data_dirs) < 3:
        return []
    rsrc_rva, rsrc_size = pe.data_dirs[2]
    if not rsrc_rva:
        return []
    base = pe.rva2off(rsrc_rva)
    if base is None:
        raise ValueError(".rsrc RVA 无法映射到文件偏移")

    tree = walk_resource_dir(pe.data, base, base)
    out = []
    for (tkind, tval), tsub, tdata in tree:
        if tdata is not None or tsub is None:
            continue
        for (nkind, nval), nsub, ndata in tsub:
            if ndata is not None or nsub is None:
                continue
            for (lkind, lval), lsub, ldata in nsub:
                if ldata is None:
                    continue
                drva, dsize = ldata
                out.append({
                    "type": tval if tkind == "id" else -1,
                    "type_name": (RESOURCE_TYPE_NAMES.get(tval, f"RT_{tval}")
                                  if tkind == "id" else str(tval)),
                    "name_kind": nkind,
                    "name": nval,
                    "lang": lval if lkind == "id" else f"named:{lval}",
                    "rva": drva,
                    "size": dsize,
                    "file_offset": pe.rva2off(drva),
                })
    return out


# --------------------------------------------------------------------------
# 各资源类型解码器
# --------------------------------------------------------------------------

def parse_string_table(buf: bytes):
    """RT_STRING: 16 个 [WORD 长度][UTF-16] 顺序条目。"""
    out, pos = [], 0
    for _ in range(16):
        if pos + 2 > len(buf):
            out.append("")
            continue
        (n,) = struct.unpack_from("<H", buf, pos)
        pos += 2
        out.append(buf[pos:pos + 2 * n].decode("utf-16le", "replace"))
        pos += 2 * n
    return out


def serialize_string_table(strings):
    """把 16 条字符串重序列化为完整 RT_STRING 块字节 ([WORD 长度][UTF-16LE] × 16)。

    PHASE 1A 的写入路径是"整块重序列化", 而不是逐字符串原位覆盖:
      * 长度计数按 UTF-16 编码单元数 (len(utf16_bytes)//2), 与 Windows 语义一致;
      * 强制恰好 16 条 (RT_STRING 块的槽位契约), 否则抛错拒绝;
      * 调用方需保证 len(new_blob) <= 原资源分配大小; 更短时只在整块末尾补 0,
        绝不在字符串之间塞 0 (否则会破坏后续条目的索引定位)。
    """
    if len(strings) != 16:
        raise ValueError(
            f"RT_STRING 块必须恰好包含 16 条字符串, 实际 {len(strings)} 条 — 拒绝序列化")
    out = bytearray()
    for s in strings:
        b = s.encode("utf-16le")
        out += struct.pack("<H", len(b) // 2)
        out += b
    return bytes(out)


def parse_menu_template(buf: bytes):
    if len(buf) < 4:
        return {"error": "buffer too small"}
    # MENUITEMTEMPLATEHEADER: WORD wVersion; WORD offset;
    # offset = 从头部末尾 (byte 4) 到第一个 MENUITEMTEMPLATE 的字节数 (可为 0)
    ver, woffset = struct.unpack_from("<HH", buf, 0)
    if ver == 1:
        raise ValueError("不支持 MENUEX 菜单")
    if ver != 0:
        return {"error": f"未知菜单模板版本 {ver}"}

    n = len(buf)

    def items(pos):
        out = []
        while True:
            if pos + 2 > n:
                return out, pos, "truncated"
            (flags,) = struct.unpack_from("<H", buf, pos)
            pos += 2
            # MF_POPUP(0x10) 项没有 ID 字, 直接跟字符串; 普通项才有 WORD id
            if flags & 0x10:
                mid = None
            else:
                if pos + 2 > n:
                    return out, pos, "truncated"
                (mid,) = struct.unpack_from("<H", buf, pos)
                pos += 2
            if flags & 0x0200:  # MF_BITMAP: 跟随 WORD 而非字符串
                if pos + 2 > n:
                    return out, pos, "truncated"
                text = struct.unpack_from("<H", buf, pos)[0]
                pos += 2
            else:
                text, pos = decode_utf16z(buf, pos)
            it = {"flags": flags, "flags_hex": f"0x{flags:04X}",
                  "id": mid, "text": text, "children": None}
            if flags & 0x10:  # MF_POPUP
                sub, pos, err = items(pos)
                it["children"] = sub
                if err:
                    it["parse_note"] = err
            out.append(it)
            if flags & 0x80:  # MF_END
                return out, pos, None

    tree, consumed, err = items(4 + woffset)
    return {"version": 0, "header_offset": woffset, "items": tree,
            "consumed_bytes": consumed, "total_bytes": n, "parse_note": err}


def serialize_menu_template(menu):
    """把 parse_menu_template 的结果重序列化为 RT_MENU 模板字节（仅 version 0）。

    PHASE 1B1 的写入路径: 与 parse 严格互逆 —— 头部 (wVersion=0, wOffset) +
    [WORD flags][WORD id(仅非 popup)][null 结尾 UTF-16 文本] + 子层级。
    flags / id / 层级 / 顺序完全由解析结果决定, 调用方只允许改 text。
    MF_BITMAP 项的 text 为 WORD 序号 (int), 原样写回。
    """
    if menu.get("version") != 0:
        raise ValueError(
            f"serialize_menu_template 仅支持 version 0 菜单, 实际 {menu.get('version')!r} — 拒绝序列化")
    out = bytearray()
    out += struct.pack("<HH", 0, int(menu.get("header_offset", 0)))

    def emit(items):
        for it in items:
            flags = it["flags"]
            out.extend(struct.pack("<H", flags))
            if not (flags & 0x10):                     # 非 popup 项才有 ID 字
                out.extend(struct.pack("<H", it["id"] or 0))
            if flags & 0x0200:                         # MF_BITMAP: WORD 序号
                out.extend(struct.pack("<H", int(it["text"])))
            else:
                out.extend((it["text"] or "").encode("utf-16le"))
                out.extend(b"\x00\x00")
            if flags & 0x10:                           # popup: 子项紧随其后
                emit(it["children"] or [])

    emit(menu["items"])
    return bytes(out)


DS_SETFONT = 0x40
DS_SHELLFONT = 0x48  # DS_SETFONT | DS_FIXEDSYS


def parse_sz_or_ord_ast(buf: bytes, pos: int, context: str = "generic"):
    """无损解析 sz_Or_Ord 字段。返回 ({kind, value, display}, new_pos)。"""
    if pos + 2 > len(buf):
        raise ValueError("sz_or_ord 越界")
    (w,) = struct.unpack_from("<H", buf, pos)
    if w == 0x0000:
        return {"kind": "none", "value": None, "display": None}, pos + 2
    if w == 0xFFFF:
        if pos + 4 > len(buf):
            raise ValueError("ordinal 越界")
        (v,) = struct.unpack_from("<H", buf, pos + 2)
        if context in ("window_class", "class") and v in CONTROL_CLASS_ATOMS:
            disp = CONTROL_CLASS_ATOMS[v]
        else:
            disp = f"ordinal:{v}"
        return {"kind": "ordinal", "value": v, "display": disp}, pos + 4
    text, pos2 = decode_utf16z(buf, pos)
    return {"kind": "string", "value": text, "display": text}, pos2


def serialize_sz_or_ord_ast(node) -> bytes:
    k = node["kind"]
    if k == "none":
        return struct.pack("<H", 0)
    if k == "ordinal":
        return struct.pack("<HH", 0xFFFF, node["value"])
    if k == "string":
        return node["value"].encode("utf-16le") + b"\x00\x00"
    raise ValueError(f"未知 sz_or_ord kind: {k!r}")


def _parse_dialog_ast_std(buf: bytes):
    n = len(buf)
    style, exstyle = struct.unpack_from("<II", buf, 0)
    (cdit,) = struct.unpack_from("<H", buf, 8)
    x, y, cx, cy = struct.unpack_from("<hhhh", buf, 10)
    pos = 18
    dmenu, pos = parse_sz_or_ord_ast(buf, pos, "menu")
    dclass, pos = parse_sz_or_ord_ast(buf, pos, "window_class")
    title, pos = decode_utf16z(buf, pos)
    font = None
    if style & DS_SETFONT:
        if pos + 2 > n:
            raise ValueError("font 越界 (std)")
        (pt,) = struct.unpack_from("<H", buf, pos)
        pos += 2
        face, pos = decode_utf16z(buf, pos)
        font = {"pointsize": pt, "typeface": face}
    controls = []
    for i in range(cdit):
        aligned = (pos + 3) & ~3
        pad_before = buf[pos:aligned]          # 原样捕获 (可能非全零)
        pos = aligned
        if pos + 18 > n:
            raise ValueError(f"控件 {i} 头越界 (std)")
        st, ex = struct.unpack_from("<II", buf, pos)
        ix, iy, icx, icy = struct.unpack_from("<hhhh", buf, pos + 8)
        (cid,) = struct.unpack_from("<H", buf, pos + 16)
        pos += 18
        wcls, pos = parse_sz_or_ord_ast(buf, pos, "class")
        wtitle, pos = parse_sz_or_ord_ast(buf, pos, "title")
        if pos + 2 > n:
            raise ValueError(f"控件 {i} creation size 越界 (std)")
        (S,) = struct.unpack_from("<H", buf, pos)
        if S == 0:
            creation = {"size_bytes": 0, "data": b""}
            pos += 2
        else:
            if S < 2:
                raise ValueError(f"控件 {i} creation size 非法 (S={S}, 非零时须 >= 2)")
            if pos + S > n:
                raise ValueError(f"控件 {i} creation data 越界 (std)")
            # Microsoft DLGITEMTEMPLATE: S 为 creation data 总字节数,
            # 包含 size WORD 自身 (payload = S - 2 字节)
            creation = {"size_bytes": S, "data": buf[pos + 2: pos + S]}
            pos += S
        controls.append({"offset": aligned, "pad_before": pad_before,
                         "style": st, "exstyle": ex,
                         "rect": [ix, iy, icx, icy], "id": cid,
                         "window_class": wcls, "title": wtitle,
                         "creation_data": creation})
    trailing = buf[pos:]
    return {"kind": "std", "header": {"style": style, "exstyle": exstyle,
            "cdit": cdit, "rect": [x, y, cx, cy]},
            "menu": dmenu, "window_class": dclass,
            "title": {"kind": "string", "value": title, "display": title},
            "font": font, "controls": controls, "trailing": trailing}


def _parse_dialog_ast_ex(buf: bytes):
    n = len(buf)
    dlgver, signature = struct.unpack_from("<HH", buf, 0)
    helpid, exstyle, style = struct.unpack_from("<III", buf, 4)
    (cdit,) = struct.unpack_from("<H", buf, 16)
    x, y, cx, cy = struct.unpack_from("<hhhh", buf, 18)
    pos = 26
    dmenu, pos = parse_sz_or_ord_ast(buf, pos, "menu")
    dclass, pos = parse_sz_or_ord_ast(buf, pos, "window_class")
    title, pos = decode_utf16z(buf, pos)
    font = None
    if style & DS_SETFONT:                     # DS_SETFONT / DS_SHELLFONT
        if pos + 6 > n:
            raise ValueError("font 越界 (ex)")
        pt, weight = struct.unpack_from("<HH", buf, pos)
        italic, charset = buf[pos + 4], buf[pos + 5]
        pos += 6
        face, pos = decode_utf16z(buf, pos)
        font = {"pointsize": pt, "weight": weight, "italic": italic,
                "charset": charset, "typeface": face}
    controls = []
    for i in range(cdit):
        aligned = (pos + 3) & ~3
        pad_before = buf[pos:aligned]
        pos = aligned
        if pos + 24 > n:
            raise ValueError(f"控件 {i} 头越界 (ex)")
        chelpid, cex, cst = struct.unpack_from("<III", buf, pos)
        ix, iy, icx, icy = struct.unpack_from("<hhhh", buf, pos + 12)
        (cid,) = struct.unpack_from("<I", buf, pos + 20)
        pos += 24
        wcls, pos = parse_sz_or_ord_ast(buf, pos, "class")
        wtitle, pos = parse_sz_or_ord_ast(buf, pos, "title")
        if pos + 2 > n:
            raise ValueError(f"控件 {i} extraCount 越界 (ex)")
        (cb,) = struct.unpack_from("<H", buf, pos)
        pos += 2                               # EX: cb 不含字段自身
        data = buf[pos: pos + cb]
        if len(data) != cb:
            raise ValueError(f"控件 {i} creation data 越界 (ex)")
        pos += cb
        controls.append({"offset": aligned, "pad_before": pad_before, "helpid": chelpid,
                         "exstyle": cex, "style": cst,
                         "rect": [ix, iy, icx, icy], "id": cid,
                         "window_class": wcls, "title": wtitle,
                         "extra_count": cb, "creation_data": data})
    trailing = buf[pos:]
    return {"kind": "ex", "dlgver": dlgver, "signature": signature,
            "header": {"helpid": helpid, "exstyle": exstyle, "style": style,
                       "cdit": cdit, "rect": [x, y, cx, cy]},
            "menu": dmenu, "window_class": dclass,
            "title": {"kind": "string", "value": title, "display": title},
            "font": font, "controls": controls, "trailing": trailing}


def parse_dialog_ast(buf: bytes):
    """无损解析 DLGTEMPLATE / DLGTEMPLATEEX 为 lossless AST。失败抛 ValueError。"""
    if len(buf) < 4:
        raise ValueError("buffer too small")
    dlgver, signature = struct.unpack_from("<HH", buf, 0)
    if dlgver == 1 and signature == 0xFFFF:
        return _parse_dialog_ast_ex(buf)
    return _parse_dialog_ast_std(buf)


def _serialize_dialog_ast_std(ast):
    h = ast["header"]
    out = bytearray()
    out += struct.pack("<IIHhhhh", h["style"], h["exstyle"], h["cdit"], *h["rect"])
    out += serialize_sz_or_ord_ast(ast["menu"])
    out += serialize_sz_or_ord_ast(ast["window_class"])
    out += ast["title"]["value"].encode("utf-16le") + b"\x00\x00"
    f = ast["font"]
    if f is not None:
        out += struct.pack("<H", f["pointsize"])
        out += f["typeface"].encode("utf-16le") + b"\x00\x00"
    if h["cdit"] != len(ast["controls"]):
        raise ValueError(f"cDlgItems ({h['cdit']}) != controls 数量 "
                         f"({len(ast['controls'])}) - 拒绝序列化")
    for c in ast["controls"]:
        required = (-len(out)) & 3
        pad = c.get("pad_before", b"")
        # 翻译感知对齐: 原文长度未变时复用原 padding (无损);
        # 文本长度变化时按当前位置机械生成必要的 DWORD 对齐 (禁止错长度旧 pad)
        out += pad if len(pad) == required else b"\x00" * required
        out += struct.pack("<IIhhhhH", c["style"], c["exstyle"], *c["rect"], c["id"])
        out += serialize_sz_or_ord_ast(c["window_class"])
        out += serialize_sz_or_ord_ast(c["title"])
        cr = c["creation_data"]
        sb = cr["size_bytes"]
        if sb == 0:
            if cr["data"]:
                raise ValueError("creation size_bytes == 0 但 payload 非空 - 拒绝序列化")
            out += struct.pack("<H", 0)
        else:
            if sb < 2 or sb != len(cr["data"]) + 2:
                raise ValueError(f"creation size_bytes ({sb}) 与 payload 长度 "
                                 f"({len(cr['data'])}) 不一致 (须 = len+2 且 >= 2)")
            out += struct.pack("<H", sb) + cr["data"]
    out += ast.get("trailing", b"")
    return bytes(out)


def _serialize_dialog_ast_ex(ast):
    h = ast["header"]
    out = bytearray()
    out += struct.pack("<HH", ast["dlgver"], ast["signature"])
    out += struct.pack("<III", h["helpid"], h["exstyle"], h["style"])
    out += struct.pack("<Hhhhh", h["cdit"], *h["rect"])
    out += serialize_sz_or_ord_ast(ast["menu"])
    out += serialize_sz_or_ord_ast(ast["window_class"])
    out += ast["title"]["value"].encode("utf-16le") + b"\x00\x00"
    f = ast["font"]
    if f is not None:
        out += struct.pack("<HHBB", f["pointsize"], f["weight"],
                           f["italic"], f["charset"])
        out += f["typeface"].encode("utf-16le") + b"\x00\x00"
    if h["cdit"] != len(ast["controls"]):
        raise ValueError(f"cDlgItems ({h['cdit']}) != controls 数量 "
                         f"({len(ast['controls'])}) - 拒绝序列化")
    for c in ast["controls"]:
        required = (-len(out)) & 3
        pad = c.get("pad_before", b"")
        out += pad if len(pad) == required else b"\x00" * required
        out += struct.pack("<IIIhhhhI", c["helpid"], c["exstyle"], c["style"],
                           *c["rect"], c["id"])
        out += serialize_sz_or_ord_ast(c["window_class"])
        out += serialize_sz_or_ord_ast(c["title"])
        if c["extra_count"] != len(c["creation_data"]):
            raise ValueError(f"extraCount ({c['extra_count']}) != creation data "
                             f"字节数 ({len(c['creation_data'])}) - 拒绝序列化")
        out += struct.pack("<H", c["extra_count"]) + c["creation_data"]
    out += ast.get("trailing", b"")
    return bytes(out)


def serialize_dialog_ast(ast) -> bytes:
    """从 lossless AST 完整重序列化 (禁止 raw search/replace / hex patch)。"""
    if ast["kind"] == "std":
        return _serialize_dialog_ast_std(ast)
    if ast["kind"] == "ex":
        return _serialize_dialog_ast_ex(ast)
    raise ValueError(f"未知 dialog kind: {ast['kind']!r}")
