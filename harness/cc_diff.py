#!/usr/bin/env python3
"""Differential test: ChronoCore in QEMU vs the independent Python model.

usage: python3 harness/cc_diff.py [--scripts 40] [--ops 400] [--seed 1] [--tag cc-diff]

For each script: generate random register operations (seeded, so reproducible),
write them to results/<tag>-<stamp>-NN.ops.bin, run firmware/build/cc_fuzz.elf on the
patched QEMU with the script loaded into RAM, and compare every value the guest read
against harness/cc_model.py. Writes results/<tag>-<stamp>.json (new file).
Exit 0 = no mismatches.
Set CC_QEMU to choose the QEMU binary, CC_QEMU_ARGS for extra arguments
(the P6 sabotage test passes -global chronocore.fault-partial-commit=on).
"""
import argparse
import json
import os
import random
import re
import shlex
import struct
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from harness.cc_model import OFF, NAME, ChronoCoreModel  # noqa: E402
from harness.wrapscope import unique_path  # noqa: E402

QEMU = os.environ.get("CC_QEMU", os.path.join(ROOT, "qemu", "build", "qemu-system-arm"))
EXTRA = shlex.split(os.environ.get("CC_QEMU_ARGS", ""))
FUZZ_ELF = os.path.join(ROOT, "firmware", "build", "cc_fuzz.elf")
MAGIC = 0x5A464343

INTERESTING_SEEDS = [0, 1, 0xFFFFFF00, 0xFFFFFFFF, 0x100000000 - 500, 0x1FFFFFFFF,
                     0x7FFFFFFFFFFFFFFF, 0xFFFFFFFFFFFFFF00, 0xFFFFFFFFFFFFFFFF]
INTERESTING_D = [0, 1, 2, 3, 500, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFE, 0xFFFFFFFF]


def gen_script(rng, n):
    ops = []

    def w(name, v):
        ops.append((0, OFF[name], v & 0xFFFFFFFF))

    def r(name):
        ops.append((1, OFF[name], 0))

    while len(ops) < n:
        k = rng.random()
        if k < 0.07:
            s = rng.choice(INTERESTING_SEEDS) if rng.random() < 0.7 else rng.getrandbits(64)
            w("SEED_LO", s)
            w("SEED_HI", s >> 32)
            w("LOAD", 1)
        elif k < 0.25:
            ch = rng.choice(("DELAY0", "DELAY1"))
            w(ch, rng.choice(INTERESTING_D) if rng.random() < 0.6 else rng.randrange(0, 2000))
        elif k < 0.40:
            w("COMMIT", rng.choice([0, 1, 2, 3, 3, 3, 4, 7]))
        elif k < 0.62:
            big = rng.random() < 0.2
            w("STEP", rng.getrandbits(32) if big else rng.choice([0, 1, 2, 3, 7, 100, 499, 500, 501, 1000]))
        elif k < 0.72:
            w("ACK", rng.choice([1, 2, 3, 0, 4]))
        elif k < 0.76:
            w("SNAP", 1)
            r("SNAP_LO")
            r("SNAP_HI")
        else:
            r(rng.choice(["STATUS", "STATUS", "DONE0_LO", "DONE0_HI", "DONE1_LO", "DONE1_HI",
                          "SNAP_LO", "SEED_LO", "ID"]))
    for name in ("STATUS", "DONE0_LO", "DONE0_HI", "DONE1_LO", "DONE1_HI"):
        r(name)
    return ops


def model_reads(ops, coverage=None):
    m, out = ChronoCoreModel(), []
    for kind, off, v in ops:
        if kind == 0:
            m.write(off, v)
        else:
            out.append(m.read(off))
    if coverage is not None:
        for k, v in m.coverage.items():
            coverage[k] = coverage.get(k, 0) + v
    return out


def run_guest(ops, path):
    blob = struct.pack("<II", MAGIC, len(ops)) + b"".join(struct.pack("<III", *o) for o in ops)
    with open(path, "xb") as f:
        f.write(blob)
    p = subprocess.run([QEMU, "-M", "mps2-an385", "-nographic", "-semihosting", *EXTRA,
                        "-device", "loader,file=%s,addr=0x20200000,force-raw=on" % path,
                        "-kernel", FUZZ_ELF], capture_output=True, text=True, timeout=120)
    out = p.stdout + p.stderr                    # semihosting text may arrive on either stream
    vals = [int(x, 16) for x in re.findall(r"^R0x([0-9A-F]{8})$", out, re.M)]
    done = "FUZZ: done ops = %d" % len(ops) in out
    return vals, done, out[-300:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scripts", type=int, default=40)
    ap.add_argument("--ops", type=int, default=400)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--tag", default="cc-diff")
    a = ap.parse_args()
    subprocess.run(["make", "-s", "-C", os.path.join(ROOT, "firmware"), "cc-fuzz"], check=True,
                   stdout=subprocess.DEVNULL)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    report_path = unique_path(os.path.join(ROOT, "results", "%s-%s.json" % (a.tag, stamp)))
    stem = report_path[:-len(".json")]
    rng = random.Random(a.seed)
    t0 = time.time()
    total_ops = total_reads = 0
    mismatches, coverage = [], {}
    for k in range(a.scripts):
        ops = gen_script(rng, a.ops)
        want = model_reads(ops, coverage)
        got, done, tail = run_guest(ops, "%s-%02d.ops.bin" % (stem, k))
        total_ops += len(ops)
        total_reads += len(want)
        if not done or len(got) != len(want):
            mismatches.append({"script": k, "error": "guest did not finish (%d/%d reads)" % (len(got), len(want)),
                               "tail": tail})
            continue
        ri = 0
        for idx, (kind, off, v) in enumerate(ops):
            if kind == 1:
                if got[ri] != want[ri]:
                    mismatches.append({"script": k, "op": idx, "reg": NAME.get(off, hex(off)),
                                       "guest": "%#010x" % got[ri], "model": "%#010x" % want[ri]})
                    break                       # first divergence per script is enough
                ri += 1
    rep = {"scripts": a.scripts, "ops_per_script": a.ops, "seed": a.seed, "total_ops": total_ops,
           "total_reads_compared": total_reads, "mismatches": len(mismatches),
           "first_mismatches": mismatches[:10], "coverage": coverage, "seconds": round(time.time() - t0, 2),
           "qemu": QEMU, "qemu_args": EXTRA}
    with open(report_path, "x") as f:
        json.dump(rep, f, indent=2)
    print("cc-diff: %d scripts x %d ops = %d ops, %d reads compared, %d mismatching scripts, %.1f s"
          % (a.scripts, a.ops, total_ops, total_reads, len(mismatches), rep["seconds"]))
    print("coverage: %s" % json.dumps(coverage))
    for m in mismatches[:5]:
        print("  mismatch: %s" % json.dumps(m))
    print("report: %s" % os.path.relpath(report_path, ROOT))
    sys.exit(0 if not mismatches else 1)


if __name__ == "__main__":
    main()
