#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
exec ./scripts/linux/check_pathA_strides.sh "$@"
