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
as --64 verification/dynamic-auto/bridge.S -o "$w/bridge.o"
kind=R_X86_64_PLT32
opt=()
if [[ ${CAO_TEST_DYNAMIC_NO_PLT:-0} == 1 ]]; then
  kind=R_X86_64_GOTPCRELX
  opt+=(-fno-plt)
fi
cc -c -O2 -fno-pic -fno-pie -fno-asynchronous-unwind-tables -fno-unwind-tables -fcf-protection=none   -fno-stack-protector "${opt[@]}" verification/dynamic-auto/provider.c -o "$w/helper.o"
readelf -Wr "$w/helper.o" >"$w/relocations"
grep -E "$kind[[:space:]].*first_cao" "$w/relocations"
grep -E "$kind[[:space:]].*second_cao" "$w/relocations"
if grep -aFq CAO-DYN-IMPORT- "$w/helper.o" "$w/spark.o" "$w/bridge.o"; then exit 1; fi
for f in spark helper bridge; do lock "$w/$f.o"; done
mode=three
objects=("$w/spark.o" "$w/spark.o.lock" "$w/helper.o" "$w/helper.o.lock" "$w/bridge.o" "$w/bridge.o.lock")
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
make_first(){ printf '.globl first_cao\n.type first_cao,@function\nfirst_cao: mov $%d,%%eax; ret\n.section .note.GNU-stack,"",@progbits\n' "$1" | build libcao_first.so; }
make_second(){ printf '.globl %s\n.type %s,@function\n%s: lea %d(%%rdi),%%eax; ret\n.section .note.GNU-stack,"",@progbits\n' "$2" "$2" "$2" "$1" | build libcao_second.so; }
invoke(){ printf '\001' | env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" "$1"; }
expect(){ printf "$2" >"$w/expected"; invoke "$1" | tee "$w/actual" | cmp "$w/expected" - || { od -An -tx1 "$w/actual"; return 1; }; }
make_first 4; make_second 8 second_cao
shared=(--shared "$w/libcao_first.so" --shared "$w/libcao_second.so")
formal "$w/discovered" "${shared[@]}"
managed "$w/discovered-managed" "${shared[@]}"
cmp "$w/discovered" "$w/discovered-managed"
cmp "$w/two" "$w/discovered"
reject "$w/no-export" formal --shared "$w/libcao_first.so"
reject "$w/no-second-file" managed --shared "$w/libcao_first.so" --shared "$w/not-there.so"
head -c 70 "$w/libcao_second.so" >"$w/truncated.so"
reject "$w/truncated-dso" formal --shared "$w/libcao_first.so" --shared "$w/truncated.so"
printf '.globl first_cao\n.type first_cao,@function\nfirst_cao: ret\n.section .note.GNU-stack,"",@progbits\n' | build libcao_ambiguous.so
reject "$w/ambiguous-export" formal --shared "$w/libcao_first.so" --shared "$w/libcao_ambiguous.so"
printf 'VERSION_1 { global: second_cao; local: *; };\n' >"$w/version.map"
printf '.globl second_impl\n.type second_impl,@function\nsecond_impl: ret\n.symver second_impl,second_cao@VERSION_1\n.section .note.GNU-stack,"",@progbits\n' |
  cc -nostdlib -shared -fPIC -Wl,-soname,libcao_version.so,--version-script,"$w/version.map" -x assembler -o "$w/version.so" -
reject "$w/versioned-export" formal --shared "$w/libcao_first.so" --shared "$w/version.so"
printf '.data\n.globl second_cao\n.type second_cao,@object\nsecond_cao: .long 1\n.section .note.GNU-stack,"",@progbits\n' | build libcao_data.so
reject "$w/non-function" formal --shared "$w/libcao_first.so" --shared "$w/libcao_data.so"
expect "$w/discovered" '\217\006\377\377'
expect "$w/two" '\217\006\377\377'
make_first 5
expect "$w/two" '\216\006\377\377'
make_second 9 second_cao
expect "$w/two" '\215\006\377\377'
expect "$w/discovered" '\215\006\377\377'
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
printf '.globl first_cao,second_cao\n.type first_cao,@function\n.type second_cao,@function\nfirst_cao: mov $4,%%eax; ret\nsecond_cao: lea 8(%%rdi),%%eax; ret\n.section .note.GNU-stack,"",@progbits\n' | build libcao_both.so
expect "$w/shared" '\217\006\377\377'
managed "$w/discovered-one" --shared "$w/libcao_both.so"
cmp "$w/shared" "$w/discovered-one"

# These must fail before publishing a final application.
reject "$w/missing-declaration" formal --dynamic libcao_first.so first_cao
reject "$w/duplicate-name" formal --dynamic libcao_first.so first_cao --dynamic libcao_second.so first_cao
reject "$w/malformed" managed --dynamic libcao_first.so first_cao --dynamic ../libcao_second.so second_cao
reject "$w/not-declared" formal --dynamic libcao_first.so first_cao --dynamic libcao_second.so not_the_symbol
cat >"$w/import-address.c" <<'SRC'
extern int first_cao(int);
extern int (*volatile callee)(int);
int (*volatile callee)(int) = first_cao;
int cao_external_bias(int argument) { return callee(argument); }
SRC
cc -c -O2 -fno-pic -fno-pie -fno-asynchronous-unwind-tables -fno-unwind-tables     "$w/import-address.c" -o "$w/bad-helper.o"
lock "$w/bad-helper.o"
old=("${objects[@]}")
objects[2]="$w/bad-helper.o"; objects[3]="$w/bad-helper.o.lock"
reject "$w/import-data" managed "${pair[@]}"
objects=("${old[@]}")
if formal "$w/two" "${pair[@]}"; then exit 1; fi
cmp "$w/two" "$w/two-managed"
echo 'two imports: distinct libraries 8f -> 8e -> 8d; same-library dedup 8f; writable provider and direct/managed match'

make_first 4; make_second 8 second_cao
for mode in four; do
  printf '.text\n.globl filler_%s\nfiller_%s: ret\n' "$mode" "$mode" | as --64 -o "$w/$mode.o"
  lock "$w/$mode.o"
  objects+=("$w/$mode.o" "$w/$mode.o.lock")
  formal "$w/$mode-direct" "${pair[@]}"
  managed "$w/$mode-managed" "${pair[@]}"
  formal "$w/$mode-auto-direct" "${shared[@]}"
  managed "$w/$mode-auto-managed" "${shared[@]}"
  cmp "$w/$mode-direct" "$w/$mode-auto-direct"
  cmp "$w/$mode-direct" "$w/$mode-auto-managed"
  cmp "$w/$mode-direct" "$w/$mode-managed"
  expect "$w/$mode-direct" '\217\006\377\377'
  echo "$mode: dual imports ran with identical output via SDK and caolib"
done
