#!/usr/bin/env python3
"""P5 acceptance test (docs/CHECKLIST.md, B5.0-B5.6): ChronoCore skeleton.

Needs the patched QEMU built by tools/build_qemu.sh (qemu/build/qemu-system-arm),
or set CC_QEMU=/path/to/qemu-system-arm.
WS_SABOTAGE=1 runs the probe on the STOCK QEMU (no ChronoCore): the test must FAIL (A2).
Prints RESULT: PASS / FAIL. Teacher approval (B5.0) is reported separately.
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, "qemu", "src")
CC_QEMU = os.environ.get("CC_QEMU", os.path.join(ROOT, "qemu", "build", "qemu-system-arm"))
if os.environ.get("WS_SABOTAGE") == "1":
    CC_QEMU = "qemu-system-arm"          # stock QEMU: ChronoCore does not exist there
COMMIT = "11aa0b1ff115b86160c4d37e7c37e6a6b13b77ea"
PROBE = os.path.join(ROOT, "firmware", "build", "cc_probe.elf")
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print("  [%s] %s %s" % ("PASS" if ok else "FAIL", name, detail))


def sh(cmd, env=None, timeout=300):
    return subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=timeout)


subprocess.run(["make", "-s", "-C", os.path.join(ROOT, "firmware"), "all"], check=True,
               stdout=subprocess.DEVNULL)

# ---- B5.0: teacher approval (reported, not a technical check) ----
appr = open(os.path.join(ROOT, "docs", "approvals.md")).read() if os.path.exists(
    os.path.join(ROOT, "docs", "approvals.md")) else ""
approved = re.search(r"^ChronoCore:\s*APPROVED", appr, re.M) is not None
print("  [%s] B5.0 teacher approval recorded in docs/approvals.md" % ("PASS" if approved else "PENDING"))

# ---- B5.1: pinned source ----
if os.path.isdir(os.path.join(SRC, ".git")):
    head = sh(["git", "-C", SRC, "rev-parse", "HEAD"]).stdout.strip()
    check("B5.1 QEMU source pinned to v8.2.2 (%s)" % COMMIT[:12], head == COMMIT, "(got %s)" % head[:12])
else:
    check("B5.1 QEMU source present at qemu/src", False, "(run tools/build_qemu.sh)")

# ---- B5.2: the build exists and reports the right version ----
ver = sh([CC_QEMU, "--version"]).stdout.splitlines()[:1] if os.path.exists(CC_QEMU) or CC_QEMU == "qemu-system-arm" else []
check("B5.2 patched QEMU built", bool(ver) and "8.2.2" in ver[0], "(%s)" % (ver[0] if ver else "missing " + CC_QEMU))

# ---- B5.3: base address and IRQ do not collide with existing AN385 devices ----
mps2 = open(os.path.join(SRC, "hw", "arm", "mps2.c")).read() if os.path.isdir(SRC) else ""
ours = re.search(r'sysbus_create_simple\("chronocore", (0x[0-9a-fA-F]+),\s*qdev_get_gpio_in\(armv7m, (\d+)\)', mps2)
if ours:
    base, irq = int(ours.group(1), 16), int(ours.group(2))
    code = re.sub(r"/\*.*?\*/", "", mps2.replace(ours.group(0), ""), flags=re.S)   # drop comments
    # Placeholder "unimplemented" regions are lower priority by design (QEMU: a real device
    # takes precedence over the unimplemented-region mapping). Our base must sit INSIDE one
    # such reserved hole, and must not equal any REAL device's address.
    holes = [(int(a, 16), int(n, 16)) for name, a, n in re.findall(
        r'create_unimplemented_device\("([^"]*RESERVED[^"]*)",\s*(0x[0-9a-fA-F]+),\s*(0x[0-9a-fA-F]+)\)', code)]
    real = re.sub(r"create_unimplemented_device\([^;]*;", "", code)
    addr_hits = [a for a in re.findall(r"\b0x4[0-9a-fA-F]{7}\b", real) if base <= int(a, 16) < base + 0x100]
    irq_hits = re.findall(r"qdev_get_gpio_in\(armv7m,\s*%d\)" % irq, real)
    in_hole = any(a <= base and base + 0x100 <= a + n for a, n in holes)
    check("B5.3 ChronoCore at %#x (inside a RESERVED hole), IRQ %d, no clash with real devices" % (base, irq),
          base == 0x40030000 and irq == 31 and in_hole and not addr_hits and not irq_hits,
          "(in reserved hole %s, address clashes %s, irq clashes %d)" % (in_hole, addr_hits, len(irq_hits)))
else:
    check("B5.3 ChronoCore instantiated in mps2.c", False)

# ---- B5.4 / B5.6: probe firmware on the patched QEMU ----
p = sh([CC_QEMU, "-M", "mps2-an385", "-nographic", "-semihosting", "-d", "guest_errors",
        "-kernel", PROBE], timeout=30)
out = p.stdout + p.stderr
print("    " + "\n    ".join(out.strip().splitlines()))
check("B5.4 gate 1: guest LDR reads ChronoCore ID = 0x31524843", "CC ID            = 0x31524843" in out)
check("B5.4 counter carry 0x00000000_FFFFFF00 + 500 = 0x00000001_000000F4, snapshot latch holds",
      "PROBE: PASS" in out)
check("B5.6 undefined offset reads 0, guest error logged, QEMU did not crash",
      "CC undefined 0x5C= 0x00000000" in out and "chronocore: read from undefined offset 0x5c" in out
      and p.returncode == 0)

# ---- B5.5: regression - earlier phases still pass on the patched QEMU ----
env = dict(os.environ, QEMU=CC_QEMU)
b = sh([os.path.join(ROOT, "harness", "run_baseline.sh")], env=env)
check("B5.5 P1 baseline still PASSes on patched QEMU", b.returncode == 0 and "RESULT: PASS" in b.stdout)
c = sh([sys.executable, os.path.join(ROOT, "harness", "tests", "p3_test.py")], env=env, timeout=900)
last = [l for l in c.stdout.splitlines() if l.startswith("RESULT")]
check("B5.5 P3 campaign still PASSes on patched QEMU", c.returncode == 0, "(%s)" % (last[0] if last else "no result"))

ok = all(results)
print("RESULT: %s (%d/%d technical checks)%s" % ("PASS" if ok else "FAIL", sum(results), len(results),
      "" if approved else "   NOTE: teacher approval (B5.0) still PENDING"))
sys.exit(0 if ok else 1)
