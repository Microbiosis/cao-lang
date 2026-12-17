#!/bin/bash
set -eu
cd "${1:-.}"
r=$PWD
w=$(mktemp -d)
trap 'rm -rf -- "$w"' EXIT
n=$r/native-toolchain/experimental/linux-x64
t=$r/native-toolchain/linux-x64
m=$r/linux-x64/caolib
s=$r/examples/native/static-provider.cao
run() { env -i PATH=/nonexistent "$@"; }
sed 's/cao-spark 1\.0\.0/cao-spark 1.0.12/' examples/native/static-provider.caobind >"$w/bind"
sed 's/1\.0\.0/1.0.12/g' examples/native/provider/spark.tsv >"$w/abi"
run "$n/cao-sha256" "$t" "$w/abi" >"$w/digest"
run "$n/cao-abi-envelope" "$t" "$w/abi" "$w/id" >"$w/carrier"
run "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$w/id" >"$w/abi.lock"
lock() { run "$n/cao-sha256" "$t" "$1" --emit-object-lock "$w/id" "$w/digest" >"$1.lock"; }
for f in spark helper constants return; do
  as --64 verification/four-object/"$f.S" -o "$w/$f.o"
  lock "$w/$f.o"
done
inputs=("$w/bind" "$w/abi" "$w/abi.lock" "$w/spark.o" "$w/spark.o.lock" "$w/helper.o" "$w/helper.o.lock" "$w/constants.o" "$w/constants.o.lock")
formal() { run "$n/cao-bound-schedule" --native-bound-four "$r" "$1" "$s" "${inputs[@]}" "${2:-$w/return.o}" "${3:-$w/return.o.lock}" cao_spark_provider; }
formal "$w/direct"
printf '\014\006\377\377' >"$w/expected"
printf '\001' | run "$w/direct" | cmp "$w/expected" -
mkdir -p "$w/pkg/fragments"
cp stdlib/source/LICENSE "$w/pkg/"
cp "$s" "$w/pkg/fragments/app.cao"
printf 'CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n' >"$w/pkg/cao.index"
run "$m" pack "$w/pkg" "$w/pkg/cao.index" "$w/pkg/cao.package"
printf 'CAO-REGISTRY\t1\npackage\tcao-check\t1.0.0\tpkg\n' >"$w/cao.registry"
printf 'CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n' >"$w/workspace"
run "$m" deps-lock "$w" "$w/workspace" "$w/workspace.lock"
manager() { run "$m" deps-exe "$w" "$w/workspace" "$w/workspace.lock" "$r" "$1" "${inputs[0]}" --provider-objects "${inputs[@]:1}" "$w/return.o" "${2:-$w/return.o.lock}" cao_spark_provider; }
manager "$w/managed"
cmp "$w/direct" "$w/managed"
printf '\001' | run "$w/managed" | cmp "$w/expected" -
reject() { local dst=$2; if "$@"; then echo "unexpected success: $dst"; exit 1; fi; test ! -e "$dst"; }
reject formal "$w/wrong-lock" "$w/return.o" "$w/helper.o.lock"
reject manager "$w/wrong-lock-mgr" "$w/helper.o.lock"
reject formal "$w/duplicate" "$w/spark.o" "$w/spark.o.lock"
sed 's/cao_return_core/cao_absent_core/g' verification/four-object/return.S >"$w/missing.S"
as --64 "$w/missing.S" -o "$w/missing.o"
lock "$w/missing.o"
reject formal "$w/missing" "$w/missing.o" "$w/missing.o.lock"
cp "$w/direct" "$w/existing"
if manager "$w/existing"; then exit 1; fi
cmp "$w/existing" "$w/direct"
sha256sum "$w/direct"
