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
data_reloc=${CAO_TEST_DATA_RELOC:-0}
wide=${CAO_TEST_LOADED_PAYLOAD:-0}
[[ $data_reloc == 0 || $data_reloc == 1 ]]
check=verification/linux-x64-bound-writable/check.inc
storage=verification/linux-x64-bound-writable/storage.inc
if [[ $data_reloc == 1 ]]; then
  cat "$check" verification/linux-x64-bound-writable/check-data-pointers.inc > "$w/check"
  cat "$storage" verification/linux-x64-bound-writable/data-pointers.inc > "$w/storage"
  check=$w/check
  storage=$w/storage
fi
if [[ $wide == 1 ]]; then
  sed -e '/^mutable_initial:/i\    .zero 1048576' -e 's/\.skip 4096/.skip 1048576/' "$storage" >"$w/wide-storage"
  storage=$w/wide-storage
fi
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

for arity in two three four; do
  fixture=verification/$arity-object
  if [[ $arity == two ]]; then fixture+=-ro; fi
  writable_owner=constants
  if [[ $arity == two ]]; then writable_owner=spark; fi
  objects=()
  for f in spark helper constants return; do
    [[ -f $fixture/$f.S ]] || continue
    if [[ $f == helper ]]; then
      sed "/add eax,dword ptr/r $check" "$fixture/$f.S" | as --64 -o "$w/$arity-$f.o"
    elif [[ $f == "$writable_owner" ]]; then
      cat "$fixture/$f.S" "$storage" > "$w/$arity-store.S"
      as --64 "$w/$arity-store.S" -o "$w/$arity-$f.o"
      if [[ $data_reloc == 1 ]]; then
        readelf -Wr "$w/$arity-$f.o" > "$w/$arity-relocs"
        grep -q '\.rela.data' "$w/$arity-relocs"
        grep -q 'R_X86_64_PC64.*cao_test_bias' "$w/$arity-relocs"
        grep -q 'R_X86_64_PC32.*cao_ro_bias' "$w/$arity-relocs"
      fi
    else
      as --64 "$fixture/$f.S" -o "$w/$arity-$f.o"
    fi
    lock "$w/$arity-$f.o"
    objects+=("$w/$arity-$f.o" "$w/$arity-$f.o.lock")
  done
  formal() { run "$n/cao-bound-schedule" "--native-bound-$arity" "$sdk" "$1" "$s" "$bind" "$abi" "$abi_lock" "${objects[@]}" cao_spark_provider; }
  managed() { run "$m" deps-exe "$w" "$w/workspace" "$w/workspace.lock" "$sdk" "$1" "$bind" --provider-objects "$abi" "$abi_lock" "${objects[@]}" cao_spark_provider; }
  formal "$w/$arity-direct"
  managed "$w/$arity-managed"
  cmp "$w/$arity-direct" "$w/$arity-managed"
  printf '\001' | run "$w/$arity-direct" | cmp "$w/expected" -
  printf '\001' | run "$w/$arity-managed" | cmp "$w/expected" -
  python3 - "$w/$arity-direct" "$data_reloc" "$wide" <<'PYELF'
import struct,sys
from pathlib import Path
b=Path(sys.argv[1]).read_bytes()
ph=[struct.unpack_from('<II6Q',b,64+56*i) for i in range(struct.unpack_from('<H',b,56)[0])]
loads=[x for x in ph if x[0]==1]
assert [x[1] for x in loads]==[5,4,6,4]
assert all(x[2]%4096==0 and x[3]%4096==0 and x[7]==4096 for x in loads)
assert all(x[2]+x[5]<=y[2] and x[3]+x[6]<=y[3] for x,y in zip(loads,loads[1:]))
rw=loads[2]
pad=1048576 if sys.argv[3]=="1" else 0
assert rw[5] == pad+(20 if sys.argv[2] == "1" else 4) and rw[6]>(1048576 if pad else 4096)
assert b[rw[2]+pad:rw[2]+pad+4]==b'\x07\0\0\0'
if pad: print('wide bound RW:',len(b),rw[5],rw[6])
PYELF
  cp "$w/$arity-direct" "$w/$arity-existing"
  if formal "$w/$arity-existing"; then exit 1; fi
  cmp "$w/$arity-direct" "$w/$arity-existing"
  if [[ $data_reloc == 1 ]]; then
    # Freshly lock every invalid source; the linker must reject it even
    # when the lock itself refers to the correct bytes.
    for variant in overflow overlap; do
      if [[ $variant == overflow ]]; then
        sed 's/cao_ro_bias - \./cao_ro_bias - . - 0x100000000/' "$w/$arity-store.S" > "$w/invalid.S"
      else
        cat "$w/$arity-store.S" > "$w/invalid.S"
        printf '\n.reloc dispatch_pc64+4,R_X86_64_PC32,cao_ro_bias\n' >> "$w/invalid.S"
      fi
      as --64 "$w/invalid.S" -o "$w/$arity-$writable_owner.o"
      lock "$w/$arity-$writable_owner.o"
      reject "$w/$arity-$variant" formal
      reject "$w/$arity-$variant-manager" managed
    done
    as --64 "$w/$arity-store.S" -o "$w/$arity-$writable_owner.o"
    lock "$w/$arity-$writable_owner.o"
    echo "$arity: writable relative pointers identified code and read-only data; re-locked overflow and overlap refused"
  fi
  objects[3]="${objects[1]}"
  reject "$w/$arity-stale" formal
  reject "$w/$arity-stale-manager" managed
  echo "$arity: direct and caolib identical; cross-object initialized storage and BSS exercised in independent RW- segment"
done
