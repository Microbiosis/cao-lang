#!/bin/bash
set -euo pipefail
R=$(pwd)
w=$(mktemp -d /tmp/cao-deps-two.XXXXXXXX)
trap 'rm -rf "$w"' EXIT
m="$R/linux-x64/caolib"
n="$R/native-toolchain/experimental/linux-x64"
t="$R/native-toolchain/linux-x64"
mkdir -p "$w/pkg/fragments"
cp stdlib/source/LICENSE "$w/pkg/"
cp examples/native/{static-provider,tensor-geometry}.cao "$w/pkg/fragments/"
printf 'CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tstatic-provider\nfile\tfragment\ttensor-geometry\n' > "$w/pkg/cao.index"
env -i PATH=/nonexistent "$m" pack "$w/pkg" "$w/pkg/cao.index" "$w/pkg/cao.package"
printf 'CAO-REGISTRY\t1\npackage\tcao-check\t1.0.0\tpkg\n' > "$w/cao.registry"
for item in static-provider tensor-geometry; do
  printf 'CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\t%s\n' "$item" > "$w/$item.workspace"
  env -i PATH=/nonexistent "$m" deps-lock "$w" "$w/$item.workspace" "$w/$item.resolved"
done
sed 's/1\.0\.0/1.0.9/g' examples/native/provider/spark.tsv > "$w/abi"
sed 's/cao-spark 1\.0\.0/cao-spark 1.0.9/' examples/native/static-provider.caobind > "$w/bind"
for f in spark helper; do as --64 "verification/two-object-fresh/$f.S" -o "$w/$f.o"; done
env -i PATH=/nonexistent "$n/cao-abi-envelope" "$t" "$w/abi" "$w/id" > "$w/carrier"
env -i PATH=/nonexistent "$n/cao-sha256" "$t" "$w/abi" > "$w/digest"
env -i PATH=/nonexistent "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$w/id" > "$w/abi.lock"
for f in spark helper; do
  env -i PATH=/nonexistent "$n/cao-sha256" "$t" "$w/$f.o" --emit-object-lock "$w/id" "$w/digest" > "$w/$f.lock"
done
run() { env -i PATH=/nonexistent "$m" deps-exe "$w" "$w/static-provider.workspace" "$1" "$R" "$2" "$w/bind" --provider-objects "$w/abi" "$w/abi.lock" "${3:-$w/spark.o}" "${4:-$w/spark.lock}" "${5:-$w/helper.o}" "${6:-$w/helper.lock}" "${7:-cao_spark_provider}"; }
reject() { local output="$2"; if run "$@"; then echo unexpected; exit 1; fi; test ! -e "$output"; }
run "$w/static-provider.resolved" "$w/app"
printf '\001' | env -i PATH=/nonexistent "$w/app" > "$w/actual"
printf '\201\006\377\377' > "$w/expected"
cmp "$w/expected" "$w/actual"
sha256sum "$w/app"
for f in spark helper; do
  as --64 "verification/two-object-ro/$f.S" -o "$w/$f-ro.o"
  env -i PATH=/nonexistent "$n/cao-sha256" "$t" "$w/$f-ro.o" --emit-object-lock "$w/id" "$w/digest" > "$w/$f-ro.lock"
done
run "$w/static-provider.resolved" "$w/app-ro" "$w/spark-ro.o" "$w/spark-ro.lock" "$w/helper-ro.o" "$w/helper-ro.lock"
printf '\001' | env -i PATH=/nonexistent "$w/app-ro" > "$w/actual-ro"
printf '\014\006\377\377' > "$w/expected-ro"
cmp "$w/expected-ro" "$w/actual-ro"
sha256sum "$w/app-ro"

reject "$w/static-provider.resolved" "$w/badswap" "$w/spark.o" "$w/helper.lock"
reject "$w/tensor-geometry.resolved" "$w/baddeps"
reject "$w/static-provider.resolved" "$w/badentry" '' '' '' '' absent_provider
cp "$w/helper.o" "$w/wrongtarget.o"
printf '\267\000' | dd of="$w/wrongtarget.o" bs=1 seek=18 conv=notrunc status=none
env -i PATH=/nonexistent "$n/cao-sha256" "$t" "$w/wrongtarget.o" --emit-object-lock "$w/id" "$w/digest" > "$w/wrongtarget.lock"
reject "$w/static-provider.resolved" "$w/badtarget" '' '' "$w/wrongtarget.o" "$w/wrongtarget.lock"
cp "$w/app" "$w/existing"
if run "$w/static-provider.resolved" "$w/existing"; then exit 1; fi
cmp "$w/app" "$w/existing"
env -i PATH=/nonexistent "$m" deps-exe "$R" stdlib/source/examples/emit-cell.workspace stdlib/source/examples/emit-cell.resolved "$R" "$w/plain"
printf '\000' > "$w/plain.expected"
env -i PATH=/nonexistent "$w/plain" | cmp "$w/plain.expected" -
env -i PATH=/nonexistent "$m" deps-exe "$w" "$w/tensor-geometry.workspace" "$w/tensor-geometry.resolved" "$R" "$w/tensor" "$R/examples/native/tensor-geometry.caobind"
env -i PATH=/nonexistent "$w/tensor" < "$R/examples/native/tensor-geometry.bin" | cmp "$R/examples/native/tensor-geometry.out" -
find "$w" -name '.caolib-build-*' | grep -q . && exit 1
echo "deps-exe: dual ELF and plain runtime pass, tensor matches golden, all five negatives refused"
