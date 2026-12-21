#!/bin/bash
set -eu
cd "${1:-.}"
r=$PWD
w=$(mktemp -d)
trap 'rm -rf -- "$w"' EXIT
n=$r/native-toolchain/experimental/linux-x64
t=$r/native-toolchain/linux-x64
m=$r/linux-x64/caolib
s=$r/examples/native/static-provider.cao
pic=${CAO_TEST_STATIC_PIC:-0}
indirect=${CAO_TEST_NO_PLT:-}
large=${CAO_TEST_LARGE_PROVIDER:-0}
extra=()
cfi=${CAO_TEST_CFI:-0}
if [[ $cfi == 1 ]]; then pic=1; fi
if [[ -n $indirect ]]; then
  pic=1
  extra+=(-fno-plt)
  case "$indirect" in
    call) extra+=(-fno-optimize-sibling-calls);;
    jmp) ;;
    *) exit 2;;
  esac
fi
run() { env -i PATH=/nonexistent "$@"; }
large_constants() {
  local padding=$1 source=$2
  sed "/^cao_ro_bias:/i\\    .space $((padding & ~15)), 0" "$source"
  printf '\n.space %d, 0\n' "$((padding & 15))"
}
sed 's/cao-spark 1\.0\.0/cao-spark 1.0.12/' examples/native/static-provider.caobind >"$w/bind"
sed 's/1\.0\.0/1.0.12/g' examples/native/provider/spark.tsv >"$w/abi"
run "$n/cao-sha256" "$t" "$w/abi" >"$w/digest"
run "$n/cao-abi-envelope" "$t" "$w/abi" "$w/id" >"$w/carrier"
run "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$w/id" >"$w/abi.lock"
lock() { run "$n/cao-sha256" "$t" "$1" --emit-object-lock "$w/id" "$w/digest" >"$1.lock"; }
for f in spark helper constants return; do
  src_for_obj="verification/four-object/$f.S"
  if [[ ${CAO_TEST_PCNARROW:-0} == 1 && $f == helper ]]; then
    src_for_obj="verification/four-object/helper-pcnarrow.S"
  elif [[ ${CAO_TEST_PC64:-0} == 1 && $f == helper ]]; then
    src_for_obj="verification/four-object/helper-pc64.S"
  fi
  if [[ $pic == 1 && $f == helper ]]; then
    if [[ $cfi == 1 ]]; then
      cc -c -O2 -fPIC -fasynchronous-unwind-tables -fcf-protection=none \
        verification/four-object/helper-cfi.c -o "$w/$f.o"
      readelf -SW "$w/$f.o" > "$w/cfi-sections"
      grep -wq '\.rodata' "$w/cfi-sections"
      grep -wq '\.rela.eh_frame' "$w/cfi-sections"
    else
      cc -c -O2 -fPIC "${extra[@]}" -fno-stack-protector -fno-asynchronous-unwind-tables \
        -fno-unwind-tables -fcf-protection=none verification/four-object/helper-pic.c -o "$w/$f.o"
    fi
    readelf -Wr "$w/$f.o" >"$w/pic-relocs"
    grep -q R_X86_64_REX_GOTPCRELX "$w/pic-relocs"
    if [[ -n $indirect ]]; then
      grep -wq R_X86_64_GOTPCRELX "$w/pic-relocs"
    fi
  elif [[ $pic == 1 && $f == spark ]]; then
    sed '/call cao_test_bias/i\    mov edi,eax' "$src_for_obj" >"$w/$f.S"
    as --64 "$w/$f.S" -o "$w/$f.o"
  elif [[ $pic == 1 && $f == constants ]]; then
    sed '/cao_post_bias:/a\    mov eax,edi' "$src_for_obj" >"$w/$f.S"
    as --64 "$w/$f.S" -o "$w/$f.o"
  elif [[ $large != 0 && $f == spark ]]; then
    sed '/^cao_spark_provider:/i\    .space 320, 0x90' "$src_for_obj" | as --64 -o "$w/$f.o"
  elif [[ $large != 0 && $f == constants ]]; then
    large_constants "$large" "$src_for_obj" | as --64 -o "$w/$f.o"
  else
    as --64 "$src_for_obj" -o "$w/$f.o"
  fi
  lock "$w/$f.o"
done
if [[ $large != 0 ]]; then
  run "$n/cao-two-object" --locked-rel-four "$r" "$s" "$w/bind" "$w/abi" "$w/abi.lock" \
    "$w/spark.o" "$w/spark.o.lock" "$w/helper.o" "$w/helper.o.lock" \
    "$w/constants.o" "$w/constants.o.lock" "$w/return.o" "$w/return.o.lock" cao_spark_provider >"$w/merged.o"
  python3 - "$w/merged.o" "$large" <<'PYMETA'
from pathlib import Path
import struct,sys
p=Path(sys.argv[1]).read_bytes()
assert struct.unpack_from('<Q', p, 64+64+32)[0] == 516+int(sys.argv[2])
assert struct.unpack_from('<Q', p, 64+128+24)[0] > 0
assert struct.unpack_from('<Q', p, struct.unpack_from('<Q', p, 64+128+24)[0]+24+8)[0]==320
PYMETA
  mkdir "$w/without-text"
  cp -a "$r/native-toolchain" "$w/without-text/"
  mkdir "$w/without-text/stdlib"
  cp -a "$r/stdlib/native" "$w/without-text/stdlib/"
  rm "$w/without-text/native-toolchain/linux-x64/"{provider-hex,elf-object-pack}
  r=$w/without-text
fi
inputs=("$w/bind" "$w/abi" "$w/abi.lock" "$w/spark.o" "$w/spark.o.lock" "$w/helper.o" "$w/helper.o.lock" "$w/constants.o" "$w/constants.o.lock")
formal() { run "$n/cao-bound-schedule" --native-bound-four "$r" "$1" "$s" "${inputs[@]}" "${2:-$w/return.o}" "${3:-$w/return.o.lock}" cao_spark_provider; }
formal "$w/direct"
printf '\014\006\377\377' >"$w/expected"
printf '\001' | run "$w/direct" | cmp "$w/expected" -
mkdir -p "$w/pkg/fragments"
cp stdlib/source/LICENSE "$w/pkg/"
cp "$s" "$w/pkg/fragments/app.cao"
printf 'CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n' >"$w/pkg/cao.index"
run "$m" pack "$w/pkg" "$w/pkg/cao.index" "$w/pkg/cao.package"
printf 'CAO-REGISTRY\t1\npackage\tcao-check\t1.0.0\tpkg\n' >"$w/cao.registry"
printf 'CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n' >"$w/workspace"
run "$m" deps-lock "$w" "$w/workspace" "$w/workspace.lock"
manager() { run "$m" deps-exe "$w" "$w/workspace" "$w/workspace.lock" "$r" "$1" "${inputs[0]}" --provider-objects "${inputs[@]:1}" "$w/return.o" "${2:-$w/return.o.lock}" cao_spark_provider; }
manager "$w/managed"
cmp "$w/direct" "$w/managed"
printf '\001' | run "$w/managed" | cmp "$w/expected" -
reject() { local dst=$2; if "$@"; then echo "unexpected success: $dst"; exit 1; fi; test ! -e "$dst"; }
reject formal "$w/wrong-lock" "$w/return.o" "$w/helper.o.lock"
reject manager "$w/wrong-lock-mgr" "$w/helper.o.lock"
reject formal "$w/duplicate" "$w/spark.o" "$w/spark.o.lock"
sed 's/cao_return_core/cao_absent_core/g' verification/four-object/return.S >"$w/missing.S"
as --64 "$w/missing.S" -o "$w/missing.o"
lock "$w/missing.o"
reject formal "$w/missing" "$w/missing.o" "$w/missing.o.lock"
cp "$w/direct" "$w/existing"
if manager "$w/existing"; then exit 1; fi
cmp "$w/existing" "$w/direct"
sha256sum "$w/direct"
if [[ $large != 0 ]]; then
  large_constants 15869 verification/four-object/constants.S | as --64 -o "$w/over.o"
  lock "$w/over.o"
  cp "$w/over.o" "$w/constants.o"
  cp "$w/over.o.lock" "$w/constants.o.lock"
  reject formal "$w/over-limit"
  reject manager "$w/over-limit-mgr"
  echo "Native app + standard library + four-object provider: $((516+large)) bytes; unchanged direct/managed output and no text tools."
fi

if [[ ${CAO_TEST_PC64:-0} == 1 ]]; then
  # Build rejection fixtures from valid, independently re-locked ELF objects.
  pc64="verification/four-object/helper-pc64.S"
  sed 's/cao_ro_bias - \. + 1/cao_ro_bias - . + 0x7fffffffffffffff/' "$pc64" >"$w/plus.S"
  sed 's/cao_bias_core - \. - 1/cao_bias_core - . - 0x8000000000000000/' "$pc64" >"$w/minus.S"
  cp "$pc64" "$w/overlap.S"
  printf '
.reloc .Lro+4, R_X86_64_PC32, cao_ro_bias
' >>"$w/overlap.S"
  cp "$pc64" "$w/past.S"
  printf '
.reloc .-4, R_X86_64_PC64, cao_ro_bias
' >>"$w/past.S"
  for bad in plus minus overlap past; do
    as --64 "$w/$bad.S" -o "$w/$bad.o"
    lock "$w/$bad.o"
    cp "$w/$bad.o" "$w/helper.o"
    cp "$w/$bad.o.lock" "$w/helper.o.lock"
    reject formal "$w/refuse-$bad"
    reject manager "$w/refuse-mgr-$bad"
  done
  echo "PC64: direct and managed forward and backward references ran; signed ±overflow, overlap and short extent rejected"
fi

if [[ ${CAO_TEST_PCNARROW:-0} == 1 ]]; then
  narrow=verification/four-object/helper-pcnarrow.S
  sed 's/cao_ro_bias - \. + 1/cao_ro_bias - . + 32768/' "$narrow" >"$w/pc16-positive.S"
  sed 's/cao_ro_bias - \. + 1/cao_ro_bias - . - 65536/' "$narrow" >"$w/pc16-negative.S"
  sed 's/cao_bias_core - \. - 1/cao_bias_core - . + 512/' "$narrow" >"$w/pc8-positive.S"
  sed 's/cao_bias_core - \. - 1/cao_bias_core - . - 128/' "$narrow" >"$w/pc8-negative.S"
  cp "$narrow" "$w/narrow-overlap.S"
  printf '\n.reloc .Lro+1, R_X86_64_PC8, cao_bias_core\n' >>"$w/narrow-overlap.S"
  cp "$narrow" "$w/narrow-past.S"
  printf '\n.reloc .Lback, R_X86_64_PC16, cao_bias_core\n' >>"$w/narrow-past.S"
  for bad in pc16-positive pc16-negative pc8-positive pc8-negative narrow-overlap narrow-past; do
    as --64 "$w/$bad.S" -o "$w/helper.o"
    lock "$w/helper.o"
    reject formal "$w/refuse-$bad"
    reject manager "$w/refuse-mgr-$bad"
  done
  echo "PC8/PC16: both public entries ran forward/backward references; six refusals per entry"
fi

if [[ $cfi == 1 ]]; then
  objcopy --rename-section .eh_frame=.unrecognized "$w/helper.o" "$w/not-cfi.o"
  cp "$w/not-cfi.o" "$w/helper.o"; lock "$w/helper.o"
  reject formal "$w/not-cfi"
  reject manager "$w/not-cfi-manager"
  # It is not valid to reference bytes in the discarded section from live code.
  cat >"$w/live.S" <<'ASMCFI'
.intel_syntax noprefix
.text
.globl cao_test_bias
cao_test_bias:
    mov eax,dword ptr [rip+cfi_symbol]
    ret
.section .eh_frame,"a",@progbits
.globl cfi_symbol
cfi_symbol:
    .long 7
ASMCFI
  as --64 "$w/live.S" -o "$w/helper.o"; lock "$w/helper.o"
  reject formal "$w/live-cfi"
  reject manager "$w/live-cfi-manager"
  echo "GCC object with .rodata and unwind metadata linked and ran through SDK and caolib; live references and unrelated sections refused"
elif [[ -n $indirect ]]; then
  python3 verification/four-object/noplt-negatives.py "$w/helper.o" "$w" "$indirect"
  for bad in noplt-addend noplt-opcode noplt-modrm noplt-place noplt-before noplt-after noplt-data noplt-overlap; do
    lock "$w/$bad.o"
    cp "$w/$bad.o" "$w/helper.o"
    cp "$w/$bad.o.lock" "$w/helper.o.lock"
    reject formal "$w/refuse-$bad"
    reject manager "$w/refuse-mgr-$bad"
  done
  echo "GCC -fno-plt $indirect: both public paths executed; 8 freshly locked malformed forms refused on each"
elif [[ $pic == 1 ]]; then
  python3 verification/four-object/pic-negatives.py "$w/helper.o" "$w"
  for bad in pic-addend pic-opcode pic-rex pic-modrm pic-displacement pic-before-section pic-overlap; do
    lock "$w/$bad.o"
    cp "$w/$bad.o" "$w/helper.o"
    cp "$w/$bad.o.lock" "$w/helper.o.lock"
    reject formal "$w/refuse-$bad"
    reject manager "$w/refuse-mgr-$bad"
  done
  echo "GCC PIC object: direct and managed output matched; seven re-locked malformed forms refused on both paths"
fi
