"""Host checks. No kernel, mount, phone, privileged client or network required."""
import io
import json
import sqlite3
import struct
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import zipfile

from check_runs import Monitor, retry_delay
from measure_m14x import summarize
from nexus_profile import BASE_SHA, ROOT, check_baseline, fragment, verify
from verify_artifact import checksums
from verify_build7 import linked, symvers, sha, REFERENCE, compare, image_exports, inventory, module


class BackupCoverage(unittest.TestCase):
    def test_live_sizes_and_mapping_changes(self):
        from check_current_backup import PARTS, check_capacities
        names = sorted(PARTS | {"vbmeta_system"})
        links = {name: ("dm-" if name.endswith("_dlkm") else "sda") + str(i)
                 for i, name in enumerate(names)}
        table = "".join(f"8 {i} 64 {links[n]}\n" for i, n in enumerate(names))
        def read(cmd, path):
            if cmd == "cat":
                return table.encode()
            return ("/dev/block/" + links[path.split("/")[-1]]).encode()
        sizes = dict.fromkeys(PARTS, 65536)
        self.assertEqual(check_capacities(sizes, read), 65536)
        for bad in ({}, sizes | {"system_dlkm": 1}, sizes | {"boot": 65537}):
            with self.assertRaises(ValueError):
                check_capacities(bad, read)
        def changing(cmd, path):
            if cmd == "cat":
                links["boot"] = "sda99"
            return read(cmd, path)
        with self.assertRaisesRegex(ValueError, "mapping changed"):
            check_capacities(sizes, changing)
        links["boot"] = "dm-2"
        with self.assertRaisesRegex(ValueError, "unrecognized"):
            check_capacities(sizes, read)

    def test_descriptor_coverage(self):
        from types import SimpleNamespace
        import hashlib
        from check_current_backup import matches_hash
        row = SimpleNamespace(hash_algorithm="sha256", flags=0, salt=b"s", image_size=3,
                              digest=hashlib.sha256(b"sabc").digest())
        self.assertTrue(matches_hash(row, b"abc padding"))
        self.assertFalse(matches_hash(row, b"abd"))
        self.assertFalse(matches_hash(row, b"ab"))
        row.flags = 1
        self.assertFalse(matches_hash(row, b"abc"))


class PairRecovery(unittest.TestCase):
    def test_rollback(self):
        from check_pair_recovery import simulate
        from check_signed_pair import encode
        old = {"boot": b"old", "vendor_boot": b"init"}
        new = {"boot": b"new", "vendor_boot": b"test"}
        before = {k: sha(v) for k, v in old.items()}
        after = {k: sha(v) for k, v in new.items()}
        with zipfile.ZipFile(io.BytesIO(encode(new))) as z:
            self.assertTrue(all(i.create_system == 3 for i in z.infolist()))
        args = old, new, before, after
        self.assertEqual(simulate(*args), "candidate matched")
        for name in new:
            for offset in range(len(new[name])+1):
                self.assertEqual(simulate(*args, cut=(name, offset)), "original matched")
            self.assertEqual(simulate(*args, corrupt=name), "original matched")
            self.assertEqual(simulate(*args, corrupt="vendor_boot", restore_fault=name),
                             "recovery required")

    def test_reject_invalid_inputs(self):
        from check_pair_recovery import simulate
        pair = {"boot": b"abc", "vendor_boot": b"def"}
        hashes = {k: sha(v) for k, v in pair.items()}
        for bad in ({"boot": b"abc"}, pair | {"dtbo": b"x"}, pair | {"boot": b"abd"},
                    pair | {"vendor_boot": b""}):
            with self.assertRaises(ValueError):
                simulate(pair, bad, hashes, hashes)
        with self.assertRaises(ValueError):
            simulate(pair, pair, hashes | {"boot": "bad"}, hashes)


class NexusRebuild(unittest.TestCase):
    def test_independent_reproduction(self):
        from check_reproduction import compare
        a = {"run": 1, "artifact_sha256": "first", "sha": "revision"}
        b = dict(a, run=2, artifact_sha256="second")
        payload = {"Image": "kernel", "modules and trees": {"driver": "digest"}}
        compare(a, b, payload, payload)
        for record in (dict(b, run=1), dict(b, artifact_sha256="first"), dict(b, sha="other")):
            with self.assertRaises(ValueError):
                compare(a, record, payload, payload)
        for field in payload:
            with self.assertRaisesRegex(ValueError, field):
                compare(a, b, payload, payload | {field: "different"})

    def test_reuse_only_unchanged_host_driver_and_trees(self):
        from check_nexus_rebuild import HOST, compare
        old = {HOST: "reviewed", "other.ko": "previous", "m14.dtb": "tree"}
        self.assertEqual(compare(old, old), 0)
        self.assertEqual(compare(old, old | {"other.ko": "new"}), 1)
        for case in (old | {HOST: "new"}, old | {"m14.dtb": "different"},
                     old | {"extra.ko": "new"}, {HOST: "reviewed"}):
            with self.assertRaises(ValueError):
                compare(old, case)

    def test_incomplete_inventory(self):
        from check_nexus_rebuild import HOST, inventory
        for entries in ([], [(HOST, b"one"), (HOST, b"two")]):
            with patch("check_nexus_rebuild.files", return_value=entries):
                with self.assertRaises(ValueError):
                    inventory(None)


class SuperReview(unittest.TestCase):
    def fixture(self, overlap=False):
        from check_build20_super import MIB, NAMES
        import hashlib
        raw = bytearray(MIB)
        g = bytearray(52)
        struct.pack_into("<II", g, 0, 0x616c4467, 52)
        struct.pack_into("<III", g, 40, 65536, 2, 4096)
        g[8:40] = hashlib.sha256(g).digest()
        raw[4096:4148] = raw[8192:8244] = g
        t = bytearray(616)
        for i, name in enumerate(NAMES):
            struct.pack_into("<36s4I", t, i*52, name.encode(), 1, i, 1, 1)
            start = 2048 if overlap else (i+1)*2048
            struct.pack_into("<QIQI", t, 312+i*24, 2048, 0, start, 0)
        h = bytearray(128)
        struct.pack_into("<IHHI", h, 0, 0x414c5030, 10, 0, 128)
        struct.pack_into("<I", h, 44, len(t))
        struct.pack_into("<6I", h, 80, 0, 6, 52, 312, 6, 24)
        h[48:80] = hashlib.sha256(t).digest()
        h[12:44] = hashlib.sha256(h).digest()
        for i in range(12288, 12288+4*65536, 65536):
            raw[i:i+744] = h+t
        return raw

    def test_dzi1_comparison_rejects_drift(self):
        from types import SimpleNamespace
        from check_build20_super import NAMES, check_reference

        class Row:
            def __init__(self, name):
                self.partition_name = name
                self.flags = 0
                self.public_key = b"dev"
                self.rollback_index_location = 1

            def encode(self):
                return self.partition_name.encode()

        class Property:
            def encode(self):
                return b"prop"

        tool = SimpleNamespace(AvbChainPartitionDescriptor=Row, AvbPropertyDescriptor=Property)
        names = "boot vendor_boot recovery dtbo prism optics bootloader fld harx init_boot keystorage ldfw tzsw"
        rows = [Row(n) for n in names.split()+list(NAMES)] + [Property() for _ in range(6)]
        stock = [Row(n) for n in names.split()+list(NAMES)]
        trees = [n.encode() for n in sorted(NAMES)]
        check_reference(tool, rows, stock, rows, trees, b"dev")
        with self.assertRaisesRegex(ValueError, "key or rollback"):
            check_reference(tool, rows, stock, rows, trees, b"other")
        with patch.object(rows[3], "rollback_index_location", 9), self.assertRaises(ValueError):
            check_reference(tool, rows, stock, rows, trees, b"dev")
        with patch.object(rows[6], "encode", return_value=b"bad"), self.assertRaises(ValueError):
            check_reference(tool, rows, stock, rows, trees, b"dev")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            check_reference(tool, rows+[rows[0]], stock, rows, trees, b"dev")

    def test_super_corruption_and_overlap(self):
        from check_build20_super import layout, MIB
        data = self.fixture()
        self.assertEqual(layout(io.BytesIO(data))[0]["system"], (MIB, MIB))
        for pos in (4100, 12288+80, 12288+3*65536+500):
            damaged = data.copy()
            damaged[pos] ^= 1
            with self.assertRaises(ValueError):
                layout(io.BytesIO(damaged))
        with self.assertRaisesRegex(ValueError, "overlap"):
            layout(io.BytesIO(self.fixture(overlap=True)))

    def test_super_truncation_and_non_extent_changes(self):
        from check_build20_super import fixed_metadata, digest
        data = self.fixture()
        old = fixed_metadata(data)
        data[12288+440] ^= 1
        self.assertEqual(old, fixed_metadata(data))
        data[12288+584] ^= 1
        self.assertNotEqual(old, fixed_metadata(data))
        with self.assertRaisesRegex(ValueError, "truncated"):
            digest(io.BytesIO(b"short"), 0, 6)


class Build20Layout(unittest.TestCase):
    def test_physical_and_logical_paths(self):
        from check_build20_layout import block_path
        for part in ("system", "vendor", "odm", "product", "system_dlkm", "vendor_dlkm"):
            self.assertEqual(block_path(part), "/dev/block/mapper/" + part)
        for part in ("vbmeta_system", "super", "vendor_boot"):
            self.assertEqual(block_path(part), "/dev/block/by-name/" + part)
        with self.assertRaises(ValueError):
            block_path("../other")

    def test_extra_tree_coverage_comes_from_parent(self):
        from types import SimpleNamespace
        from check_build20_layout import LOGICAL, trees
        class Tree:
            def __init__(self, name):
                self.partition_name = name
        tool = SimpleNamespace(AvbHashtreeDescriptor=Tree)
        rows = [Tree(name) for name in LOGICAL + ("system_dlkm",)]
        with patch("check_build20_layout.parse", return_value=(None, None, rows, None)):
            required = {"system_dlkm", "vendor_dlkm"}
            actual = trees(tool, None, required.union(LOGICAL))
            self.assertEqual(required - actual.keys(), {"vendor_dlkm"})
            rows.append(Tree("system_dlkm"))
            with self.assertRaises(ValueError):
                trees(tool, None, required.union(LOGICAL))

    def test_first_stage_avb_flags(self):
        from check_build20_layout import avb_mounts
        rows = """odm /odm erofs ro wait,avb,logical,first_stage_mount
vendor_dlkm /vendor_dlkm erofs ro logical,first_stage_mount,avb=vbmeta_system
system /system erofs ro wait,logical,first_stage_mount # avb
boot /boot emmc defaults first_stage_mount,avb=boot
# product /product erofs ro wait,avb,logical,first_stage_mount"""
        self.assertEqual(avb_mounts(rows), {"odm", "vendor_dlkm"})
        for invalid in ("", "odm /odm erofs", "system /system erofs ro logical"):
            with self.assertRaises(ValueError):
                avb_mounts(invalid)

    def test_map_by_name_and_convert_kib(self):
        from check_build20_layout import capacities
        self.assertEqual(capacities("254 5 386112 dm-5", {"vendor": "/dev/block/dm-5"}),
                         {"vendor": 395378688})

    def test_reject_incomplete_or_ambiguous_mapping(self):
        from check_build20_layout import capacities
        for table, links in (("", {"vendor": "dm-5"}),
                             ("254 5 10 dm-5", {"odm": "dm-5", "vendor": "dm-5"}),
                             ("254 5 10 dm-5\n254 5 11 dm-5", {"vendor": "dm-5"})):
            with self.assertRaises(ValueError):
                capacities(table, links)

    def test_layout_includes_tree_and_optional_fec(self):
        from types import SimpleNamespace
        from check_build20_layout import extent
        row = SimpleNamespace(image_size=4096, tree_offset=4096, tree_size=4096,
                              fec_offset=12288, fec_size=4096)
        self.assertEqual(extent(row), 16384)
        row.fec_size = 0
        self.assertEqual(extent(row), 8192)


class DevelopmentChain(unittest.TestCase):
    class AvbChainPartitionDescriptor:
        def __init__(self, name, slot):
            self.partition_name = name
            self.rollback_index_location = slot
            self.flags = 0
            self.public_key = b"original"

    def setUp(self):
        self.rows = [self.AvbChainPartitionDescriptor(name, slot) for name, slot in
                     (("recovery", 6), ("dtbo", 7), ("optics", 13), ("prism", 12))]

    def test_csc_opt_in(self):
        from check_build20_chain import bind
        bind(self, self.rows, b"new")
        self.assertEqual([r.public_key for r in self.rows], [b"new"]*2 + [b"original"]*2)
        bind(self, self.rows, b"development", csc=True)
        self.assertTrue(all(r.public_key == b"development" for r in self.rows))

    def test_csc_missing_or_duplicate(self):
        from check_build20_chain import bind
        for rows in (self.rows[:-1], self.rows + [self.rows[-1]]):
            with self.assertRaises(ValueError):
                bind(self, rows, b"new", csc=True)

    def test_csc_flags_and_slot(self):
        from check_build20_chain import bind
        for field, value in (("flags", 1), ("rollback_index_location", 12)):
            with self.subTest(field=field), patch.object(self.rows[2], field, value):
                with self.assertRaises(ValueError):
                    bind(self, self.rows, b"new", csc=True)


class USBGuest(unittest.TestCase):
    def test_driver_order(self):
        from otg_guest import closure
        graph = {"xhci_exynos": ["phy", "host"], "host": ["phy"], "phy": []}
        self.assertEqual(closure(graph), ["phy", "host", "xhci_exynos"])
        for broken in ({"xhci_exynos": ["phy"]}, graph | {"phy": ["host"]}):
            with self.assertRaises(ValueError):
                closure(broken)

    def test_guest_failure_evidence(self):
        from otg_guest import report
        banner = b"Linux version 5.15.211-android13-8@jaf1887 test Run /init as init process "
        order = ["phy", "xhci_exynos"]
        with self.assertRaisesRegex(ValueError, "phy returned errno 14 after 0 loads"):
            report(banner + b"NEXUS-USB-FAIL 00 0014", order)
        for failure in (b"", b"NEXUS-USB-FAIL 99 0001", b"Kernel panic NEXUS-USB-LOADED",
                        b"NEXUS-USB-FAIL NEXUS-USB-LOADED"):
            with self.assertRaises(ValueError):
                report(banner + failure, order)
        with patch("builtins.print"):
            report(banner + b"NEXUS-USB-LOADED", order)


class BootReadiness(unittest.TestCase):
    def test_guest_requires_matching_kernel_and_ordered_userspace(self):
        from boot_smoke import check_console, MARKER
        banner = b"Linux version 5.15.211-android13-8@jaf1887 mock"
        init = b"Run /init as init process"
        good = banner + init + MARKER
        check_console(good)
        for bad in (banner, init + MARKER, banner + MARKER + init, banner + init,
                    good + b"Kernel panic", good + b"Oops:", b"BUG:" + good):
            with self.assertRaises(ValueError):
                check_console(bad)

    def test_android_progress_is_not_boot_success(self):
        from boot_smoke import android_report
        log = (b"init first stage started! init: Loaded kernel module "
               b"module verification failed Kernel panic - not syncing: "
               b"Attempted to kill init! exitcode=0x00000600")
        result = android_report(log)
        self.assertTrue(result["first_stage_started"])
        self.assertTrue(result["init_aborted"])
        self.assertTrue(result["panic"])
        self.assertEqual(result["module_load_messages"], 1)
        self.assertEqual(result["module_signature_warnings"], 1)
        self.assertFalse(result["android_boot_verified"])
        self.assertFalse(android_report(b"")["android_boot_verified"])

    def test_pair_requires_both_exact_payloads(self):
        from verify_otg20_signing import check_report
        pair = {"boot": ("boot.img", 100), "vendor_boot": ("vendor_boot.img", 90)}
        lines = [f"{n}: Successfully verified sha256 hash of {path} for image of {length} bytes"
                 for n, (path, length) in pair.items()]
        good = "\n".join(lines)
        check_report(good, pair)
        for bad in (lines[0], good + "\n" + lines[0], good.replace("90 bytes", "89 bytes"),
                    good.replace("vendor_boot.img", "other.img")):
            with self.assertRaises(ValueError):
                check_report(bad, pair)

    def test_signing_rehearsal_requires_enabled_verification(self):
        from verify_otg20_signing import check_metadata
        good = ("Algorithm: SHA256_RSA4096\nFlags: 0\nPartition Name: boot\n"
                "Flags: 0\nDigest: " + "a" * 64)
        check_metadata(good, ["boot"])
        for bad in (good.replace("Flags: 0", "Flags: 3", 1), good[:-1],
                    good.replace("boot", "other"), good.replace("SHA256_RSA4096", "NONE")):
            with self.assertRaises(ValueError):
                check_metadata(bad, ["boot"])


class SigningInputs(unittest.TestCase):
    def test_kernel_delta(self):
        from assemble_otg20 import PAGE, verify_delta
        header = bytearray(PAGE)
        struct.pack_into("<I", header, 8, 3)
        old = bytes(header) + b"old" + bytes(PAGE - 3)
        struct.pack_into("<I", header, 8, 4)
        new = bytes(header) + b"test" + bytes(PAGE - 4)
        verify_delta("boot.img", old, new, b"test")
        for bad in (old, new[:-1], new[:-1] + b"x", b"x" + new[1:]):
            with self.assertRaises(ValueError):
                verify_delta("boot.img", old, bad, b"test")

    def test_vendor_fragment_growth(self):
        from assemble_otg20 import PAGE, verify_delta

        def sample(fragment):
            header = bytearray(PAGE)
            body = b"platform" + fragment
            struct.pack_into("<I", header, 24, len(body))
            struct.pack_into("<I", header, 2100, 3)
            struct.pack_into("<III", header, 2112, 216, 2, 108)
            table = bytearray(PAGE)
            struct.pack_into("<III", table, 108, len(fragment), 8, 3)
            return (bytes(header) + body + bytes(-len(body) % PAGE)
                    + b"dtb" + bytes(PAGE - 3) + table + b"config")

        old = sample(b"old")
        fragment = b"x" * PAGE
        new = sample(fragment)
        verify_delta("vendor_boot.img", old, new, fragment)
        for offset in (24, PAGE, PAGE + 8, PAGE * 3, PAGE * 4 + 108, len(new) - 1):
            bad = bytearray(new)
            bad[offset] ^= 1
            with self.assertRaises(ValueError):
                verify_delta("vendor_boot.img", old, bad, fragment)


class OTGFragment(unittest.TestCase):
    @staticmethod
    def record(name, data=b""):
        header = bytearray(b"070701" + b"0" * 104)
        header[54:62] = f"{len(data):08X}".encode()
        header[94:102] = f"{len(name)+1:08X}".encode()
        header += name + bytes(1)
        return bytes(header) + bytes(-len(header) % 4) + data + bytes(-len(data) % 4)

    def test_private_fragment_roundtrip(self):
        from stage_otg20 import TARGET, locate, replace
        host = self.record(TARGET, b"old")
        others = b"".join(self.record(f"{i}.ko".encode(), b"body") for i in range(296))
        trailer = self.record(b"TRAILER!!!")
        data = host + others + trailer
        changed = replace(data, b"new driver", sha(b"old"))
        self.assertEqual(changed, self.record(TARGET, b"new driver") + others + trailer)
        self.assertEqual(replace(changed, b"old", sha(b"new driver")), data)
        with self.assertRaises(ValueError):
            replace(data, b"new", sha(b"wrong"))
        for malformed in (data[:-5], data + b"extra", host + data, others + trailer,
                          host + trailer, b"broken" + data):
            with self.assertRaises(ValueError):
                locate(malformed)


class CurrentBackup(unittest.TestCase):
    def test_backup_kernel_identity(self):
        from check_current_backup import check_identity
        manifest = {"type": "raw", "kernelVersion": "5.15.211 #1 SMP"}
        check_identity(manifest, "5.15.211", "#1 SMP")
        for release, version in (("5.15.189", "#1 SMP"), ("5.15.211", "#2 SMP")):
            with self.assertRaises(ValueError):
                check_identity(manifest, release, version)

    def test_backup_embedded_config(self):
        from check_current_backup import check_image
        import gzip
        image = bytearray(64)
        image[56:60] = b"ARMd"
        image += b"Linux version example build IKCFG_ST" + gzip.compress(b"config") + b"IKCFG_ED"
        boot = bytearray(4096)
        boot[:8] = b"ANDROID!"
        struct.pack_into("<I", boot, 8, len(image))
        struct.pack_into("<I", boot, 40, 4)
        data = bytes(boot + image)
        check_image(data, "example", b"config")
        for blob, release, config in ((data, "other", b"config"), (data, "example", b"stale"),
                                      (data[:-1], "example", b"config")):
            with self.assertRaises(ValueError):
                check_image(blob, release, config)


class OTGReview(unittest.TestCase):
    def test_footer_bounds(self):
        from check_otg20 import has_header
        data = bytearray(1024)
        data[-64:-60] = b"AVBf"
        struct.pack_into(">QQQ", data, 1024 - 52, 128, 256, 256)
        self.assertFalse(has_header(data))
        data[256:260] = b"AVB0"
        self.assertTrue(has_header(data))
        struct.pack_into(">Q", data, 1024 - 36, 705)
        self.assertFalse(has_header(data))
        self.assertFalse(has_header(b""))

    def test_only_host_replaced(self):
        from check_otg20 import HOST, substitute
        info = {"name": HOST, "depends": "phy"}
        original = (info, {"module_layout": 42})
        drivers = {HOST: original, "phy": object()}
        exports = {"host": (HOST, 1)}
        replacement = (info | {"vermagic": "new"}, original[1])
        result = substitute(drivers, exports, replacement, exports)
        self.assertIs(result["phy"], drivers["phy"])
        self.assertIs(result[HOST], replacement)
        self.assertIs(drivers[HOST], original)
        for bad in ((info, {}), (info | {"depends": ""}, original[1]),
                    (info | {"name": "other"}, original[1])):
            with self.assertRaises(ValueError):
                substitute(drivers, exports, bad, exports)
        for bad in ({}, {"host": (HOST, 2)}, {"host": ("other", 1)}):
            with self.assertRaises(ValueError):
                substitute(drivers, exports, replacement, bad)

    def test_incomplete_manifest(self):
        from check_otg20 import check_backup
        with patch("pathlib.Path.read_bytes", return_value=b'{"hashAlgorithm":"SHA-256","hashes":{}}'):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                check_backup(ROOT)


class Profiles(unittest.TestCase):
    def test_otg_uses_normal_enumeration(self):
        lines = (ROOT / "patches/m14x-xhci-otg.patch").read_text().splitlines()
        self.assertEqual(lines[:2], ["--- a/drivers/usb/host/xhci-exynos.c",
                                     "+++ b/drivers/usb/host/xhci-exynos.c"])
        removed = "\n".join(line[1:] for line in lines[2:] if line.startswith("-"))
        for hcd in ("main_hcd", "shared_hcd"):
            self.assertIn(f"hdev = xhci->{hcd}->self.root_hub;", removed)
        for access in ("usb_get_intfdata(hdev->actconfig->interface[0])",
                       "hub->ports[0]", "port_dev->quirks |= USB_PORT_QUIRK_FAST_ENUM"):
            self.assertEqual(removed.count(access), 2)
        added = [line[1:].strip() for line in lines[2:] if line.startswith("+")]
        self.assertTrue(all(line.startswith(("/*", "*")) for line in added))

    def test_otg_nexus_only(self):
        recipe = (ROOT / "scripts/configure-dzi1.sh").read_text()
        block = recipe.split('if [[ "$profile" == recore85-lz4-nexus ]]; then', 1)[1].split("\n    fi", 1)[0]
        name = "patches/m14x-xhci-otg.patch"
        self.assertEqual(recipe.count(name), 2)
        self.assertEqual(block.count(name), 2)
        self.assertIn('apply --check "$PWD/' + name + '"', block)
        self.assertIn('apply "$PWD/' + name + '"', block)

    def test_source_isolation(self):
        workflow = (ROOT / ".github/workflows/jaf-run130-pinned.yml").read_text(encoding="utf8")
        self.assertIn("BAKASU_SHA: " + BASE_SHA, workflow)
        self.assertNotIn("- bakasu-35307", workflow)
        with self.assertRaisesRegex(ValueError, "source revision"):
            check_baseline(b"", "dca70aefe5dc9e3abc09f2998ac643ffc83fd60f")
        with self.assertRaisesRegex(ValueError, "baseline drift"):
            check_baseline(b"CONFIG_UNEXPECTED=y", BASE_SHA)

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

class Actions(unittest.TestCase):
    def setUp(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.monitor = Monitor(db)

    @patch("check_runs.time.sleep")
    @patch("check_runs.time.time")
    def test_rolling_budget(self, now, sleep):
        clock = [1000.0]
        now.side_effect = lambda: clock[0]
        sleep.side_effect = lambda delay: clock.__setitem__(0, clock[0] + delay)
        other = Monitor(self.monitor.db)
        for i in range(41):
            (other if i % 2 else self.monitor).reserve()
        self.assertGreater(clock[0], 1060)

    @patch("check_runs.urllib.request.urlopen")
    @patch("check_runs.time.sleep")
    @patch("check_runs.time.time")
    def test_rate_limit(self, now, sleep, request):
        clock = [0.]
        now.side_effect = lambda: clock[0]
        sleep.side_effect = lambda delay: clock.__setitem__(0, clock[0] + delay)
        request.side_effect = HTTPError("", 429, "", {}, None)
        with self.assertRaises(HTTPError):
            self.monitor.request("42")
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [2, 4, 8, 16])
        self.assertEqual(request.call_count, 5)
        err = HTTPError("", 403, "", {}, None)
        self.assertIsNone(retry_delay(err, 1, 0))
        err.headers["Retry-After"] = "120"
        self.assertEqual(retry_delay(err, 1, 0), 120)
        err.headers["Retry-After"] = "Thu, 01 Jan 1970 00:02:00 GMT"
        self.assertEqual(retry_delay(err, 1, 30), 90)
        err.headers.update({"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "170"})
        self.assertEqual(retry_delay(err, 1, 30), 141)

    def test_checkpoint_per_attempt(self):
        run = dict(id=42, head_sha="abc", display_title="test", run_attempt=1,
                   status="completed", conclusion="success", updated_at="now", html_url="")
        files = dict(total_count=1, artifacts=[dict(id=1, name="test")])
        with patch.object(self.monitor, "request", side_effect=[
                run, files, run, run | {"run_attempt": 2}, files]) as request:
            self.monitor.check(42)
            self.assertEqual(self.monitor.check(42)["artifacts"][0]["id"], 1)
            self.assertEqual(self.monitor.check(42)["run_attempt"], 2)
            self.assertEqual(request.call_count, 5)

class Measurements(unittest.TestCase):
    start = """kernel=test
selinux=Enforcing
encryption=encrypted
/proc/uptime
100.00 0
/proc/pressure/memory
some avg10=0 avg60=0 avg300=0 total=200
/sys/class/power_supply/battery/charge_counter
3000000
/sys/class/power_supply/battery/status
Discharging
/sys/block/zram0/comp_algorithm
[lzo-rle] lz4
/proc/vmstat
pswpout 420
"""
    end = (start.replace("100.00", "3700.00").replace("3000000", "2960000")
           .replace("total=200", "total=300").replace("420", "430"))

    def test_observed_deltas(self):
        stats = summarize(self.start, self.end)
        self.assertEqual(stats["mean_discharge_mA"], 40)
        self.assertEqual(stats["delta"], {"psi_memory_some_us": 100, "pswpout": 10})

    def test_inconclusive_charge(self):
        for end in (self.end.replace("Discharging", "Charging"),
                    self.end.replace("2960000", "3000000"),
                    self.end.replace("2960000", "unavailable")):
            self.assertIsNone(summarize(self.start, end)["mean_discharge_mA"])

    def test_refuse_mixed_samples(self):
        for end in (self.start, self.end.replace("430", "12"),
                    self.end.replace("Enforcing", "Permissive"),
                    self.end.replace("encrypted", "unencrypted"),
                    self.end.replace("test", "other"),
                    self.end.replace("[lzo-rle] lz4", "lzo-rle [lz4]")):
            with self.assertRaises(ValueError):
                summarize(self.start, end)

class Dzi1(unittest.TestCase):
    def test_compiler_fields_only(self):
        from dzi1 import effective_digest
        control = b"CONFIG_SECURITY_SELINUX=y\nCONFIG_CLANG_VERSION=180103\n"
        self.assertEqual(effective_digest(control),
                         effective_digest(control.replace(b"180103", b"230108")))
        for change in (control.replace(b"=y", b"=n"), control + b"CONFIG_EXTRA=y\n"):
            self.assertNotEqual(effective_digest(control), effective_digest(change))

    def test_source_and_workflow(self):
        from dzi1 import BAKASU, PROFILE, SOURCE
        recipe = (ROOT / "scripts/configure-dzi1.sh").read_text()
        workflow = (ROOT / ".github/workflows/jaf-run130-pinned.yml").read_text(encoding="utf8")
        for pin in (BAKASU, SOURCE):
            self.assertIn(pin, recipe)
        self.assertIn("- " + PROFILE, workflow)
        self.assertEqual(workflow.count("if: inputs.optimization_profile != '" + PROFILE + "'"), 4)
        self.assertIn("--disable KSU_SUSFS", recipe)


class Packaging(unittest.TestCase):
    def test_rejected_evidence(self):
        from package_dzi1 import PROFILE, reviewed_image
        for status in ("failure", "success"):
            state = dict(profile=PROFILE, conclusion=status, offline_recheck="passed",
                         artifact_sha256=sha(b"original" if status == "success" else b"bad"))
            with self.assertRaises(ValueError):
                reviewed_image(b"bad", state)

    def test_unapproved_installer(self):
        from package_dzi1 import assemble, installer
        with self.assertRaises(ValueError):
            installer(b"modified", b"old", b"new")
        with self.assertRaises(ValueError):
            assemble(b"wrong template", b"new")


class StockDrivers(unittest.TestCase):
    def test_versioned_dependencies(self):
        from audit_dzi1_stock import compare as check
        info = {"depends": "bridge-driver", "vermagic": "old SMP modversions arm64"}
        refs = {"module_layout": 1, "helper": 2}
        drivers = {"consumer": (info, refs),
                   "bridge_driver": (info | {"depends": ""}, {"module_layout": 1})}
        stock = {"module_layout": 1}
        exports = {"helper": ("bridge_driver", 2)}
        magic = "new SMP modversions arm64"
        self.assertEqual(check(drivers, exports, stock, stock, magic), (2, 1))
        for table, candidate, version in [
            ({}, stock, magic),
            ({"helper": ("bridge_driver", 3)}, stock, magic),
            ({"helper": ("wrong_provider", 2)}, stock, magic),
            (exports, {"module_layout": 4}, magic),
            (exports, stock | {"helper": 2}, magic),
            (exports, stock, "new UP modversions arm64"),
        ]:
            with self.assertRaises(ValueError):
                check(drivers, table, stock, candidate, version)
        with self.assertRaises(ValueError):
            check({"consumer": drivers["consumer"]}, exports, stock, stock, magic)


class Firmware(unittest.TestCase):
    def test_incomplete_and_mixed(self):
        from check_dzi1_firmware import STOCK, status
        match = dict.fromkeys(STOCK, "DZI1")
        self.assertEqual(status(match), 0)
        self.assertEqual(status(match | {"init_boot.img": "missing"}), 3)
        self.assertEqual(status(match | {"dtbo.img": "ReCore-Revamp 8.5"}), 2)
        self.assertEqual(status({"boot.img": "DZI1"}), 3)

    def test_recovery_backup_is_never_trimmed(self):
        import tempfile
        import check_dzi1_firmware as fw
        with tempfile.TemporaryDirectory() as folder, patch.multiple(
                fw, STOCK={"boot.img": (5, sha(b"stock"))},
                PORT={"boot.img": sha(b"rom")}, PORT_LENGTH={"boot.img": 3}):
            root = ROOT / folder
            backup = root / "boot.emmc.win"
            for data, label in [(b"rom", "ReCore-Revamp 8.5"),
                                (b"rom\0\0", "ReCore prefix, zero tail"),
                                (b"romXY", "ReCore prefix, nonzero tail"),
                                (b"bad", "short or encoded image")]:
                backup.write_bytes(data)
                self.assertEqual(fw.inspect(root), {"boot.img": label})
                self.assertEqual(fw.status(fw.inspect(root)), 2)
            backup.write_bytes(b"stock")
            self.assertEqual(fw.status(fw.inspect(root)), 0)
            (root / "boot.img").write_bytes(b"stock")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                fw.inspect(root)
            with zipfile.ZipFile(root / "backup.zip", "w") as z:
                z.writestr("boot.emmc.win", b"stock")
                z.writestr("./boot.img", b"other")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                fw.inspect(root / "backup.zip")

    def test_reject_duplicate_or_oversize(self):
        import tempfile
        from check_dzi1_firmware import inspect
        with tempfile.TemporaryDirectory() as d:
            path = ROOT / d / "test.zip"
            with zipfile.ZipFile(path, "w") as f:
                f.writestr("boot.img", b"test")
                f.writestr("./boot.img", b"test")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                inspect(path)
            with zipfile.ZipFile(path, "w") as f:
                f.writestr("boot.img", b"test")
                f.writestr("other/dtbo.img", b"ignored")
            with patch("check_dzi1_firmware.STOCK", {"boot.img": (3, ""), "dtbo.img": (3, "")}):
                self.assertEqual(inspect(path), {"boot.img": "oversize", "dtbo.img": "missing"})


class RecoreBoot(unittest.TestCase):
    def setUp(self):
        self.boot = bytearray(8192)
        self.boot[:8] = b"ANDROID!"
        struct.pack_into("<9I", self.boot, 8, 4096, 0, 0, 1584, 0, 0, 0, 0, 4)
        self.boot[4096+56:4096+60] = b"ARMd"

    def test_preserve_header(self):
        from recore85_trial import kernel, trial
        self.boot[44:47] = b"abc"
        image = self.boot[4096:4300]
        data = trial(bytes(self.boot), bytes(image))
        self.assertEqual(kernel(data), image)
        self.assertEqual(data[12:4096], self.boot[12:4096])
        self.assertFalse(any(data[4300:]))

    def test_reject_unreviewed_layout(self):
        from recore85_trial import kernel, trial
        for offset in (0, 12, 20, 24, 40, 1580, 1584, 4096+56):
            broken = self.boot.copy()
            broken[offset] ^= 1
            with self.assertRaises(ValueError):
                kernel(broken)
        with self.assertRaises(ValueError):
            trial(bytes(self.boot), bytes(4097))
        struct.pack_into("<I", self.boot, 8, 4095)
        self.boot[-1] = 1
        with self.assertRaises(ValueError):
            kernel(self.boot)


class ReCoreUSB(unittest.TestCase):
    def setUp(self):
        import gzip
        from check_recore85 import RELEASE, TARGET
        self.cfg = b'CONFIG_SCSC_AP_INTERFACE_NAME="swlan0"\n'
        self.data = {("getprop", k): v.encode() for k, v in TARGET.items()}
        self.data.update({
            ("uname", "-r"): RELEASE.encode(),
            ("cat", "/proc/config.gz"): gzip.compress(self.cfg),
            ("cat", "/proc/modules"): b"driver 12 0 - Live 0x0\n",
            ("getenforce",): b"Enforcing",
            ("getprop", "ro.crypto.state"): b"unsupported",
            ("getprop", "ro.boot.flash.locked"): b"",
            ("getprop", "ro.boot.vbmeta.device_state"): b"",
            ("getprop", "ro.boot.verifiedbootstate"): b"",
        })

    def report(self):
        from check_recore85 import compare
        return compare(self.cfg, self.cfg.replace(b"swlan0", b"wlan1"),
                       {"driver": set()}, lambda *args: self.data[args])

    def test_report_never_authorizes(self):
        result = self.report()
        self.assertEqual(result["review_differences"], ["SCSC_AP_INTERFACE_NAME"])
        for key in ("encryption_reported", "unlock_reported", "flash_approved",
                    "installed_partitions_verified", "module_binaries_verified"):
            self.assertFalse(result[key])
        self.assertNotIn("swlan0", json.dumps(result))
        self.assertNotIn("driver", json.dumps(result))

    def test_android_lock_properties_never_prove_physical_state(self):
        for fields, report in (
                ((b"1", b"locked", b"green"), "locked/green"),
                ((b"0", b"unlocked", b"orange"), "unlocked/orange"),
                ((b"0", b"locked", b"green"), "inconsistent or unknown"),
                ((b"0", b"", b""), "incomplete")):
            for key, value in zip(("flash.locked", "vbmeta.device_state", "verifiedbootstate"), fields):
                self.data["getprop", "ro.boot." + key] = value
            result = self.report()
            self.assertEqual(result["android_boot_report"], report)
            self.assertEqual(result["unlock_reported"], report == "unlocked/orange")
            self.assertFalse(result["physical_lock_verified"])
            self.assertFalse(result["flash_approved"])

    def test_spoof_support_is_not_activation(self):
        from check_recore85 import boot_evidence
        setting = b"CONFIG_KSU_SUSFS_SPOOF_CMDLINE_OR_BOOTCONFIG"
        for value, expected in ((b"=y", True), (b"=n", False), (b"=yes", False)):
            result = boot_evidence(setting + value, lambda *args: self.data[args])
            self.assertEqual(result["bootconfig_spoof_support"], expected)
            self.assertFalse(result["physical_lock_verified"])

    def test_usb_driver_graph(self):
        from check_recore85 import graph, verify_holders
        providers = [{"name": "provider_a", "depends": ""},
                     {"name": "consumer", "depends": "provider-a"}]
        expected = graph(providers)
        rows = [b"provider_a 12 1 consumer,[permanent], Live 0".split(), b"consumer 12 0 - Live 0".split()]
        self.assertEqual(verify_holders(rows, expected), 1)
        for holders in (b"-", b"consumer,consumer,", b"other,", b"provider_a,"):
            rows[0][3] = holders
            with self.assertRaises(ValueError):
                verify_holders(rows, expected)
        for malformed in (providers[1:], providers + providers):
            with self.assertRaises(ValueError):
                graph(malformed)

    def test_usb_rejects_drift(self):
        import gzip
        for key, value in [(("getprop", "ro.bootloader"), b""),
                           (("uname", "-r"), b"other"),
                           (("cat", "/proc/config.gz"), gzip.compress(b"other")),
                           (("cat", "/proc/modules"), b"other 12 0 - Live 0x0"),
                           (("cat", "/proc/modules"), b"driver 12 0 - Loading 0x0")]:
            with self.subTest(key=key), patch.dict(self.data, {key: value}):
                with self.assertRaises(ValueError):
                    self.report()


class CombinedReCore(unittest.TestCase):
    def test_profile_choices(self):
        from recore_profile import options
        for codec in ("lz4", "zstd"):
            settings = options("recore85-" + codec)
            self.assertEqual(len(settings), 8)
            self.assertEqual(settings["ZRAM_DEF_COMP"], '"' + codec + '"')
            self.assertEqual(settings["SCSC_AP_INTERFACE_NAME"], '"swlan0"')
            self.assertEqual(settings["BLOCK_LEGACY_AUTOLOAD"], "y")
            self.assertEqual(settings["DISABLE_LOCKSCREEN_USB_RESTRICTION"], "n")
            self.assertFalse(set(settings) & (fragment("turbo").keys() | fragment("storage").keys()))
            self.assertFalse(any(k.startswith("KSU") for k in settings))
        with self.assertRaises(ValueError):
            options("recore85-other")

    def test_combined_requires_exact_delta(self):
        from recore_profile import check, options
        from dzi1 import check_config, check_image
        settings = options("recore85-lz4")
        before = {k: "y" if v == "n" else "n" for k, v in settings.items()}
        before["SECURITY_SELINUX"] = "y"

        def encode(values):
            return "".join(f"CONFIG_{k}={v}\n" for k, v in values.items()).encode()

        baseline, result = encode(before), encode(before | settings)
        with self.assertRaises(ValueError):
            check_config(result)
        with self.assertRaises(ValueError):
            check(baseline, result, "recore85-lz4")
        with self.assertRaises(ValueError):
            check_image(result, b"", profile="recore85-lz4")
        with patch("recore_profile.check_config") as authenticate:
            check(baseline, result, "recore85-lz4")
            authenticate.assert_called_once_with(baseline)
            with self.assertRaises(ValueError):
                check(baseline, result, "recore85-zstd")
            with self.assertRaises(ValueError):
                check(baseline, encode(before | settings | {"SECURITY_SELINUX": "n"}),
                      "recore85-lz4")

    def test_recore_image_identity(self):
        import gzip
        from dzi1 import check_image
        cfg = b"CONFIG_SECURITY_SELINUX=y\n"
        header = bytes(56) + b"ARMdLinux version 5.15.211-android13-8@jaf1887 "
        image = header + b"IKCFG_ST" + gzip.compress(cfg) + b"IKCFG_ED "
        args = dict(profile="recore85-lz4", baseline=b"test")
        with patch("recore_profile.check"):
            name = "v4.2.0-rc3-dca70aef@BakaSU"
            self.assertEqual(check_image(cfg, image + name.encode() + b"\0", **args), name)
            with self.assertRaisesRegex(ValueError, "identity"):
                check_image(cfg, image + b"v4.1.0-dca70aef@BakaSU\0", **args)

    def test_trial_origin(self):
        from recore85_trial import verify_origin
        revision, profile = "a" * 40, "recore85-lz4"
        with zipfile.ZipFile(io.BytesIO(), "w") as z:
            z.writestr("builder-revision.txt", revision + "\n")
            z.writestr("optimization-profile.txt", profile + "\n")
            verify_origin(z, revision, profile)
            for sha1, name in [(revision[:7], profile), ("b" * 40, profile),
                               (revision, "recore85-zstd"), (revision, "dzi1-35307")]:
                with self.assertRaises(ValueError):
                    verify_origin(z, sha1, name)


class ReCoreImageAudit(unittest.TestCase):
    def test_reject_wrong_vendor_before_unpack(self):
        from audit_recore18 import drivers_from_vendor
        with self.assertRaisesRegex(ValueError, "vendor image"):
            drivers_from_vendor(b"other")

    def test_diagnostic_rejects_unreported_changes_and_kernel_drift(self):
        from audit_recore18 import check_delta
        reference = json.loads(REFERENCE.read_bytes())
        for group in ("kernel", "trees", "modules"):
            altered = reference | {group: {}}
            with self.assertRaises(ValueError):
                check_delta(altered, {k: [] for k in reference})
            if group != "modules":
                with self.assertRaises(ValueError):
                    check_delta(altered, compare(reference, altered))

    def test_late_module_is_pinned_and_cannot_replace_a_driver(self):
        import audit_recore18 as a
        with self.assertRaisesRegex(ValueError, "wrong DZI1"):
            a.with_booster({}, b"other")
        fixture = ({"name": "input_booster_lkm"}, {})
        with patch.object(a, "BOOSTER", sha(b"fixture")), patch.object(a, "module", return_value=fixture):
            drivers = a.with_booster({}, b"fixture")
            self.assertEqual(drivers["input_booster_lkm"], fixture)
            with self.assertRaisesRegex(ValueError, "duplicate"):
                a.with_booster(drivers, b"fixture")


class Manager20Update(unittest.TestCase):
    def test_arm64_manager(self):
        from check_manager20 import require_arm64
        abi = "native-code: 'arm64-v8a'"
        require_arm64(abi)
        for bad in ("", abi + " 'x86'", "native-code: 'x86'", abi + "\n" + abi):
            with self.assertRaises(ValueError):
                require_arm64(bad)

    def test_update_conflicts(self):
        from check_manager20 import compare
        candidate = (35307, b"nexus")
        self.assertEqual(compare(candidate, candidate), [])
        self.assertEqual(compare((35306, b"nexus"), candidate), [])
        self.assertEqual(compare((35347, b"upstream"), candidate),
                         ["different signing certificates", "version downgrade"])
        self.assertEqual(compare((35307, b"other"), candidate), ["different signing certificates"])

    def test_strict_package_and_path(self):
        from check_manager20 import base_path, version
        line = "package: name='com.resukisu.resukisu' versionCode='35307'"
        self.assertEqual(version(line), 35307)
        with self.assertRaises(ValueError):
            version(line.replace("resukisu", "other"))
        good = "package:/data/app/~~X-/com.resukisu.resukisu-A==/base.apk"
        self.assertEqual(base_path(good), good[8:])
        for bad in ("", good+";id", good+"\n"+good, good.replace("~~X-", "..")):
            with self.assertRaises(ValueError):
                base_path(bad)


class ManagerSigner(unittest.TestCase):
    def test_scheme_and_trust_are_independent(self):
        import check_manager18 as checker
        evidence = "\n".join(f"Verified using {version} scheme (test): {value}"
                             for version, value in [("v1", "false"), ("v2", "true"),
                                                    ("v3", "false"), ("v3.1", "false"),
                                                    ("v4", "true")])
        with patch.object(checker, "certificate", return_value=b"fixture"):
            extra = evidence.replace("v3 scheme (test): false", "v3 scheme (test): true")
            self.assertEqual(checker.signing_issues(extra), ["untrusted signer", "unsupported v3"])
            with patch.multiple(checker, SIZE=7, EXPECTED=sha(b"fixture")):
                self.assertEqual(checker.signing_issues(evidence), [])
                self.assertEqual(checker.signing_issues(extra), ["unsupported v3"])
                for malformed in (evidence.split("\n", 1)[1], evidence + "\n" + evidence):
                    with self.assertRaises(ValueError):
                        checker.signing_issues(malformed)

    def test_requires_verified_single_signer_and_matching_der(self):
        from check_manager18 import certificate
        evidence = ("Verified using v2 scheme (APK Signature Scheme v2): true\n"
                    "Number of signers: 1\nSigner #1 certificate SHA-256 digest: "
                    + sha(b"test") + "\n-----BEGIN CERTIFICATE-----\ndGVzdA==\n"
                    "-----END CERTIFICATE-----\n")
        self.assertEqual(certificate(evidence), b"test")
        for altered in (evidence.replace("true", "false"), evidence * 2,
                        evidence.replace("dGVzdA==", "dGVzdDE="),
                        evidence.replace("signers: 1", "signers: 2")):
            with self.assertRaises(ValueError):
                certificate(altered)


class Project24Review(unittest.TestCase):
    def test_release_drift(self):
        from review_project24 import changes
        assets = {"kernel.zip": "sha256:a", "manager.apk": "sha256:b"}
        release = dict(tag="r3", target="abc", assets=assets)
        self.assertEqual(changes(release, "r3", "abc", assets), [])
        release.update(target="other", assets={"kernel.zip": None, "extra": None})
        self.assertEqual(changes(release, "r3", "abc", assets),
                         ["tag target", "extra", "kernel.zip", "manager.apk"])

    def test_review_records_missing_schedule_and_prerelease(self):
        from review_project24 import review
        progress = json.loads((ROOT / "PROGRESS.json").read_bytes())
        baseline = progress["daily_review"]
        nexus = progress["github_dzi1"]

        def rows(key, tag, target):
            assets = [{"name": k, "digest": v} for k, v in baseline[key + "_assets"].items()]
            item = dict(draft=False, tag_name=tag, assets=assets, prerelease=True, html_url="url")
            return [[dict(draft=True), item], {"object": {"sha": target}}]

        answers = rows("project24", baseline["project24_tag"], baseline["project24_head"])
        answers += rows("nexus", nexus["tag"], nexus["target"])
        answers += [[{"sha": baseline["project24_head"]}], {"workflow_runs": []},
                    {"workflow_runs": []}]
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        with patch.object(Monitor, "request", side_effect=answers) as fetch:
            result = review(db, progress)
        self.assertIn("event=schedule", fetch.call_args.args[0])
        self.assertEqual(result["legacy_schedule"]["status"], "no runs")
        self.assertFalse(result["nexus"]["changes"])
        self.assertEqual(db.execute("SELECT count(*) FROM release_checks").fetchone()[0], 5)


class NexusPair(unittest.TestCase):
    def test_single_signer_only(self):
        import nexus_pair as n
        from recore_profile import options
        self.assertEqual(options(n.PROFILE), options("recore85-lz4"))
        cfg = b"# CONFIG_KSU_MULTI_MANAGER_SUPPORT is not set\n"
        image = n.NEXUS.encode() + b"\0"
        n.check_pair(cfg, image)
        for data, payload in [(b"", image), (cfg, b""), (cfg, image + n.UPSTREAM.encode()),
                              (cfg + b"CONFIG_KSU_DEBUG=y\n", image)]:
            with self.assertRaises(ValueError):
                n.check_pair(data, payload)
        with self.assertRaises(ValueError):
            n.provision(b"changed")

    def test_usb_reference_is_scoped(self):
        from nexus_pair import PROFILE
        from verify_build7 import check_contracts
        ref = json.loads(REFERENCE.read_bytes())
        changed = json.loads((ROOT / "configs/recore18-usb.json").read_bytes())
        mods = ref["modules"].copy()
        for key, versions in changed.items():
            mods[key] = mods[key] | {"versions": versions}
        candidate = ref | {"modules": mods}
        self.assertEqual(check_contracts(ref, candidate, "recore85-lz4")["modules"], sorted(changed))
        self.assertFalse(any(check_contracts(ref, candidate, PROFILE).values()))
        name = next(iter(changed))
        mods[name]["versions"] = "other"
        self.assertEqual(check_contracts(ref, candidate, PROFILE)["modules"], [name])
        self.assertTrue(check_contracts(ref, candidate | {"kernel": {}}, PROFILE)["kernel"])


class RecoveryBackup(unittest.TestCase):
    def test_android_cannot_start_partition_reads(self):
        from backup_twrp import recovery
        with self.assertRaises(ValueError):
            recovery(lambda *args: b"")

    def test_recovery_backup_resume_and_drift(self):
        import tempfile
        from pathlib import Path
        from backup_twrp import copy_parts
        calls = []
        values = {"ro.twrp.version": b"3", "ro.bootmode": b"recovery",
                  "ro.product.device": b"m14x", "ro.boot.em.model": b"SM-M146B",
                  "ro.bootloader": b"M146BXXSFDZI1"}

        def fake(command, *args):
            calls.append(command)
            if command == "getprop":
                return values.get(args[0], b"")
            return {"id": b"0", "blockdev": b"3", "cat": b"abc",
                    "sha256sum": sha(b"abc").encode() + b"  /dev/block/by-name/boot"}[command]

        with tempfile.TemporaryDirectory() as d, patch("backup_twrp.STOCK", {"boot.img": (3, "")}):
            folder = Path(d).resolve()
            copy_parts(folder, fake)
            copy_parts(folder, fake)
            self.assertEqual(calls.count("cat"), 1)
            (folder / "boot.img").write_bytes(b"xyz")
            with self.assertRaisesRegex(ValueError, "preserving"):
                copy_parts(folder, fake)
            self.assertEqual((folder / "boot.img").read_bytes(), b"xyz")


class SignedPairTransport(unittest.TestCase):
    def test_exact_pair_and_readback(self):
        from check_signed_pair import encode, check_archive
        images = {"boot": b"kernel", "vendor_boot": b"vendor"}
        data = encode(images)
        self.assertEqual(data, encode(dict(reversed(list(images.items())))))
        check_archive(data, images)
        with self.assertRaisesRegex(ValueError, "payload changed"):
            check_archive(data, images | {"boot": b"broken"})
        for incomplete in ({"boot": b"kernel"}, images | {"vbmeta": b"parent"}):
            with self.assertRaisesRegex(ValueError, "exact boot pair"):
                encode(incomplete)

    def test_executable_and_unknown_entries_rejected(self):
        from check_signed_pair import encode, check_archive
        images = {"boot": b"kernel", "vendor_boot": b"vendor"}
        for name in ("META-INF/com/google/android/update-binary", "../vendor_boot.img"):
            data = io.BytesIO(encode(images))
            with zipfile.ZipFile(data, "a") as z:
                z.writestr(name, b"test")
            with self.assertRaisesRegex(ValueError, "inventory"):
                check_archive(data.getvalue(), images)


class KernelFlasher(unittest.TestCase):
    def test_report_checks_in_shell(self):
        import subprocess
        from package_recore import TARGET_REPORTS, target_checks
        fixture = {
            "ro.recore.codename": "monster14", "ro.build.version.oneui": "80500",
            "ro.build.version.release": "16", "ro.bootloader": "M146BXXSFDZI1",
            "ro.bootimage.build.version.incremental": "M146BXXSFDZI1",
            "ro.vendor.build.version.incremental": "M146BXXSFDZI1",
            "ro.boot.verifiedbootstate": "orange", "ro.boot.flash.locked": "0",
            "ro.boot.vbmeta.device_state": "unlocked", "ro.boot.veritymode": "enforcing",
            "ro.crypto.state": "encrypted",
        }
        self.assertEqual(TARGET_REPORTS, fixture)
        reports = dict(fixture, selinux="Enforcing")
        def run(values, fail=""):
            cases = "".join(f'{k}) echo "{v}";; ' for k, v in values.items())
            shell = ('stop_install() { exit 17; }\n'
                     'getprop() { case "$1" in ' + cases + '*) exit 2;; esac; '
                     '[ "$1" != "' + fail + '" ]; }\ngetenforce() { getprop selinux; }\n'
                     + target_checks() + '\nexit 0')
            return subprocess.run(["/bin/sh", "-c", shell], env={"PATH": "/nonexistent"},
                                  timeout=3).returncode
        self.assertEqual(run(reports), 0)
        for key in reports:
            for bad in ("", "unexpected"):
                self.assertEqual(run(reports | {key: bad}), 17, key)
            self.assertEqual(run(reports, key), 17, key)

    def test_reject_missing_positive_boot_evidence(self):
        import package_recore as k
        state = dict(status="success", profile=k.PROFILE, offline_recheck="passed",
                     driver_audit="passed", apk_controls=5)
        for extra in ({}, {"signing_review": {"boot_signed_sha256": sha(b"image")},
                           "ak3_roundtrip": {"repacked_boot_sha256": sha(b"image"),
                                             "vendor_boot_required": False}}):
            with self.assertRaisesRegex(ValueError, "trust evidence"):
                k.prepare(None, None, None, state | extra)

    def test_kernel_only_rejects_vendor_change_and_missing_signed_bytes(self):
        import package_recore as k
        state = dict(status="success", profile=k.PROFILE, offline_recheck="passed",
                     driver_audit="passed", apk_controls=5,
                     signing_review={"boot_signed_sha256": sha(b"signed")})
        for report in ({}, {"repacked_boot_sha256": sha(b"unsigned")}):
            with self.assertRaisesRegex(ValueError, "signed image"):
                k.prepare(None, None, None, dict(state, ak3_roundtrip=report))
        report = dict(vendor_boot_required=True, repacked_boot_sha256=sha(b"signed"))
        with self.assertRaisesRegex(ValueError, "requires vendor_boot"):
            k.prepare(None, None, None, dict(state, ak3_roundtrip=report))

    def test_reject_wrong_package_or_failed_artifact(self):
        import package_recore as k
        with self.assertRaisesRegex(ValueError, "wrong AK3"):
            k.assemble(b"fake", None, b"")
        with self.assertRaisesRegex(ValueError, "requires successful"):
            k.prepare(None, None, None, {"status": "failure"})

    def test_reject_failed_backup_review_after_successful_build(self):
        from package_recore import prepare, PROFILE
        state = dict(status="success", profile=PROFILE, offline_recheck="passed",
                     driver_audit="passed", apk_controls=5, packaging_blocked=True)
        with self.assertRaisesRegex(ValueError, "backup review"):
            prepare(None, None, None, state)

    def test_full_partition_binding(self):
        import tempfile
        from pathlib import Path
        import package_recore as k
        raw = b"example"
        stock = {"boot.img": (10, "old"), "init_boot.img": (4, sha(b"init"))}
        with tempfile.TemporaryDirectory() as d, patch.multiple(
                k, STOCK=stock, PORT={"boot.img": sha(raw)}, PORT_LENGTH={"boot.img": len(raw)}):
            root = Path(d)
            (root / "boot.img").write_bytes(raw)
            (root / "init_boot.img").write_bytes(b"init")
            hashes = k.partition_digests(root)
            with self.assertRaises(ValueError):
                k.check_backups(root, hashes)
            (root / "boot.img").write_bytes(raw + bytes(3))
            k.check_backups(root, hashes)
            (root / "boot.img").write_bytes(raw + b"bad")
            with self.assertRaises(ValueError):
                k.check_backups(root, hashes)


class BackupLayout(unittest.TestCase):
    def test_full_payload_tail_and_manifest(self):
        import tempfile
        from pathlib import Path
        import audit_recore18 as a
        with tempfile.TemporaryDirectory() as d, patch.multiple(
                a, STOCK={"boot.img": (6, sha(b"oldend")), "init_boot.img": (4, sha(b"init"))},
                PORT={"boot.img": sha(b"rom")}, PORT_LENGTH={"boot.img": 3}):
            stock, ref, backup = (Path(d) / name for name in ("stock", "ref", "backup"))
            for path in (stock, ref, backup):
                path.mkdir()
            (stock / "boot.img").write_bytes(b"oldend")
            (ref / "boot.img").write_bytes(b"rom")
            for path in (stock, backup):
                (path / "init_boot.img").write_bytes(b"init")
            for data in (b"romend", b"rom", b"romXYZ", b"oldend"):
                (backup / "boot.img").write_bytes(data)
                (backup / "backup.json").write_text(json.dumps({
                    "hashAlgorithm": "SHA-256", "hashes": {"boot": sha(data), "init_boot": sha(b"init")}}))
                if data == b"romend":
                    a.verify_backup_layout(backup, stock, ref)
                else:
                    with self.assertRaises(ValueError):
                        a.verify_backup_layout(backup, stock, ref)
            (backup / "boot.img").write_bytes(b"romend")
            with self.assertRaises(ValueError):
                a.verify_backup_layout(backup, stock, ref)


class VendorReview(unittest.TestCase):
    def test_test10_is_diagnostic_only(self):
        from audit_recore18 import TEST10_XHCI, compare_test10
        old = ({"usb": 1}, {"export": 2}, {"usb": "old", "other": "same"})
        hashes = old[2] | {"usb": TEST10_XHCI}
        with patch("builtins.print"):
            compare_test10(old, (old[0], old[1], hashes))
        for changed in [({}, old[1], hashes), (old[0], {}, hashes),
                        (old[0], old[1], hashes | {"other": "changed"}),
                        (old[0], old[1], {"usb": TEST10_XHCI}), old]:
            with self.assertRaises(ValueError):
                compare_test10(old, changed)


class BootRoundTrip(unittest.TestCase):
    def test_candidate_is_alone_under_partition_name(self):
        import tempfile
        from pathlib import Path
        from subprocess import CompletedProcess
        import check_boot_roundtrip as check
        seen = []

        def verify(argv, cwd, **options):
            self.assertEqual(list(cwd.iterdir()), [cwd / "boot.img"])
            self.assertEqual(Path(argv[-1]), cwd / "boot.img")
            seen.append(Path(argv[-1]).read_bytes())
            return CompletedProcess(argv, 0 if len(seen) == 1 else 1,
                                    f"boot: Successfully verified sha256 hash of {argv[-1]} for image of 128 bytes".encode())

        with tempfile.TemporaryDirectory() as d, patch.object(check.subprocess, "run", side_effect=verify), \
                patch.object(check, "STOCK", {"boot.img": (128, "")}):
            parent = Path(d).resolve()
            original = bytes(64) + b"AVBf" + bytes(60)
            (parent / "boot.img").write_bytes(original)
            result = check.compare(original, bytes(128), "avbtool", parent)
            self.assertEqual(seen, [original, bytes(128)])
            self.assertTrue(result["input_avb_verified"])
            self.assertFalse(result["output_avb_verified"])
            self.assertFalse(result["footer_preserved"])
            self.assertEqual((parent / "boot.img").read_bytes(), original)
            self.assertEqual(len(list(parent.iterdir())), 1)

    def test_reject_metadata_only_success(self):
        import tempfile
        from pathlib import Path
        from subprocess import CompletedProcess
        import check_boot_roundtrip as check
        with tempfile.TemporaryDirectory() as d, patch.object(
                check.subprocess, "run", return_value=CompletedProcess([], 0, b"Successfully verified footer")):
            with self.assertRaisesRegex(ValueError, "boot hash"):
                check.isolated_verify(b"test", "avbtool", Path(d))
