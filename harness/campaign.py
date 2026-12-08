#!/usr/bin/env python3
"""WrapScope P3 campaign: every routine x a deterministic set of boundary cases.

usage: python3 harness/campaign.py [--tag campaign]

Case rule (checklist B3.5) for a W-bit counter, P = 2**W:
  timeouts T : 0, 1, 500, P/2-1, P/2, P/2+1, P-1
  poll steps : T <= 2000 -> 1, 3, 7      else k, k+1, k+3 with k = ceil(T/1000)
               (big steps keep every case under ~1000 polls inside the emulator)
  origins    : 0, 1, P/2-1, P/2, P/2+1, P-T-1, P-T, P-T+1, T-1, T, T+1, P-2, P-1  (mod P, no repeats)
               -> right before/after the up-counter wrap (P-T..) and the down-counter wrap (T..)
  max_ticks  : F + 3*step (the timeout can be reached)  and  F - 1 (it cannot)  [capped below 2**31]
               where F = first poll >= T
read64 cases : origin64 in 0, 1, 5, 2^32-2, 2^32-1, 2^32, 2^33-1, 2^63-1, 2^64-2, 2^64-1,
               each with and without one injected tick.
"""
import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from harness import wrapscope  # noqa: E402
from harness.summarize import summarize  # noqa: E402

MAX_TICKS_LIMIT = (1 << 31) - 1


def ceil_div(a, b):
    return -(-a // b)


def unique(seq):
    out = []
    for x in seq:
        if x not in out:
            out.append(x)
    return out


def timeout_cases(name, width):
    P = 1 << width
    cases = []
    for T in unique([0, 1, 500, P // 2 - 1, P // 2, P // 2 + 1, P - 1]):
        if T <= 2000:
            steps = [1, 3, 7]
        else:
            k = ceil_div(T, 1000)
            steps = [k, k + 1, k + 3]
        origins = unique([o % P for o in (0, 1, P // 2 - 1, P // 2, P // 2 + 1, P - T - 1, P - T,
                                          P - T + 1, T - 1, T, T + 1, P - 2, P - 1)])
        for step in steps:
            if step >= P:
                continue
            F = ceil_div(T, step) * step
            budgets = unique([min(F + 3 * step, MAX_TICKS_LIMIT)] + ([min(F - 1, MAX_TICKS_LIMIT)] if F >= 1 else []))
            for origin in origins:
                for mx in budgets:
                    cases.append({"routine": name, "origin": origin, "timeout": T,
                                  "poll_step": step, "max_ticks": mx})
    return cases


def read64_cases(name):
    origins = [0, 1, 5, 2**32 - 2, 2**32 - 1, 2**32, 2**33 - 1, 2**63 - 1, 2**64 - 2, 2**64 - 1]
    return [{"routine": name, "origin64": o, "inject": inj} for o in origins for inj in (False, True)]


def build_cases():
    by_name, _ = wrapscope.load_routines()
    cases = []
    for name in sorted(by_name, key=lambda n: by_name[n]["id"]):
        r = by_name[name]
        cases += timeout_cases(name, r["width"]) if r["api"] == "timeout" else read64_cases(name)
    return cases


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="campaign")
    ap.add_argument("--elf", default=os.path.join(ROOT, "firmware", "build", "wrapscope.elf"))
    a = ap.parse_args()
    cases = build_cases()
    stamp = time.strftime("%Y%m%d-%H%M%S")
    cases_path = wrapscope.unique_path(os.path.join(ROOT, "results", "%s-%s.cases.json" % (a.tag, stamp)))
    os.makedirs(os.path.dirname(cases_path), exist_ok=True)
    json.dump(cases, open(cases_path, "w"))
    print("campaign: %d cases (list saved to %s)" % (len(cases), os.path.relpath(cases_path, ROOT)))
    log, lines, meta = wrapscope.run(cases, a.elf, a.tag, case_timeout=20)
    summary_path = summarize(log)
    print(open(summary_path).read())
    sys.exit(1 if meta["error"] or any(r["verdict"].startswith("ERROR") for r in lines) else 0)


if __name__ == "__main__":
    main()
