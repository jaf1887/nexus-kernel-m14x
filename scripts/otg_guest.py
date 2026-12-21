"""Build 20 xHCI dependency test for a disposable ARM64 guest, without USB hardware."""
import re
import struct
import subprocess

from stage_otg20 import locate
from verify_build7 import module, sha
from verify_otg20_signing import INPUTS, WORK


def closure(deps, root="xhci_exynos"):
    ordered = []
    active = set()
    done = set()

    def visit(name):
        if name in done:
            return
        if name in active or name not in deps:
            raise ValueError("cyclic or missing module dependency")
        active.add(name)
        for child in deps[name]:
            visit(child)
        active.remove(name)
        done.add(name)
        ordered.append(name)

    visit(root)
    return ordered


def select_drivers():
    vendor = (WORK / "otg20-private/presign/vendor_boot.img.unsigned").read_bytes()
    if (len(vendor), sha(vendor)) != INPUTS["vendor_boot"]:
        raise ValueError("unexpected vendor input")
    length = struct.unpack_from("<I", vendor, 24)[0]
    dtb = struct.unpack_from("<I", vendor, 2100)[0]
    table = 4096 + ((length+4095) & ~4095) + ((dtb+4095) & ~4095)
    size, offset, kind = struct.unpack_from("<III", vendor, table+108)
    if kind != 3 or size+offset != length:
        raise ValueError("unexpected driver fragment")
    data = subprocess.check_output(["lz4", "-dc"], input=vendor[4096+offset:4096+length])
    locate(data)
    files, deps = {}, {}
    pos = 0
    while True:
        n = int(data[pos+94:pos+102], 16)
        name = data[pos+110:pos+109+n]
        if name == b"TRAILER!!!":
            break
        size = int(data[pos+54:pos+62], 16)
        start = (pos+110+n+3) & ~3
        if name.endswith(b".ko"):
            body = data[start:start+size]
            info, _ = module(body)
            key = info["name"]
            if key in deps:
                raise ValueError("duplicate module identity")
            files[key] = body
            deps[key] = [d.replace("-", "_") for d in info["depends"].split(",") if d]
        pos = (start+size+3) & ~3
    return {k: files[k] for k in closure(deps)}


# Each file in the synthetic initramfs is indexed by dependency order.
# Linux finit_module receives zero flags. Only PID 1 in the guest runs this.
def guest_init(count):
    if not 1 <= count < 100:
        raise ValueError("unexpected driver count")
    entries = "\n".join(f'    .asciz "/{i:02d}"' for i in range(count))
    return r"""
.global _start
_start:
    mov x8, #172
    svc #0
    cmp x0, #1
    b.ne idle
    adr x19, filenames
    mov x20, #0
next:
    mov x0, #-100
    mov x1, x19
    mov x2, #0
    mov x3, #0
    mov x8, #56
    svc #0
    cmp x0, #0
    b.lt fail
    mov x21, x0
    adr x1, empty
    mov x2, #0
    mov x8, #273
    svc #0
    mov x22, x0
    mov x0, x21
    mov x8, #57
    svc #0
    mov x0, x22
    cbnz x0, fail
    add x19, x19, #4
    add x20, x20, #1
    cmp x20, #COUNT
    b.lt next
    adr x1, success
    mov x2, #oklen
    b report
fail:
    neg x0, x0
    adr x1, failure
    adr x3, index
    ldrh w4, [x19, #1]
    strh w4, [x3]
    adr x3, status
    mov x4, #10
    mov x5, #3
digit:
    udiv x6, x0, x4
    msub x7, x6, x4, x0
    add x7, x7, #48
    strb w7, [x3, x5]
    mov x0, x6
    subs x5, x5, #1
    b.ge digit
    mov x2, #errlen
report:
    mov x0, #1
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
empty:
    .byte 0
success:
    .ascii "NEXUS-USB-LOADED\n"
    .equ oklen, .-success
filenames:
ENTRIES
.data
failure:
    .ascii "NEXUS-USB-FAIL "
index:
    .ascii "00 "
status:
    .ascii "0000\n"
    .equ errlen, .-failure
""".replace("COUNT", str(count)).replace("ENTRIES", entries)


def report(logs, order):
    output = logs.partition(b"Run /init as init process")[2]
    if not order or order[-1] != "xhci_exynos":
        raise ValueError("wrong guest module list")
    failed = re.search(rb"NEXUS-USB-FAIL (\d\d) (\d{4})", output)
    if failed:
        index = int(failed[1])
        if index >= len(order):
            raise ValueError("unknown failure index")
        raise ValueError(f"{order[index]} returned errno {int(failed[2])} after {index} loads")
    if (b"NEXUS-USB-LOADED" not in output or b"NEXUS-USB-FAIL" in output
            or b"Linux version 5.15.211-android13-8@jaf1887 " not in logs
            or any(x in logs for x in (b"Kernel panic", b"Oops:", b"BUG:", b"Internal error:"))):
        raise ValueError("guest did not confirm clean completion")
    print(len(order), "guest modules loaded including xhci_exynos. No hardware probe.")
