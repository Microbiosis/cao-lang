#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Development reference opt-in. Only Cao and target QEMU are used in --replay.
set -euo pipefail
cd -- "$(dirname -- "$0")/../.."
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
case "${1:-}" in
  --reference) : "${CLANG:?Set the path to the development Clang with LLD}";;
  --replay) :;;
  *) echo 'usage: build.sh --reference | --replay' >&2; exit 2;;
esac
make_target() {
  local arch=$1 isa=$2 stem="$scratch/$1"
  local dst="native-toolchain/experimental/linux-$arch/cao-prel-compose-bound"
  if [[ $mode == --reference ]]; then
    "$CLANG" --target="$isa-linux-gnu" -fuse-ld=lld -Oz -ffreestanding -fno-builtin -fno-pic -fno-stack-protector -nostdlib -static -ffunction-sections -fdata-sections \
      -Wl,--gc-sections,-T,source/runtime/linux-armrv-bound-lock.reference.ld \
      source/runtime/linux-armrv-prel-lock.reference.S source/runtime/linux-armrv-bound-lock.reference.c -o "$stem.stub"
    python3 verification/armrv-bound-lock/emit-reference.py \
      "verification/armrv-prel-abi/native-replay/linux-$arch.composer" "$stem.stub" "$arch" "$stem.expected"
  fi
  env -i PATH=/nonexistent ./bootstrap/linux-x64/cao "linux-$arch" "source/runtime/linux-$arch-bound-lock.cao" "$stem.emit"
  env -i PATH=/nonexistent "${QEMU_BIN_DIR:-/usr/bin}/qemu-$isa" "$stem.emit" >"$stem.rebuilt"
  if [[ $mode == --reference ]]; then
    cmp "$stem.expected" "$stem.rebuilt"
    install -m 755 "$stem.rebuilt" "$dst"
  else
    cmp "$dst" "$stem.rebuilt"
  fi
  sha256sum "$dst"
}
mode=$1
make_target arm64 aarch64 & arm=$!
make_target riscv64 riscv64 & rv=$!
rc=0
wait "$arm" || rc=1
wait "$rv" || rc=1
exit "$rc"
