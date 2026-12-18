#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
compiler=${1:-"$root/bootstrap/linux-x64/cao"}
w=$(mktemp -d)
trap 'rm -rf -- "$w"' EXIT
run() { env -i PATH=/nonexistent "$@"; }
expect() {
  local expected=$1 status=0
  shift
  env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" "$@" || status=$?
  test "$status" = "$expected"
}
build_lib() {
  local soname=$1 sym=$2 value=$3
  printf '.globl %s\n.type %s,@function\n%s:\n mov $%s,%%eax\n ret\n.section .note.GNU-stack,"",@progbits\n' \
    "$sym" "$sym" "$sym" "$value" > "$w/lib.S"
  cc -shared -nostdlib -fPIC -Wl,-soname,"$soname" "$w/lib.S" -o "$w/$soname"
}
run "$compiler" linux-x64 "$root/source/runtime/linux-x64-dynamic-fixture.cao" "$w/emit"
run "$w/emit" > "$w/writer"
chmod +x "$w/writer"
cmp "$root/native-toolchain/dynamic/linux-x64/cao-dyn-call" "$w/writer"
for pair in 'libcao_fixture.so cao_fixture_value' 'libcao_other.so.7 another_value'; do
  read -r lib symbol <<< "$pair"
  run "$w/writer" "$lib" "$symbol" > "$w/app"
  run "$w/writer" "$lib" "$symbol" > "$w/replay"
  cmp "$w/app" "$w/replay"
  chmod +x "$w/app"
  readelf -lW "$w/app" > "$w/program"
  readelf -dW "$w/app" > "$w/dynamic"
  grep -q 'INTERP ' "$w/program"
  grep -q 'DYNAMIC ' "$w/program"
  grep -Fq "[$lib]" "$w/dynamic"
  if grep -Eq 'RWE|RUNPATH|RPATH' "$w/program" "$w/dynamic"; then exit 1; fi
  build_lib "$lib" "$symbol" 42
  expect 42 "$w/app"
  build_lib "$lib" "$symbol" 73
  expect 73 "$w/app"
  build_lib "$lib" unrelated_symbol 73
  expect 127 "$w/app" 2>"$w/wrong"
  grep -q "undefined symbol: $symbol" "$w/wrong"
  rm "$w/$lib"
  expect 127 "$w/app" 2>"$w/missing"
  grep -Fq "$lib: cannot open shared object file" "$w/missing"
done
for bad in '../path.so' 'a/b.so' '.local.so' '-local.so' '' 'bad!name' "$(printf '%064d' 0)"; do
  if run "$w/writer" "$bad" valid > "$w/bad"; then exit 1; fi
  test ! -s "$w/bad"
  if run "$w/writer" valid.so "$bad" > "$w/bad"; then exit 1; fi
  test ! -s "$w/bad"
done
if run "$w/writer" > "$w/bad"; then exit 1; fi
test ! -s "$w/bad"
echo 'two explicit SONAME/import pairs, repeated deterministic output, each app exits 42/73 as its library changes; missing dependencies and malformed inputs rejected'
