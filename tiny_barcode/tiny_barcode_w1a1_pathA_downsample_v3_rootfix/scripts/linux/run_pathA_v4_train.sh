#!/usr/bin/env bash
set -e
cd "$(dirname "$0")/../.."
CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES:-0} python W1A1/tiny_barcode_w1a1/train_w1a1_mid_only_v4_pathA_downsample.py "$@"
