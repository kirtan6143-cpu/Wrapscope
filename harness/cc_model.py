#!/usr/bin/env python3
"""Independent reference model of ChronoCore (spec/INTERFACE.md section 9).

Written from the specification text, deliberately in a different style from the
C device model (qemu/chronocore.c): Python integers, one 64-bit counter value,
deadlines as plain numbers mod 2**64, channel state as strings. It is used as a
second implementation (checklist A10): harness/cc_diff.py runs the same random
register script on both and any difference is a bug in one of them.
"""
M64 = (1 << 64) - 1
M32 = (1 << 32) - 1

ID = 0x31524843
OFF = {"ID": 0x00, "STATUS": 0x04, "COMMIT": 0x08, "ACK": 0x0C, "SNAP": 0x10, "SNAP_LO": 0x14,
       "SNAP_HI": 0x18, "DELAY0": 0x20, "DONE0_LO": 0x24, "DONE0_HI": 0x28, "DELAY1": 0x30,
       "DONE1_LO": 0x34, "DONE1_HI": 0x38, "SEED_LO": 0x40, "SEED_HI": 0x44, "LOAD": 0x48, "STEP": 0x4C}
NAME = {v: k for k, v in OFF.items()}

OK, BAD_MASK, BUSY, MISSING = 0, 1, 2, 3


class Channel:
    def __init__(self):
        self.state = "IDLE"      # IDLE / ARMED / DONE
        self.staged = False
        self.duration = 0
        self.deadline = 0
        self.expiry = 0          # DONEn_HI:DONEn_LO


class ChronoCoreModel:
    def __init__(self):
        self.counter = 0
        self.snap = 0
        self.seed_lo = self.seed_hi = 0
        self.last = OK
        self.ch = [Channel(), Channel()]
        self.coverage = {"commit_ok": 0, "commit_bad_mask": 0, "commit_busy": 0, "commit_missing": 0,
                         "expired_by_step": 0, "expired_duration0": 0, "expired_in_big_step": 0,
                         "acked_done": 0, "deadline_crossed_2^32": 0, "deadline_crossed_2^64": 0}

    # -- spec 9.3: IRQ level --------------------------------------------------
    @property
    def irq(self):
        return any(c.state == "DONE" for c in self.ch)

    def status(self):
        bits = 0
        for i, c in enumerate(self.ch):
            bits |= (c.state == "ARMED") << i
            bits |= (c.state == "DONE") << (2 + i)
            bits |= c.staged << (4 + i)
        return bits | (self.last << 8)

    # -- spec 9.2: COMMIT -----------------------------------------------------
    def commit(self, mask):
        chosen = [i for i in range(2) if mask >> i & 1]
        if mask not in (1, 2, 3):
            code = BAD_MASK
        elif any(self.ch[i].state != "IDLE" for i in chosen):
            code = BUSY
        elif any(not self.ch[i].staged for i in chosen):
            code = MISSING
        else:
            code = OK
        self.last = code
        self.coverage[("commit_ok", "commit_bad_mask", "commit_busy", "commit_missing")[code]] += 1
        if code != OK:
            return
        sample = self.counter                    # one sample for every selected channel
        for i in chosen:
            c = self.ch[i]
            c.staged = False
            c.deadline = (sample + c.duration) & M64
            if (sample >> 32) != (c.deadline >> 32):
                self.coverage["deadline_crossed_2^32"] += 1
            if c.deadline < sample:
                self.coverage["deadline_crossed_2^64"] += 1
            if c.duration == 0:
                c.state, c.expiry = "DONE", sample
                self.coverage["expired_duration0"] += 1
            else:
                c.state = "ARMED"

    # -- spec 9.4: test clock STEP, tick by tick in principle ------------------
    def step(self, n):
        # Equivalent to n single ticks: a channel expires on the tick where the
        # counter becomes equal to its deadline.
        for c in self.ch:
            if c.state == "ARMED":
                distance = (c.deadline - self.counter) & M64
                if 1 <= distance <= n:
                    c.state, c.expiry = "DONE", c.deadline
                    self.coverage["expired_by_step"] += 1
                    if distance < n:
                        self.coverage["expired_in_big_step"] += 1
        self.counter = (self.counter + n) & M64

    def write(self, off, v):
        v &= M32
        n = NAME.get(off)
        if n == "SNAP" and v & 1:
            self.snap = self.counter
        elif n == "SEED_LO":
            self.seed_lo = v
        elif n == "SEED_HI":
            self.seed_hi = v
        elif n == "LOAD" and v & 1:
            self.counter = (self.seed_hi << 32) | self.seed_lo
        elif n == "STEP":
            self.step(v)
        elif n in ("DELAY0", "DELAY1"):
            c = self.ch[0 if n == "DELAY0" else 1]
            c.duration, c.staged = v, True
        elif n == "COMMIT":
            self.commit(v)
        elif n == "ACK":
            for i, c in enumerate(self.ch):
                if v >> i & 1 and c.state == "DONE":
                    c.state = "IDLE"
                    self.coverage["acked_done"] += 1

    def read(self, off):
        n = NAME.get(off)
        return {
            "ID": ID, "STATUS": self.status(),
            "SNAP_LO": self.snap & M32, "SNAP_HI": self.snap >> 32,
            "SEED_LO": self.seed_lo, "SEED_HI": self.seed_hi,
            "DONE0_LO": self.ch[0].expiry & M32, "DONE0_HI": self.ch[0].expiry >> 32,
            "DONE1_LO": self.ch[1].expiry & M32, "DONE1_HI": self.ch[1].expiry >> 32,
        }.get(n, 0)                                  # write-only / undefined read as 0
