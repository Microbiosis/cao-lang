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

for arity in two three four; do
  fixture=verification/$arity-object
  if [[ $arity == two ]]; then fixture+=-ro; fi
  objects=()
  for f in spark helper constants return; do
    [[ -f $fixture/$f.S ]] || continue
    src=$fixture/$f.S
    if [[ $f == helper ]]; then src=verification/ro-relocations/helper.S; fi
    as --64 "$src" -o "$w/$arity-$f.o"
    lock "$w/$arity-$f.o"
    objects+=("$w/$arity-$f.o" "$w/$arity-$f.o.lock")
  done
  raw() { run "$n/cao-two-object" "--locked-rel-$arity" "$sdk" "$s" "$bind" "$abi" "$abi_lock" "${objects[@]}" cao_spark_provider; }
  formal() { run "$n/cao-bound-schedule" "--native-bound-$arity" "$sdk" "$1" "$s" "$bind" "$abi" "$abi_lock" "${objects[@]}" cao_spark_provider; }
  managed() { run "$m" deps-exe "$w" "$w/workspace" "$w/workspace.lock" "$sdk" "$1" "$bind" --provider-objects "$abi" "$abi_lock" "${objects[@]}" cao_spark_provider; }

  # Independent assembler fixture must have both PC widths in .rela.rodata.
  readelf -Wr "$w/$arity-helper.o" | grep -A3 "'.rela.rodata'" >"$w/relocs"
  grep -qw R_X86_64_PC32 "$w/relocs"
  grep -qw R_X86_64_PC64 "$w/relocs"
  raw >"$w/$arity-merged.o"
  formal "$w/$arity-direct"
  managed "$w/$arity-managed"
  cmp "$w/$arity-direct" "$w/$arity-managed"
  printf '\001' | run "$w/$arity-direct" | cmp "$w/expected" -
  printf '\001' | run "$w/$arity-managed" | cmp "$w/expected" -

  python3 verification/ro-relocations/rejections.py "$w/$arity-helper.o" "$w"
  base=("${objects[@]}")
  for bad in outside overlap branch bad-link wrong-place duplicate missing pc64-range; do
    lock "$w/$bad.o"
    objects[2]="$w/$bad.o"
    objects[3]="$w/$bad.o.lock"
    reject "$w/$arity-refuse-$bad" formal
    reject "$w/$arity-refuse-mgr-$bad" managed
  done
  objects=("${base[@]}")
  objects[2]="$w/outside.o"
  reject "$w/$arity-refuse-stale" formal
  reject "$w/$arity-refuse-stale-mgr" managed
  objects=("${base[@]}")
  echo "$arity: PC32 data + PC64 dispatch in .rodata ran via direct and managed paths; 9 refusals per path"
done

# Also run the same two table entries from an R-- page in the
# freestanding ELF path, where code-to-data distances are different.
cat >"$w/entry.S" <<'ASM'
.text
.p2align 4
.globl cao_spark_provider
.type cao_spark_provider,@function
cao_spark_provider:
    mov $1,%eax
    call cao_test_bias
    mov %eax,%edi
    mov $60,%eax
    syscall
.globl cao_bias_core
cao_bias_core:
    lea 2(%rax,%rax,2),%eax
    ret
ASM
as --64 "$w/entry.S" -o "$w/entry.o"
lock "$w/entry.o"
objects[0]="$w/entry.o"
objects[1]="$w/entry.o.lock"
run "$n/cao-two-object" --locked-exec-four "$sdk" "$s" "$bind" "$abi" "$abi_lock" "${objects[@]}" cao_spark_provider >"$w/segmented"
chmod +x "$w/segmented"
status=0
run "$w/segmented" || status=$?
test "$status" -eq 14
python3 - "$w/segmented" <<'PY'
from pathlib import Path
import struct, sys
p = Path(sys.argv[1]).read_bytes()
assert struct.unpack_from('<HHH', p, 52) == (64, 56, 3)
loads = [struct.unpack_from('<II6Q', p, 64 + 56*i) for i in range(3)]
rx, ro = [entry for entry in loads if entry[0] == 1]
assert (rx[1], ro[1]) == (5, 4)
assert ro[2] % 4096 == 0 and rx[2] + rx[5] <= ro[2]
assert ro[2] + ro[5] == len(p)
PY
echo 'four freestanding: table relocates correctly after page alignment, R-- segment verified, exit 14'
