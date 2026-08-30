#!/usr/bin/env bash
set -euo pipefail

root_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

python3 -m py_compile "${root_dir}"/tools/ring-data/*.py
python3 "${root_dir}/tests/host/test_profile_replay.py"
