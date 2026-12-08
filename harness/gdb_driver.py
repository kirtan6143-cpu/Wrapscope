# WrapScope GDB-side driver. Runs INSIDE GDB (gdb -x gdb_driver.py).
#
# It only moves data: writes each case into the firmware mailbox, lets the
# firmware run, injects a tick when asked, and records the raw result.
# It never decides what the correct answer is; that is the oracle's job,
# done afterwards by harness/wrapscope.py.
#
# Input : $WS_JOB  - JSON job file written by wrapscope.py
# Output: $WS_RAW  - one JSON object per line ("ready", then one per case)
import json
import os
import struct

import gdb

MAGIC, VERSION = 0x424D5357, 1
FIELDS = ["magic", "version", "seq", "ack", "routine_id", "origin", "timeout",
          "poll_step", "max_ticks", "origin64_lo", "origin64_hi", "inject",
          "status", "fired_after", "value_lo", "value_hi"]           # spec section 7

job = json.load(open(os.environ["WS_JOB"]))
raw = open(os.environ["WS_RAW"], "a")


def emit(obj):
    raw.write(json.dumps(obj) + "\n")
    raw.flush()


def words(inf, addr, n):
    return list(struct.unpack("<%dI" % n, bytes(inf.read_memory(addr, 4 * n))))


def put(inf, addr, values):
    inf.write_memory(addr, struct.pack("<%dI" % len(values), *values))


gdb.execute("set pagination off")
gdb.execute("set confirm off")
gdb.execute("target remote :%d" % job["port"])

sym = job["symbols"]
mb = sym["ws_mb"]
gdb.Breakpoint("*%d" % sym["ws_ready"], internal=True)
gdb.execute("continue")                       # run until the firmware has booted

inf = gdb.selected_inferior()
head = words(inf, mb, 16)

# Checklist B2.1: the mailbox layout GDB sees must match spec section 7 exactly.
layout_ok = all(
    int(gdb.parse_and_eval("(unsigned int)&ws_mb.%s" % name)) - mb == 4 * i
    for i, name in enumerate(FIELDS))
size_ok = int(gdb.parse_and_eval("sizeof(ws_mb)")) == 64
ok = head[0] == MAGIC and head[1] == VERSION and layout_ok and size_ok
emit({"ready": ok, "magic": head[0], "version": head[1],
      "layout_ok": layout_ok, "size_ok": size_ok})
if not ok:
    gdb.execute("kill")
    raise SystemExit(1)

gdb.Breakpoint("*%d" % sym["ws_case_done"], internal=True)
seq = head[2]

for i, req in enumerate(job["requests"]):
    seq = (seq + 1) & 0xFFFFFFFF
    # fields routine_id .. inject live at word offsets 4..11
    put(inf, mb + 16, [req["routine_id"], req["origin"], req["timeout"], req["poll_step"],
                       req["max_ticks"], req["origin64_lo"], req["origin64_hi"], req["inject"]])
    inject_addr = req.get("inject_addr")
    if req["inject"] and inject_addr is not None:
        gdb.execute("tbreak *%d" % inject_addr, to_string=True)   # one-shot breakpoint
    put(inf, mb + 8, [seq])                    # bump seq last: this starts the case

    injected = False
    while True:
        gdb.execute("continue", to_string=True)
        pc = int(gdb.parse_and_eval("(unsigned int)$pc"))
        if inject_addr is not None and pc == inject_addr and not injected:
            # One timer tick: low word +1, carry into the high word on wrap.
            lo, hi = words(inf, sym["ws_time_lo"], 1)[0], words(inf, sym["ws_time_hi"], 1)[0]
            lo = (lo + 1) & 0xFFFFFFFF
            if lo == 0:
                hi = (hi + 1) & 0xFFFFFFFF
            put(inf, sym["ws_time_lo"], [lo])
            put(inf, sym["ws_time_hi"], [hi])
            injected = True
            continue
        if pc == sym["ws_case_done"]:
            break
        emit({"index": i, "error": "unexpected stop at pc=%#x" % pc})
        gdb.execute("kill")
        raise SystemExit(1)

    w = words(inf, mb, 16)
    emit({"index": i, "ack_ok": w[3] == seq, "status": w[12], "fired_after": w[13],
          "value": (w[15] << 32) | w[14], "injected": injected})

gdb.execute("kill")
