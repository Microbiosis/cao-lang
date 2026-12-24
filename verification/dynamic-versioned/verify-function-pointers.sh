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
 mov first_cao@GOTPCREL(%rip),%rax
 call *%rax
 add %eax,%ebx
 call choice
 add %eax,%ebx
 mov choice@GOTPCREL(%rip),%rax
 call *%rax
 add %ebx,%eax
 pop %rbx
 ret
1:
 mov $1000,%eax
 pop %rbx
 ret
ASM
# Only MOV-taking loads in the accepted path; keep the unsupported CMP
# as an explicit negative test below.
sed '/cmp first_cao@GOTPCREL/d' "$w/helper.S" >"$w/good.S"
cat >"$w/get.S" <<'ASM'
.text
.globl get_first
.type get_first,@function
get_first:
 mov first_cao@GOTPCREL(%rip),%rax
 ret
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
int old_impl(void){return 3;}
int new_impl(void){return 99;}
__asm__(".symver old_impl,cao_choice@CAO_1");
__asm__(".symver new_impl,cao_choice@@CAO_2");
SRC
printf 'CAO_1 { global: cao_choice; };\nCAO_2 { global: cao_choice; local: old_impl; new_impl; } CAO_1;\n' >"$w/version"
build_dso(){ cc -shared -nostdlib -fPIC -Wl,--hash-style=gnu,-soname,libcao_pointer.so,--version-script,"$w/version" -DFIRST="$1" "$w/lib.c" -o "$w/libcao_pointer.so";python3 verification/dynamic-versioned/strip-sections.py "$w/libcao_pointer.so"; }
build_dso 4
pair=(--shared "$w/libcao_pointer.so")
direct(){ local l=$1 output=$2;shift 2;run "$l/native-toolchain/experimental/linux-x64/cao-bound-schedule" --native-bound-many "$l" "$output" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "$@"; }
invoke(){ printf '\001' | env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" "$1"; }
expect(){ printf "$2" | cmp - <(invoke "$1"); }
direct "$L1" "$w/g1" "${args[@]}" "${pair[@]}"
direct "$L2" "$w/g2" "${args[@]}" "${pair[@]}"
cmp "$w/g1" "$w/g2"
expect "$w/g1" '\215\006\377\377'
readelf -sDW "$w/g1" | grep -E 'FUNC.*GLOBAL.*UND.*(first_cao|cao_choice)' >"$w/sym"
test "$(wc -l <"$w/sym")" = 2
test "$(readelf -rWD "$w/g1" | grep -c GLOB_DAT)" = 2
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
cmp "$w/managed/app" "$w/g1";expect "$w/managed/app" '\215\006\377\377'
# Replacement DSO changes both address-taking and branch calls, unchanged executable.
build_dso 5
expect "$w/g1" '\213\006\377\377'
# Branch through GOT, in the same import as address-taken pointer (unrelaxed).
sed 's/call first_cao$/call *first_cao@GOTPCREL(%rip)/' "$w/good.S" | as --64 -mrelax-relocations=no -o "$w/indirect.o"
lock "$w/indirect.o";testargs=("${args[@]}");testargs[2]=$w/indirect.o;testargs[3]=$w/indirect.o.lock
direct "$L1" "$w/indirect" "${testargs[@]}" "${pair[@]}"
expect "$w/indirect" '\213\006\377\377'
# Pointer-only versioned import, no transfer to a local thunk.
sed 's/call choice$/mov choice@GOTPCREL(%rip),%rax\n call *%rax/' "$w/good.S" | as --64 -o "$w/pointeronly.o"
lock "$w/pointeronly.o";testargs[2]=$w/pointeronly.o;testargs[3]=$w/pointeronly.o.lock
direct "$L2" "$w/pointeronly" "${testargs[@]}" "${pair[@]}"
expect "$w/pointeronly" '\213\006\377\377'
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
cat "$w/sym"
echo 'Function pointers: two strong GLOB_DAT slots, one versioned; four objects, dual generations, direct/GOT/indirect calls and pointer equality; DSO replacement 8d06ffff->8b06ffff; workspace parity and four refusals.'
