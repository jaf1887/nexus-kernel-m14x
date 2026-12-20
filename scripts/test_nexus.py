"""Host checks. No kernel, mount, phone, privileged client or network required."""
import io
import zipfile
import json
import struct
import unittest

from nexus_profile import fragment, verify
from verify_artifact import checksums
from verify_build7 import linked, symvers, sha, REFERENCE, compare, image_exports, inventory, module


class Profiles(unittest.TestCase):
    def test_fragments(self):
        self.assertEqual(fragment("baseline"), {})
        self.assertEqual(fragment("battery"), fragment("eco"))
        self.assertEqual(fragment("storage-wbt"), fragment("storage"))
        self.assertEqual(fragment("balanced"), fragment("memory") | fragment("eco"))
        for name in ("zram-lz4", "zram-zstd", "turbo"):
            self.assertEqual(len(fragment(name)), 3)
        with self.assertRaises(ValueError):
            fragment("../unexpected")

    def test_reject_drift_and_dropped_settings(self):
        before = {"SECURITY_SELINUX": "y"}
        cfg = fragment("balanced")
        verify(before, before | cfg, cfg)
        for after in (before, cfg, before | cfg | {"HZ": "1000"}):
            with self.assertRaises(ValueError):
                verify(before, after, cfg)


class ABI(unittest.TestCase):
    def test_reference(self):
        ref = json.loads(REFERENCE.read_bytes())
        self.assertEqual(len(ref["modules"]), 298)
        self.assertEqual(len(ref["kernel"]), 7946)
        self.assertEqual(ref["kernel"]["module_layout"], 0x222dd63)
        self.assertEqual(len(ref["trees"]), 169)
        self.assertEqual(sum("/m14x/" in p and p.endswith(".dtbo") for p in ref["trees"]), 3)
        for key in ref:
            delta = compare(ref, ref | {key: {}})
            self.assertEqual(len(delta[key]), len(ref[key]))

    def test_bad_objects(self):
        with self.assertRaises(ValueError):
            module(b"not ELF")
        with self.assertRaises(ValueError):
            inventory([("test.dtbo", bytes(100))], {})

    def test_manifest(self):
        line = sha(b"test") + "  ./Image\n"
        for manifest in (line, "", line * 2, line.replace("Image", "absent"),
                         line.replace(line[:4], "abcd")):
            with zipfile.ZipFile(io.BytesIO(), "w") as z:
                z.writestr("Image", b"test")
                z.writestr("SHA256SUMS", manifest)
                if manifest == line:
                    checksums(z, False)
                else:
                    with self.assertRaises(ValueError):
                        checksums(z, False)

    def test_symvers(self):
        a = "0x1234 symbol vmlinux EXPORT_SYMBOL\n"
        b = "0x4321 other drivers/example EXPORT_SYMBOL\n"
        exports, kernel = symvers(a + b)
        self.assertEqual(kernel, {"symbol": 0x1234})
        self.assertEqual(exports["other"], 0x4321)
        with self.assertRaises(ValueError):
            symvers(a + b + a)

    def test_image(self):
        data = bytearray(128)
        data[56:60] = b"ARMd"
        struct.pack_into("<i", data, 68, 32)
        struct.pack_into("<I", data, 76, 0x1234)
        data[100:105] = b"test\0"
        self.assertEqual(image_exports(bytes(data), 64, 76), {"test": 0x1234})
        boundaries = """1000 T _text
1040 R __start___ksymtab
104c R __stop___ksymtab_gpl
104c R __start___kcrctab"""
        self.assertEqual(linked(data, boundaries), {"test": 0x1234})
        with self.assertRaises(ValueError):
            linked(data, boundaries.replace("104c R __start", "104d R __start"))
        struct.pack_into("<i", data, 68, -1)
        with self.assertRaises(ValueError):
            image_exports(bytes(data), 64, 76)
