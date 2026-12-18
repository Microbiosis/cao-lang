#!/bin/bash
# SPDX-License-Identifier: MIT
# GNU as only constructs independently locked ELF fixtures.
set -euo pipefail
cd -- "$(dirname -- "$0")/../.."
r=$PWD
compiler=${1:-"$r/bootstrap/linux-x64/cao"}
w=$(mktemp -d)
trap 'rm -rf -- "$w"' EXIT
sdk=$w/sdk
mkdir -p "$sdk/stdlib"
cp -a "$r/native-toolchain" "$sdk/"
run_cao() { env -i PATH=/nonexistent "$@"; }
run_cao "$compiler" linux-x64 "$r/source/runtime/linux-x64-dynamic-bound.cao" "$w/emit"
run_cao "$w/emit" > "$w/rebuilt"
cmp "$w/rebuilt" "$sdk/native-toolchain/dynamic/linux-x64/cao-dyn-bound"
cp -a "$r/stdlib/native" "$sdk/stdlib/"
rm "$sdk/native-toolchain/linux-x64/"{provider-hex,elf-object-pack}
n=$sdk/native-toolchain/experimental/linux-x64
t=$sdk/native-toolchain/linux-x64
m=$r/linux-x64/caolib
s=$r/examples/native/static-provider.cao
run() { env -i PATH=/nonexistent "$@"; }
abi=$w/abi
bind=$w/bind
abi_lock=$w/abi.lock
cp examples/native/static-provider.caobind "$bind"
cp examples/native/provider/spark.tsv "$abi"
run "$n/cao-sha256" "$t" "$abi" >"$w/digest"
run "$n/cao-abi-envelope" "$t" "$abi" "$w/id" >"$w/carrier"
run "$n/cao-sha256" "$t" "$abi" --emit-lock "$w/id" >"$abi_lock"
lock() { run "$n/cao-sha256" "$t" "$1" --emit-object-lock "$w/id" "$w/digest" >"$1.lock"; }
mkdir -p "$w/pkg/fragments"
cp stdlib/source/LICENSE "$w/pkg/"
cp "$s" "$w/pkg/fragments/app.cao"
printf 'CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n' >"$w/pkg/cao.index"
run "$m" pack "$w/pkg" "$w/pkg/cao.index" "$w/pkg/cao.package"
printf 'CAO-REGISTRY\t1\npackage\tcao-check\t1.0.0\tpkg\n' >"$w/cao.registry"
printf 'CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n' >"$w/workspace"
run "$m" deps-lock "$w" "$w/workspace" "$w/workspace.lock"
printf '\217\006\377\377' >"$w/expected"
reject() { local path=$1 action=$2; shift 2; if "$action" "$path" "$@"; then exit 1; fi; test ! -e "$path"; }

cat verification/two-object-ro/spark.S verification/linux-x64-bound-writable/storage.inc | as --64 -o "$w/spark.o"
as --64 verification/dynamic-two/helper.S -o "$w/helper.o"
for f in spark helper; do lock "$w/$f.o"; done
mode=two
objects=("$w/spark.o" "$w/spark.o.lock" "$w/helper.o" "$w/helper.o.lock")
formal(){
  local outfile=$1; shift
  run "$n/cao-bound-schedule" "--native-bound-$mode" "$sdk" "$outfile" "$s" "$bind" "$abi" "$abi_lock" "${objects[@]}" cao_spark_provider "$@"
}
managed(){
  local outfile=$1; shift
  run "$m" deps-exe "$w" "$w/workspace" "$w/workspace.lock" "$sdk" "$outfile" "$bind" --provider-objects "$abi" "$abi_lock" "${objects[@]}" cao_spark_provider "$@"
}
pair=(--dynamic libcao_first.so first_cao --dynamic libcao_second.so second_cao)
formal "$w/two" "${pair[@]}"
managed "$w/two-managed" "${pair[@]}"
cmp "$w/two" "$w/two-managed"
readelf -dW "$w/two" >"$w/dynamic"
grep -Fq '[libcao_first.so]' "$w/dynamic"
grep -Fq '[libcao_second.so]' "$w/dynamic"
test "$(grep -c NEEDED "$w/dynamic")" = 2
readelf -lW "$w/two" >"$w/ph"
test "$(grep -c ' LOAD .* RW ' "$w/ph")" = 2
build(){
  local soname=$1
  cc -nostdlib -shared -fPIC -Wl,-soname,"$soname" -x assembler -o "$w/$soname" -
}
make_first(){ printf '.globl first_cao\nfirst_cao: mov $%d,%%eax; ret\n.section .note.GNU-stack,"",@progbits\n' "$1" | build libcao_first.so; }
make_second(){ printf '.globl %s\n%s: add $%d,%%eax; ret\n.section .note.GNU-stack,"",@progbits\n' "$2" "$2" "$1" | build libcao_second.so; }
invoke(){ printf '\001' | env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" "$1"; }
expect(){ printf "$2" >"$w/expected"; invoke "$1" | tee "$w/actual" | cmp "$w/expected" - || { od -An -tx1 "$w/actual"; return 1; }; }
make_first 4; make_second 8 second_cao
expect "$w/two" '\217\006\377\377'
make_first 5
expect "$w/two" '\216\006\377\377'
make_second 9 second_cao
expect "$w/two" '\215\006\377\377'
cmp "$w/two" "$w/two-managed"
make_second 9 incorrect
if invoke "$w/two" >"$w/failed" 2>"$w/error"; then exit 1; fi
test ! -s "$w/failed"; grep -q 'undefined symbol: second_cao' "$w/error"
rm "$w/libcao_second.so"
if invoke "$w/two" >"$w/failed" 2>"$w/error"; then exit 1; fi
test ! -s "$w/failed"; grep -Fq 'libcao_second.so: cannot open shared object file' "$w/error"

# Two functions in the same library share a single DT_NEEDED.
pair_same=(--dynamic libcao_both.so first_cao --dynamic libcao_both.so second_cao)
formal "$w/shared" "${pair_same[@]}"
readelf -dW "$w/shared" >"$w/dynamic"
test "$(grep -c NEEDED "$w/dynamic")" = 1
printf '.globl first_cao,second_cao\nfirst_cao: mov $4,%%eax; ret\nsecond_cao: add $8,%%eax; ret\n.section .note.GNU-stack,"",@progbits\n' | build libcao_both.so
expect "$w/shared" '\217\006\377\377'

# These must fail before publishing a final application.
reject "$w/missing-declaration" formal --dynamic libcao_first.so first_cao
reject "$w/duplicate-name" formal --dynamic libcao_first.so first_cao --dynamic libcao_second.so first_cao
reject "$w/malformed" managed --dynamic libcao_first.so first_cao --dynamic ../libcao_second.so second_cao
cp "$w/helper.o" "$w/helper-good.o"
for variant in missing duplicate; do
  if [[ $variant == missing ]]; then marker='CAO-NOT-IMPORT-2'; else marker='CAO-DYN-IMPORT-1'; fi
  sed "s/CAO-DYN-IMPORT-2/$marker/" verification/dynamic-two/helper.S | as --64 -o "$w/helper.o"
  lock "$w/helper.o"
  reject "$w/$variant-marker" formal "${pair[@]}"
done
mv "$w/helper-good.o" "$w/helper.o"; lock "$w/helper.o"
if formal "$w/two" "${pair[@]}"; then exit 1; fi
cmp "$w/two" "$w/two-managed"
echo 'two imports: distinct libraries 8f -> 8e -> 8d; same-library dedup 8f; writable provider and direct/managed match'

make_first 4; make_second 8 second_cao
for mode in three four; do
  printf '.text\n.globl filler_%s\nfiller_%s: ret\n' "$mode" "$mode" | as --64 -o "$w/$mode.o"
  lock "$w/$mode.o"
  objects+=("$w/$mode.o" "$w/$mode.o.lock")
  formal "$w/$mode-direct" "${pair[@]}"
  managed "$w/$mode-managed" "${pair[@]}"
  cmp "$w/$mode-direct" "$w/$mode-managed"
  expect "$w/$mode-direct" '\217\006\377\377'
  echo "$mode: dual imports ran with identical output via SDK and caolib"
done
