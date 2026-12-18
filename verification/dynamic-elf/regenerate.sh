#!/bin/bash
# SPDX-License-Identifier: MIT
# Developer reference only.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
encoder=${1:-"$root/verification/armrv-pair/emit.py"}
w=$(mktemp -d)
trap 'rm -rf -- "$w"' EXIT
cd "$w"
python3 "$here/generate.py" layout.bin
as --64 "$here/writer.S" -o writer.o
ld -s -z noexecstack -o writer writer.o
python3 "$encoder" writer "$root/source/runtime/linux-x64-dynamic-fixture.cao"
