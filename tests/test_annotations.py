# SPDX-License-Identifier: MIT
"""Structural imports must reject false extents and ambiguous REL coordinates."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from annotations import Index, dol_sections, ingest, rel_sections, splits, symbols, validate_metadata
from annotations import live_bindings


class AnnotationTests(unittest.TestCase):
    def metadata(self):
        declared, units = splits("Sections:\n\t.text type:code align:4\n\t.data type:data align:4\nsrc/a.cpp: comment:0\n\t.text start:0 end:0x20\n\t.data start:0 end:8\n")
        sections = [{**s, "start": 0, "size": 32 if i == 1 else 8, "index": i}
                    for i, s in enumerate(declared, 1)]
        entries = symbols("hello = .text:0x00000000; // type:function size:0x20 scope:global align:4 stripped\nvalue = .data:0x00000000; // type:object size:0x8 scope:local data:4byte noreloc\n")
        validate_metadata(sections, entries, units)
        return {"id": 7, "name": "example.rel", "coordinates": "section-relative",
                "sections": sections, "symbols": entries, "source_splits": units}

    def test_source_and_symbol_flags_retained(self):
        m = self.metadata()
        self.assertEqual(m["symbols"][0]["source_units"], ["src/a.cpp"])
        self.assertEqual(m["symbols"][0]["flags"], ["stripped"])
        self.assertEqual(m["symbols"][1]["data_kind"], "4byte")

    def test_rel_sections_do_not_share_offsets(self):
        index = Index({"modules": [self.metadata()]})
        self.assertEqual(index.lookup(7, ".text", 0)["symbols"][0]["name"], "hello")
        self.assertEqual(index.lookup(7, 2, 0)["symbols"][0]["name"], "value")
        with self.assertRaises(ValueError):
            index.lookup(7, None, 0)

    def test_symbol_and_split_extents_checked(self):
        m = self.metadata()
        m["symbols"][0]["size"] = 36
        with self.assertRaises(ValueError):
            validate_metadata(m["sections"], m["symbols"], m["source_splits"])
        m = self.metadata()
        m["source_splits"][0]["end"] = 36
        with self.assertRaises(ValueError):
            validate_metadata(m["sections"], m["symbols"], m["source_splits"])

    def test_unknown_attributes_fail_closed(self):
        with self.assertRaises(ValueError):
            symbols("x = .text:0x0; // type:function size:4 scope:global imaginary")
        with self.assertRaises(ValueError):
            splits("Sections:\n\t.text type:imaginary\n")

    def test_dol_section_mapping_and_file_bounds(self):
        data = bytearray(0x120)
        for offset, value in ((0, 0x100), (0x48, 0x80003100), (0x90, 32)):
            struct.pack_into(">I", data, offset, value)
        declared = [{"name": ".text", "kind": "code", "alignment": 4}]
        units = [{"source": "x.c", "section": ".text", "start": 0x80003100, "end": 0x80003120}]
        self.assertEqual(dol_sections(data, declared, units)[0]["index"], 0)
        struct.pack_into(">I", data, 0x90, 36)
        with self.assertRaises(ValueError):
            dol_sections(data, declared, units)

    def test_wrong_binary_identity_rejected_before_metadata(self):
        with tempfile.TemporaryDirectory(prefix="ww-annotation-test-") as directory:
            root = Path(directory)
            (root / "config/GZLE01").mkdir(parents=True)
            (root / "config/GZLE01/config.yml").write_text("object: sys/main.dol\nhash: " + "0" * 40 + "\nmodules: []\n")
            dol = root / "main.dol"
            dol.write_bytes(bytes(0x100))
            with patch("annotations.checked_checkout", return_value="test"):
                with self.assertRaisesRegex(ValueError, "binary identity mismatch"):
                    ingest(root, dol, root, lambda _: {})

    def test_live_address_translation_uses_section_binding(self):
        index = Index({"modules": [self.metadata()]})
        b = {"module_id": 7, "section": 1, "start": 0x81000000, "size": 32}
        result = index.absolute(0x81000004, [b])
        self.assertEqual(result["symbols"][0]["displacement"], 4)
        self.assertEqual(result["coordinate"], 4)
        with self.assertRaises(ValueError):
            index.absolute(0x81000004, [b, b])
        with self.assertRaises(ValueError):
            index.absolute(0x81000004, [{**b, "size": 64}])

    def test_rel_flags_and_unmapped_sections_rejected(self):
        data = bytearray(0x100)
        for offset, value in ((0, 7), (12, 4), (16, 0x40), (28, 3),
                              (0x48, 0x81), (0x4C, 32), (0x50, 0xA0), (0x54, 8)):
            struct.pack_into(">I", data, offset, value)
        m = self.metadata()
        sections = rel_sections(data, [{k: v for k, v in s.items() if k in ("name", "kind", "alignment")}
                                       for s in m["sections"]])
        self.assertEqual(sections[0]["index"], 1)
        struct.pack_into(">I", data, 0x58, 0xB0)
        with self.assertRaises(ValueError):
            rel_sections(data, m["sections"])
        struct.pack_into(">I", data, 0x58, 0)
        struct.pack_into(">I", data, 0x48, 0x80)
        with self.assertRaises(ValueError):
            rel_sections(data, m["sections"])

    def test_live_list_read_uses_actual_debug_protocol_and_rejects_cycles(self):
        index = Index({"modules": [self.metadata()]})
        header, table = 0x81000000, 0x81000100
        memory = {0x800030C8: header.to_bytes(4, "big")}
        data = bytearray(0x40)
        for offset, value in ((0, 7), (12, 3), (16, table)):
            struct.pack_into(">I", data, offset, value)
        memory[header] = data
        memory[table] = struct.pack(">6I", 0, 0, 0x81100001, 32, 0x81100100, 8)
        def request(port, command, **params):
            self.assertEqual(command, "read_ram")
            blob = memory[params["addr"]]
            self.assertEqual(len(blob), params["len"])
            # The integrated RecompCore machine publishes read_ram as data.
            return {"data": blob.hex()}
        self.assertEqual(len(live_bindings(request, 4381, index)), 2)
        struct.pack_into(">I", data, 4, header)
        with self.assertRaises(ValueError):
            live_bindings(request, 4381, index)


if __name__ == "__main__":
    unittest.main()
