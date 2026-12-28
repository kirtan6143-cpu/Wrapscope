# Repository audit (what the website relies on)

- Base: branch p4-p6-p7 at f4cdd49. The website lives in web/ only; no existing file is changed.
- Routines: 14 in spec/routines.json (B1-B6, B8 and seven correct ones). The website's own
  firmware adds 7 real-world routines from web/firmware/ (ids 80-86).
- The six-page manuscript and routine table use B8 for off-by-one. B7 is unused.
- Launcher: `python3 harness/wrapscope.py --cases FILE --elf ELF --tag NAME --case-timeout S`.
  Writes results/NAME-<time>.jsonl, .meta.json, .gdb.txt, .job.json, .raw.jsonl.
- Case fields (spec/INTERFACE.md): width_bits, direction, origin, timeout, poll_step,
  max_ticks; read64: origin64, inject. The oracle (harness/oracle.py) decides FIRED, HANG
  or OUT_OF_CONTRACT; the launcher turns that into PASS / FAIL_* verdicts.
- Recorded runs used: evidence-p4-unpatched (3,586 cases, 9.02 s), evidence-p4-patched,
  realworld (5,308 cases, 13.24 s), webcheck (the one-tick check), and the older
  8 Dec campaign meta (9.42 s), each shown with its own time.
- WrapFix: evidence-p4-wrapscope-patched report (site 0x43c, 11 bits) and the P4 test log (16/16).
- ChronoCore: qemu/chronocore.c register map, evidence-p6 log (20/20) and the
  differential result (101,051 operations, 27,076 reads, 0 mismatches).
