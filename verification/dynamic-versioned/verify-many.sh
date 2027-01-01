#!/bin/bash
# SPDX-License-Identifier: MIT
# GNU assembler/compiler only create independent fixture inputs; all
# application construction and lock validation run through native SDK.
set -euo pipefail
[[ $# == 4 ]]
G1=$(realpath "$1"); G2=$(realpath "$2"); L1=$(realpath "$3"); L2=$(realpath "$4")
R=$(cd -- "$(dirname -- "$0")/../.." && pwd -P);cd "$R"
w=$(mktemp -d);trap 'rm -rf "$w"' EXIT
n=$L1/native-toolchain/experimental/linux-x64;t=$L1/native-toolchain/linux-x64
run(){ env -i PATH=/nonexistent "$@"; }
s=$R/examples/native/static-provider.cao
cp examples/native/static-provider.caobind "$w/bind"
cp examples/native/provider/spark.tsv "$w/abi"
run "$n/cao-sha256" "$t" "$w/abi" >"$w/digest"
run "$n/cao-abi-envelope" "$t" "$w/abi" "$w/id" >"$w/carrier"
run "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$w/id" >"$w/abi.lock"
lock(){ run "$n/cao-sha256" "$t" "$1" --emit-object-lock "$w/id" "$w/digest" >"$1.lock"; }
cat >"$w/a.c" <<'SRC'
int first_cao(int x){(void)x;return 1;}
int second_cao(int x){return x+2;}
volatile int external_value=6;
int fourth_cao(int x){return x;}
int fifth_cao(int x){return x;}
int sixth_cao(int x){return x;}
int seventh_cao(int x){return x;}
SRC
cat >"$w/b.c" <<'SRC'
#ifndef OLD_BIAS
#define OLD_BIAS 3
#endif
int old_impl(int x){return x+OLD_BIAS;}
int default_impl(int x){return x+100;}
__asm__(".symver old_impl,cao_choice@CAO_1");
__asm__(".symver default_impl,cao_choice@@CAO_2");
SRC
printf 'CAO_1 { global: cao_choice; };\nCAO_2 { global: cao_choice; local: *; } CAO_1;\n' >"$w/version"
cc -shared -nostdlib -fPIC -Wl,--hash-style=sysv,-soname,libcao_a.so "$w/a.c" -o "$w/libcao_a.so"
build_b(){ cc -shared -nostdlib -fPIC -Wl,--hash-style=gnu,-soname,libcao_b.so,--version-script,"$w/version" -DOLD_BIAS="$1" "$w/b.c" -o "$w/libcao_b.so"; }
build_b 3
python3 verification/dynamic-versioned/strip-sections.py "$w/libcao_a.so"
python3 verification/dynamic-versioned/strip-sections.py "$w/libcao_b.so"
pair=(--shared "$w/libcao_a.so" --shared "$w/libcao_b.so")
cc -c -O2 -fPIC -fno-plt -Wa,-mrelax-relocations=no -fno-asynchronous-unwind-tables -fno-unwind-tables -fcf-protection=none -fno-stack-protector -DWIDE verification/dynamic-versioned/provider.c -o "$w/helper.o"
as --64 verification/dynamic-auto/bridge.S -o "$w/bridge.o"
lock "$w/helper.o";lock "$w/bridge.o"
# Use one object containing the two independently compiled fixture components
# solely for the two-object baseline, never in the actual native link.
ld -r "$w/helper.o" "$w/bridge.o" -o "$w/merged.o";lock "$w/merged.o"
cat verification/two-object-ro/spark.S verification/linux-x64-bound-writable/storage.inc | as --64 -o "$w/spark0.o"
lock "$w/spark0.o"
mkdir -p "$w/pkg/fragments";cp "$R/LICENSE" "$w/pkg/LICENSE";cp "$s" "$w/pkg/fragments/app.cao"
printf 'CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n' >"$w/pkg/cao.index"
run "$G1/cao-workspace-build" --sdk-pack "$G1" "$w/pkg" "$w/pkg/cao.index" "$w/pkg/cao.package"
pin=$(run "$G1/cao-integrity" sha256 "$w/pkg/cao.package")
run "$G1/cao-workspace-build" --sdk-registry "$G1" "$w/reg" "$w/pkg" "$pin" -
printf 'CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n' >"$w/workspace"
run "$G1/cao-workspace-range" "$G1/cao-workspace-replay" "$G1/cao-integrity" "$w/reg" "$w/workspace" "$w/res"
direct(){ local l=$1 output=$2;shift 2;run "$l/native-toolchain/experimental/linux-x64/cao-bound-schedule" --native-bound-many "$l" "$output" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "$@"; }
managed(){ local g=$1 l=$2 output=$3;shift 3;run "$g/cao-workspace-build" --sdk-locked-bound-many "$g" "$l" "$w/reg" "$w/workspace" "$w/res/cao.resolved" "$output" "$w/bind" "$w/abi" "$w/abi.lock" "$@"; }
invoke(){ printf '\001' | env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" "$1"; }
printf '\217\006\377\377' >"$w/expected"
check(){ invoke "$1" | cmp "$w/expected" -;test "$(readelf -rWD "$1" | grep -c GLOB_DAT)" = 8;readelf -rWD "$1" | grep -q 'cao_choice@CAO_1'; }
if [[ ${CAO_TEST_ONLY_EIGHT:-0} != 1 ]];then
direct "$L1" "$w/two" "$w/spark0.o" "$w/spark0.o.lock" "$w/merged.o" "$w/merged.o.lock" cao_spark_provider "${pair[@]}"
check "$w/two"
direct "$L1" "$w/three" "$w/spark0.o" "$w/spark0.o.lock" "$w/helper.o" "$w/helper.o.lock" "$w/bridge.o" "$w/bridge.o.lock" cao_spark_provider "${pair[@]}"
check "$w/three"
fi
counts=(4 5 6 7 8);if [[ ${CAO_TEST_ONLY_EIGHT:-0} == 1 ]];then counts=(8);fi
# Capacity mode uses the same live relocations and eight import types, with
# more private snapshots and temporary static references. Every object runs.
if [[ ${CAO_TEST_OBJECT_CAPACITY:-0} == 1 ]];then
 counts=(8 9 17 65 129)
 if [[ ${CAO_TEST_CAPACITY_GATE:-0} == 1 ]];then counts=(8 65);fi
fi
for count in "${counts[@]}";do
 c=$((count-3))
 sed 's/call cao_test_bias/call chain_1/' verification/two-object-ro/spark.S | cat - verification/linux-x64-bound-writable/storage.inc | as --64 -o "$w/spark$count.o"
 lock "$w/spark$count.o"
 args=("$w/spark$count.o" "$w/spark$count.o.lock" "$w/helper.o" "$w/helper.o.lock" "$w/bridge.o" "$w/bridge.o.lock")
 for i in $(seq 1 "$c");do
  next=chain_$((i+1)); [[ $i != "$c" ]] || next=cao_test_bias
  printf '.text\n.globl chain_%d\nchain_%d:\n incl mutable_initial(%%rip)\n incl mutable_zero(%%rip)\n jmp %s\n' "$i" "$i" "$next" | as --64 -o "$w/chain-$i.o"
  lock "$w/chain-$i.o";args+=("$w/chain-$i.o" "$w/chain-$i.o.lock")
 done
 direct "$L1" "$w/direct$count" "${args[@]}" cao_spark_provider "${pair[@]}"
 check "$w/direct$count"
 managed "$G2" "$L2" "$w/build$count" "${args[@]}" cao_spark_provider "${pair[@]}"
 check "$w/build$count/app"
 cmp "$w/direct$count" "$w/build$count/app"
 if [[ ${CAO_TEST_OBJECT_CAPACITY:-0} == 1 ]];then
  pa=$(run "$G1/cao-integrity" sha256 "$w/libcao_a.so")
  pb=$(run "$G1/cao-integrity" sha256 "$w/libcao_b.so")
  pins=(--shared-pin "$w/libcao_a.so" "$pa" --shared-pin "$w/libcao_b.so" "$pb")
  direct "$L2" "$w/cap-pin$count" "${args[@]}" cao_spark_provider "${pins[@]}"
  managed "$G1" "$L1" "$w/cap-build$count" "${args[@]}" cao_spark_provider "${pins[@]}"
  cmp "$w/direct$count" "$w/cap-pin$count"
  cmp "$w/direct$count" "$w/cap-build$count/app"
  check "$w/cap-pin$count";check "$w/cap-build$count/app"
  sha256sum "$w/direct$count"
  if [[ -n ${CAO_TEST_OLD_LINK:-} ]];then
   if [[ $count == 8 ]];then
    direct "$CAO_TEST_OLD_LINK" "$w/old$count" "${args[@]}" cao_spark_provider "${pins[@]}"
    cmp "$w/old$count" "$w/direct$count"
   elif [[ $count == 9 ]];then
    if direct "$CAO_TEST_OLD_LINK" "$w/old$count" "${args[@]}" cao_spark_provider "${pins[@]}";then exit 1;fi
    test ! -e "$w/old$count"
   fi
  fi
 fi
 echo "$count independent objects, native workspace and direct byte-identical, eight versioned/function/data imports"
done
if [[ ${CAO_TEST_OBJECT_CAPACITY:-0} == 1 ]];then
 bad=("${args[@]}");bad[${#bad[@]}-1]=${args[1]}
 if direct "$L2" "$w/cap-bad-lock" "${bad[@]}" cao_spark_provider "${pins[@]}";then exit 1;fi
 test ! -e "$w/cap-bad-lock"
 if managed "$G2" "$L2" "$w/cap-missing" "${args[@]:0:${#args[@]}-2}" cao_spark_provider "${pins[@]}";then exit 1;fi
 test ! -e "$w/cap-missing"
 badpins=("${pins[@]}");badpins[5]=$pa
 if direct "$L2" "$w/cap-bad-pin" "${args[@]}" cao_spark_provider "${badpins[@]}";then exit 1;fi
 test ! -e "$w/cap-bad-pin"
 if direct "$L2" "$w/direct$count" "${args[@]}" cao_spark_provider "${pins[@]}";then exit 1;fi
 check "$w/direct$count"
 if direct "$L2" "$w/cap-dup" "${args[@]}" "${args[@]:0:2}" cao_spark_provider "${pins[@]}";then exit 1;fi
 test ! -e "$w/cap-dup"
 echo 'Capacity: late object lock, missing link, DSO digest, output collision and duplicate symbol rejected.'
 exit 0
fi
# 8 objects across both independently reconstructed generations.
direct "$L2" "$w/gen2" "${args[@]}" cao_spark_provider "${pair[@]}"
cmp "$w/direct8" "$w/gen2"
# Build-time DSO approval: check exact snapshot bytes, before loader metadata.
if [[ ${CAO_TEST_DSO_PIN:-0} == 1 ]];then
 pa=$(run "$G1/cao-integrity" sha256 "$w/libcao_a.so")
 pb=$(run "$G1/cao-integrity" sha256 "$w/libcao_b.so")
 pins=(--shared-pin "$w/libcao_a.so" "$pa" --shared-pin "$w/libcao_b.so" "$pb")
 direct "$L1" "$w/pinned1" "${args[@]}" cao_spark_provider "${pins[@]}"
 direct "$L2" "$w/pinned2" "${args[@]}" cao_spark_provider "${pins[@]}"
 managed "$G2" "$L2" "$w/pinned-build" "${args[@]}" cao_spark_provider "${pins[@]}"
 cmp "$w/direct8" "$w/pinned1";cmp "$w/pinned1" "$w/pinned2";cmp "$w/pinned2" "$w/pinned-build/app"
 check "$w/pinned1";check "$w/pinned-build/app"
 badpins=("${pins[@]}");badpins[5]=$pa
 if direct "$L2" "$w/bad-pin" "${args[@]}" cao_spark_provider "${badpins[@]}";then exit 1;fi
 test ! -e "$w/bad-pin"
 if managed "$G2" "$L2" "$w/bad-pin-build" "${args[@]}" cao_spark_provider "${badpins[@]}";then exit 1;fi
 test ! -e "$w/bad-pin-build"
 badpins[5]=A000000000000000000000000000000000000000000000000000000000000000
 if direct "$L2" "$w/malformed-pin" "${args[@]}" cao_spark_provider "${badpins[@]}";then exit 1;fi
 test ! -e "$w/malformed-pin"
 build_b 4
 if direct "$L2" "$w/stale-dso-pin" "${args[@]}" cao_spark_provider "${pins[@]}";then exit 1;fi
 test ! -e "$w/stale-dso-pin"
 if managed "$G2" "$L2" "$w/stale-dso-pin-build" "${args[@]}" cao_spark_provider "${pins[@]}";then exit 1;fi
 test ! -e "$w/stale-dso-pin-build"
 printf '\216\006\377\377' >"$w/expected";check "$w/pinned1"
 build_b 3;python3 verification/dynamic-versioned/strip-sections.py "$w/libcao_b.so"
 printf '\217\006\377\377' >"$w/expected"
 echo 'DSO SHA-256 pins, private snapshots, exact dual generation and five rejections; runtime loader replacement still intentional.'
fi
# Host loader replaces just the DSO, not the locked executable.
sha256sum "$w/direct8" "$w/build8/app" >"$w/execs"
build_b 4
printf '\216\006\377\377' >"$w/expected"
check "$w/direct8";check "$w/build8/app";sha256sum -c "$w/execs"
build_b 3
reject(){ local out=$1 action=$2;shift 2;if "$action" "$@" "$out";then exit 1;fi;test ! -e "$out"; }
try_direct(){ local output=${!#};direct "$L2" "$output" "${@:1:$#-1}"; }
try_managed(){ local output=${!#};managed "$G2" "$L2" "$output" "${@:1:$#-1}"; }
bad=("${args[@]}");bad[15]=${args[1]}
reject "$w/bad-lock" try_direct "${bad[@]}" cao_spark_provider "${pair[@]}"
reject "$w/bad-lock-managed" try_managed "${bad[@]}" cao_spark_provider "${pair[@]}"
reject "$w/ninth" try_direct "${args[@]}" "${args[@]:0:2}" cao_spark_provider "${pair[@]}"
reject "$w/ninth-managed" try_managed "${args[@]}" "${args[@]:0:2}" cao_spark_provider "${pair[@]}"
reject "$w/missing" try_direct "${args[@]}" cao_spark_provider "${pair[@]:0:2}"
reject "$w/missing-managed" try_managed "${args[@]}" cao_spark_provider "${pair[@]:0:2}"
reject "$w/dup-dso" try_direct "${args[@]}" cao_spark_provider "${pair[@]}" "${pair[@]:0:2}"
reject "$w/mixed" try_managed "${args[@]}" cao_spark_provider "${pair[@]}" --dynamic libcao_a.so fourth_cao
printf 'CAO_2 { global: cao_choice; local: *; };\n' >"$w/wrong"
printf 'int cao_choice(int x){return x+100;}\n' >"$w/wrong.c"
cc -shared -nostdlib -fPIC -Wl,--version-script,"$w/wrong",-soname,libcao_b.so "$w/wrong.c" -o "$w/libcao_b.so"
reject "$w/wrong-version" try_direct "${args[@]}" cao_spark_provider "${pair[@]}"
reject "$w/wrong-version-managed" try_managed "${args[@]}" cao_spark_provider "${pair[@]}"
# Explicit SONAME/function mode also crosses the many boundary. Its two
# unversioned imports produce the same result through discovery.
cc -c -O2 -fno-pic -fno-pie -fno-asynchronous-unwind-tables -fno-unwind-tables -fcf-protection=none -fno-stack-protector verification/dynamic-auto/provider.c -o "$w/function.o"
lock "$w/function.o"
funcargs=("${args[@]}");funcargs[2]="$w/function.o";funcargs[3]="$w/function.o.lock"
printf 'int first_cao(int x){(void)x;return 4;}\n' >"$w/fa.c"
printf 'int second_cao(int x){return x+8;}\n' >"$w/fb.c"
cc -shared -nostdlib -fPIC -Wl,-soname,libcao_first.so "$w/fa.c" -o "$w/libcao_first.so"
cc -shared -nostdlib -fPIC -Wl,-soname,libcao_second.so "$w/fb.c" -o "$w/libcao_second.so"
direct "$L1" "$w/functions" "${funcargs[@]}" cao_spark_provider --dynamic libcao_first.so first_cao --dynamic libcao_second.so second_cao
managed "$G2" "$L2" "$w/functions-build" "${funcargs[@]}" cao_spark_provider --dynamic libcao_first.so first_cao --dynamic libcao_second.so second_cao
cmp "$w/functions" "$w/functions-build/app"
printf '\217\006\377\377' >"$w/expected"
invoke "$w/functions" | cmp "$w/expected" -
test "$(readelf -rWD "$w/functions" | grep -c GLOB_DAT)" = 2
echo 'Explicit two-function dynamic mode, eight objects, native direct/workspace identical.'
echo '8 imports, two sectionless DSOs, cross-object RW/BSS, identical G1/G2, replacement changed output; 10 rejection cases.'
