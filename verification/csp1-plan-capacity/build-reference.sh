#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Development-only reference generation. Runtime rebuild uses actual Cao.
set -euo pipefail
[[ $# == 2 ]]
zig=$(realpath "$1"); out=$(realpath -m "$2"); mkdir -p "$out"
cd "$(dirname "$0")/../.."
flags=(-Wall -Werror -fno-builtin -fno-stack-protector -fno-pie -no-pie -static -nostdlib -ffunction-sections -fdata-sections -fno-asynchronous-unwind-tables -fno-unwind-tables)
for t in replay range build; do
 f=source/runtime/linux-x64-workspace-$t.reference.c
 if [[ $t = range ]]; then
  "${CC:-cc}" -Os "${flags[@]}" -Wl,--gc-sections,--build-id=none,-s "$f" -o "$out/$t-x64"
 else
  "${CC:-cc}" -Oz -fipa-pta "${flags[@]}" -Wl,--gc-sections,--build-id=none,-s,-z,noseparate-code,-z,norelro,-z,noexecstack "$f" -o "$out/$t-x64.linked"
  python3 - "$out/$t-x64.linked" "$out/$t-x64" <<'PY'
from pathlib import Path
import struct,sys
b=bytearray(Path(sys.argv[1]).read_bytes());off=struct.unpack_from('<Q',b,32)[0];size,count=struct.unpack_from('<HH',b,54)
assert size==56 and count
end=max(struct.unpack_from('<Q',b,off+i*size+8)[0]+struct.unpack_from('<Q',b,off+i*size+32)[0] for i in range(count))
assert off+size*count<=end<=len(b)
struct.pack_into('<Q',b,40,0);struct.pack_into('<HHH',b,58,0,0,0)
p=Path(sys.argv[2]);p.write_bytes(b[:end]);p.chmod(0o755)
PY
 fi
 python3 verification/armrv-pair/emit.py "$out/$t-x64" "$out/linux-x64-workspace-$t.cao"
done
export ZIG_GLOBAL_CACHE_DIR="$out/zgc" ZIG_LOCAL_CACHE_DIR="$out/zlc"
for arch in arm64 riscv64; do
 isa=$arch; inc=riscv; [[ $arch != arm64 ]] || { isa=aarch64; inc=aarch64; }
 for t in replay range build; do
  f=source/runtime/linux-x64-workspace-$t.reference.c; gc=()
  [[ $t = replay ]] || gc=(-ffunction-sections -fdata-sections -Wl,--gc-sections)
  [[ $t != build ]] || f=source/runtime/linux-armrv-workspace-build.reference.c
  "$zig" cc "${gc[@]}" -target "$isa-linux-musl" -Oz -Werror -Wall -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -isystem "$(dirname "$zig")/lib/libc/include/$inc-linux-any" -isystem "$(dirname "$zig")/lib/libc/include/any-linux-any" -isystem "$(dirname "$zig")/lib/libc/include/$isa-linux-musl" -isystem "$(dirname "$zig")/lib/libc/include/generic-musl" -nostdlib -static -Wl,--build-id=none,-z,noexecstack,-z,max-page-size=65536 -s "$f" -o "$out/$t-$arch"
  python3 verification/armrv-pair/emit.py "$out/$t-$arch" "$out/linux-$arch-workspace-$t.cao"
 done
done
