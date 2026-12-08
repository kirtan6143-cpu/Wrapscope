#!/usr/bin/env python3
"""P2 acceptance test (docs/CHECKLIST.md, B2.1-B2.9).

Runs the real firmware in QEMU through the harness and checks each P2 item.
Prints one line per check and RESULT: PASS / FAIL. Exit 0 = PASS.
Set WS_SABOTAGE=1 to deliberately expect a wrong answer: the test must then FAIL
(this proves the test can catch a problem; checklist A2).
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from harness import wrapscope  # noqa: E402

ELF = os.path.join(ROOT, "firmware", "build", "wrapscope.elf")
ELF_HANG = os.path.join(ROOT, "firmware", "build", "wrapscope_hang.elf")
ELF_BASELINE = os.path.join(ROOT, "firmware", "build", "baseline.elf")
SABOTAGE = os.environ.get("WS_SABOTAGE") == "1"

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print("  [%s] %s %s" % ("PASS" if ok else "FAIL", name, detail))


subprocess.run(["make", "-s", "-C", os.path.join(ROOT, "firmware"), "all"], check=True,
               stdout=subprocess.DEVNULL)

# ---- B2.6: spec reference examples through the real firmware (correct routine) ----
E = [  # (name, case, expected observed result)
    ("E1", {"origin": 0xFFFFFF00, "timeout": 500, "poll_step": 1, "max_ticks": 100000}, ("FIRED", 500)),
    ("E2", {"origin": 0xFFFFFF00, "timeout": 500, "poll_step": 3, "max_ticks": 100000}, ("FIRED", 501)),
    ("E3", {"origin": 0, "timeout": 0, "poll_step": 1, "max_ticks": 10}, ("FIRED", 0)),
    ("E6", {"origin": 5, "timeout": 500, "poll_step": 1, "max_ticks": 400}, ("HANG", 400)),
]
if SABOTAGE:
    E[0] = ("E1", E[0][1], ("FIRED", 499))     # deliberately wrong expectation
cases = [dict(routine="up32_ok", **c) for _, c, _ in E]
_, lines, meta = wrapscope.run(cases, ELF, "p2-examples", case_timeout=10, quiet=True)
for (name, _, (st, fa)), rec in zip(E, lines):
    obs = rec["observed"]
    check("B2.6 %s observed %s %s" % (name, st, fa),
          obs.get("status") == st and obs.get("fired_after") == fa and rec["verdict"] == "PASS",
          "(got %s, verdict %s)" % (obs, rec["verdict"]))

# ---- B2.3: all cases in ONE QEMU session ----
check("B2.3 one QEMU session for %d cases" % len(cases), meta["error"] is None and meta["cases"] == len(cases))

# ---- B2.1 / B2.2: mailbox magic, version and layout verified by the driver ----
raw = [json.loads(x) for x in open(os.path.join(ROOT, "results", "%s-%s.raw.jsonl" % (meta["tag"], meta["stamp"])))]
check("B2.1/B2.2 mailbox magic, version, layout", raw[0].get("ready") is True and raw[0].get("layout_ok") is True,
      "(%s)" % raw[0])

# ---- B2.5: every log line matches spec section 8 ----
KEYS = {"case_id", "routine_id", "routine", "api", "case", "observed", "expected", "verdict"}
schema_ok = all(set(r) == KEYS and isinstance(r["case_id"], int) and isinstance(r["case"], dict)
                and isinstance(r["observed"], dict) and isinstance(r["verdict"], str) for r in lines)
check("B2.5 log schema matches spec section 8", schema_ok)

# ---- B2.4: verdicts come from the oracle (re-derive independently from the log) ----
from harness.oracle import verdict  # noqa: E402
check("B2.4 every verdict equals oracle.verdict(case, observed)",
      all(verdict(r["api"], r["case"], r["observed"]) == r["verdict"] for r in lines))

# ---- B2.7: unknown routine id is reported as an error ----
_, bad, _ = wrapscope.run([{"routine_id": 153, "api": "timeout", "origin": 0, "timeout": 1,
                            "poll_step": 1, "max_ticks": 10}], ELF, "p2-badroutine", 10, quiet=True)
check("B2.7 unknown routine id -> ERROR_BAD_ROUTINE", bad[0]["verdict"] == "ERROR_BAD_ROUTINE",
      "(got %s)" % bad[0]["verdict"])

# ---- B2.8: firmware that never answers -> clear timeout, no endless wait ----
_, hang, hmeta = wrapscope.run([dict(routine="up32_ok", **E[0][1])], ELF_HANG, "p2-noanswer",
                               case_timeout=3, quiet=True)
check("B2.8 frozen firmware -> ERROR_NO_ANSWER with message",
      hang[0]["verdict"] == "ERROR_NO_ANSWER" and "no answer" in (hmeta["error"] or ""),
      "(%s)" % hmeta["error"])

# ---- wrong firmware: harness refuses to run (missing mailbox symbols) ----
try:
    wrapscope.run(cases[:1], ELF_BASELINE, "p2-wrongelf", 5, quiet=True)
    check("B2.2 wrong firmware is refused", False)
except SystemExit as e:
    check("B2.2 wrong firmware is refused", "missing symbols" in str(e))

# ---- B2.9 / A5: repeatability ----
_, again, _ = wrapscope.run(cases, ELF, "p2-repeat", case_timeout=10, quiet=True)
check("B2.9 two runs give identical observed results",
      [r["observed"] for r in lines] == [r["observed"] for r in again])

ok = all(results)
print("RESULT: %s (%d/%d checks)" % ("PASS" if ok else "FAIL", sum(results), len(results)))
sys.exit(0 if ok else 1)
