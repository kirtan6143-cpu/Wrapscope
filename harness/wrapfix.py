#!/usr/bin/env python3
"""WrapFix (P4): find and repair the B1 "absolute deadline" rollover bug in a
compiled Cortex-M (Thumb-2) ELF, in place and at the same size.

usage:
  python3 harness/wrapfix.py find  ELF            [--json]
  python3 harness/wrapfix.py patch ELF OUT        [--json] [--report REPORT.json]

The faulty idiom (what GCC -O1 emits for `return now >= start + timeout;`):

    ldr   rN, [rX, #imm]     ; rN = now   (the counter was just loaded)
    add   rD, rM             ; rD = start + timeout   <- carry out of bit 31 is lost
    cmp   rD, rN             ; deadline vs now
    ite   hi
    movhi rD, #0             ; deadline > now  -> "not yet"
    movls rD, #1             ; otherwise       -> "expired"

The repair rewrites three halfwords, keeping every other byte:

    subs  rD, rN, rD         ; elapsed = now - start      (modular, survives a wrap)
    cmp   rD, rM             ; elapsed vs timeout
    ite   cc                 ; carry clear = unsigned elapsed < timeout -> "not yet"
    (the two MOVs stay: their conditions come from the IT instruction)

Detection works on the raw instruction encodings, not on disassembly text:
the ELF is parsed with `struct` (section headers, symbol table, ARM mapping
symbols $t/$d so literal pools are never decoded as code). objdump is only
used to print a human-readable listing in the report.

Rules: the input file is never modified; OUT must not already exist.
Exit codes: find -> 0 always (prints the sites); patch -> 0 if >=1 site patched,
1 if nothing to patch or a site cannot be repaired at the same size, 2 on usage errors.

WRAPFIX_SABOTAGE=1 (test-only, checklist A2) keeps `ite hi` in the repair, which is
deliberately wrong: the P4 acceptance test must then FAIL.
"""
import argparse
import hashlib
import json
import os
import struct
import subprocess
import sys

# --------------------------------------------------------------------------- ELF parsing


class Elf32:
    """Just enough of an ELF32 little-endian reader for ARM executables."""

    def __init__(self, path):
        self.path = path
        self.data = open(path, "rb").read()
        d = self.data
        if d[:4] != b"\x7fELF" or d[4] != 1 or d[5] != 1:
            raise SystemExit("%s: not a 32-bit little-endian ELF" % path)
        (self.e_type, self.e_machine, _, _, _, self.e_shoff, _, _, _, _,
         self.e_shentsize, self.e_shnum, self.e_shstrndx) = struct.unpack_from("<HHIIIIIHHHHHH", d, 16)
        if self.e_machine != 40:
            raise SystemExit("%s: not an ARM ELF (e_machine=%d)" % (path, self.e_machine))
        self.sections = []
        for i in range(self.e_shnum):
            name, typ, flags, addr, off, size, link, info, align, entsize = struct.unpack_from(
                "<IIIIIIIIII", d, self.e_shoff + i * self.e_shentsize)
            self.sections.append({"name_off": name, "type": typ, "flags": flags, "addr": addr,
                                  "offset": off, "size": size, "link": link, "entsize": entsize,
                                  "index": i})
        shstr = self.sections[self.e_shstrndx]
        for s in self.sections:
            s["name"] = self._cstr(shstr["offset"] + s["name_off"])
        self.symbols = self._read_symbols()

    def _cstr(self, off):
        end = self.data.index(b"\0", off)
        return self.data[off:end].decode("ascii", "replace")

    def _read_symbols(self):
        syms = []
        for s in self.sections:
            if s["type"] != 2:            # SHT_SYMTAB
                continue
            strtab = self.sections[s["link"]]
            for i in range(s["size"] // 16):
                name, value, size, info, other, shndx = struct.unpack_from("<IIIBBH", self.data, s["offset"] + 16 * i)
                syms.append({"name": self._cstr(strtab["offset"] + name), "value": value, "size": size,
                             "type": info & 0xF, "shndx": shndx})
        return syms

    def section(self, name):
        for s in self.sections:
            if s["name"] == name:
                return s
        raise SystemExit("%s: no %s section" % (self.path, name))

    def functions(self, sec):
        """Thumb functions (STT_FUNC) inside section `sec`, sorted by address."""
        out = []
        for sym in self.symbols:
            if sym["type"] == 2 and sym["shndx"] == sec["index"] and sym["size"] > 0:
                out.append({"name": sym["name"], "addr": sym["value"] & ~1, "size": sym["size"]})
        return sorted(out, key=lambda f: f["addr"])

    def data_ranges(self, sec):
        """Address ranges marked as data by ARM mapping symbols ($d ... next $t/$a)."""
        marks = sorted((s["value"], s["name"][:2]) for s in self.symbols
                       if s["shndx"] == sec["index"] and s["name"][:2] in ("$t", "$a", "$d")
                       and (len(s["name"]) == 2 or s["name"][2] == "."))
        ranges, end = [], sec["addr"] + sec["size"]
        for i, (addr, kind) in enumerate(marks):
            if kind == "$d":
                nxt = marks[i + 1][0] if i + 1 < len(marks) else end
                ranges.append((addr, nxt))
        return ranges

    def file_offset(self, sec, addr):
        """Instruction address -> file offset, from the section header (sh_addr, sh_offset)."""
        if not sec["addr"] <= addr < sec["addr"] + sec["size"]:
            raise ValueError("address %#x outside %s" % (addr, sec["name"]))
        return sec["offset"] + (addr - sec["addr"])


# --------------------------------------------------------------------------- Thumb encodings

COND = {"eq": 0, "ne": 1, "cs": 2, "cc": 3, "mi": 4, "pl": 5, "vs": 6, "vc": 7,
        "hi": 8, "ls": 9, "ge": 10, "lt": 11, "gt": 12, "le": 13}


def is_32bit_first_half(hw):
    """Thumb-2: a halfword starting 0b11101, 0b11110 or 0b11111 begins a 32-bit instruction."""
    return (hw >> 11) in (0b11101, 0b11110, 0b11111)


def dec_add_reg(hw):
    """ADD (register) T2: 01000100 D mmmm ddd  -> (Rd, Rm) with Rd = D:ddd (Rd is also Rn).
    Also accept ADDS (register) T1 0001100 Rm Rn Rd when Rd == Rn."""
    if hw & 0xFF00 == 0x4400:
        rd = ((hw >> 4) & 0x8) | (hw & 0x7)
        reg_m = (hw >> 3) & 0xF
        if rd != 15 and reg_m != 15 and rd != 13 and reg_m != 13:
            return rd, reg_m
    if hw & 0xFE00 == 0x1800:
        reg_m, rn, rd = (hw >> 6) & 7, (hw >> 3) & 7, hw & 7
        if rd == rn:
            return rd, reg_m
        if rd == reg_m:                     # adds rD, rM, rD is the same sum
            return rd, rn
    return None


def dec_cmp_reg(hw):
    """CMP (register) T1: 0100001010 mmm nnn; T2: 01000101 N mmmm nnn  -> (Rn, Rm)."""
    if hw & 0xFFC0 == 0x4280:
        return hw & 7, (hw >> 3) & 7
    if hw & 0xFF00 == 0x4500:
        return ((hw >> 4) & 0x8) | (hw & 7), (hw >> 3) & 0xF
    return None


def enc_it(firstcond, pattern):
    """IT encoding 10111111 firstcond mask. pattern is the x/y/z letters after 'i' e.g. 'te'."""
    c0 = firstcond & 1
    mask, bit = 0, 3
    for letter in pattern[1:]:
        mask |= ((c0 if letter == "t" else c0 ^ 1) << bit)
        bit -= 1
    mask |= 1 << bit                    # terminating 1
    return 0xBF00 | (firstcond << 4) | mask


ITE_HI = enc_it(COND["hi"], "te")       # 0xBF8C
ITE_CC = enc_it(COND["cc"], "te")       # 0xBF34
assert ITE_HI == 0xBF8C and ITE_CC == 0xBF34


def dec_mov_imm(hw):
    """MOV(S) immediate T1: 00100 ddd iiiiiiii -> (Rd, imm8)."""
    if hw & 0xF800 == 0x2000:
        return (hw >> 8) & 7, hw & 0xFF
    return None


def dec_ldr_dest(hw):
    """Destination register of a 16-bit LDR (imm T1/T2, literal, register), else None."""
    if hw & 0xF800 == 0x6800:           # LDR Rt, [Rn, #imm5*4]
        return hw & 7
    if hw & 0xF800 == 0x9800:           # LDR Rt, [SP, #imm8*4]
        return (hw >> 8) & 7
    if hw & 0xF800 == 0x4800:           # LDR Rt, [PC, #imm8*4]
        return (hw >> 8) & 7
    if hw & 0xFE00 == 0x5800:           # LDR Rt, [Rn, Rm]
        return hw & 7
    return None


def dec_ldr32_dest(hw1, hw2):
    """Destination of 32-bit LDR.W Rt, [...] (T3 / T4 / literal), else None."""
    if hw1 & 0xFFF0 in (0xF8D0, 0xF850) or hw1 & 0xFF7F == 0xF85F:
        return (hw2 >> 12) & 0xF
    return None


def enc_subs_reg(rd, rn, reg_m):
    """SUBS (register) T1: 0001101 mmm nnn ddd  (low registers only)."""
    assert max(rd, rn, reg_m) <= 7
    return 0x1A00 | (reg_m << 6) | (rn << 3) | rd


def enc_cmp_reg(rn, reg_m):
    """CMP (register): T1 for two low registers, T2 otherwise."""
    if rn <= 7 and reg_m <= 7:
        return 0x4280 | (reg_m << 3) | rn
    return 0x4500 | ((rn & 8) << 4) | (reg_m << 3) | (rn & 7)


# --------------------------------------------------------------------------- search

def decode_stream(elf, sec, func, data_ranges):
    """Yield (addr, [hw] or [hw1, hw2]) for each instruction in func, skipping data."""
    addr, end = func["addr"], func["addr"] + func["size"]
    while addr < end:
        if any(a <= addr < b for a, b in data_ranges):
            addr += 2
            continue
        off = elf.file_offset(sec, addr)
        hw = struct.unpack_from("<H", elf.data, off)[0]
        if is_32bit_first_half(hw) and addr + 2 < end:
            hw2 = struct.unpack_from("<H", elf.data, off + 2)[0]
            yield addr, [hw, hw2]
            addr += 4
        else:
            yield addr, [hw]
            addr += 2


def find_sites(elf_path):
    elf = Elf32(elf_path)
    sec = elf.section(".text")
    data = elf.data_ranges(sec)
    sites = []
    for func in elf.functions(sec):
        insns = list(decode_stream(elf, sec, func, data))
        for i in range(len(insns) - 4):
            window = insns[i:i + 5]
            if any(len(w[1]) != 1 for w in window):
                continue
            (a0, [h_add]), (_, [h_cmp]), (_, [h_it]), (_, [h_m1]), (_, [h_m2]) = window
            add, cmp_, m1, m2 = dec_add_reg(h_add), dec_cmp_reg(h_cmp), dec_mov_imm(h_m1), dec_mov_imm(h_m2)
            if not (add and cmp_ and m1 and m2) or h_it != ITE_HI:
                continue
            rd, reg_m = add
            cn, now = cmp_
            if cn != rd or m1 != (rd, 0) or m2 != (rd, 1):
                continue
            # rN must have just been loaded as "now": the closest earlier write to rN is an LDR.
            loaded_at = None
            for addr, hws in reversed(insns[:i]):
                dest = dec_ldr_dest(hws[0]) if len(hws) == 1 else dec_ldr32_dest(*hws)
                if dest == now:
                    loaded_at = addr
                    break
                if len(hws) == 1 and (writes_low_reg(hws[0]) == now):
                    break
            if loaded_at is None:
                continue
            sites.append({"function": func["name"], "func_addr": func["addr"], "addr": a0,
                          "offset_in_func": a0 - func["addr"], "rD": rd, "rM": reg_m, "rN": now,
                          "now_loaded_at": loaded_at,
                          "old": [h_add, h_cmp, h_it], "file_offset": elf.file_offset(sec, a0),
                          "text": {"sh_addr": sec["addr"], "sh_offset": sec["offset"]}})
    return elf, sec, sites


def writes_low_reg(hw):
    """Rough 'which low register does this 16-bit instruction write' for the backward scan
    (only needs to stop the search conservatively; anything unknown returns None)."""
    top5 = hw >> 11
    if top5 in (0b00000, 0b00001, 0b00010, 0b00011):   # shifts, add/sub 3-reg/imm3
        return hw & 7
    if top5 in (0b00100, 0b00110, 0b00111):            # mov/add/sub imm8
        return (hw >> 8) & 7
    if hw & 0xFC00 == 0x4000 and (hw >> 6) & 0xF not in (0b1000, 0b1010, 0b1011):  # data-proc except tst/cmp/cmn
        return hw & 7
    return None


# --------------------------------------------------------------------------- patch

def repair_halfwords(site, sabotage=False):
    rd, reg_m, rn = site["rD"], site["rM"], site["rN"]
    if max(rd, rn) > 7:
        return None, "rD/rN not low registers: no 16-bit SUBS exists (needs a trampoline patch)"
    return [enc_subs_reg(rd, rn, rd), enc_cmp_reg(rd, reg_m), ITE_HI if sabotage else ITE_CC], None


def popcount(x):
    return bin(x).count("1")


def mnemonic_listing(elf_path, start, length):
    try:
        out = subprocess.run(["arm-none-eabi-objdump", "-d", "--start-address=%#x" % start,
                              "--stop-address=%#x" % (start + length), elf_path],
                             capture_output=True, text=True).stdout
        return [l.strip() for l in out.splitlines() if l.startswith(" ") and ":" in l]
    except FileNotFoundError:
        return []


def patch(elf_path, out_path, sabotage=False):
    if os.path.exists(out_path):
        raise SystemExit("refusing to overwrite existing file: %s" % out_path)
    if os.path.abspath(out_path) == os.path.abspath(elf_path):
        raise SystemExit("output must be a new file")
    elf, sec, sites = find_sites(elf_path)
    data = bytearray(elf.data)
    report = {"input": elf_path, "output": out_path,
              "input_sha256": hashlib.sha256(elf.data).hexdigest(), "sabotage": sabotage,
              "text_section": {"sh_addr": "%#x" % sec["addr"], "sh_offset": "%#x" % sec["offset"],
                               "sh_size": sec["size"]},
              "sites": []}
    ok_count = 0
    for s in sites:
        new, why = repair_halfwords(s, sabotage)
        entry = {"function": s["function"], "addr": "%#x" % s["addr"], "file_offset": "%#x" % s["file_offset"],
                 "registers": {"rD": "r%d" % s["rD"], "rM": "r%d" % s["rM"], "rN(now)": "r%d" % s["rN"]},
                 "old": ["%04x" % h for h in s["old"]]}
        if new is None:
            entry["skipped"] = why
        else:
            for k, hw in enumerate(new):
                struct.pack_into("<H", data, s["file_offset"] + 2 * k, hw)
            entry["new"] = ["%04x" % h for h in new]
            entry["bits_flipped"] = sum(popcount(a ^ b) for a, b in zip(s["old"], new))
            ok_count += 1
        report["sites"].append(entry)
    if ok_count == 0:
        return report, 1
    assert len(data) == len(elf.data)
    with open(out_path, "xb") as f:          # "x": fail if it appeared meanwhile
        f.write(bytes(data))
    report["output_sha256"] = hashlib.sha256(bytes(data)).hexdigest()
    report["size_bytes"] = len(data)
    for entry in report["sites"]:
        if "new" in entry:
            a = int(entry["addr"], 16)
            entry["before"] = mnemonic_listing(elf_path, a, 10)
            entry["after"] = mnemonic_listing(out_path, a, 10)
    return report, 0


# --------------------------------------------------------------------------- CLI

def print_sites(path, sites):
    print("WrapFix find: %s" % path)
    if not sites:
        print("  no B1 deadline idiom found")
    for s in sites:
        print("  site: %s @ %#x (+%d)  rD=r%d (start/deadline)  rM=r%d (timeout)  rN=r%d (now, loaded at %#x)"
              % (s["function"], s["addr"], s["offset_in_func"], s["rD"], s["rM"], s["rN"], s["now_loaded_at"]))
        print("        halfwords %s  at file offset %#x  (.text sh_addr %#x, sh_offset %#x)"
              % (" ".join("%04x" % h for h in s["old"]), s["file_offset"], s["text"]["sh_addr"], s["text"]["sh_offset"]))
    print("  sites found: %d" % len(sites))


def print_report(rep):
    print("WrapFix patch: %s -> %s%s" % (rep["input"], rep["output"], "   [SABOTAGE: ite hi kept]" if rep["sabotage"] else ""))
    for e in rep["sites"]:
        print("  %s @ %s (file offset %s)  %s" % (e["function"], e["addr"], e["file_offset"],
                                                  " ".join("%s=%s" % kv for kv in e["registers"].items())))
        if "skipped" in e:
            print("    SKIPPED: %s" % e["skipped"])
            continue
        print("    old -> new halfwords: %s -> %s   (%d bits flipped)"
              % (" ".join(e["old"]), " ".join(e["new"]), e["bits_flipped"]))
        for before, after in zip(e.get("before", []), e.get("after", [])):
            print("      %-44s | %s" % (before[:44], after))
    print("  patched sites: %d   output size: %s bytes" % (sum(1 for e in rep["sites"] if "new" in e), rep.get("size_bytes", "-")))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("find")
    f.add_argument("elf")
    f.add_argument("--json", action="store_true")
    p = sub.add_parser("patch")
    p.add_argument("elf")
    p.add_argument("out")
    p.add_argument("--json", action="store_true")
    p.add_argument("--report", help="also write the report as JSON to this NEW file")
    a = ap.parse_args()
    if a.cmd == "find":
        _, _, sites = find_sites(a.elf)
        if a.json:
            print(json.dumps(sites, indent=2))
        else:
            print_sites(a.elf, sites)
        return 0
    sabotage = os.environ.get("WRAPFIX_SABOTAGE") == "1"
    rep, code = patch(a.elf, a.out, sabotage)
    if a.json:
        print(json.dumps(rep, indent=2))
    else:
        print_report(rep)
    if a.report:
        with open(a.report, "x") as fh:
            json.dump(rep, fh, indent=2)
    if code:
        print("  nothing patched")
    return code


if __name__ == "__main__":
    sys.exit(main())
