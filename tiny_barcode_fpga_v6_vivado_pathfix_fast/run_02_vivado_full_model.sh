#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
vivado -mode batch -source 05_vivado/run_vivado_full_model.tcl
