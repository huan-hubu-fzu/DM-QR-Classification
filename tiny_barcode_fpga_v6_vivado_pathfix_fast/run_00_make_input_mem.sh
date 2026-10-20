#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python tools/make_input_mem_128x128.py
