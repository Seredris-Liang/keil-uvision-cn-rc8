"""无原版时测试合成资源。设置 UV4_ORIGINAL 后额外验证真实构建，不启动程序。"""
import collections
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build
import catalog
import merge_translations
import patch_hardcoded_pane_strings as panes
import pe_resources as pe
from rc4_dialogs import DIALOGS
from rc4_menu_translations import MENU
from rc4_strings_core import STRINGS as CORE
from rc4_strings_more import STRINGS as MORE
from rc4_strings_tooltips import STRINGS as TIPS


class CatalogTests(unittest.TestCase):
    def test_catalog_and_historical_dictionaries(self):
        rows = catalog.read_catalog()
        self.assertEqual(collections.Counter(key[0] for key in rows),
                         {"STRING": 752, "MENU": 259, "DIALOG": 1430})
        strings = {**CORE, **MORE, **TIPS}
        self.assertEqual(len(strings), len(CORE) + len(MORE) + len(TIPS))
        for sid, translation in strings.items():
            self.assertEqual(rows["STRING", sid // 16 + 1, 1033, str(sid)]["Chinese"], translation)
        for rid, controls in DIALOGS.items():
            for ref, translation in controls.items():
                self.assertEqual(rows["DIALOG", rid, 1033, ref]["Chinese"], translation)
        for (kind, _, _, _), row in rows.items():
            if kind == "MENU" and row["Original"] in MENU:
                self.assertEqual(row["Chinese"], MENU[row["Original"]])
        for rid, i in build.LABELS:
            self.assertEqual(rows["DIALOG", rid, 1033, f"ctl:{i}"]["CtlClass"], "STATIC")

    def test_format_guards(self):
        for original, translation in [
            ("%08X / %d", "%X / %d"), ("%% %Ts", "%% %s"), ("%1 and %2", "%2 和 %1"),
            ("save %1!s!", "保存 %1"), ("$base", "$previous"), ("&Open", "打开(&X)"),
            ("&Open", "打开&"), ("Save\tCtrl+S", "保存\tCtrl+P"),
            ("Help\nDetails", "帮助\n"), ("A\n\nB", "甲\n乙\n"),
            ("All|*.*||", "所有|*.txt||"), ("All|*.*||", "所有|*.*|"), ("A", "甲\0"),
        ]:
            with self.subTest(original=original, translation=translation), self.assertRaises(ValueError):
                catalog.validate_text(original, translation)
        catalog.validate_text("Colors && Fonts", "颜色和字体")
        catalog.validate_text("File %1!s!\n%s\tCtrl+S", "文件 %1!s!\n%s\tCtrl+S")

    def test_csv_windows_checkout_and_duplicate(self):
        original = catalog.CSV_PATH.read_text(encoding="utf-8-sig")
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "test.csv"
            p.write_bytes(original.replace("\n", "\r\n").encode("utf-8-sig"))
            self.assertEqual(catalog.read_catalog(p), catalog.read_catalog())
            p.write_bytes((original + "\n" + original.splitlines()[1]).encode("utf-8"))
            with self.assertRaisesRegex(ValueError, "重复资源键"):
                catalog.read_catalog(p)

    def test_reject_wrong_metadata(self):
        row = next(iter(catalog.read_catalog().values()))
        for override in [dict(Status="TODO"), dict(LANGID="9"), dict(ItemRef="-1"),
                         dict(ResourceID="10"), dict(ResourceType="OTHER"), dict(CtlID="1")]:
            with self.subTest(override=override), self.assertRaises(ValueError):
                catalog.validate_row({**row, **override})

    def test_merge_preserves_local_edits_and_rejects_source_drift(self):
        key, row = next(iter(catalog.read_catalog().items()))
        custom = {key: {**row, "Chinese": "档案(&F)"}}
        self.assertEqual(merge_translations.merge(custom, {key: row})[0], custom)
        self.assertEqual(merge_translations.merge(custom, {key: row}, update=True)[0], {key: row})
        with self.assertRaises(ValueError):
            merge_translations.merge(custom, {key: {**row, "Original": "Different"}})


class BuildTests(unittest.TestCase):
    def test_reject_wrong_version_before_parsing(self):
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            build.build_resources(b"not a PE", {})

    def test_string_roundtrip_limits_and_original(self):
        strings = ["File", "neighbour"] + [""] * 14
        blob = pe.serialize_string_table(strings)
        row = {"Original": "File", "Chinese": "文件"}
        result = build.render(blob, "STRING", 1, {"0": row})
        self.assertEqual(len(blob), len(result))
        self.assertEqual(pe.parse_string_table(result), ["文件"] + strings[1:])
        for bad in [dict(Original="F"), dict(Chinese="文件菜单超长")]:
            with self.assertRaises(ValueError):
                build.render(blob, "STRING", 1, {"0": {**row, **bad}})

    def test_menu_command_identity(self):
        blob = pe.serialize_menu_template({"version": 0, "items": [
            {"flags": 0x80, "id": 55, "text": "Open file"}]})
        row = {"Original": "Open file", "Chinese": "打开"}
        menu = pe.parse_menu_template(build.render(blob, "MENU", 1, {"0": row}))
        self.assertEqual((menu["items"][0]["id"], menu["items"][0]["text"]), (55, "打开"))
        with self.assertRaises(ValueError):
            build.render(blob, "MENU", 1, {"0/1": row})

    def test_no_overwrite_or_partial_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe, report = Path(tmp) / "old.exe", Path(tmp) / "result.json"
            exe.write_bytes(b"keep")
            with self.assertRaises(FileExistsError):
                panes.write_outputs(b"new", exe, report, {})
            self.assertFalse(report.exists())
            self.assertEqual(exe.read_bytes(), b"keep")
            with self.assertRaises(ValueError):
                panes.write_outputs(b"new", Path(tmp) / "UV4.exe", report, {})

    def test_recorded_ansi_slots(self):
        manifest = json.loads((ROOT / "manifests/uv4_cn_rc8_manifest.json").read_text(encoding="utf8"))
        self.assertEqual(manifest["output_sha256"], build.RC8_SHA256)
        self.assertEqual(manifest["input_sha256"], panes.EXPECTED_INPUT_SHA256)
        self.assertEqual([(int(r["file_offset"], 16), r["original"], r["translation"])
                          for r in manifest["records"]], panes.ENTRIES)
        for offset, src, legacy in panes.ENTRIES:
            dst = panes.CURRENT_CAPTIONS.get(offset, legacy)
            catalog.validate_text(src, dst)
            self.assertLessEqual(len(dst.encode("gbk")), len(src.encode("ascii")))


@unittest.skipUnless(os.environ.get("UV4_ORIGINAL"), "需要本机原版 UV4_ORIGINAL")
class RealBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = Path(os.environ["UV4_ORIGINAL"]).read_bytes()
        cls.res, cls.report = build.build_resources(cls.original, catalog.read_catalog())

    def test_exact_images_and_ansi_scope(self):
        self.assertEqual(build.digest(self.res), build.RESOURCE_SHA256)
        out, report = panes.apply_captions(self.res)
        self.assertEqual(build.digest(out), build.ANSI_SHA256)
        self.assertEqual(len(out), len(self.original))
        self.assertEqual(len(self.report["targets"]), 324)
        self.assertEqual(self.report["resource_changed_bytes"], 118725)
        self.assertEqual(report["changed_byte_count"], 840)
        restored = bytearray(out)
        for start, source, _ in panes.ENTRIES:
            restored[start:start + len(source)] = source.encode("ascii")
        self.assertEqual(restored, self.res)

    def test_bad_slot_rejected(self):
        off, src, dst = panes.ENTRIES[0]
        for bad in [[(off + 1, src, dst)], [(off, src, "长" * 25)],
                    [(off, src, dst)] * 2, [(0, src, dst)]]:
            with self.subTest(bad=bad), mock.patch.object(panes, "ENTRIES", bad), self.assertRaises(ValueError):
                panes.apply_captions(self.res)

    def test_only_listed_label_positions_change(self):
        actual = {}
        for target in self.report["targets"]:
            if target["resource_type"] != "RT_DIALOG":
                continue
            off = target["offset"]
            old, new = [pe.parse_dialog_ast(data[off:off + target["size"]])
                        for data in (self.original, self.res)]
            self.assertEqual(old["header"], new["header"])
            for i, (a, b) in enumerate(zip(old["controls"], new["controls"], strict=True)):
                for field in ("id", "style", "exstyle", "window_class", "creation_data"):
                    self.assertEqual(a[field], b[field])
                if a["rect"] != b["rect"]:
                    self.assertEqual(a["rect"][1::2], b["rect"][1::2])
                    actual[target["resource_id"], i] = tuple(b["rect"][::2])
        self.assertEqual(actual, build.LABELS)


if __name__ == "__main__":
    unittest.main()
