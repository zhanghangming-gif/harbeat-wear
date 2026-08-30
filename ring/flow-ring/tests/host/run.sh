#!/usr/bin/env bash
set -euo pipefail

test_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
project_dir="$(cd "${test_dir}/../.." && pwd)"
build_dir="$(mktemp -d)"
trap 'rm -rf "${build_dir}"' EXIT

cc -std=c11 -Wall -Wextra -Werror \
  -I"${project_dir}/include" \
  "${project_dir}/src/usb_ack.c" \
  "${test_dir}/test_usb_ack.c" \
  -o "${build_dir}/test_usb_ack"

"${build_dir}/test_usb_ack"
