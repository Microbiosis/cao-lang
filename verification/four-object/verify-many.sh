#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
r=$(cd -- "${1:-.}" && pwd -P)
cd "$r"
w=$(mktemp -d); trap 'rm -rf "$w"' EXIT
n=$r/native-toolchain/experimental/linux-x64
t=$r/native-toolchain/linux-x64
s=$r/examples/native/static-provider.cao
run(){ env -i PATH=/nonexistent "$@"; }
cp examples/native/static-provider.caobind "$w/bind"
cp examples/native/provider/spark.tsv "$w/abi"
run "$n/cao-sha256" "$t" "$w/abi" > "$w/digest"
run "$n/cao-abi-envelope" "$t" "$w/abi" "$w/id" > "$w/carrier"
run "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$w/id" > "$w/abi.lock"
lock(){ run "$n/cao-sha256" "$t" "$1" --emit-object-lock "$w/id" "$w/digest" > "$1.lock"; }
for x in spark helper constants;do as --64 "verification/four-object/$x.S" -o "$w/$x.o"; lock "$w/$x.o";done
sed 's/jmp cao_bias_core/jmp extra_1/' verification/four-object/return.S >"$w/return.S"
as --64 "$w/return.S" -o "$w/return.o"; lock "$w/return.o"
for count in 5 6 7 8; do
  args=(); objs=()
  for x in spark helper constants return;do args+=("$w/$x.o" "$w/$x.o.lock"); objs+=("$w/$x.o");done
  for ((i=1;i<=count-4;i++));do
    next=extra_$((i+1)); ((i==count-4)) && next=cao_bias_core
    printf '.intel_syntax noprefix\n.text\n.global extra_%s\nextra_%s:\n add eax,1\n jmp %s\n' "$i" "$i" "$next" >"$w/extra$i.S"
    as --64 "$w/extra$i.S" -o "$w/extra$i.o"
    lock "$w/extra$i.o"; args+=("$w/extra$i.o" "$w/extra$i.o.lock");objs+=("$w/extra$i.o")
  done
  run "$n/cao-bound-schedule" --native-bound-many "$r" "$w/app$count" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "${args[@]}" cao_spark_provider
  run "$n/cao-bound-schedule" --native-bound-many "$r" "$w/replay$count" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "${args[@]}" cao_spark_provider
  cmp "$w/app$count" "$w/replay$count"
  # Independent equivalent four-object provider: fold only the fixture
  # assembly before compiling, not the actual many-object build.
  cat "$w/return.S" >"$w/oracle.S"
  for ((i=1;i<=count-4;i++));do cat "$w/extra$i.S" >>"$w/oracle.S";done
  as --64 "$w/oracle.S" -o "$w/oracle.o"; lock "$w/oracle.o"
  run "$n/cao-bound-schedule" --native-bound-four "$r" "$w/oracle$count" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "${args[@]:0:6}" "$w/oracle.o" "$w/oracle.o.lock" cao_spark_provider
  printf '\001' | run "$w/oracle$count" >"$w/expected"
  printf '\001' | run "$w/app$count" >"$w/actual"; od -An -tx1 "$w/actual"; cmp "$w/expected" "$w/actual"
  # Native archive closure uses exact count and same lock order.
  ar rcs "$w/group$count.a" "${objs[@]}"
  auto=("ar-closure:$w/group$count.a:cao_spark_provider" "${args[1]}")
  for ((i=1;i<count;i++));do auto+=(ar-next "${args[2*i+1]}");done
  run "$n/cao-bound-schedule" --native-bound-many "$r" "$w/auto$count" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "${auto[@]}" cao_spark_provider
  cmp "$w/app$count" "$w/auto$count"
  printf '\001' | run "$w/auto$count" | cmp "$w/expected" -
  echo "$count independently locked objects: direct and archive closure/replay byte-identical"
done
bad=("${args[@]}");bad[15]=${bad[1]}
if run "$n/cao-bound-schedule" --native-bound-many "$r" "$w/bad" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "${bad[@]}" cao_spark_provider;then exit 1;fi
test ! -e "$w/bad"
if run "$n/cao-bound-schedule" --native-bound-many "$r" "$w/nine" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "${args[@]}" "${args[0]}" "${args[1]}" cao_spark_provider;then exit 1;fi
test ! -e "$w/nine"
echo 'wrong late object lock and duplicate strong definition refused'
