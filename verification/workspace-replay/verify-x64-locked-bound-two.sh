#!/bin/bash
# SPDX-License-Identifier: MIT
# Development tools only create fixtures and oracle locks; the tested
# build independently verifies every lock under an empty PATH.
set -euo pipefail
[[ $# -eq 2 && $1 == /* && $2 == /* ]]
R=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
G1=$1 G2=$2
w=$(mktemp -d '/tmp/cao bound workspace.XXXXXXXX')
trap 'rm -rf "$w"' EXIT
m="$R/linux-x64/caolib"
n="$R/native-toolchain/experimental/linux-x64"
t="$R/native-toolchain/linux-x64"
empty() { env -i PATH=/nonexistent "$@"; }
mkdir -p "$w/pkg/fragments"
cp "$R/stdlib/source/LICENSE" "$w/pkg/"
cp "$R/examples/native/static-provider.cao" "$w/pkg/fragments/"
printf 'CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tstatic-provider\n' >"$w/pkg/cao.index"
empty "$m" pack "$w/pkg" "$w/pkg/cao.index" "$w/pkg/cao.package"
printf 'CAO-REGISTRY\t1\npackage\tcao-check\t1.0.0\tpkg\n' >"$w/cao.registry"
printf 'CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tstatic-provider\n' >"$w/app.workspace"
empty "$m" deps-lock "$w" "$w/app.workspace" "$w/approved"
sed 's/1\.0\.0/1.0.9/g' "$R/examples/native/provider/spark.tsv" >"$w/abi"
sed 's/cao-spark 1\.0\.0/cao-spark 1.0.9/' "$R/examples/native/static-provider.caobind" >"$w/bind"
for x in spark helper; do as --64 "$R/verification/two-object-fresh/$x.S" -o "$w/$x.o"; done
empty "$n/cao-abi-envelope" "$t" "$w/abi" "$w/id" >"$w/carrier"
empty "$n/cao-sha256" "$t" "$w/abi" >"$w/digest"
empty "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$w/id" >"$w/abi.lock"
for x in spark helper; do
  empty "$n/cao-sha256" "$t" "$w/$x.o" --emit-object-lock "$w/id" "$w/digest" >"$w/$x.lock"
done
cmd() {
  local sdk=$1 out=$2
  empty "$sdk/cao-workspace-build" --sdk-locked-bound-two "$sdk" "$R" "$w" "${3:-$w/app.workspace}" "${4:-$w/approved}" "$out" "$w/bind" "$w/abi" "$w/abi.lock" "$w/spark.o" "$w/spark.lock" "${5:-$w/helper.o}" "${6:-$w/helper.lock}" "${7:-cao_spark_provider}"
}
for g in "$G1" "$G2"; do
  out="$w/${g##*/} bundle"
  cmd "$g" "$out"
  cmp "$w/approved" "$out/cao.resolved"
  test ! -e "$out/source.cao"
  printf '\001' | empty "$out/app" | cmp <(printf '\201\006\377\377') -
done
diff -qr "$w/${G1##*/} bundle" "$w/${G2##*/} bundle"
empty "$m" deps-exe "$w" "$w/app.workspace" "$w/approved" "$R" "$w/oracle" "$w/bind" --provider-objects "$w/abi" "$w/abi.lock" "$w/spark.o" "$w/spark.lock" "$w/helper.o" "$w/helper.lock" cao_spark_provider
cmp "$w/oracle" "$w/${G2##*/} bundle/app"
sha256sum "$w/${G2##*/} bundle/app" | cut -d ' ' -f1
reject() { if cmd "$G2" "$w/absent" "$@"; then exit 1; fi; test ! -e "$w/absent"; }
reject '' '' '' "$w/spark.lock"
reject '' '' '' '' not_exported
cp "$w/helper.o" "$w/wrong.o"
printf '\267\000' | dd of="$w/wrong.o" bs=1 seek=18 conv=notrunc status=none
empty "$n/cao-sha256" "$t" "$w/wrong.o" --emit-object-lock "$w/id" "$w/digest" >"$w/wrong.lock"
reject '' '' "$w/wrong.o" "$w/wrong.lock"
printf '\n' >>"$w/pkg/fragments/static-provider.cao"
reject
truncate -s -1 "$w/pkg/fragments/static-provider.cao"
if cmd "$G2" "$w/${G2##*/} bundle"; then exit 1; fi
cmp "$w/oracle" "$w/${G2##*/} bundle/app"
printf 'CAO-WORKSPACE\t2\nallow\twrite\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tstatic-provider\n' >"$w/effects.workspace"
printf 'CAO-DEPS\t2\neffect\tfragment\tstatic-provider\twrite\n' >"$w/pkg/cao.deps"
empty "$m" deps-lock "$w" "$w/effects.workspace" "$w/effects.lock"
# The same valid effects lock may drive a source replay, never foreign ELF.
empty "$G2/cao-workspace-replay" --locked "$G2/cao-integrity" "$w" "$w/effects.workspace" "$w/effects.lock" "$w/source-only"
reject "$w/effects.workspace" "$w/effects.lock"
test -z "$(find "$w" -maxdepth 1 -type d -name '*.cao-*' -o -maxdepth 1 -type d -name '.caolib-build-*')"
echo 'Native locked workspace -> two locked ELF objects -> app: 8106ffff, two builds byte-identical; six refusals, format-2 effects preserved.'
