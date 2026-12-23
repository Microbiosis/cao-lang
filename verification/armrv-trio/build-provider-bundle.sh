#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Reference regeneration uses Clang only for the independent test objects.
# Replay regenerates the shipped CMR1 packet with the Cao compiler.
set -euo pipefail
cd -- "$(dirname -- "$0")/../.."
mode=${1:-}
case "$mode" in
  --reference) : "${CLANG:?Set path to Clang for developer-only fixture regeneration}";;
  --replay) :;;
  *) echo 'usage: build-provider-bundle.sh --replay | --reference' >&2; exit 2;;
esac
s=$(mktemp -d)
trap 'rm -rf -- "$s"' EXIT
f=verification/armrv-trio/fixtures
for arch in arm64 riscv64; do
 if [[ $arch == arm64 ]]; then isa=aarch64;tag=arm;flags=();else isa=riscv64;tag=rv;flags=(-march=rv64im -mabi=lp64);fi
 if [[ $mode == --reference ]]; then
  for count in 2 3 4 5 6; do
   for ((i=0;i<count;i++)); do
    "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -DCHAIN="$count" -DPART="$i" -c "$f/provider-bundle.S" -o "$s/$tag-$count-$i.o"
   done
  done
  for count in 7 10 14 15; do
   for ((i=0;i<count;i++)); do
    entry=helper$i; [[ $i != 0 ]] || entry=provider
    def=(-DCALLEE=helper$((i+1))); [[ $i != $((count-1)) ]] || def=(-DLEAF=3)
    "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -DENTRY="$entry" "${def[@]}" -c "$f/provider-bundle.S" -o "$s/$tag-$count-$i.o"
   done
  done
  for k in entry helper extra; do
   "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -c "$f/provider-bundle-$k.S" -o "$s/$tag-$k.o"
  done
  python3 - "$s" "$f" "$tag" <<'PY'
from pathlib import Path
import struct,sys
s,f=map(Path,sys.argv[1:3]);tag=sys.argv[3]
for n in (2,3,4,5,6,7,10,14,15,'data'):
    names=[str(i) for i in range(n)] if isinstance(n,int) else ['entry','helper','extra']
    members=[(s/(f'{tag}-{n}-{k}.o' if isinstance(n,int) else f'{tag}-{k}.o')).read_bytes() for k in names]
    (f/f'{tag}-provider-bundle-{n}.cmr').write_bytes(b'CMR1'+struct.pack('<I',len(members))+b''.join(struct.pack('<I',len(m))+m for m in members))
PY
  for k in entry helper extra constants state; do
   src="$f/provider-dataonly-$k.S"
   [[ $k != entry ]] || src="$f/provider-bundle-entry.S"
   "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -c "$src" -o "$f/$tag-provider-dataonly-$k.o"
  done
  python3 verification/armrv-pair/emit.py --bundle "$f/$tag-provider-bundle-3.cmr" "$f/$tag-provider-bundle-3-object.cao"
 fi
 env -i PATH=/nonexistent ./bootstrap/linux-x64/cao "linux-$arch" "$f/$tag-provider-bundle-3-object.cao" "$s/$tag-emitter"
 env -i PATH=/nonexistent "${QEMU_BIN_DIR:-/usr/bin}/qemu-$isa" "$s/$tag-emitter" > "$s/$tag.cmr"
 cmp "$s/$tag.cmr" "$f/$tag-provider-bundle-3.cmr"
 sha256sum "$f/$tag-provider-bundle-3.cmr"
done
