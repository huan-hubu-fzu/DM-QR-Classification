#!/usr/bin/env bash
set -e
cd "$(dirname "$0")/../.."
python W1A1/tiny_barcode_w1a1/check_pathA_strides.py "$@"
