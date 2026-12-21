"""Start the exact staged kernel under isolated QEMU TCG with a synthetic PID 1."""
import argparse
import json
import os
from pathlib import Path
import selectors
import shutil
import struct
import subprocess
import tempfile
import time

from check_dzi1_firmware import STOCK
from check_otg20 import check_backup
from verify_build7 import sha
from verify_otg20_signing import INPUTS, WORK

MARKER = b"NEXUS-SMOKE-USERSPACE-OK"
INIT = r"""
.global _start
_start:
    mov x8, #172
    svc #0
    cmp x0, #1
    b.ne idle
    mov x0, #1
    adr x1, message
    mov x2, #length
    mov x8, #64
    svc #0
idle:
    mov x0, #0
    mov x1, #0
    mov x2, #0
    mov x3, #0
    mov x4, #0
    mov x8, #73
    svc #0
    b idle
message:
    .ascii "NEXUS-SMOKE-USERSPACE-OK\n"
    .equ length, .-message
"""


def archive(program, drivers=()):
    # The console node exists only as metadata in the emulated initramfs.
    data = bytearray()
    for i, (name, mode, body, major, minor) in enumerate([
            (b"dev", 0o040755, b"", 0, 0),
            (b"dev/console", 0o020600, b"", 5, 1),
            (b"init", 0o100755, program, 0, 0),
            *((f"{i:02d}".encode(), 0o100444, body, 0, 0) for i, body in enumerate(drivers)),
            (b"TRAILER!!!", 0, b"", 0, 0)], 1):
        fields = (i, mode, 0, 0, 1, 0, len(body), 0, 0, major, minor, len(name)+1, 0)
        data += b"070701" + b"".join(b"%08x" % n for n in fields) + name + b"\0"
        data += bytes(-len(data) % 4)
        data += body
        data += bytes(-len(data) % 4)
    return bytes(data)


def check_console(data):
    if any(item in data for item in (b"Kernel panic", b"Oops:", b"BUG:", b"Internal error:")):
        raise ValueError("guest kernel fault")
    if b"Linux version 5.15.211-android13-8@jaf1887 " not in data:
        raise ValueError("wrong or missing guest banner")
    if MARKER not in data.partition(b"Run /init as init process")[2]:
        raise ValueError("guest userspace not confirmed")


def android_report(logs):
    return {
        "first_stage_started": b"init first stage started!" in logs,
        "module_load_messages": logs.count(b"init: Loaded kernel module"),
        "symbol_version_errors": logs.count(b"disagrees about version"),
        "module_signature_warnings": logs.count(b"module verification failed"),
        "btf_mismatch": b"module BTF mismatch" in logs,
        "init_aborted": b"Attempted to kill init! exitcode=0x00000600" in logs,
        "panic": b"Kernel panic" in logs,
        "android_boot_verified": False,
    }


def ramdisks(reference):
    backup = WORK / "kf-current"
    init = (backup / "init_boot.img").read_bytes()
    if (len(init), sha(init)) != STOCK["init_boot.img"]:
        raise ValueError("wrong init_boot")
    if reference:
        vendor = (backup / "vendor_boot.img").read_bytes()
    else:
        vendor = (WORK / "otg20-private/presign/vendor_boot.img.unsigned").read_bytes()
        if (len(vendor), sha(vendor)) != INPUTS["vendor_boot"]:
            raise ValueError("wrong vendor payload")
    vendor_size = struct.unpack_from("<I", vendor, 24)[0]
    init_size = struct.unpack_from("<I", init, 12)[0]
    return vendor[4096:4096+vendor_size] + init[4096:4096+init_size]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("minimal", "android", "reference", "usb"), default="minimal")
    mode = parser.parse_args().mode
    data = (WORK / "otg20-private/presign/boot.img.unsigned").read_bytes()
    if (len(data), sha(data)) != INPUTS["boot"]:
        raise ValueError("wrong staging input")
    if mode == "reference":
        check_backup(WORK / "kf-current")
        data = (WORK / "kf-current/boot.img").read_bytes()
    kernel = data[4096:4096+struct.unpack_from("<I", data, 8)[0]]
    return run_guest(kernel, mode)


def run_guest(kernel, mode):
    root = WORK / "arm64-smoke"
    if not str(root).startswith("/mnt/d/") or root.resolve() != root or not shutil.which("setpriv"):
        raise ValueError("run in WSL from D")
    if kernel[56:60] != b"ARMd":
        raise ValueError("bad ARM64 header")
    with tempfile.TemporaryDirectory(dir=root) as name:
        folder = Path(name)
        folder.chmod(0o755)
        env = dict(PATH="/usr/bin:/bin", HOME=name, TMPDIR=name, XDG_CACHE_HOME=name)
        (folder / "Image").write_bytes(kernel)
        if mode in ("reference", "android"):
            (folder / "initramfs").write_bytes(ramdisks(mode == "reference"))
        else:
            drivers, source = {}, INIT
            if mode == "usb":
                from otg_guest import guest_init, select_drivers
                drivers = select_drivers()
                source = guest_init(len(drivers))
            for cmd in (["aarch64-linux-gnu-as", "-o", "init.o", "-"],
                        ["aarch64-linux-gnu-ld", "-static", "-o", "init", "init.o"]):
                subprocess.run(cmd, input=source.encode(), cwd=folder, env=env, check=True)
            (folder / "initramfs").write_bytes(archive((folder / "init").read_bytes(), drivers.values()))
        cmd = ["setpriv", "--reuid=nobody", "--regid=nogroup", "--clear-groups",
               "--no-new-privs", "env", "LD_LIBRARY_PATH=" + str(root),
               str(root / "qemu-system-aarch64"), "-machine", "virt,gic-version=3",
               "-accel", "tcg", "-cpu", "cortex-a72" if mode == "minimal" else "max", "-m", "1536M", "-smp", "2",
               "-nodefaults", "-display", "none", "-monitor", "none", "-serial", "stdio",
               "-nic", "none", "-no-reboot", "-kernel", "Image", "-initrd", "initramfs",
               "-append", "console=ttyAMA0 earlycon=pl011,0x9000000 rdinit=/init"]
        logs = bytearray()
        with subprocess.Popen(cmd, env=env, cwd=folder, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as guest:
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(guest.stdout, selectors.EVENT_READ)
                    stop = time.monotonic() + 120
                    while time.monotonic() < stop and len(logs) < 4000000:
                        if not selector.select(1):
                            continue
                        chunk = os.read(guest.stdout.fileno(), 16384)
                        if not chunk:
                            break
                        logs += chunk
                        if mode == "usb" and (b"NEXUS-USB-LOADED" in logs or
                                              b"\n" in logs.partition(b"NEXUS-USB-FAIL ")[2]):
                            break
                        if mode == "minimal" and MARKER in logs:
                            break
            finally:
                if guest.poll() is None:
                    guest.kill()
        if mode == "usb":
            from otg_guest import report
            print("Guest module signature warnings:", logs.count(b"module verification failed"))
            print("Missing Samsung extra-info buffer:", b"No extra info buffer" in logs)
            print("Symbol-version errors:", logs.count(b"disagrees about version"))
            try:
                report(logs, list(drivers))
            except ValueError as error:
                print("USB guest stopped:", error)
                return 2
            return 0
        if mode != "minimal":
            print(mode, json.dumps(android_report(logs)))
            return 2  # Generic virt lacks M14x hardware and Android partitions.
        check_console(logs)
        print("Guest warnings:", logs.count(b"WARNING:"))
        print("The staged kernel reached synthetic PID 1 on QEMU virt. No Android or M14 boot claim.")


if __name__ == "__main__":
    raise SystemExit(main())
