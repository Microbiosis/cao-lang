#!/bin/bash
# SPDX-License-Identifier: MIT
# GNU assembler/linker are test oracles, never called by the prelinker.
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

cat >"$w/a.S" <<'ASM'
.text
.p2align 4
.space 320,0x90
.globl cao_spark_provider
.type cao_spark_provider,@function
cao_spark_provider:
    mov $13,%edi
    call relay
    ret
ASM
cat >"$w/b.S" <<'ASM'
.text
.p2align 4
.globl relay
relay: jmp compute
ASM
cat >"$w/c.S" <<'ASM'
.text
.p2align 4
.globl compute
compute:
    lea (%rdi,%rdi,2),%eax
    add big_constant(%rip),%eax
    jmp finish_large
ASM
cat >"$w/d.S" <<'ASM'
.text
.p2align 4
.globl finish_large
finish_large:
    add $1,%eax
    ret
.section .rodata,"a",@progbits
.p2align 4
.globl big_constant
ASM
for x in a b c; do
  as --64 "$w/$x.S" -o "$w/$x.o"
  lock "$w/$x.o"
done
make_d() {
  { cat "$w/d.S"; printf '.space %d\nbig_constant:\n.long %d\n' "$1" "${2:-3}"; } | as --64 -o "$w/d.o"
  lock "$w/d.o"
}
prelink() {
  local option=$1 entry=$2 out=$3
  run "$n/cao-two-object" "$option" "$r" "$s" "$w/bind" "$w/abi" "$w/abi.lock" \
    "$w/a.o" "$w/a.o.lock" "$w/b.o" "$w/b.o.lock" "$w/c.o" "$w/c.o.lock" \
    "$w/d.o" "$w/d.o.lock" "$entry" >"$out"
}
check() {
  python3 - "$w/merged.o" "$1" <<'PY'
from pathlib import Path
import struct,sys
p=Path(sys.argv[1]).read_bytes()
assert p[:7]==b'\x7fELF\x02\x01\x01'
assert struct.unpack_from('<HH',p,16)==(1,62)
h=struct.unpack_from('<Q',p,40)[0]
assert struct.unpack_from('<HHH',p,58)==(64,5,4)
sections=[struct.unpack_from('<IIQQQQIIQQ',p,h+64*i) for i in range(5)]
text=sections[1]
assert text[2]==6 and text[8]==16 and text[5]==int(sys.argv[2])
assert text[4]+text[5]==len(p) and text[4]%16==0
assert {s[1] for s in sections}=={0,1,2,3}
sym=sections[2][4]+24
name,info,other,section,value,size=struct.unpack_from('<IBBHQQ',p,sym)
assert (name,info,other,section,value,size)==(1,18,0,1,320,11)
PY
  cat >"$w/start.S" <<'ASM'
.text
.globl _start
_start:
    call cao_spark_provider
    mov %eax,%edi
    mov $60,%eax
    syscall
.section .note.GNU-stack,"",@progbits
ASM
  as --64 "$w/start.S" -o "$w/start.o"
  ld -z noexecstack -o "$w/app" "$w/start.o" "$w/merged.o"
  local ec=0
  run "$w/app" || ec=$?
  test "$ec" = 43
  sha256sum "$w/merged.o"
}
reject() {
  if prelink "$1" "$2" "$w/rejected.o"; then echo unexpected success; exit 1; fi
  test ! -s "$w/rejected.o"
}
# Aligned code is rounded to 384 before .rodata.
make_d 2000
prelink --locked-rel-four cao_spark_provider "$w/merged.o"
check 2388
reject --locked-four cao_spark_provider
reject --locked-rel-four big_constant # does not match the locked ABI
cp "$w/a.o" "$w/good-a.o"
cp "$w/a.o.lock" "$w/good-a.lock"
sed 's/cao_spark_provider/hidden_entry/g' "$w/a.S" | as --64 -o "$w/a.o"
lock "$w/a.o"
reject --locked-rel-four cao_spark_provider # ABI name matches, definition missing
{ cat "$w/d.S"; printf '.globl cao_spark_provider\ncao_spark_provider:\nbig_constant:\n.long 3\n'; } | as --64 -o "$w/d.o"
lock "$w/d.o"
reject --locked-rel-four cao_spark_provider # ABI name resolves to data, not code
mv "$w/good-a.o" "$w/a.o"
mv "$w/good-a.lock" "$w/a.o.lock"
make_d 2000
cp "$w/d.o.lock" "$w/saved.lock"
make_d 2001
mv "$w/saved.lock" "$w/d.o.lock"
reject --locked-rel-four cao_spark_provider
make_d 3708
prelink --locked-rel-four cao_spark_provider "$w/merged.o"
check 4096
make_d 15996
prelink --locked-rel-four cao_spark_provider "$w/merged.o"
check 16384
make_d 15997
prelink --locked-rel-four cao_spark_provider "$w/merged.o"
check 16385
make_d 1048576
prelink --locked-rel-four cao_spark_provider "$w/merged.o"
check 1048964
echo '4 objects: 2388, 4096, 16384, 16385 and 1048964 byte relocatable products execute 43; stale lock and noncode/missing entry rejected'

# Switch A's export to a freestanding process entry. The other three objects
# still contribute branches and the distant read-only constant. The fixture
# assembler above does not participate in final image creation.
cat >"$w/entry.S" <<'ASM'
.text
.p2align 4
.space 320,0x90
.globl cao_spark_provider
.type cao_spark_provider,@function
cao_spark_provider:
    push $13
    pop %rdi
    call relay
    xchg %eax,%edi
    push $60
    pop %rax
    syscall
ASM
as --64 "$w/entry.S" -o "$w/a.o"
lock "$w/a.o"
check_exec() {
  local size=$1 value=${2:-3} ec=0
  prelink --locked-exec-four cao_spark_provider "$w/native"
  prelink --locked-exec-four cao_spark_provider "$w/replay"
  cmp "$w/native" "$w/replay"
  python3 - "$w/native" "$size" "$value" <<'PY'
from pathlib import Path
import struct,sys
p=Path(sys.argv[1]).read_bytes()
total=int(sys.argv[2])
assert len(p)==8192+total-384
assert p[:7]==b'\x7fELF\x02\x01\x01'
assert struct.unpack_from('<HHIQQQ',p,16)==(2,62,1,0x401140,64,0)
assert struct.unpack_from('<H',p,56)==(3,)
assert struct.unpack_from('<II6Q',p,64)==(1,5,0,0x400000,0x400000,8192,8192,4096)
assert struct.unpack_from('<II6Q',p,176)==(1,4,8192,0x402000,0x402000,total-384,total-384,4096)
assert struct.unpack_from('<II6Q',p,120)==(0x6474e551,6,0,0,0,0,0,16)
assert not any(p[232:4096])
assert not any(p[4096+384:8192])
assert p[-4:]==struct.pack('<I',int(sys.argv[3]))
PY
  chmod +x "$w/native"
  run "$w/native" || ec=$?
  test "$ec" = "$((40+value))"
  sha256sum "$w/native"
}
make_d 2000
check_exec 2388
make_d 3708
check_exec 4096
reject --locked-exec-four big_constant
cp "$w/d.o.lock" "$w/valid.lock"
make_d 2000
mv "$w/valid.lock" "$w/d.o.lock"
reject --locked-exec-four cao_spark_provider
make_d 15996
check_exec 16384
cp "$w/d.o.lock" "$w/saved-large.lock"
make_d 15996 9
mv "$w/d.o.lock" "$w/fresh-large.lock"
mv "$w/saved-large.lock" "$w/d.o.lock"
reject --locked-exec-four cao_spark_provider
mv "$w/fresh-large.lock" "$w/d.o.lock"
check_exec 16384 9
make_d 15997
check_exec 16385
make_d 1048576 9
check_exec 1048964 9
make_d 2000
sed 's/call relay/call not_defined/' "$w/entry.S" | as --64 -o "$w/a.o"
lock "$w/a.o"
reject --locked-exec-four cao_spark_provider
sed 's/cao_spark_provider/other_entry/g' "$w/entry.S" | as --64 -o "$w/a.o"
lock "$w/a.o"
reject --locked-exec-four cao_spark_provider
as --64 "$w/entry.S" -o "$w/a.o"
lock "$w/a.o"
sed 's/add big_constant(%rip),%eax/add $3,%eax/' "$w/c.S" | as --64 -o "$w/c.o"
lock "$w/c.o"
sed '/^\.section .rodata/,$d' "$w/d.S" | as --64 -o "$w/d.o"
lock "$w/d.o"
prelink --locked-exec-four cao_spark_provider "$w/no-ro"
python3 - "$w/no-ro" <<'PYTEST'
from pathlib import Path
import struct,sys
p=Path(sys.argv[1]).read_bytes()
assert struct.unpack_from('<H',p,56)==(2,)
assert struct.unpack_from('<II6Q',p,64)==(1,5,0,0x400000,0x400000,len(p),len(p),4096)
assert not any(p[176:4096])
PYTEST
chmod +x "$w/no-ro"
ec=0; run "$w/no-ro" || ec=$?
test "$ec" = 43
echo '4 objects: native ET_EXEC executes at 2388, 4096, 16384, 16385 and 1048964 packed bytes; changed distant constant with fresh lock exits 49; invalid inputs emit nothing'
