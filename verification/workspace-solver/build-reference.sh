#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Development only; the native SDK rebuild consumes the Cao emitters instead.
set -euo pipefail
[[ $# == 2 ]]
zig=$(realpath "$1");out=$(realpath -m "$2");mkdir -p "$out"
cd "$(dirname "$0")/../.."
export ZIG_GLOBAL_CACHE_DIR="$out/zgc" ZIG_LOCAL_CACHE_DIR="$out/zlc"
for arch in x64 arm64 riscv64; do
  case "$arch" in x64) isa=x86_64;page=4096;; arm64) isa=aarch64;page=65536;; riscv64) isa=riscv64;page=65536;; esac
  "$zig" cc -target "$isa-linux-musl" -Oz -Wall -Werror -ffreestanding -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-pie -no-pie -nostdlib -static -Wl,--build-id=none,-z,noexecstack,-z,max-page-size="$page" -s source/runtime/linux-workspace-solve.reference.c -o "$out/solve-$arch.linked"
  python3 - "$out/solve-$arch.linked" "$out/solve-$arch" "$page" <<'PY'
import struct,sys
from pathlib import Path
b=bytearray(Path(sys.argv[1]).read_bytes())
assert b[:6]==b'\x7fELF\x02\x01'
off=struct.unpack_from('<Q',b,32)[0];size,count=struct.unpack_from('<HH',b,54)
assert size==56 and count and off+size*count<=len(b)
page=int(sys.argv[3])
for i in range(count):
    kind,flags,offset,vaddr,paddr,filesz,memsz,align=struct.unpack_from('<II6Q',b,off+i*size)
    assert kind not in (2,3), "dynamic interpreter is not a native solver"
    if kind==1:
        assert align>=page and (vaddr-offset)%page==0 and filesz<=memsz

end=max(struct.unpack_from('<Q',b,off+i*size+8)[0]+struct.unpack_from('<Q',b,off+i*size+32)[0] for i in range(count))
assert off+size*count<=end<=len(b)
struct.pack_into('<Q',b,40,0);struct.pack_into('<HHH',b,58,0,0,0)
p=Path(sys.argv[2]);p.write_bytes(b[:end]);p.chmod(0o755)
PY
  python3 verification/armrv-pair/emit.py "$out/solve-$arch" "$out/linux-$arch-workspace-solve.cao"
done
