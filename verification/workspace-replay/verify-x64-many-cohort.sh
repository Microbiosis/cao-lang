#!/bin/bash
# SPDX-License-Identifier: MIT
# Actual native locked workspace and 8-object provider. Tools for fixture
# assembly are outside the empty-PATH native application build.
set -euo pipefail
[[ ( $# == 2 || $# == 4 ) && $1 == /* && $2 == /* ]]
G1=$1 G2=$2
R=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
cd "$R"
L1=${3:-$R} L2=${4:-$R}
[[ $L1 == /* && $L2 == /* ]]
w=$(mktemp -d);trap 'rm -rf "$w"' EXIT
n=$L1/native-toolchain/experimental/linux-x64
t=$L1/native-toolchain/linux-x64
s=$R/examples/native/static-provider.cao
run(){ env -i PATH=/nonexistent "$@"; }
mkdir -p "$w/pkg/fragments"
cp "$R/stdlib/source/LICENSE" "$w/pkg/"
cp "$s" "$w/pkg/fragments/app.cao"
printf 'CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n' >"$w/pkg/cao.index"
run "$G1/cao-workspace-build" --sdk-pack "$G1" "$w/pkg" "$w/pkg/cao.index" "$w/pkg/cao.package"
pin=$(run "$G1/cao-integrity" sha256 "$w/pkg/cao.package")
run "$G1/cao-workspace-build" --sdk-registry "$G1" "$w/reg" "$w/pkg" "$pin" -
printf 'CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n' >"$w/workspace"
run "$G1/cao-workspace-range" "$G1/cao-workspace-replay" "$G1/cao-integrity" "$w/reg" "$w/workspace" "$w/resolve"
cp "$w/resolve/cao.resolved" "$w/approved"
cp examples/native/static-provider.caobind "$w/bind"
cp examples/native/provider/spark.tsv "$w/abi"
run "$n/cao-sha256" "$t" "$w/abi" >"$w/digest"
run "$n/cao-abi-envelope" "$t" "$w/abi" "$w/id" >"$w/carrier"
run "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$w/id" >"$w/abi.lock"
lock(){ run "$n/cao-sha256" "$t" "$1" --emit-object-lock "$w/id" "$w/digest" >"$1.lock"; }
for x in spark helper constants; do as --64 "verification/four-object/$x.S" -o "$w/$x.o"; lock "$w/$x.o"; done
sed 's/jmp cao_bias_core/jmp extra_1/' verification/four-object/return.S >"$w/return.S"
as --64 "$w/return.S" -o "$w/return.o";lock "$w/return.o"
for i in 1 2;do
 printf '.intel_syntax noprefix\n.text\n.globl extra_%d\nextra_%d: add eax,1\n jmp extra_%d\n' "$i" "$i" "$((i+1))" >"$w/extra$i.S"
done
cat >"$w/extra3.S" <<'ASM'
.intel_syntax noprefix
.text
.global extra_3
extra_3:
    inc dword ptr [rip+extra_counter]
    add eax,dword ptr [rip+extra_counter]
    inc dword ptr [rip+extra_zero]
    add eax,dword ptr [rip+extra_zero]
    jmp extra_4
ASM
cat >"$w/extra4.S" <<'ASM'
.intel_syntax noprefix
.text
.global extra_4
extra_4:
    jmp cao_bias_core
.data
.p2align 4
.global extra_counter
extra_counter: .long 7
.bss
.p2align 4
.global extra_zero
extra_zero: .zero 16
ASM
for i in 1 2 3 4;do as --64 "$w/extra$i.S" -o "$w/extra$i.o";lock "$w/extra$i.o";done
args=();objs=()
for x in spark helper constants return extra1 extra2 extra3 extra4;do args+=("$w/$x.o" "$w/$x.o.lock");objs+=("$w/$x.o");done
# Independent four-object equivalent fixture, only the fixture source
# is aggregated for the oracle.
cat "$w/return.S" "$w/extra1.S" "$w/extra2.S" "$w/extra3.S" "$w/extra4.S" | as --64 -o "$w/merged.o";lock "$w/merged.o"
run "$n/cao-bound-schedule" --native-bound-four "$L1" "$w/oracle" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "${args[@]:0:6}" "$w/merged.o" "$w/merged.o.lock" cao_spark_provider
cmd(){ local g=$1 verb=$2 out=$3 link=$L2;shift 3; [[ $g != "$G1" ]] || link=$L1; run "$g/cao-workspace-build" "$verb" "$g" "$link" "$w/reg" "$w/workspace" "$w/approved" "$out" "$w/bind" "$w/abi" "$w/abi.lock" "$@"; }
cmd "$G1" --sdk-cohort-author-many "$w/first" "${args[@]}" cao_spark_provider
cmd "$G2" --sdk-cohort-replay-many "$w/replay" "${args[@]}" cao_spark_provider "$w/first/cao.cohort"
diff -qr "$w/first" "$w/replay"
cmd "$G2" --sdk-locked-bound-many "$w/plain" "${args[@]}" cao_spark_provider
cmp "$w/plain/app" "$w/first/app"
printf '\001' | run "$w/oracle" >"$w/expected"
for a in first replay plain;do printf '\001' | run "$w/$a/app" | cmp "$w/expected" -;done
readelf -lW "$w/first/app" | grep -E 'LOAD.* RW +0x1000'
test "$(wc -l < "$w/first/cao.cohort")" = 23
# Deliberately place all eight independent objects in an archive; the
# strong dependency chain induces the same object discovery order.
ar rcs "$w/lib.a" "${objs[@]}"
auto=("ar-closure:$w/lib.a:cao_spark_provider" "${args[1]}")
for ((i=1;i<8;i++));do auto+=(ar-next "${args[2*i+1]}");done
cmd "$G2" --sdk-cohort-replay-many "$w/auto" "${auto[@]}" cao_spark_provider "$w/first/cao.cohort"
diff -qr "$w/auto" "$w/first"
# Correctly re-lock a changed final provider. Old cohort must refuse.
sed 's/\.long 7/.long 9/' "$w/extra4.S" | as --64 -o "$w/extra4.o"; lock "$w/extra4.o"
if cmd "$G2" --sdk-cohort-replay-many "$w/stale" "${args[@]}" cao_spark_provider "$w/first/cao.cohort";then exit 1;fi
test ! -e "$w/stale"
cmd "$G2" --sdk-cohort-author-many "$w/updated" "${args[@]}" cao_spark_provider
cmd "$G1" --sdk-cohort-replay-many "$w/updated-replay" "${args[@]}" cao_spark_provider "$w/updated/cao.cohort"
diff -qr "$w/updated" "$w/updated-replay"
printf '\001' | run "$w/updated/app" >"$w/new-output"
! cmp -s "$w/expected" "$w/new-output"
printf '\001' | run "$w/first/app" | cmp "$w/expected" -
if cmd "$G2" --sdk-locked-bound-many "$w/nine" "${args[@]}" "${args[0]}" "${args[1]}" cao_spark_provider;then exit 1;fi
test ! -e "$w/nine"
echo '8-object locked workspace: RW/BSS across objects, identical raw/archive/approved replay, upgrade and old lock refusal, duplicate strong object refused'
od -An -tx1 "$w/expected" "$w/new-output"
