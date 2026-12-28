#!/usr/bin/env bash
# Builds the website's own firmware: the team's 14 routines plus 7 real-world ones.
# Output goes to web/build only. firmware/ and spec/ are read, never changed.
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p web/build
python3 - <<'PY'
import json
a = json.load(open("spec/routines.json"))["routines"]
b = json.load(open("web/firmware/realworld_routines.json"))["routines"]
json.dump({"routines": a + b}, open("web/build/routines.json", "w"), indent=1)
PY
python3 tools/gen_routines.py web/build/routines.json web/build/ws_routines_gen.h
# Same compiler flags as the team's build (firmware/Makefile). -o keeps the header made above.
make -s -C firmware BUILD=../web/build \
  ROUTINES_C="routines/timeout_c.c ../web/firmware/realworld.c" \
  -o ../web/build/ws_routines_gen.h ../web/build/wrapscope.elf
echo "built web/build/wrapscope.elf"
