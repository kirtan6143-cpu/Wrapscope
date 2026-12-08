#!/usr/bin/env python3
"""Turn a WrapScope JSONL log into a results table (checklist B3.6).

usage: python3 harness/summarize.py results/<run>.jsonl
Writes results/<run>.summary.md (new file) and returns its path.
Every number in the table is counted from the log; nothing is typed by hand.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLS = ["PASS", "FAIL_EARLY", "FAIL_LATE", "FAIL_HANG", "FAIL_TORN", "OUT_OF_CONTRACT", "ERROR"]


def bucket(v):
    return "ERROR" if v.startswith("ERROR") else v


def summarize(log_path):
    sys.path.insert(0, ROOT)
    from harness.wrapscope import load_routines, unique_path
    by_name, _ = load_routines()
    recs = [json.loads(line) for line in open(log_path) if line.strip()]
    rows, witness = {}, {}
    for r in recs:
        row = rows.setdefault(r["routine"], {c: 0 for c in COLS})
        row[bucket(r["verdict"])] += 1
        if r["verdict"].startswith("FAIL") and r["routine"] not in witness:
            witness[r["routine"]] = r

    out = ["# WrapScope campaign results", "",
           "Source log: `%s` (%d cases)" % (os.path.relpath(log_path, ROOT), len(recs)), "",
           "| Routine | Bug | Correct? | Cases | " + " | ".join(COLS) + " | Caught? |",
           "|---|---|---|---|" + "---|" * len(COLS) + "---|"]
    totals = {c: 0 for c in COLS}
    for name in sorted(rows, key=lambda n: by_name.get(n, {"id": 999})["id"]):
        row, info = rows[name], by_name.get(name, {})
        n = sum(row.values())
        fails = sum(row[c] for c in COLS if c.startswith("FAIL"))
        if info.get("correct"):
            caught = "n/a (0 false alarms)" if fails == 0 and row["ERROR"] == 0 else "FALSE ALARM"
        else:
            caught = "yes" if fails > 0 else "NO"
        out.append("| `%s` | %s | %s | %d | %s | %s |" % (
            name, info.get("bug") or "—", "yes" if info.get("correct") else "no", n,
            " | ".join(str(row[c]) for c in COLS), caught))
        for c in COLS:
            totals[c] += row[c]
    total_n = sum(totals.values())
    out.append("| **Total** | | | **%d** | %s | |" % (total_n, " | ".join("**%d**" % totals[c] for c in COLS)))
    out += ["", "Totals reconcile: %d cases = %s -> %s" % (
        len(recs), " + ".join("%d %s" % (totals[c], c) for c in COLS),
        "OK" if total_n == len(recs) else "MISMATCH"), "", "## First failing case (witness) per routine", ""]
    for name in sorted(witness, key=lambda n: by_name.get(n, {"id": 999})["id"]):
        w = witness[name]
        out.append("- `%s`: case %s -> observed %s, expected %s, verdict **%s**" % (
            name, json.dumps(w["case"]), json.dumps(w["observed"]), json.dumps(w["expected"]), w["verdict"]))
    path = unique_path(log_path[:-len(".jsonl")] + ".summary.md")
    open(path, "w").write("\n".join(out) + "\n")
    return path


if __name__ == "__main__":
    print(open(summarize(sys.argv[1])).read())
