#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Developer reference only: emit Cao source, SDK rebuild uses pure Cao.
set -euo pipefail
[[ $# == 2 ]]
zig=$(realpath "$1");out=$(realpath -m "$2");mkdir -p "$out"
cd "$(dirname "$0")/../.."
export ZIG_GLOBAL_CACHE_DIR="$out/zgc" ZIG_LOCAL_CACHE_DIR="$out/zlc"
flags=(-Wall -Werror -fno-builtin -fno-stack-protector -fno-pie -no-pie -static -nostdlib -ffunction-sections -fdata-sections -fno-asynchronous-unwind-tables -fno-unwind-tables)
for tool in package-pack workspace-replay workspace-build; do
    "${CC:-cc}" -Oz -fipa-pta "${flags[@]}" -Wl,--gc-sections,--build-id=none,-s,-z,noseparate-code,-z,norelro,-z,noexecstack "source/runtime/linux-x64-$tool.reference.c" -o "$out/$tool-x64.linked"
    python3 - "$out/$tool-x64.linked" "$out/$tool-x64" <<'PY'
from pathlib import Path
import struct,sys
b=bytearray(Path(sys.argv[1]).read_bytes())
off=struct.unpack_from('<Q',b,32)[0];size,count=struct.unpack_from('<HH',b,54)
assert size==56 and count and off+size*count<=len(b)
end=max(struct.unpack_from('<Q',b,off+i*size+8)[0]+struct.unpack_from('<Q',b,off+i*size+32)[0] for i in range(count))
assert off+size*count<=end<=len(b)
struct.pack_into('<Q',b,40,0);struct.pack_into('<HHH',b,58,0,0,0)
p=Path(sys.argv[2]);p.write_bytes(b[:end]);p.chmod(0o755)
PY
    python3 verification/armrv-pair/emit.py "$out/$tool-x64" "$out/linux-x64-$tool.cao"
done
for arch in arm64 riscv64; do
    isa=$arch; [[ $arch != arm64 ]] || isa=aarch64
    inc=riscv; [[ $arch != arm64 ]] || inc=aarch64
    for tool in package-pack workspace-replay; do
        gc=(); [[ $tool != package-pack ]] || gc=(-ffunction-sections -fdata-sections -Wl,--gc-sections)
        "$zig/zig" cc "${gc[@]}" -target "$isa-linux-musl" -Oz -Werror -Wall -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -isystem "$zig/lib/libc/include/$inc-linux-any" -isystem "$zig/lib/libc/include/any-linux-any" -isystem "$zig/lib/libc/include/$isa-linux-musl" -isystem "$zig/lib/libc/include/generic-musl" -nostdlib -static -Wl,--build-id=none,-z,noexecstack,-z,max-page-size=65536 -s "source/runtime/linux-x64-$tool.reference.c" -o "$out/$tool-$arch"
        python3 verification/armrv-pair/emit.py "$out/$tool-$arch" "$out/linux-$arch-$tool.cao"
    done
done
