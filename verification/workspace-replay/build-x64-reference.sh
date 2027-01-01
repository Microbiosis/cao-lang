#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Development-only reference generation; not an SDK/rebuild input.
set -euo pipefail
[[ $# == 1 ]]
out=$(realpath -m "$1")
mkdir -p "$out"
cd "$(dirname "$0")/../.."
flags=(-Wall -Werror -fno-builtin -fno-stack-protector -fno-pie -no-pie -static -nostdlib -ffunction-sections -fdata-sections -fno-asynchronous-unwind-tables -fno-unwind-tables)
"${CC:-cc}" -Oz -fipa-pta "${flags[@]}" -Wl,--gc-sections,--build-id=none,-s,-z,noseparate-code,-z,norelro,-z,noexecstack source/runtime/linux-x64-workspace-replay.reference.c -o "$out/replay.linked"
"${CC:-cc}" -Os "${flags[@]}" -Wl,--gc-sections,--build-id=none,-s source/runtime/linux-x64-workspace-range.reference.c -o "$out/cao-workspace-range"
# The executable loader needs only program headers and their file-backed bytes.
# Omit unneeded section headers; the native compiler checks actual image bounds.
python3 - "$out/replay.linked" "$out/cao-workspace-replay" <<'PY'
from pathlib import Path
import struct,sys
b=bytearray(Path(sys.argv[1]).read_bytes())
assert b[:6]==b'\x7fELF\x02\x01'
off=struct.unpack_from('<Q',b,32)[0]
size,count=struct.unpack_from('<HH',b,54)
assert size==56 and count and off+size*count<=len(b)
end=max(struct.unpack_from('<Q',b,off+i*size+8)[0]+struct.unpack_from('<Q',b,off+i*size+32)[0] for i in range(count))
assert off+size*count<=end<=len(b)
struct.pack_into('<Q',b,40,0)
struct.pack_into('<HHH',b,58,0,0,0)
b=b[:end]
p=Path(sys.argv[2]);p.write_bytes(b);p.chmod(0o755)
PY
for tool in replay range; do
  python3 verification/armrv-pair/emit.py "$out/cao-workspace-$tool" "$out/linux-x64-workspace-$tool.cao"
done
"${CC:-cc}" -Oz -fipa-pta "${flags[@]}" -Wl,--gc-sections,--build-id=none,-s,-z,noseparate-code,-z,norelro,-z,noexecstack source/runtime/linux-x64-workspace-stream.reference.c -o "$out/cao-workspace-stream"
"${CC:-cc}" -nostdlib -static -no-pie -Wa,--defsym,CAO_WORKSPACE_REBUILD=1 -Wl,--build-id=none,-s,-z,noexecstack source/runtime/linux-x64-sdk-rebuild.reference.S -o "$out/cao-workspace-rebuild"
for tool in stream rebuild; do
  python3 verification/armrv-pair/emit.py "$out/cao-workspace-$tool" "$out/linux-x64-workspace-$tool.cao"
done
"${CC:-cc}" -Oz -fipa-pta "${flags[@]}" -Wl,--gc-sections,--build-id=none,-s,-z,noseparate-code,-z,norelro,-z,noexecstack source/runtime/linux-x64-workspace-build.reference.c -o "$out/cao-workspace-build"
python3 verification/armrv-pair/emit.py "$out/cao-workspace-build" "$out/linux-x64-workspace-build.cao"
