# WrapScope website

An interactive front end for WrapScope. Six pages: Experiment, Campaign, WrapFix,
ChronoCore, Evidence and Limits. It has two modes, and the badge in the header always
says which one is active.

| Mode | What it does | Needs |
|---|---|---|
| **LIVE** | Runs any start value you type on QEMU through `harness/wrapscope.py` and the real oracle | Ubuntu, QEMU, gdb-multiarch, built firmware |
| **REPLAY** | Shows recorded runs from `results/`; new inputs get a labelled preview only | Any browser |

Every value on screen is labelled **LIVE** (just run), **RECORDED** (from a log file),
**DERIVED** (computed in the browser from the inputs or the specification) or
**CONCEPTUAL** (the 3D/2D teaching model).

## Live mode (the demo laptop)

```sh
web/start.sh          # then open http://127.0.0.1:8765
```

The first start builds `web/build/wrapscope.elf`: the team's 14 routines plus 7 real-world
ones from `web/firmware/`. **Nothing in `firmware/`, `spec/` or `harness/` is changed**; the
team's launcher and oracle are used as they are. After editing a routine, run
`web/scripts/build_firmware.sh` and start again.

The built site in `web/frontend/dist` is served directly, so Node is not needed for the
demo. The backend uses only the Python standard library, listens on 127.0.0.1 only, accepts
only routines from the built table, runs one request at a time with a time limit, and writes
each run as `results/web-live-<time>.jsonl` (plus `.gdb.txt`, `.meta.json`). It never
deletes files.

## Replay mode (any computer, or GitHub Pages)

```sh
cd web/frontend/dist && python3 -m http.server 8800     # open http://127.0.0.1:8800
```

For GitHub Pages, publish the contents of `web/frontend/dist`.

## Rebuilding

```sh
python3 web/scripts/build_replay.py --paper-evidence PATH/TO/WrapScope_paper_evidence_v2
cd web/frontend && npm install && npm run build
```

`build_replay.py` reads only existing result files and copies the originals into
`web/frontend/public/evidence/` so the Evidence drawer can show them.

## Tests

```sh
node --experimental-strip-types web/tests/explain.test.mjs           # wording for every recorded entry (Node 22.6+)
python3 web/tests/browser_test.py http://127.0.0.1:8765              # clicks through the running site
python3 web/tests/failure_test.py                                    # broken QEMU, lost backend, offline
```

The last two need Python Playwright and Chrome.

## Troubleshooting

- Header says REPLAY on the demo laptop: the backend is not running, or `/api/health`
  found no QEMU, GDB or ELF. Run `curl http://127.0.0.1:8765/api/health`.
- Header says ERROR after a run: the launcher failed. No verdict is shown for a failed run.
- ChronoCore live runs need the patched QEMU (`tools/build_qemu.sh`); the website shows
  the recorded P6 results and a browser copy of `harness/cc_model.py`.
- No 3D view: the browser has no WebGL. The 2D view is used automatically.
