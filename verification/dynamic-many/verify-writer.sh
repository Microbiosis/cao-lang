#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")/../.." && pwd)
writer=${1:-"$root/native-toolchain/dynamic/linux-x64/cao-dyn-bound"}
w=$(mktemp -d);trap 'rm -rf -- "$w"' EXIT
cd "$w"
cat > app.S <<'ASM'
.intel_syntax noprefix
.text
    call func
    mov edi,eax
    .byte 0x48,0x8b,0x15
fixup: .long direct-.-4
    add edi,[rdx]
    call addr
    add edi,[rax]
    mov eax,60
    syscall
func:
    .byte 15,11
    .ascii "CAO-DYN-IMPORT-1"
addr:
    .byte 15,11
    .ascii "CAO-DYN-IMPORT-3"
direct:
    .byte 15,11
    .ascii "CAO-DYN-DATA---2"
    .short 1
    .long fixup-direct
    .zero 124
ASM
as --64 app.S -o app.o
objcopy -O binary --only-section=.text app.o code
python3 - <<'PY'
import struct as s
from pathlib import Path
c=Path('code').read_bytes()
p=bytearray(4096)+c
p[:16]=b'\x7fELF\x02\x01\x01'+bytes(9)
s.pack_into('<HHIQQQI6H',p,16,2,62,1,0x401000,64,0,0,64,56,2,0,0,0)
s.pack_into('<II6Q',p,64,1,5,0,0x400000,0x400000,len(p),len(p),4096)
s.pack_into('<II6Q',p,120,0x6474e551,6,0,0,0,0,0,16)
Path('app.base').write_bytes(p)
PY
printf 'int f(void){return 9;}\n' >a.c
printf 'int val=11; int other=13;\n' >b.c
printf 'DEMO_2 { global: f; local: *; };\n' >ver
gcc -nostdlib -shared -fPIC -Wl,-soname,libdemo_a.so,--version-script=ver a.c -o libdemo_a.so
gcc -nostdlib -shared -fPIC -Wl,-soname,libdemo_b.so b.c -o libdemo_b.so
emit(){ env -i PATH=/nonexistent "$writer" app.base --imports libdemo_a.so f func "$1" libdemo_b.so val object - libdemo_b.so other data - ; }
emit DEMO_2 >app
chmod +x app
status=0;env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" ./app || status=$?
test "$status" = 33
readelf -dW app > tags
grep -q VERNEED tags
grep -q VERSYM tags
emit DEMO_9 >bad
chmod +x bad
status=0;env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" ./bad 2>error || status=$?
test "$status" = 1 || test "$status" = 127
grep -q 'DEMO_9.*not found' error
echo 'two DSOs: versioned function, direct GOTPCREL object and data thunk executed, wrong version rejected'
# The maximum of eight distinct needed DSOs, each with its own version.
python3 - <<'PY'
import struct as s
from pathlib import Path
code=bytearray(b'\x31\xff')
locations=[]
for n in range(8):
    locations.append(len(code))
    code+=b'\xe8\0\0\0\0\x01\xc7'
code+=bytes.fromhex('b83c0000000f05')
for n,loc in enumerate(locations,1):
    spot=len(code)
    s.pack_into('<i',code,loc+1,spot-loc-5)
    code+=b'\x0f\x0bCAO-DYN-IMPORT-'+str(n).encode()
p=bytearray(Path('app.base').read_bytes()[:4096])+code
s.pack_into('<QQ',p,96,len(p),len(p))
Path('eight.base').write_bytes(p)
PY
args=()
for i in {1..8}; do
  printf 'int n%s(void){return %s;}\n' "$i" "$i" > max.c
  printf 'V_%s { global: n%s; local: *; };\n' "$i" "$i" > max.ver
  gcc -nostdlib -shared -fPIC -Wl,-soname,"libd$i.so",--version-script=max.ver max.c -o "libd$i.so"
  args+=("libd$i.so" "n$i" func "V_$i")
done
env -i PATH=/nonexistent "$writer" eight.base --imports "${args[@]}" > eight
chmod +x eight
status=0;env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" ./eight || status=$?
test "$status" = 36
if env -i PATH=/nonexistent "$writer" eight.base --imports "${args[@]}" libd9.so n9 func - > too-many; then exit 1; fi
test ! -s too-many
echo 'eight independent versioned DSOs and imports ran, ninth rejected with no output'
