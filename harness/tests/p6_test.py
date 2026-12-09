#!/usr/bin/env python3
"""P6 acceptance test (docs/CHECKLIST.md, B6.1-B6.9): ChronoCore channels + interrupt.

Needs the patched QEMU built by tools/build_qemu.sh (qemu/build/qemu-system-arm),
or set CC_QEMU=/path/to/qemu-system-arm.
WS_SABOTAGE=1 runs every ChronoCore program with the test-only fault switch
`-global chronocore.fault-partial-commit=on` (COMMIT arms what it can instead of
all-or-none): the test must then FAIL (A2).
Prints one line per check and RESULT: PASS / FAIL. Exit 0 = PASS.
"""
import os
import re
import struct
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from harness.wrapfix import Elf32  # noqa: E402  (reuse the ELF reader)
from harness.wrapscope import unique_path  # noqa: E402

CC_QEMU = os.environ.get("CC_QEMU", os.path.join(ROOT, "qemu", "build", "qemu-system-arm"))
SABOTAGE = os.environ.get("WS_SABOTAGE") == "1"
EXTRA = ["-global", "chronocore.fault-partial-commit=on"] if SABOTAGE else []
BUILD = os.path.join(ROOT, "firmware", "build")
results = []
transcript = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    line = "  [%s] %s %s" % ("PASS" if ok else "FAIL", name, detail)
    print(line)
    transcript.append(line)


def run_guest(elf, timeout=60):
    p = subprocess.run([CC_QEMU, "-M", "mps2-an385", "-nographic", "-semihosting", *EXTRA,
                        "-kernel", os.path.join(BUILD, elf)], capture_output=True, text=True, timeout=timeout)
    out = p.stdout + p.stderr
    transcript.append("---- %s%s ----\n%s" % (elf, " (SABOTAGE)" if SABOTAGE else "", out.strip()))
    return p.returncode, out


def field(out, label):
    m = re.search(re.escape(label) + r"\s*=?\s*(0x[0-9A-F_]+|\d+)", out)
    if not m:
        return None
    v = m.group(1).replace("_", "")
    return int(v, 16) if v.startswith("0x") else int(v)


b = subprocess.run(["make", "-s", "-C", os.path.join(ROOT, "firmware"), "-B", "all", "CFLAGS_EXTRA=-Werror"],
                   capture_output=True, text=True)
check("A3 all firmware (incl. cc_app, cc_p6test, cc_fuzz) builds with -Werror", b.returncode == 0,
      "" if b.returncode == 0 else b.stderr[-300:])
if b.returncode:
    print("RESULT: FAIL")
    sys.exit(1)

# ---- B6.1 vector table: 48 entries, ChronoCore_IRQHandler at index 47 ----
for elf_name, handler in (("cc_app.elf", "ChronoCore_IRQHandler"), ("wrapscope.elf", "Default_Handler")):
    elf = Elf32(os.path.join(BUILD, elf_name))
    sym = {s["name"]: s for s in elf.symbols}
    vt, text = sym["vector_table"], elf.section(".text")
    words = struct.unpack_from("<48I", elf.data, elf.file_offset(text, vt["value"]))
    check("B6.1 %s: vector_table is 48 words, [47] = %s" % (elf_name, handler),
          vt["size"] == 48 * 4 and words[47] == (sym[handler]["value"] | 1),
          "(size %d, [47] = %#x, %s = %#x)" % (vt["size"], words[47], handler, sym[handler]["value"]))

# ---- B6.2 the driver really is two STRs + one STR + a STATUS read ----
dis = subprocess.run(["arm-none-eabi-objdump", "-d", os.path.join(BUILD, "cc_app.elf")],
                     capture_output=True, text=True).stdout
arm = dis[dis.index("<cc_arm_pair>:"):].split("\n\n")[0]
strs = re.findall(r"\tstr\s+r\d, \[r2, #(\d+)\]", arm)
check("B6.2 cc_arm_pair = STR DELAY0, STR DELAY1, STR COMMIT, LDR STATUS",
      strs == ["32", "48", "8"] and re.search(r"ldr\s+r0, \[r2, #4\]", arm) is not None, "(STR offsets %s)" % strs)
irq = dis[dis.index("<ChronoCore_IRQHandler>:"):].split("\n\n")[0]
check("B6.2 handler: SNAP, read done mask, copy records, ACK copied mask, DSB",
      all(x in irq for x in ("#16]", "#4]", "#36]", "#40]", "#52]", "#56]", "#12]", "dsb")))

# ---- B6.3 gate 2 ----
rc, out = run_guest("cc_app.elf")
print("    " + "\n    ".join(out.strip().splitlines()))
check("B6.3 gate 2: both channels armed by one COMMIT (result 0)",
      field(out, "CC commit result") == 0 and field(out, "CC STATUS armed mask") == 3)
check("B6.3 IRQ 31 pending while interrupts masked, handler not yet run",
      field(out, "CC IRQ 31 pending") == 1 and out.count("CC handler entries    = 0x00000000") == 1)
check("B6.3 both records = 0x00000001_000000F4",
      field(out, "CC record ch0") == 0x1000000F4 and field(out, "CC record ch1") == 0x1000000F4,
      "(%s, %s)" % (field(out, "CC record ch0"), field(out, "CC record ch1")))
check("B6.3 service delay = 20 for both channels (served at 0x00000001_00000108)",
      field(out, "CC service delay ch0") == 20 and field(out, "CC service delay ch1") == 20
      and field(out, "CC served at") == 0x100000108)
check("B6.3 IRQ cleared after both ACKs (one handler entry, STATUS 0, not re-pended)",
      "CC handler entries    = 0x00000001" in out and field(out, "CC handler acked mask") == 3
      and field(out, "CC STATUS after ACK") == 0 and field(out, "CC IRQ 31 pending now") == 0)
check("B6.3 timeline armed +0, pending +500, served +520, GATE2: PASS",
      field(out, "CC timeline: pending +") == 500 and field(out, "CC timeline: served +") == 520
      and "GATE2: PASS" in out and rc == 0)

# ---- B6.4 - B6.7 scenario firmware ----
rc, out = run_guest("cc_p6test.elf")
lines = {m.group(1): m.group(3) for m in re.finditer(r"^(T\d\d) (.*): (PASS|FAIL)$", out, re.M)}
groups = [
    ("B6.4 COMMIT validation: bad mask -> 1, missing -> 3, busy -> 2 checked in that order",
     ["T02", "T03", "T04", "T06"]),
    ("B6.4 one channel still DONE -> two-channel COMMIT rejected (code 2), free channel not started", ["T05"]),
    ("B6.5 equal durations expire on the same step; unequal ones exactly their difference apart",
     ["T07", "T08", "T15"]),
    ("B6.6 durations 0, 1, 0x80000000, 0xFFFFFFFF and a full 64-bit wrap", ["T09", "T10", "T11", "T12"]),
    ("B6.7 DONE records stable until ACK across rollover; ACK is W1C per channel; IRQ = DONE0|DONE1",
     ["T13", "T14", "T01"]),
    ("B6.7 expiry only on a tick (LOAD onto a deadline is not a tick)", ["T16"]),
]
for name, ids in groups:
    bad = [i for i in ids if lines.get(i) != "PASS"]
    check(name, not bad, "(%s)" % (", ".join("%s %s" % (i, lines.get(i, "missing")) for i in bad) if bad else "+".join(ids)))
check("B6.4-7 all %d scenarios PASS (P6TEST: PASS)" % len(lines), "P6TEST: PASS" in out and len(lines) == 16)

# ---- B6.8 independent model: differential test ----
env = dict(os.environ, CC_QEMU=CC_QEMU, CC_QEMU_ARGS=" ".join(EXTRA))
d = subprocess.run([sys.executable, os.path.join(ROOT, "harness", "cc_diff.py"), "--scripts", "200", "--ops", "500",
                    "--tag", "p6-cc-diff"], capture_output=True, text=True, env=env, timeout=900)
transcript.append(d.stdout)
summary = d.stdout.splitlines()[0] if d.stdout else d.stderr[-200:]
check("B6.8 QEMU model == independent Python model on 200 random scripts (seed 1)", d.returncode == 0, "(%s)" % summary)

# ---- B6.9 regression: P5 gate 1, P1 baseline and the full P3 campaign on this QEMU ----
r = subprocess.run([sys.executable, os.path.join(ROOT, "harness", "tests", "p5_test.py")],
                   capture_output=True, text=True, env=dict(os.environ, CC_QEMU=CC_QEMU, WS_SABOTAGE="0"), timeout=1200)
last = [ln for ln in r.stdout.splitlines() if ln.startswith("RESULT")]
check("B6.9 regression: p5_test.py (gate 1 + P1 + P3 campaign) still PASSes", r.returncode == 0,
      "(%s)" % (last[0][:60] if last else "no result"))

os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
log = unique_path(os.path.join(ROOT, "results", "p6-%s.txt" % time.strftime("%Y%m%d-%H%M%S")))
ok = all(results)
transcript.append("RESULT: %s (%d/%d checks)" % ("PASS" if ok else "FAIL", sum(results), len(results)))
with open(log, "x") as f:
    f.write("\n".join(transcript) + "\n")
print("log: %s" % os.path.relpath(log, ROOT))
print("RESULT: %s (%d/%d checks)" % ("PASS" if ok else "FAIL", sum(results), len(results)))
sys.exit(0 if ok else 1)
