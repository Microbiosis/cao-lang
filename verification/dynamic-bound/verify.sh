#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")/../.." && pwd)
cd "$root"
compiler=${1:-"$root/bootstrap/linux-x64/cao"}
w=$(mktemp -d); trap 'rm -rf -- "$w"' EXIT
run() { env -i PATH=/nonexistent "$@"; }
n=$root/native-toolchain/experimental/linux-x64
t=$root/native-toolchain/linux-x64
s=$root/examples/native/static-provider.cao
cp examples/native/provider/spark.tsv "$w/abi"
cp examples/native/static-provider.caobind "$w/bind"
run "$n/cao-abi-envelope" "$t" "$w/abi" "$w/id" >"$w/carrier"
run "$n/cao-sha256" "$t" "$w/abi" >"$w/digest"
run "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$w/id" >"$w/abi.lock"
if [[ ${CAO_TEST_DYNAMIC_WRITABLE:-0} == 1 ]]; then
  cat verification/two-object-ro/spark.S verification/linux-x64-bound-writable/storage.inc | as --64 -o "$w/spark.o"
  { sed '/cao_test_bias:/r verification/dynamic-bound/writable-check.inc' verification/dynamic-bound/thunk.S
    printf '\n.bad_data:\n    ud2\n'
  } | as --64 -o "$w/helper.o"
else
  as --64 verification/two-object-ro/spark.S -o "$w/spark.o"
  as --64 verification/dynamic-bound/thunk.S -o "$w/helper.o"
fi
for ob in spark helper; do
  run "$n/cao-sha256" "$t" "$w/$ob.o" --emit-object-lock "$w/id" "$w/digest" >"$w/$ob.lock"
done
run "$n/cao-bound-schedule" --native-bound-two "$root" "$w/static" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "$w/spark.o" "$w/spark.lock" "$w/helper.o" "$w/helper.lock" cao_spark_provider
run "$compiler" linux-x64 "$root/source/runtime/linux-x64-dynamic-bound.cao" "$w/emit"
run "$w/emit" >"$w/postlink"; chmod +x "$w/postlink"
cmp "$w/postlink" "$root/native-toolchain/dynamic/linux-x64/cao-dyn-bound"
run "$w/postlink" "$w/static" libcao_bound_demo.so candidate_bias >"$w/app"
run "$w/postlink" "$w/static" libcao_bound_demo.so candidate_bias >"$w/replay"; cmp "$w/app" "$w/replay"
chmod +x "$w/app"
readelf -lW "$w/app" >"$w/ph"; readelf -dW "$w/app" >"$w/dyn"
if [[ ${CAO_TEST_DYNAMIC_WRITABLE:-0} == 1 ]]; then
  readelf -lW "$w/static" >"$w/original-ph"
  test "$(grep -Ec '^  LOAD .* RW ' "$w/original-ph")" = 1
  test "$(grep -Ec '^  LOAD .* RW ' "$w/ph")" = 2
fi
grep -q INTERP "$w/ph"
grep -q DYNAMIC "$w/ph"
grep -Fq libcao_bound_demo.so "$w/dyn"
if grep -Eq 'RWE|RPATH|RUNPATH' "$w/ph" "$w/dyn"; then exit 1; fi
build(){
  printf '.globl %s\n.type %s,@function\n%s:\n lea %s(%%rax,%%rax,2),%%eax\n ret\n.section .note.GNU-stack,"",@progbits\n' "$2" "$2" "$2" "$1" >"$w/lib.S"
  cc -nostdlib -shared -fPIC -Wl,-soname,libcao_bound_demo.so "$w/lib.S" -o "$w/libcao_bound_demo.so"
}
invoke(){ printf '\001' | env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" "$w/app"; }
expect(){ printf "$1" >"$w/wanted"; invoke | tee "$w/actual" | cmp "$w/wanted" - || { od -An -tx1 "$w/actual"; return 1; }; }
build 11 candidate_bias
expect '\014\006\377\377'
build 12 candidate_bias
expect '\377\006\377\377'
cmp "$w/app" "$w/replay"
build 12 wrong_name
if invoke >"$w/failed" 2>"$w/error"; then exit 1; fi
test ! -s "$w/failed"; grep -q 'undefined symbol: candidate_bias' "$w/error"
rm "$w/libcao_bound_demo.so"
if invoke >"$w/failed" 2>"$w/error"; then exit 1; fi
test ! -s "$w/failed"; grep -q 'libcao_bound_demo.so.*cannot open shared object file' "$w/error"
for input in "$w/app" "$n/cao-image-compiler" "$w/spark.o"; do
  if run "$w/postlink" "$input" libcao_bound_demo.so candidate_bias >"$w/failed"; then exit 1; fi
  test ! -s "$w/failed"
done
bound_args=("$s" "$w/bind" "$w/abi" "$w/abi.lock" "$w/spark.o" "$w/spark.lock" "$w/helper.o" "$w/helper.lock" cao_spark_provider)
combined(){ run "$n/cao-bound-schedule" --native-bound-two "$root" "$1" "${bound_args[@]}" --dynamic "$2" candidate_bias; }
combined "$w/combined" libcao_bound_demo.so
cmp "$w/app" "$w/combined"
if combined "$w/combined" libcao_bound_demo.so; then exit 1; fi
if combined "$w/not-created" ../invalid.so; then exit 1; fi
test ! -e "$w/not-created"; cmp "$w/app" "$w/combined"
m=$root/linux-x64/caolib
mkdir -p "$w/pkg/fragments"
cp stdlib/source/LICENSE "$w/pkg/"
cp "$s" "$w/pkg/fragments/app.cao"
printf 'CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n' >"$w/pkg/cao.index"
run "$m" pack "$w/pkg" "$w/pkg/cao.index" "$w/pkg/cao.package"
printf 'CAO-REGISTRY\t1\npackage\tcao-check\t1.0.0\tpkg\n' >"$w/cao.registry"
printf 'CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n' >"$w/workspace"
run "$m" deps-lock "$w" "$w/workspace" "$w/workspace.lock"
managed(){
  run "$m" deps-exe "$w" "$w/workspace" "$w/workspace.lock" "$root" "$1" "$w/bind" --provider-objects      "$w/abi" "$w/abi.lock" "$w/spark.o" "$w/spark.lock" "$w/helper.o" "$w/helper.lock" cao_spark_provider --dynamic "$2" candidate_bias
}
managed "$w/managed" libcao_bound_demo.so
cmp "$w/combined" "$w/managed"
if managed "$w/bad-managed" ../invalid.so; then exit 1; fi
test ! -e "$w/bad-managed"
sha256sum "$w/app"
echo 'ordinary locked-bound Cao app now calls stdlib then shared provider; loader failures and invalid images refused'

# Exercise the other two public arities with extra independently locked
# providers that do not add imports. The call still reaches the same DSO.
if [[ ${CAO_TEST_DYNAMIC_ARITIES:-0} == 1 ]]; then
  build 11 candidate_bias
  printf '\014\006\377\377' >"$w/initial"
  extra=()
  for arity in three four; do
    printf '.text\n.globl filler_%s\nfiller_%s: ret\n' "$arity" "$arity" | as --64 -o "$w/$arity.o"
    run "$n/cao-sha256" "$t" "$w/$arity.o" --emit-object-lock "$w/id" "$w/digest" >"$w/$arity.lock"
    extra+=("$w/$arity.o" "$w/$arity.lock")
    run "$n/cao-bound-schedule" "--native-bound-$arity" "$root" "$w/$arity-direct" \
      "${bound_args[@]:0:8}" "${extra[@]}" cao_spark_provider --dynamic libcao_bound_demo.so candidate_bias
    run "$m" deps-exe "$w" "$w/workspace" "$w/workspace.lock" "$root" "$w/$arity-managed" "$w/bind" \
      --provider-objects "$w/abi" "$w/abi.lock" "$w/spark.o" "$w/spark.lock" "$w/helper.o" "$w/helper.lock" \
      "${extra[@]}" cao_spark_provider --dynamic libcao_bound_demo.so candidate_bias
    cmp "$w/$arity-direct" "$w/$arity-managed"
    printf '\001' | env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" "$w/$arity-direct" | cmp "$w/initial" -
    echo "$arity: both public dynamic paths emitted and ran identical ELF"
  done
fi
