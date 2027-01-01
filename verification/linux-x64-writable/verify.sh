#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
cd -- "$(dirname -- "$0")/../.."
r=$PWD
w=$(mktemp -d)
trap 'rm -rf -- "$w"' EXIT
n=$r/native-toolchain/experimental/linux-x64
t=$r/native-toolchain/linux-x64
s=$r/examples/native/static-provider.cao
run() { env -i PATH=/nonexistent "$@"; }
cp examples/native/static-provider.caobind "$w/bind"
cp examples/native/provider/spark.tsv "$w/abi"
run "$n/cao-sha256" "$t" "$w/abi" >"$w/digest"
run "$n/cao-abi-envelope" "$t" "$w/abi" "$w/id" >"$w/carrier"
run "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$w/id" >"$w/abi.lock"
lock() { run "$n/cao-sha256" "$t" "$1" --emit-object-lock "$w/id" "$w/digest" >"$1.lock"; }
cat >"$w/entry.S" <<'ASM'
.text
.globl cao_spark_provider
.type cao_spark_provider,@function
cao_spark_provider:
    call tick
    cmp $43,%eax
    jne fail
    call tick
    cmp $44,%eax
    jne fail
    mov %eax,%edi
    mov $60,%eax
    syscall
fail:
    mov $2,%edi
    mov $60,%eax
    syscall
ASM
cat >"$w/tick.S" <<'ASM'
.text
.globl tick
tick:
    addl $1, hits(%rip)
    mov hits(%rip), %eax
    addl $20, counter(%rip)
    add counter(%rip), %eax
    subl $20, counter(%rip)
.ifndef NO_RO
    add bias(%rip), %eax
.endif
    ret
ASM
cat >"$w/const.S" <<'ASM'
.text
ret
.section .rodata,"a",@progbits
.p2align 4
.globl bias
bias: .long 19
ASM
cat >"$w/data.S" <<'ASM'
.text
ret
.data
.p2align 4
.globl counter
counter: .long 3
.bss
.p2align 4
.skip 8192
.globl hits
hits: .zero 4
ASM
as --64 "$w/entry.S" -o "$w/entry.o"
as --64 "$w/tick.S" -o "$w/tick.o"
as --64 "$w/const.S" -o "$w/const.o"
as --64 "$w/data.S" -o "$w/data.o"
for item in entry tick const data; do lock "$w/$item.o"; done
emit() {
  run "$n/cao-two-object" "$1" "$r" "$s" "$w/bind" "$w/abi" "$w/abi.lock" \
    "$w/entry.o" "$w/entry.o.lock" "$w/tick.o" "$w/tick.o.lock" \
    "$w/const.o" "$w/const.o.lock" "$w/data.o" "$w/data.o.lock" cao_spark_provider >"$2"
}
reject() {
  if emit "$1" "$w/rejected"; then echo 'unexpected acceptance' >&2; exit 1; fi
  test ! -s "$w/rejected"
}
check_run() {
  chmod +x "$1"
  local a=0 b=0
  run "$1" || a=$?
  run "$1" || b=$?
  test "$a" = 44 && test "$b" = 44
  python3 - "$1" "$2" "$3" <<'PY'
import struct,sys
from pathlib import Path
p=Path(sys.argv[1]).read_bytes()
have_ro=int(sys.argv[2])
have_data=int(sys.argv[3])
n=struct.unpack_from('<H',p,56)[0]
loads=[struct.unpack_from('<II6Q',p,64+i*56) for i in range(n)]
loads=[ph for ph in loads if ph[0]==1]
assert [x[1] for x in loads] == ([5,4,6] if have_ro else [5,6])
assert all(x[2]%4096==0 and x[3]%4096==0 and x[7]==4096 for x in loads)
assert all(a[2]+a[5]<=b[2] and a[3]+a[6]<=b[3] for a,b in zip(loads,loads[1:]))
rw=loads[-1]
assert rw[5] == 4*have_data
assert rw[6] >= rw[5] + 8196
assert rw[2]+rw[5] == len(p)
if have_data:
    assert struct.unpack_from('<I',p,rw[2])[0] in (3,22)
PY
}
emit --locked-exec-four "$w/run"
emit --locked-exec-four "$w/replay"
cmp "$w/run" "$w/replay"
check_run "$w/run" 1 1
reject --locked-rel-four
cp "$w/data.o" "$w/orig"
cp "$w/data.o.lock" "$w/orig.lock"
sed 's/\.skip 8192/.skip 16384/' "$w/data.S" | as --64 -o "$w/data.o"
reject --locked-exec-four # stale lock
lock "$w/data.o"
emit --locked-exec-four "$w/wide-bss"
check_run "$w/wide-bss" 1 1 # actual BSS greater than old section limit
# The layout must reject an impossible low-half VA extent before
# publishing bytes, not attempt a massive zero-filled output.
sed 's/\.skip 8192/.skip 0x7ffffffff000/' "$w/data.S" | as --64 -o "$w/data.o"
lock "$w/data.o"
reject --locked-exec-four
# Relocations at high initialized-data and code offsets, with BSS much
# larger than the file, use distinct exact-sized scratch mappings.
sed '/^\.globl tick/i\.skip 1048576,0x90' "$w/tick.S" | as --64 -o "$w/tick.o"
lock "$w/tick.o"
sed '/^\.globl counter/i\.skip 1048576' "$w/data.S" | sed 's/\.skip 8192/.skip 16777216/' | as --64 -o "$w/data.o"
lock "$w/data.o"
emit --locked-exec-four "$w/high-layout"
emit --locked-exec-many "$w/high-layout-many"
cmp "$w/high-layout" "$w/high-layout-many"
chmod +x "$w/high-layout"
ec=0; run "$w/high-layout" || ec=$?
test "$ec" = 44
python3 - "$w/high-layout" <<'PYTEST'
import struct,sys
from pathlib import Path
p=Path(sys.argv[1]).read_bytes()
loads=[struct.unpack_from('<II6Q',p,64+i*56) for i in range(struct.unpack_from('<H',p,56)[0])]
loads=[x for x in loads if x[0]==1]
assert [x[1] for x in loads]==[5,4,6]
rx,ro,rw=loads
assert rx[5]>1048576 and rw[5]==1048580 and rw[6]>=rw[5]+16777216+4
assert rw[2]+rw[5]==len(p)
assert struct.unpack_from('<I',p,rw[2]+1048576)[0]==3
import hashlib
print('wide: ELF file=%d RX=%d R=%d RW_file=%d RW_mem=%d SHA256=%s' % (len(p),rx[5],ro[5],rw[5],rw[6],hashlib.sha256(p).hexdigest()))
PYTEST
as --64 "$w/tick.S" -o "$w/tick.o"; lock "$w/tick.o"

sed 's/\.p2align 4/.p2align 5/' "$w/data.S" | as --64 -o "$w/data.o"
lock "$w/data.o"
reject --locked-exec-four # unsupported alignment
sed 's/^\.data$/.section .cao_bad_data,"awx",@progbits/' "$w/data.S" | as --64 -o "$w/data.o" 2>/dev/null
lock "$w/data.o"
reject --locked-exec-four # never map write + execute
sed 's/call tick/call hits/' "$w/entry.S" | as --64 -o "$w/entry.o"
lock "$w/entry.o"
cp "$w/orig" "$w/data.o"; cp "$w/orig.lock" "$w/data.o.lock"
reject --locked-exec-four # PLT32 cannot target writable storage
as --64 "$w/entry.S" -o "$w/entry.o"; lock "$w/entry.o"
printf '.text\n.globl filler\nfiller: ret\n' | as --64 -o "$w/const.o"; lock "$w/const.o"
as --64 --defsym NO_RO=1 "$w/tick.S" -o "$w/tick.o"; lock "$w/tick.o"
sed 's/\.long 3/.long 22/' "$w/data.S" | as --64 -o "$w/data.o"; lock "$w/data.o"
emit --locked-exec-four "$w/rw-only"
check_run "$w/rw-only" 0 1
# Zero-fill-only load: supply expected starting value via immediate add.
sed '/add counter(%rip), %eax/c\    addl $42, %eax' "$w/tick.S" | sed '/counter(%rip)/d' | as --64 --defsym NO_RO=1 -o "$w/tick.o"
lock "$w/tick.o"
sed '/^\.data$/,/^\.bss$/{ /^\.bss$/!d; }' "$w/data.S" | as --64 -o "$w/data.o"; lock "$w/data.o"
emit --locked-exec-four "$w/bss-only"
check_run "$w/bss-only" 0 0
echo 'RW: initialized data and >8 KiB BSS persist across calls; fresh processes reset; split and BSS-only loads, fail-closed checks pass'
