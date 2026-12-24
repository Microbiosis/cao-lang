#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
cd "$(dirname "$0")/../.."; R=$PWD; w=$(mktemp -d);trap 'rm -rf "$w"' EXIT
n=$R/native-toolchain/experimental/linux-x64
t=$R/native-toolchain/linux-x64
s=$R/examples/native/static-provider.cao
run(){ env -i PATH=/nonexistent "$@"; }
cp examples/native/static-provider.caobind "$w/bind"
cp examples/native/provider/spark.tsv "$w/abi"
run "$n/cao-sha256" "$t" "$w/abi" >"$w/digest"
run "$n/cao-abi-envelope" "$t" "$w/abi" "$w/id" >"$w/carrier"
run "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$w/id" >"$w/abi.lock"
for tag in two three four;do
 fixture=$tag-object
 [[ $tag != two ]] || fixture=two-object-fresh
 a=(); items=(spark helper); [[ $tag == two ]] || items+=(constants); [[ $tag != four ]] || items+=(return)
 for x in "${items[@]}";do
  as --64 verification/$fixture/$x.S -o "$w/$x.o"; run "$n/cao-sha256" "$t" "$w/$x.o" --emit-object-lock "$w/id" "$w/digest" > "$w/$x.lock"
  a+=("$w/$x.o" "$w/$x.lock")
 done
 run "$n/cao-bound-schedule" --native-bound-$tag "$R" "$w/$tag-fixed" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "${a[@]}" cao_spark_provider
 run "$n/cao-bound-schedule" --native-bound-many "$R" "$w/$tag-many" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "${a[@]}" cao_spark_provider
 cmp "$w/$tag-fixed" "$w/$tag-many"
 printf '\001' | run "$w/$tag-many" | od -An -tx1
 echo "$tag fixed and many equal"
done
