#!/bin/bash
# SPDX-License-Identifier: MIT
# GNU as only constructs independently locked ELF fixtures.
set -euo pipefail
cd -- "$(dirname -- "$0")/../.."
r=$PWD
w=$(mktemp -d)
trap 'rm -rf -- "$w"' EXIT
sdk=$w/sdk
mkdir -p "$sdk/stdlib"
cp -a "$r/native-toolchain" "$sdk/"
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
printf '\014\006\377\377' >"$w/expected"
reject() { local path=$1; shift; if "$@" "$path"; then exit 1; fi; test ! -e "$path"; }

for arity in two three; do
  fixture=verification/$arity-object
  if [[ $arity == two ]]; then fixture+=-ro; fi
  build_members() {
    local pad=$1 f
    objects=()
    for f in spark helper constants; do
      [[ -f $fixture/$f.S ]] || continue
      {
        sed -e '/^cao_spark_provider:/i\    .space 8192, 0x90' \
            -e "/^cao_ro_bias:/i\\    .space $((pad & ~15)), 0" "$fixture/$f.S"
        if grep -q '^cao_ro_bias:' "$fixture/$f.S"; then
          printf '\n.space %d, 0\n' "$((pad & 15))"
        fi
      } | as --64 -o "$w/$f.o"
      lock "$w/$f.o"
      objects+=("$w/$f.o" "$w/$f.o.lock")
    done
  }
  raw() { run "$n/cao-two-object" "--locked-rel-$arity" "$sdk" "$s" "$bind" "$abi" "$abi_lock" "${objects[@]}" cao_spark_provider; }
  formal() { run "$n/cao-bound-schedule" "--native-bound-$arity" "$sdk" "$1" "$s" "$bind" "$abi" "$abi_lock" "${objects[@]}" cao_spark_provider; }
  managed() { run "$m" deps-exe "$w" "$w/workspace" "$w/workspace.lock" "$sdk" "$1" "$bind" --provider-objects "$abi" "$abi_lock" "${objects[@]}" cao_spark_provider; }
  raw_size() {
    python3 - "$1" <<'PY'
import struct,sys
from pathlib import Path
p=Path(sys.argv[1]).read_bytes()
assert struct.unpack_from('<HH',p,16) == (1,62)
h=struct.unpack_from('<Q',p,40)[0]
text_off,text_size=struct.unpack_from('<QQ',p,h+64+24)
symbols_off=struct.unpack_from('<Q',p,h+128+24)[0]
assert text_off+text_size==len(p)
assert struct.unpack_from('<Q',p,symbols_off+32)[0]==8192
print(text_size)
PY
  }
  build_members 0
  raw >"$w/base.o"
  pad=$((16384-$(raw_size "$w/base.o")))
  test "$pad" -gt 7000
  build_members "$pad"
  raw >"$w/16384.o"
  test "$(raw_size "$w/16384.o")" -eq 16384
  formal "$w/$arity-direct"
  managed "$w/$arity-managed"
  cmp "$w/$arity-direct" "$w/$arity-managed"
  printf '\001' | run "$w/$arity-direct" | cmp "$w/expected" -
  printf '\001' | run "$w/$arity-managed" | cmp "$w/expected" -
  cp "$w/helper.o.lock" "$w/good.lock"
  cp "$w/spark.o.lock" "$w/helper.o.lock"
  reject "$w/$arity-stale-direct" formal
  reject "$w/$arity-stale-manager" managed
  mv "$w/good.lock" "$w/helper.o.lock"
  build_members "$((pad+1))"
  formal "$w/$arity-over-direct"
  managed "$w/$arity-over-manager"
  cmp "$w/$arity-over-direct" "$w/$arity-over-manager"
  printf '\001' | run "$w/$arity-over-direct" | cmp "$w/expected" -
  build_members "$((pad+262144-16384))"
  raw >"$w/262144.o"
  test "$(raw_size "$w/262144.o")" -eq 262144
  formal "$w/$arity-wide-direct"
  managed "$w/$arity-wide-manager"
  cmp "$w/$arity-wide-direct" "$w/$arity-wide-manager"
  printf '\001' | run "$w/$arity-wide-direct" | cmp "$w/expected" -
  sha256sum "$w/$arity-direct" "$w/$arity-wide-direct"
  echo "$arity: 16384, 16385 and 262144 bytes ran via both paths with no text tools; mismatched lock rejected"
done
