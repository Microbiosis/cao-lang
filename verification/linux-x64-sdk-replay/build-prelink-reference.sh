#!/bin/bash
# SPDX-License-Identifier: MIT
# Optional development generator. Not called by native SDK reconstruction.
set -euo pipefail
cd -- "$(dirname -- "$0")/../.."
w=$(mktemp -d)
trap 'rm -rf -- "$w"' EXIT
as --64 source/runtime/linux-x64-two-object.reference.S -o "$w/prelink.o"
ld -Ttext=0x401000 -o "$w/prelink.elf" "$w/prelink.o"
objcopy -O binary -j .text "$w/prelink.elf" "$w/prelink.text"
python3 - "$w/prelink.text" "$w/prelink.native" <<'PY'
from pathlib import Path
import struct,sys
code=Path(sys.argv[1]).read_bytes()
# One fixed RX PT_LOAD: 4096-byte header, text at entry 0x401000.
head=bytearray(4096)
struct.pack_into('<16sHHIQQQIHHHHHH',head,0,b'\x7fELF\x02\x01\x01',2,62,1,0x401000,64,0,0,64,56,1,0,0,0)
struct.pack_into('<IIQQQQQQ',head,64,1,5,0,0x400000,0x400000,4096+len(code),4096+len(code),4096)
Path(sys.argv[2]).write_bytes(head+code)
PY
python3 verification/armrv-pair/emit.py "$w/prelink.native" source/runtime/linux-x64-two-object.cao
# The developer generator is only an oracle; the native Cao-rebuilt output
# is the distributed executable, not necessarily this temporary reference.
if [[ -n ${1:-} ]]; then cmp -- "$w/prelink.native" "$1"; fi
