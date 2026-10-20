#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
exec ./scripts/linux/run_pathA_v4_train.sh "$@"
