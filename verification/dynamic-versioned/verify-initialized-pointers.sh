#!/bin/bash
# SPDX-License-Identifier: MIT
# Independently assembled fixtures; app build and locks use native tools.
set -euo pipefail
[[ $# == 4 ]]
L1=$(realpath "$1"); L2=$(realpath "$2");G1=$(realpath "$3"); G2=$(realpath "$4")
R=$(cd -- "$(dirname -- "$0")/../.." && pwd -P);cd "$R"
w=$(mktemp -d);trap 'rm -rf "$w"' EXIT
n=$L1/native-toolchain/experimental/linux-x64;t=$L1/native-toolchain/linux-x64
run(){ env -i PATH=/nonexistent "$@"; }
s=$R/examples/native/static-provider.cao
cp examples/native/static-provider.caobind "$w/bind";cp examples/native/provider/spark.tsv "$w/abi"
run "$n/cao-sha256" "$t" "$w/abi" >"$w/digest"
run "$n/cao-abi-envelope" "$t" "$w/abi" "$w/id" >"$w/carrier"
run "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$w/id" >"$w/abi.lock"
lock(){ run "$n/cao-sha256" "$t" "$1" --emit-object-lock "$w/id" "$w/digest" >"$1.lock"; }
cat >"$w/helper.S" <<'ASM'
.text
.globl cao_external_bias
.type cao_external_bias,@function
.type first_cao,@function
.type choice,@function
.symver choice,cao_choice@CAO_1
.type shared_data,@object
cao_external_bias:
 push %rbx
 call get_first
 cmp first_cao@GOTPCREL(%rip),%rax
 # CMP is not in the supported canonical MOV relocation subset; comparison
 # below is emitted against a register instead.
 mov first_cao@GOTPCREL(%rip),%rcx
 cmp %rcx,%rax
 jne 1f
 call first_cao
 mov %eax,%ebx
 mov first_ptr(%rip),%rax
 call *%rax
 add %eax,%ebx
 call choice
 add %eax,%ebx
 mov choice_ptr(%rip),%rax
 call *%rax
 add %ebx,%eax
 mov data_ptr(%rip),%rcx
 mov shared_data@GOTPCREL(%rip),%rdx
 cmp %rdx,%rcx
 jne 1f
 addl $1,(%rcx)
 add (%rdx),%eax
 pop %rbx
 ret
1:
 mov $1000,%eax
 pop %rbx
 ret
.data
.p2align 3
first_ptr: .quad first_cao
choice_ptr: .quad choice
data_ptr: .quad shared_data
ASM
# Only MOV-taking loads in the accepted path; keep the unsupported CMP
# as an explicit negative test below.
sed '/cmp first_cao@GOTPCREL/d' "$w/helper.S" >"$w/good.S"
cat >"$w/get.S" <<'ASM'
.text
.globl get_first
.type get_first,@function
get_first:
 mov other_ptr(%rip),%rax
 ret
.data
.p2align 3
other_ptr: .quad first_cao
ASM
as --64 -mrelax-relocations=no "$w/good.S" -o "$w/helper.o"
as --64 "$w/get.S" -o "$w/get.o"
as --64 verification/dynamic-auto/bridge.S -o "$w/bridge.o"
as --64 verification/two-object-ro/spark.S -o "$w/spark.o"
for f in spark helper get bridge;do lock "$w/$f.o";done
args=("$w/spark.o" "$w/spark.o.lock" "$w/helper.o" "$w/helper.o.lock" "$w/get.o" "$w/get.o.lock" "$w/bridge.o" "$w/bridge.o.lock" cao_spark_provider)
cat >"$w/lib.c" <<'SRC'
#ifndef FIRST
#define FIRST 4
#endif
int first_cao(int x){(void)x;return FIRST;}
int shared_data[2]={FIRST+1,FIRST+1};
int old_data[2]={FIRST+1,FIRST+1};
__asm__(".symver old_data,cao_data@CAO_1");
int old_impl(void){return 3;}
int new_impl(void){return 99;}
__asm__(".symver old_impl,cao_choice@CAO_1");
__asm__(".symver new_impl,cao_choice@@CAO_2");
SRC
printf 'CAO_1 { global: cao_choice; cao_data; local: old_data; };\nCAO_2 { global: cao_choice; local: old_impl; new_impl; } CAO_1;\n' >"$w/version"
build_dso(){ cc -shared -nostdlib -fPIC -Wl,--hash-style=gnu,-soname,libcao_pointer.so,--version-script,"$w/version" -DFIRST="$1" "$w/lib.c" -o "$w/libcao_pointer.so";python3 verification/dynamic-versioned/strip-sections.py "$w/libcao_pointer.so"; }
build_dso 4
pair=(--shared "$w/libcao_pointer.so")
direct(){ local l=$1 output=$2;shift 2;run "$l/native-toolchain/experimental/linux-x64/cao-bound-schedule" --native-bound-many "$l" "$output" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "$@"; }
invoke(){ printf '\001' | env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" "$1"; }
expect(){ printf "$2" | cmp - <(invoke "$1"); }
direct "$L1" "$w/g1" "${args[@]}" "${pair[@]}"
direct "$L2" "$w/g2" "${args[@]}" "${pair[@]}"
cmp "$w/g1" "$w/g2"
expect "$w/g1" '\205\006\377\377'
readelf -sDW "$w/g1" | grep -E 'FUNC.*GLOBAL.*UND.*(first_cao|cao_choice)' >"$w/sym"
test "$(wc -l <"$w/sym")" = 2
test "$(readelf -rWD "$w/g1" | grep -c GLOB_DAT)" = 3
test "$(readelf -rWD "$w/g1" | grep -c 'R_X86_64_64 ')" = 4
readelf -rWD "$w/g1" | grep 'R_X86_64_64 ' >"$w/abs"
test "$(grep -c first_cao "$w/abs")" = 2
grep -q 'cao_choice@CAO_1' "$w/abs"
grep -q shared_data "$w/abs"
readelf -rWD "$w/g1" | grep -q 'cao_choice@CAO_1'
# Native workspace with pinned exact DSO snapshot uses the same ELF.
mkdir -p "$w/pkg/fragments";cp "$R/LICENSE" "$w/pkg/LICENSE";cp "$s" "$w/pkg/fragments/app.cao"
printf 'CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n' >"$w/pkg/cao.index"
run "$G1/cao-workspace-build" --sdk-pack "$G1" "$w/pkg" "$w/pkg/cao.index" "$w/pkg/cao.package"
pin=$(run "$G1/cao-integrity" sha256 "$w/pkg/cao.package")
run "$G1/cao-workspace-build" --sdk-registry "$G1" "$w/reg" "$w/pkg" "$pin" -
printf 'CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n' >"$w/workspace"
run "$G1/cao-workspace-range" "$G1/cao-workspace-replay" "$G1/cao-integrity" "$w/reg" "$w/workspace" "$w/res"
pin=$(run "$G2/cao-integrity" sha256 "$w/libcao_pointer.so")
run "$G2/cao-workspace-build" --sdk-locked-bound-many "$G2" "$L2" "$w/reg" "$w/workspace" "$w/res/cao.resolved" "$w/managed" "$w/bind" "$w/abi" "$w/abi.lock" "${args[@]}" --shared-pin "$w/libcao_pointer.so" "$pin"
cmp "$w/managed/app" "$w/g1";expect "$w/managed/app" '\205\006\377\377'
# Replacement DSO changes both address-taking and branch calls, unchanged executable.
build_dso 5
expect "$w/g1" '\202\006\377\377'
# Initialized data address plus a bounded interior offset: compare with
# GOT+4, modify only the second element, and check the first stays intact.
sed 's/\.quad shared_data$/\.quad shared_data+4/; /mov shared_data@GOTPCREL(%rip),%rdx/a\ add $4,%rdx
/addl \$1,(%rcx)/i\ push %r9\n push %r10\n mov -4(%rdx),%r9d\n mov (%rdx),%r10d
/addl \$1,(%rcx)/a\ cmp -4(%rdx),%r9d\n jne 2f\n add $1,%r10d\n cmp (%rdx),%r10d\n jne 2f\n pop %r10\n pop %r9\n jmp 3f\n2: pop %r10\n pop %r9\n jmp 1f\n3:' "$w/good.S" >"$w/offset.S"
# Exercise normal and versioned data export, with the *same* loader RELA.
for mode in offset versioned-offset;do
 if [[ $mode == versioned-offset ]];then
  sed 's/shared_data/data_choice/g; /\.type data_choice,@object/a\ .symver data_choice,cao_data@CAO_1' "$w/offset.S" >"$w/$mode.S"
 fi
 as --64 -mrelax-relocations=no "$w/$mode.S" -o "$w/$mode.o"
 lock "$w/$mode.o";testargs=("${args[@]}");testargs[2]=$w/$mode.o;testargs[3]=$w/$mode.o.lock
 direct "$L1" "$w/$mode-g1" "${testargs[@]}" "${pair[@]}"
 direct "$L2" "$w/$mode-g2" "${testargs[@]}" "${pair[@]}"
 cmp "$w/$mode-g1" "$w/$mode-g2";expect "$w/$mode-g2" '\202\006\377\377'
 readelf -rWD "$w/$mode-g2" >"$w/$mode.rela"
 grep -E 'R_X86_64_64 .* (shared_data|cao_data@CAO_1) \+ 4$' "$w/$mode.rela"
 run "$G2/cao-workspace-build" --sdk-locked-bound-many "$G2" "$L2" "$w/reg" "$w/workspace" "$w/res/cao.resolved" "$w/$mode-managed" "$w/bind" "$w/abi" "$w/abi.lock" "${testargs[@]}" --shared-pin "$w/libcao_pointer.so" "$(run "$G2/cao-integrity" sha256 "$w/libcao_pointer.so")"
 cmp "$w/$mode-g2" "$w/$mode-managed/app"
 expect "$w/$mode-managed/app" '\202\006\377\377'
done
# Branch through GOT, in the same import as address-taken pointer (unrelaxed).
sed 's/call first_cao$/call *first_cao@GOTPCREL(%rip)/' "$w/good.S" | as --64 -mrelax-relocations=no -o "$w/indirect.o"
lock "$w/indirect.o";testargs=("${args[@]}");testargs[2]=$w/indirect.o;testargs[3]=$w/indirect.o.lock
direct "$L1" "$w/indirect" "${testargs[@]}" "${pair[@]}"
expect "$w/indirect" '\202\006\377\377'
# Pointer-only versioned import, no transfer to a local thunk.
sed 's/call choice$/mov choice@GOTPCREL(%rip),%rax\n call *%rax/' "$w/good.S" | as --64 -o "$w/pointeronly.o"
lock "$w/pointeronly.o";testargs[2]=$w/pointeronly.o;testargs[3]=$w/pointeronly.o.lock
direct "$L2" "$w/pointeronly" "${testargs[@]}" "${pair[@]}"
expect "$w/pointeronly" '\202\006\377\377'
# Refuse unsupported memory operation, missing strong export, type mismatch,
# and explicit mode spoofing of the private combined marker.
as --64 -mrelax-relocations=no "$w/helper.S" -o "$w/bad.o";lock "$w/bad.o"
bad=("${args[@]}");bad[2]=$w/bad.o;bad[3]=$w/bad.o.lock
if direct "$L2" "$w/bad-cmp" "${bad[@]}" "${pair[@]}";then exit 1;fi
test ! -e "$w/bad-cmp"
sed 's/first_cao/absent_cao/g' "$w/good.S" | as --64 -o "$w/missing.o"
lock "$w/missing.o";bad[2]=$w/missing.o;bad[3]=$w/missing.o.lock
if direct "$L2" "$w/bad-missing" "${bad[@]}" "${pair[@]}";then exit 1;fi
test ! -e "$w/bad-missing"
sed 's/\.type first_cao,@function/.type first_cao,@object/' "$w/good.S" | as --64 -o "$w/wrong.o"
lock "$w/wrong.o";bad[2]=$w/wrong.o;bad[3]=$w/wrong.o.lock
if direct "$L2" "$w/bad-type" "${bad[@]}" "${pair[@]}";then exit 1;fi
test ! -e "$w/bad-type"
if direct "$L2" "$w/bad-marker" "${args[@]}" --dynamic libcao_pointer.so '!first_cao';then exit 1;fi
test ! -e "$w/bad-marker"
# Relocation must be aligned in initialized RW, with a bounded data addend.
for mode in readonly addend negative huge function-addend unaligned weak;do
  case $mode in
   readonly) sed 's/^\.data$/.section .rodata,"a"/' "$w/good.S";;
   addend) sed 's/\.quad shared_data$/\.quad shared_data+8/' "$w/good.S";;
   negative) sed 's/\.quad shared_data$/\.quad shared_data-1/' "$w/good.S";;
   huge) sed 's/\.quad shared_data$/\.quad shared_data+0x80000000/' "$w/good.S";;
   function-addend) sed 's/\.quad first_cao$/\.quad first_cao+1/' "$w/good.S";;
   unaligned) sed '/^data_ptr:/i .byte 0' "$w/good.S";;
   weak) sed -e '/^\.type shared_data/i .weak shared_data' -e 's/\.quad shared_data$/.quad shared_data+1/' "$w/good.S";;
  esac | as --64 -o "$w/$mode.o"
  lock "$w/$mode.o";bad=("${args[@]}");bad[2]=$w/$mode.o;bad[3]=$w/$mode.o.lock
  if direct "$L2" "$w/bad-$mode" "${bad[@]}" "${pair[@]}";then exit 1;fi
  test ! -e "$w/bad-$mode"
done
# Malformed input bytes and two claims to the same RW cell are rejected.
python3 - "$w/helper.o" "$w/nonzero.o" "$w/duplicate.o" <<'PY2'
import struct,sys
from pathlib import Path
b=Path(sys.argv[1]).read_bytes()
sh=struct.unpack_from('<Q',b,40)[0]
n,st=struct.unpack_from('<HH',b,60)
headers=[struct.unpack_from('<IIQQQQIIQQ',b,sh+64*i) for i in range(n)]
names=b[headers[st][4]:headers[st][4]+headers[st][5]]
def off(name):return next(h[4] for h in headers if names[h[0]:].split(b'\0')[0]==name)
x=bytearray(b);x[off(b'.data')]=1;Path(sys.argv[2]).write_bytes(x)
x=bytearray(b);struct.pack_into('<Q',x,off(b'.rela.data')+24,0);Path(sys.argv[3]).write_bytes(x)
PY2
for mode in nonzero duplicate;do
 lock "$w/$mode.o";bad=("${args[@]}");bad[2]=$w/$mode.o;bad[3]=$w/$mode.o.lock
 if direct "$L2" "$w/bad-$mode" "${bad[@]}" "${pair[@]}";then exit 1;fi
 test ! -e "$w/bad-$mode"
done
# Fill the first import's 32-reference capacity (one MOV + 31 RW cells,
# two in other objects/locations), and actually read the last table cell.
python3 - "$w/good.S" "$w/full.S" <<'PY2'
import sys
from pathlib import Path
s=Path(sys.argv[1]).read_text()
s=s.replace('first_ptr: .quad first_cao','first_ptr: .quad first_cao\n.rept 28\n.quad first_cao\n.endr\nlast_ptr: .quad first_cao')
s=s.replace('cmp %rcx,%rax\n jne 1f','cmp %rcx,%rax\n jne 1f\n mov last_ptr(%rip),%rax\n cmp %rcx,%rax\n jne 1f',1)
Path(sys.argv[2]).write_text(s)
PY2
as --64 "$w/full.S" -o "$w/full.o";lock "$w/full.o"
full=("${args[@]}");full[2]=$w/full.o;full[3]=$w/full.o.lock
direct "$L1" "$w/full" "${full[@]}" "${pair[@]}"
direct "$L2" "$w/full-g2" "${full[@]}" "${pair[@]}"
cmp "$w/full" "$w/full-g2";expect "$w/full" '\202\006\377\377'
test "$(readelf -rWD "$w/full" | grep -c 'R_X86_64_64 ')" = 33
sed 's/\.rept 28/.rept 29/' "$w/full.S" | as --64 -o "$w/excess.o"
lock "$w/excess.o";full[2]=$w/excess.o;full[3]=$w/excess.o.lock
if direct "$L2" "$w/bad-excess" "${full[@]}" "${pair[@]}";then exit 1;fi
test ! -e "$w/bad-excess"
cat "$w/sym" "$w/abs"
echo 'Initialized RW dynamic pointers: four R_X86_64_64 slots plus three GLOB_DAT, including versioned function and shared data; DSO replacement 8506ffff->8206ffff; workspace parity, 33 address slots, 14 refusals, normal and versioned interior data pointers; dual generations and locked workspace.'
