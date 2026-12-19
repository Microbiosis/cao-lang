#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
if [[ $# != 2 || $2 != /* ]]; then
  echo "usage: $0 linux-x64|linux-arm64|linux-riscv64|win64 ABSOLUTE_NEW_OUTPUT" >&2
  exit 2
fi
target=$1
out=$2
[[ ! -e /nonexistent && ! -e "$out" && ! -L "$out" ]]
src=$root/source/tools/workspace-lock-write.cao
native=()
validator=()
case "$target" in
  linux-x64) cc=$root/bootstrap/linux-x64/cao ;;
  linux-arm64|linux-riscv64)
    isa=${target#linux-}
    [[ $isa != arm64 ]] || isa=aarch64
    q=${QEMU_BIN_DIR:-/usr/bin}/qemu-$isa
    [[ $q = /* && -x $q ]]
    cc=$root/bootstrap/$target/cao
    native=("$q")
    validator=(--runner "$q")
    ;;
  win64) cc=$root/bootstrap/linux-x64/cao ;;
  *) exit 2 ;;
esac
env -i PATH=/nonexistent "${native[@]}" "$cc" "$target" "$src" "$out"
if [[ $target == win64 ]]; then
  printf 'Windows x86-64 cross-build only; no run in this harness.\n'
else
  python3 "$root/verification/workspace-lock/native/verify.py" "$out" "${validator[@]}"
fi
