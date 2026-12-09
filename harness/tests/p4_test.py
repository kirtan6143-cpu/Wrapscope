#!/usr/bin/env python3
"""P4 acceptance test (docs/CHECKLIST.md, B4.1-B4.9): WrapFix binary repair.

  1. WrapFix finds exactly one site in wrapscope.elf (the B1 routine) and none in
     up32_ok or any other routine; it also finds expired_bad in baseline.elf.
  2. The patched ELF is a NEW file of the same size; the input is unchanged; the byte
     diff is confined to the three halfwords of the site; WrapFix finds 0 sites in it.
  3. The full P3 campaign runs on the patched ELF: up32_b1_deadline now has 0 FAIL and
     behaves exactly like up32_ok; every other routine's observed results are identical
     to the unpatched run.
  4. The patched baseline firmware waits 500 ticks in both runs (P1 bug fixed in the binary).
Prints one line per check and RESULT: PASS / FAIL. Exit 0 = PASS.
WS_SABOTAGE=1 makes WrapFix keep `ite hi` (a wrong repair): the test must then FAIL (A2).
"""
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from harness import wrapscope, wrapfix  # noqa: E402
from harness.campaign import build_cases  # noqa: E402
from harness.summarize import summarize  # noqa: E402

BUILD = os.path.join(ROOT, "firmware", "build")
ELF = os.path.join(BUILD, "wrapscope.elf")
BASE_ELF = os.path.join(BUILD, "baseline.elf")
SABOTAGE = os.environ.get("WS_SABOTAGE") == "1"
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("  [%s] %s %s" % ("PASS" if ok else "FAIL", name, detail))


def sha(path):
    import hashlib
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


subprocess.run(["make", "-s", "-C", os.path.join(ROOT, "firmware"), "all"], check=True,
               stdout=subprocess.DEVNULL)
os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
stamp = time.strftime("%Y%m%d-%H%M%S")
OUT = wrapscope.unique_path(os.path.join(ROOT, "results", "p4-wrapscope-patched-%s.elf" % stamp))
OUT_BASE = wrapscope.unique_path(os.path.join(ROOT, "results", "p4-baseline-patched-%s.elf" % stamp))
REPORT = OUT[:-len(".elf")] + ".report.json"

# ---- B4.1 / B4.2: detection ----
_, _, sites = wrapfix.find_sites(ELF)
names = [s["function"] for s in sites]
check("B4.1 exactly 1 site in wrapscope.elf, in up32_b1_deadline", names == ["up32_b1_deadline"], "(found %s)" % names)
check("B4.2 0 sites in up32_ok (and in every other routine)", "up32_ok" not in names and len(names) == 1)
s = sites[0] if sites else None
check("B4.1 registers decoded from the encodings: rD=r0 rM=r1 rN(now)=r3",
      s is not None and (s["rD"], s["rM"], s["rN"]) == (0, 1, 3))
_, _, bsites = wrapfix.find_sites(BASE_ELF)
check("B4.1 also finds expired_bad in baseline.elf (no hard-coded addresses)",
      [x["function"] for x in bsites] == ["expired_bad"], "(found %s)" % [x["function"] for x in bsites])

# ---- B4.3 - B4.5: patch ----
env = dict(os.environ, WRAPFIX_SABOTAGE="1" if SABOTAGE else "0")
before = sha(ELF)
p = subprocess.run([sys.executable, os.path.join(ROOT, "harness", "wrapfix.py"), "patch", ELF, OUT,
                    "--report", REPORT], capture_output=True, text=True, env=env)
print("    " + "\n    ".join(p.stdout.strip().splitlines()))
check("B4.3 wrapfix patch exit 0, new file written", p.returncode == 0 and os.path.exists(OUT))
check("B4.3 input ELF unchanged (sha256)", sha(ELF) == before)
a, b = open(ELF, "rb").read(), open(OUT, "rb").read() if os.path.exists(OUT) else b""
check("B4.4 same size (%d bytes)" % len(a), len(a) == len(b))
diff = [i for i in range(min(len(a), len(b))) if a[i] != b[i]]
site_bytes = set(range(s["file_offset"], s["file_offset"] + 6)) if s else set()
check("B4.4 byte diff confined to the 3 halfwords at file offset %#x" % (s["file_offset"] if s else 0),
      bool(diff) and set(diff) <= site_bytes, "(%d bytes differ)" % len(diff))
rep = json.load(open(REPORT)) if os.path.exists(REPORT) else {"sites": []}
e = rep["sites"][0] if rep["sites"] else {}
check("B4.5 report: 4408 4298 bf8c -> 1a18 4288 bf34, 11 bits flipped",
      e.get("old") == ["4408", "4298", "bf8c"] and e.get("new") == ["1a18", "4288", "bf34"]
      and e.get("bits_flipped") == 11, "(%s -> %s, %s bits)" % (e.get("old"), e.get("new"), e.get("bits_flipped")))
_, _, again = wrapfix.find_sites(OUT) if os.path.exists(OUT) else (None, None, [1])
check("B4.6 patched ELF contains 0 faulty sites (idempotent)", not again)
r = subprocess.run([sys.executable, os.path.join(ROOT, "harness", "wrapfix.py"), "patch", ELF, OUT],
                   capture_output=True, text=True)
check("B4.6 refuses to overwrite an existing output file", r.returncode != 0 and "refusing to overwrite" in (r.stdout + r.stderr))

# ---- B4.7 / B4.8: campaign on unpatched and patched ELF ----
cases = build_cases()
log0, lines0, meta0 = wrapscope.run(cases, ELF, "p4-unpatched", case_timeout=20, quiet=True)
log1, lines1, meta1 = wrapscope.run(cases, OUT, "p4-patched", case_timeout=20, quiet=True)
summary = summarize(log1)
check("campaigns ran with no harness errors", not meta0["error"] and not meta1["error"]
      and not any(x["verdict"].startswith("ERROR") for x in lines0 + lines1),
      "(%d cases each, %.1f s + %.1f s)" % (len(cases), meta0["seconds"], meta1["seconds"]))


def per(lines):
    d = {}
    for x in lines:
        d.setdefault(x["routine"], []).append(x)
    return d


u, pt = per(lines0), per(lines1)
b1_before = sum(1 for x in u["up32_b1_deadline"] if x["verdict"].startswith("FAIL"))
b1_after = [x for x in pt["up32_b1_deadline"] if x["verdict"].startswith("FAIL")]
check("B4.7 up32_b1_deadline: %d FAIL before -> 0 FAIL after patch" % b1_before,
      b1_before > 0 and not b1_after, "(after: %d FAIL%s)" % (len(b1_after),
                                                              ", first %s" % b1_after[0]["case"] if b1_after else ""))


def key(x):
    c = x["case"]
    return (c["origin"], c["timeout"], c["poll_step"], c["max_ticks"])


ok_obs = {key(x): x["observed"] for x in pt["up32_ok"]}
b1_obs = {key(x): x["observed"] for x in pt["up32_b1_deadline"]}
check("B4.7 patched up32_b1_deadline == up32_ok on all %d cases" % len(b1_obs), b1_obs == ok_obs)
changed = [n for n in u if n != "up32_b1_deadline" and [x["observed"] for x in u[n]] != [x["observed"] for x in pt[n]]]
check("B4.8 every other routine (%d) observed identical to the unpatched run" % (len(u) - 1), not changed,
      "(changed: %s)" % changed if changed else "")

# ---- B4.9: the P1 baseline binary, repaired by WrapFix, now waits 500 ticks in both runs ----
q = subprocess.run([sys.executable, os.path.join(ROOT, "harness", "wrapfix.py"), "patch", BASE_ELF, OUT_BASE],
                   capture_output=True, text=True, env=env)
bl = subprocess.run([os.path.join(ROOT, "harness", "run_baseline.sh")], capture_output=True, text=True,
                    env=dict(os.environ, ELF=OUT_BASE, EXPECT_FIXED="1"))
tail = [ln for ln in bl.stdout.splitlines() if "bad" in ln.lower() or "RESULT" in ln]
check("B4.9 patched baseline.elf: buggy routine now waits 0x1F4 at counter 0xFFFFFF00",
      q.returncode == 0 and bl.returncode == 0 and "RESULT: PASS" in bl.stdout, "(%s)" % "; ".join(tail[-3:]))

print("report:  %s" % os.path.relpath(REPORT, ROOT))
print("patched: %s" % os.path.relpath(OUT, ROOT))
print("log: %s" % os.path.relpath(log1, ROOT))
print("summary: %s" % os.path.relpath(summary, ROOT))
ok = all(results)
print("RESULT: %s (%d/%d checks)" % ("PASS" if ok else "FAIL", sum(results), len(results)))
sys.exit(0 if ok else 1)
