#!/bin/bash
# SPDX-License-Identifier: MIT
# Native bounded byte/word COPY relocation tests. External as/ld only create test fixtures.
set -euo pipefail
[[ $# == 4 ]]
L1=$(realpath "$1");L2=$(realpath "$2");G1=$(realpath "$3");G2=$(realpath "$4")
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
.type copy_data,@object
.type copy_big,@object
.type copy_zero,@object
.type choice,@object
.symver choice,copy_choice@CAO_1
cao_external_bias:
 push %rbx
 call first_cao
 mov %eax,%ebx
 xor %eax,%eax
 mov copy_data(%rip),%al
 movsbl copy_data(%rip),%r8d
 cmp %eax,%r8d
 jne 1f
 add %eax,%ebx
 add $1,%eax
 mov %al,copy_data(%rip)
 call get_copy
 mov %rax,%rdx
 lea copy_data(%rip),%rax
 cmp %rax,%rdx
 jne 1f
 call get_copy_value
 cmp $4,%eax
 jne 1f
 call get_local
 lea copy_data(%rip),%rdx
 cmp %rdx,%rax
 jne 1f
 mov $3,%eax
 mov %al,copy_data(%rip)
 movzwl copy_big(%rip),%eax
 add %eax,%ebx
 add $1,%rax
 mov %eax,%r8d
 mov %r8w,copy_big(%rip)
 movswq copy_big(%rip),%r9
 movzwl copy_big(%rip),%eax
 cmp %rax,%r9
 jne 1f
 cmp $8,%rax
 jne 1f
 sub $1,%rax
 mov %ax,copy_big(%rip)
 mov copy_zero(%rip),%eax
 test %eax,%eax
 jne 1f
 mov $7,%eax
 mov %eax,copy_zero(%rip)
 mov copy_zero(%rip),%eax
 cmp $7,%eax
 jne 1f
 xor %eax,%eax
 mov %eax,copy_zero(%rip)
 mov choice(%rip),%eax
 add %eax,%ebx
 mov %ebx,%eax
 pop %rbx
 ret
1:
 mov $1000,%eax
 pop %rbx
 ret
ASM
cat >"$w/get.S" <<'ASM'
.text
.globl get_local
.type get_local,@function
.type copy_data,@object
get_local:
 mov copy_data@GOTPCREL(%rip),%rax
 mov ptr(%rip),%rdx
 cmp %rax,%rdx
 jne 1f
 mov copy_big@GOTPCREL(%rip),%rdx
 add $1,%rdx
 cmp interior(%rip),%rdx
 jne 1f
 mov choice@GOTPCREL(%rip),%rdx
 cmp version_ptr(%rip),%rdx
 jne 1f
 ret
1: xor %eax,%eax; ret
.type choice,@object
.symver choice,copy_choice@CAO_1
.data
.p2align 3
ptr: .quad copy_data
interior: .quad copy_big+1
version_ptr: .quad choice
ASM
as --64 "$w/helper.S" -o "$w/helper.o"
as --64 -mrelax-relocations=no "$w/get.S" -o "$w/get.o"
as --64 verification/dynamic-auto/bridge.S -o "$w/bridge.o"
as --64 verification/two-object-ro/spark.S -o "$w/spark.o"
for f in spark helper get bridge;do lock "$w/$f.o";done
args=("$w/spark.o" "$w/spark.o.lock" "$w/helper.o" "$w/helper.o.lock" "$w/get.o" "$w/get.o.lock" "$w/bridge.o" "$w/bridge.o.lock" cao_spark_provider)
cat >"$w/a.c" <<'SRC'
#ifndef BIAS
#define BIAS 4
#endif
#ifndef DATA_TYPE
#define DATA_TYPE unsigned char
#endif
#ifndef ATTR
#define ATTR
#endif
ATTR DATA_TYPE copy_data=3;
unsigned short copy_big=7;
int copy_zero;
int first_cao(void){return BIAS;}
void *get_copy(void){return &copy_data;}
int get_copy_value(void){return copy_data;}
SRC
cat >"$w/b.S" <<'ASM'
.data
.p2align 2
.globl old_data
.type old_data,@object
old_data: .long 5
.size old_data,4
.symver old_data,copy_choice@CAO_1
.globl new_data
.type new_data,@object
new_data: .long 99
.size new_data,4
.symver new_data,copy_choice@@CAO_2
ASM
printf 'CAO_1 {}; CAO_2 {} CAO_1;\n' >"$w/version"
as --64 "$w/b.S" -o "$w/b.o"
ld -shared --hash-style=sysv -soname libcao_copy_b.so --version-script "$w/version" -o "$w/libcao_copy_b.so" "$w/b.o"
python3 verification/dynamic-versioned/strip-sections.py "$w/libcao_copy_b.so"
build_dso(){
 cc -shared -nostdlib -fPIC -Wl,--hash-style=gnu,-soname,libcao_copy_a.so "$@" "$w/a.c" -o "$w/libcao_copy_a.so"
 python3 verification/dynamic-versioned/strip-sections.py "$w/libcao_copy_a.so"
}
build_dso
pair=(--shared "$w/libcao_copy_a.so" --shared "$w/libcao_copy_b.so")
direct(){ local l=$1 output=$2;shift 2;run "$l/native-toolchain/experimental/linux-x64/cao-bound-schedule" --native-bound-many "$l" "$output" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "$@"; }
invoke(){ printf '\001'|env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" "$1"; }
expect(){ printf "$2"|cmp - <(invoke "$1"); }
direct "$L1" "$w/g1" "${args[@]}" "${pair[@]}"
direct "$L2" "$w/g2" "${args[@]}" "${pair[@]}"
cmp "$w/g1" "$w/g2";expect "$w/g2" '\210\006\377\377'
readelf -rWD "$w/g2" >"$w/rel";cat "$w/rel"
test "$(grep -c R_X86_64_COPY "$w/rel")" = 4
test "$(grep -c R_X86_64_GLOB_DAT "$w/rel")" = 3
test "$(grep -c "R_X86_64_64 " "$w/rel" || true)" = 0
grep -q 'copy_choice@CAO_1' "$w/rel"
readelf -sDW "$w/g2" | grep -E 'OBJECT.*GLOBAL.*copy_(data|big|zero|choice)' >"$w/syms"
test "$(wc -l <"$w/syms")" = 4
test "$(grep -c ' 1 OBJECT' "$w/syms")" = 1
test "$(grep -c ' 2 OBJECT' "$w/syms")" = 1
build_dso -DBIAS=5
expect "$w/g2" '\207\006\377\377'
direct "$L2" "$w/replacement" "${args[@]}" "${pair[@]}"
cmp "$w/g2" "$w/replacement"
# Old pin and exact native workspace public route.
if [[ -e "$G1/cao-workspace-build" ]];then
 mkdir -p "$w/pkg/fragments";cp "$R/LICENSE" "$w/pkg/LICENSE";cp "$s" "$w/pkg/fragments/app.cao"
 printf 'CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n' >"$w/pkg/cao.index"
 run "$G1/cao-workspace-build" --sdk-pack "$G1" "$w/pkg" "$w/pkg/cao.index" "$w/pkg/cao.package"
 pin=$(run "$G1/cao-integrity" sha256 "$w/pkg/cao.package")
 run "$G1/cao-workspace-build" --sdk-registry "$G1" "$w/reg" "$w/pkg" "$pin" -
 printf 'CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n' >"$w/workspace"
 run "$G1/cao-workspace-range" "$G1/cao-workspace-replay" "$G1/cao-integrity" "$w/reg" "$w/workspace" "$w/res"
 p1=$(run "$G2/cao-integrity" sha256 "$w/libcao_copy_a.so");p2=$(run "$G2/cao-integrity" sha256 "$w/libcao_copy_b.so")
 managed=( "$G2/cao-workspace-build" --sdk-locked-bound-many "$G2" "$L2" "$w/reg" "$w/workspace" "$w/res/cao.resolved" )
 pinargs=(--shared-pin "$w/libcao_copy_a.so" "$p1" --shared-pin "$w/libcao_copy_b.so" "$p2")
 run "${managed[@]}" "$w/managed" "$w/bind" "$w/abi" "$w/abi.lock" "${args[@]}" "${pinargs[@]}"
 cmp "$w/managed/app" "$w/g2";expect "$w/managed/app" '\207\006\377\377'
 build_dso
 if run "${managed[@]}" "$w/stale" "$w/bind" "$w/abi" "$w/abi.lock" "${args[@]}" "${pinargs[@]}";then exit 1;fi
 test ! -e "$w/stale"
fi
refuse(){ if direct "$L2" "$w/rejected" "$@";then exit 1;fi;test ! -e "$w/rejected"; }
build_dso -DDATA_TYPE=short
refuse "${args[@]}" "${pair[@]}"
build_dso '-DATTR=__attribute__((visibility("protected")))'
refuse "${args[@]}" "${pair[@]}"
build_dso '-DATTR=__attribute__((weak))'
refuse "${args[@]}" "${pair[@]}"
build_dso
# Wrong access width, PC32 opcode and addend, and noncanonical GOT.
for patch in 's/mov copy_data(%rip),%al/mov copy_data(%rip),%eax/' 's/movsbl copy_data(%rip),%r8d/movswl copy_data(%rip),%r8d/' 's/mov copy_data(%rip),%al/mov copy_data+1(%rip),%al/' 's/mov copy_data(%rip),%al/add copy_data(%rip),%al/' 's/mov %r8w,copy_big(%rip)/mov %r8d,copy_big(%rip)/' 's/movzwl copy_big(%rip),%eax/movzbl copy_big(%rip),%eax/' 's/mov choice(%rip),%eax/mov choice(%rip),%ax/' 's/mov choice(%rip),%eax/mov choice(%rip),%r8w/';do
 sed "$patch" "$w/helper.S"|as --64 -o "$w/bad.o";lock "$w/bad.o";bad=("${args[@]}");bad[2]=$w/bad.o;bad[3]=$w/bad.o.lock
 refuse "${bad[@]}" "${pair[@]}"
done
# Reject one-past or negative absolute addends, unaligned initialized pointers,
# and a read-only address cell (all share ordinary PC32 imports).
for patch in 's/\.quad copy_big+1/.quad copy_big+2/' 's/\.quad copy_big+1/.quad copy_big-1/' 's/^ptr:/.byte 0; ptr:/' 's/^\.data$/.section .rodata/';do
 sed "$patch" "$w/get.S"|as --64 -o "$w/bad.o";lock "$w/bad.o";bad=("${args[@]}");bad[4]=$w/bad.o;bad[5]=$w/bad.o.lock
 refuse "${bad[@]}" "${pair[@]}"
done
# Weak requester must not allocate a copy; explicit dynamic interface cannot spoof marker.
sed '/.type copy_data,@object/a .weak copy_data' "$w/helper.S"|as --64 -o "$w/bad.o";lock "$w/bad.o";bad=("${args[@]}");bad[2]=$w/bad.o;bad[3]=$w/bad.o.lock
refuse "${bad[@]}" "${pair[@]}"
refuse "${args[@]}" --dynamic libcao_copy_a.so ':copy_data'
echo 'COPY objects: 1/2-byte initialized and 4-byte versioned/BSS, explicit version, cross-object and DSO address identity, real writes; seventeen direct refusals, mixed PC32/GOT/initialized pointers; native pinned workspace parity and stale pin refusal when supplied.'
