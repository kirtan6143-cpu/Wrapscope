#!/usr/bin/env python3
"""Runs the team's launcher (harness/wrapscope.py) unchanged, with the website's routine
table (web/build/routines.json: the 14 original routines plus 7 real-world ones)."""
import json, os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
from harness import wrapscope  # noqa: E402

def load_routines():
    data = json.load(open(os.path.join(ROOT, "web", "build", "routines.json")))["routines"]
    return {r["name"]: r for r in data}, {r["id"]: r for r in data}

wrapscope.load_routines = load_routines
wrapscope.main()
