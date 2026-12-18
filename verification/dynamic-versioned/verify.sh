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
reject() { local path=$1 action=$2; shift 2; if "$action" "$path" "$@"; then exit 1; fi; test ! -e "$path"; }

cat verification/two-object-ro/spark.S verification/linux-x64-bound-writable/storage.inc | as --64 -o "$w/spark.o"
as --64 verification/dynamic-auto/bridge.S -o "$w/bridge.o"
wide=()
expected_records=4
if [[ ${CAO_TEST_WIDE:-0} == 1 ]]; then wide=(-DWIDE); expected_records=8; fi
compile_provider(){
  local output=$1; shift
  cc -c -O2 -fPIC -fno-asynchronous-unwind-tables -fno-unwind-tables -fcf-protection=none \
    -fno-stack-protector "${wide[@]}" "$@" verification/dynamic-versioned/provider.c -o "$output"
}
compile_provider "$w/helper.o"
readelf -Wr "$w/helper.o" >"$w/relocations"
grep -E 'PLT32.*first_cao' "$w/relocations"
grep -E 'PLT32.*second_cao' "$w/relocations"
grep -E 'PLT32.*cao_choice@CAO_1' "$w/relocations"
grep -E 'REX_GOTPCRELX.*external_value' "$w/relocations"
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
strip_sections(){
  if [[ ${CAO_TEST_SECTIONLESS:-0} == 1 ]]; then
    python3 verification/dynamic-versioned/strip-sections.py "$1"
    readelf -hW "$1" | grep -E 'Number of section headers:[[:space:]]+0$'
  fi
}
build_a(){
  cat >"$w/a.c" <<SRC
int first_cao(int x) { (void)x; return 1; }
int second_cao(int x) { return x+2; }
volatile int external_value = $1;
int fourth_cao(int x) { return x; }
int fifth_cao(int x) { return x; }
int sixth_cao(int x) { return x; }
int seventh_cao(int x) { return x; }
int eighth_cao(int x) { return x; }
SRC
  cc -shared -nostdlib -fPIC -Wl,-soname,libcao_a.so,--hash-style=sysv "$w/a.c" -o "$w/libcao_a.so"
  strip_sections "$w/libcao_a.so"
}
cat >"$w/b.c" <<'SRC'
int old_impl(int x) { return x+3; }
int default_impl(int x) { return x+100; }
__asm__(".symver old_impl,cao_choice@CAO_1");
__asm__(".symver default_impl,cao_choice@@CAO_2");
SRC
printf 'CAO_1 { global: cao_choice; };\nCAO_2 { global: cao_choice; local: *; } CAO_1;\n' > "$w/ver.map"
cc -shared -nostdlib -fPIC -Wl,-soname,libcao_b.so,--hash-style=gnu,--version-script,"$w/ver.map" "$w/b.c" -o "$w/libcao_b.so"
strip_sections "$w/libcao_b.so"
build_a 6
pair=(--shared "$w/libcao_a.so" --shared "$w/libcao_b.so")
formal "$w/direct" "${pair[@]}"
managed "$w/managed" "${pair[@]}"
cmp "$w/direct" "$w/managed"
readelf -dW "$w/direct" >"$w/dynamic"
grep -E 'VERNEED|VERSYM' "$w/dynamic"
test "$(readelf -rWD "$w/direct" | grep -c GLOB_DAT)" = "$expected_records"
invoke(){ printf '\001' | env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" "$1"; }
expect(){ printf "$2" >"$w/expected"; invoke "$1" | tee "$w/actual" | cmp "$w/expected" - || { od -An -tx1 "$w/actual"; return 1; }; }
expect "$w/direct" '\217\006\377\377'
expect "$w/managed" '\217\006\377\377'
build_a 7
expect "$w/direct" '\216\006\377\377'
if [[ ${CAO_TEST_WIDE:-0} == 1 ]]; then
  compile_provider "$w/too-many.o" -DTOO_WIDE
  lock "$w/too-many.o"
  keep=( "${objects[@]}" )
  objects[2]=$w/too-many.o; objects[3]=$w/too-many.o.lock
  reject "$w/ninth-import" formal "${pair[@]}"
  objects=( "${keep[@]}" )
fi
if [[ ${CAO_TEST_SECTIONLESS:-0} == 1 ]]; then
  cp "$w/libcao_a.so" "$w/bad-phdr.so"
  python3 - "$w/bad-phdr.so" <<'PYBAD'
from pathlib import Path
import struct
import sys
p = Path(sys.argv[1])
b = bytearray(p.read_bytes())
ph = struct.unpack_from('<Q', b, 32)[0]
num = struct.unpack_from('<H', b, 56)[0]
for i in range(num):
    at = ph + i * 56
    if struct.unpack_from('<I', b, at)[0] == 2:
        dyn, = struct.unpack_from('<Q', b, at + 8)
        while struct.unpack_from('<q', b, dyn)[0] not in (0, 5):
            dyn += 16
        if struct.unpack_from('<q', b, dyn)[0] != 5:
            raise ValueError('no DT_STRTAB')
        struct.pack_into('<Q', b, dyn + 8, 0x100000000)
        break
else:
    raise ValueError('no PT_DYNAMIC')
p.write_bytes(b)
PYBAD
  reject "$w/unmapped-dynamic-pointer" formal --shared "$w/bad-phdr.so" --shared "$w/libcao_b.so"
fi
# Wrong version is rejected both for a fresh link and by the system loader.
cat > "$w/wrong.c" <<'SRC'
int default_impl(int x) { return x+100; }
__asm__(".symver default_impl,cao_choice@@CAO_2");
SRC
printf 'CAO_2 { global: cao_choice; local: *; };\n' > "$w/wrong.map"
cc -shared -nostdlib -fPIC -Wl,-soname,libcao_b.so,--hash-style=gnu,--version-script,"$w/wrong.map" "$w/wrong.c" -o "$w/libcao_b.so"
strip_sections "$w/libcao_b.so"
reject "$w/version-missing" formal "${pair[@]}"
if invoke "$w/direct" >"$w/failed" 2>"$w/error"; then exit 1; fi
test ! -s "$w/failed"; grep -F CAO_1 "$w/error"
printf '%s imports: direct read/write exported data, function calls, and non-default symbol version in the same app.\n' "$expected_records"
