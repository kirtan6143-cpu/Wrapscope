#!/usr/bin/env python3
"""P3 acceptance test (docs/CHECKLIST.md, B3.1-B3.8).

Runs the full campaign on the real firmware and checks the bug library.
Prints one line per check and RESULT: PASS / FAIL. Exit 0 = PASS.
WS_SABOTAGE=1 pretends a buggy routine is correct: the test must then FAIL (A2).
"""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from harness import wrapscope  # noqa: E402
from harness.campaign import build_cases  # noqa: E402
from harness.summarize import summarize  # noqa: E402

ELF = os.path.join(ROOT, "firmware", "build", "wrapscope.elf")
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print("  [%s] %s %s" % ("PASS" if ok else "FAIL", name, detail))


subprocess.run(["make", "-s", "-C", os.path.join(ROOT, "firmware"), "all"], check=True,
               stdout=subprocess.DEVNULL)
by_name, _ = wrapscope.load_routines()
if os.environ.get("WS_SABOTAGE") == "1":
    by_name["up32_b1_deadline"] = dict(by_name["up32_b1_deadline"], correct=True)

# ---- B3.1: every routine exists in the firmware with the right name and id ----
nm = subprocess.run(["arm-none-eabi-nm", ELF], capture_output=True, text=True, check=True).stdout
syms = {line.split()[2] for line in nm.splitlines() if len(line.split()) == 3}
gen = open(os.path.join(ROOT, "firmware", "build", "ws_routines_gen.h")).read()
table = {int(m.group(1), 16): m.group(2) for m in re.finditer(r"\{ (0x[0-9a-f]+)u, WS_API_\w+, .*?, (\w+)(?:, 0)? ?\}", gen)}
table.update({int(m.group(1), 16): m.group(2) for m in re.finditer(r"\{ (0x[0-9a-f]+)u, WS_API_READ64, 0u, WS_UP, 0, (\w+) \}", gen)})
missing = [n for n in by_name if n not in syms]
wrong_id = [n for n, r in by_name.items() if table.get(r["id"]) != n]
check("B3.1 all %d routines present with spec ids" % len(by_name), not missing and not wrong_id,
      "(missing %s, wrong id %s)" % (missing, wrong_id) if missing or wrong_id else "")

# ---- B3.5: the case list is deterministic ----
cases = build_cases()
check("B3.5 case list deterministic (%d cases)" % len(cases), cases == build_cases())

# ---- run the campaign ----
log, lines, meta = wrapscope.run(cases, ELF, "p3-campaign", case_timeout=20, quiet=True)
check("campaign ran with no harness errors", meta["error"] is None
      and not any(r["verdict"].startswith("ERROR") for r in lines), "(%s, %.1f s)" % (meta["counts"], meta["seconds"]))

per = {}
for r in lines:
    per.setdefault(r["routine"], []).append(r)

# ---- B3.2: correct routines never fail ----
for name, info in sorted(by_name.items(), key=lambda kv: kv[1]["id"]):
    if info["correct"]:
        fails = [r for r in per[name] if r["verdict"].startswith("FAIL")]
        check("B3.2 %s: 0 FAIL in %d cases" % (name, len(per[name])), not fails,
              "(%d fails, first %s)" % (len(fails), fails[0]["case"]) if fails else "")

# ---- B3.3 / B3.4: every bug caught with the expected kind, and passes some ordinary case ----
for name, info in sorted(by_name.items(), key=lambda kv: kv[1]["id"]):
    if info["correct"]:
        continue
    kinds = {r["verdict"] for r in per[name] if r["verdict"].startswith("FAIL")}
    want = set(info["expect_fail"])
    check("B3.3 %s (%s) caught as %s" % (name, info["bug"], "/".join(sorted(want))),
          bool(kinds & want), "(saw %s)" % sorted(kinds))
    check("B3.4 %s also passes ordinary cases" % name, any(r["verdict"] == "PASS" for r in per[name]))

# ---- B3.6: results table generated from the log; totals reconcile ----
summary = summarize(log)
text = open(summary).read()
check("B3.6 summary generated and totals reconcile", "-> OK" in text, "(%s)" % os.path.relpath(summary, ROOT))

# ---- B3.7: assembly twins give identical results to the C versions ----
def key(r):
    c = r["case"]
    return (c["origin"], c["timeout"], c["poll_step"], c["max_ticks"])
for name, info in by_name.items():
    if "twin" in info:
        a = {key(r): r["observed"] for r in per[name]}
        c = {key(r): r["observed"] for r in per[info["twin"]]}
        check("B3.7 %s == %s on all %d cases" % (name, info["twin"], len(a)), a == c and len(a) > 0)

# ---- extra: correct routines behave the same at every origin (time-origin shift) ----
for name, info in by_name.items():
    if info["correct"] and info["api"] == "timeout":
        groups = {}
        for r in per[name]:
            c = r["case"]
            groups.setdefault((c["timeout"], c["poll_step"], c["max_ticks"]), set()).add(
                (r["observed"]["status"], r["observed"]["fired_after"] if r["observed"]["status"] == "FIRED" else None))
        check("origin-shift %s: same result at every origin" % name, all(len(v) == 1 for v in groups.values()))

# ---- B3.8: the B1 pattern WrapFix needs is unchanged ----
dis = subprocess.run(["arm-none-eabi-objdump", "-d", ELF], capture_output=True, text=True).stdout
b1 = dis[dis.index("<up32_b1_deadline>:"):].split("\n\n")[0]
check("B3.8 up32_b1_deadline still compiles to add / cmp / ite hi",
      "add\tr0, r1" in b1 and "cmp\tr0, r3" in b1 and "ite\thi" in b1)

ok = all(results)
print("log: %s" % os.path.relpath(log, ROOT))
print("RESULT: %s (%d/%d checks)" % ("PASS" if ok else "FAIL", sum(results), len(results)))
sys.exit(0 if ok else 1)
