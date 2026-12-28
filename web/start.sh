#!/usr/bin/env bash
# Live demo on Ubuntu: builds the website's firmware if needed, then starts the site.
set -e
cd "$(dirname "$0")/.."
[ -f web/build/wrapscope.elf ] || web/scripts/build_firmware.sh
exec python3 web/backend/server.py
