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
      helper_source=verification/four-object/helper-pic.c
      if [[ ${CAO_TEST_WEAK_GOT_C:-0} == 1 ]]; then
        helper_source=verification/four-object/helper-weak-got.c
      fi
      cc -c -O2 -fPIC "${extra[@]}" -fno-stack-protector -fno-asynchronous-unwind-tables \
        -fno-unwind-tables -fcf-protection=none "$helper_source" -o "$w/$f.o"
    fi
    readelf -Wr "$w/$f.o" >"$w/pic-relocs"
    grep -q R_X86_64_REX_GOTPCRELX "$w/pic-relocs"
    if [[ ${CAO_TEST_WEAK_GOT_C:-0} == 1 ]]; then
      grep -E 'R_X86_64_REX_GOTPCRELX.*optional_feature' "$w/pic-relocs"
    fi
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
  formal "$w/over-limit"
  manager "$w/over-limit-mgr"
  cmp "$w/over-limit" "$w/over-limit-mgr"
  printf '\001' | run "$w/over-limit" | cmp "$w/expected" -
  # Both the former 16 KiB and 1 MiB carrier boundaries are now legal.
  large_constants "$((1048576-544-516+1))" verification/four-object/constants.S | as --64 -o "$w/over-frame.o"
  lock "$w/over-frame.o"
  cp "$w/over-frame.o" "$w/constants.o"
  cp "$w/over-frame.o.lock" "$w/constants.o.lock"
  formal "$w/over-frame"
  manager "$w/over-frame-mgr"
  cmp "$w/over-frame" "$w/over-frame-mgr"
  printf '\001' | run "$w/over-frame" | cmp "$w/expected" -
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

# Feature experiments mutate fixtures and locks. Restore the independently
# assembled baseline when several feature gates are requested together.
reset_feature_objects() {
  local f
  for f in spark helper constants return; do
    as --64 "verification/four-object/$f.S" -o "$w/$f.o"
    lock "$w/$f.o"
  done
}
if [[ ${CAO_TEST_WEAK:-0} == 1 ]]; then
  reset_feature_objects
  # Test the actual ABI entry, independently locked objects and both public
  # SDK/manager build entrances, not a linker-only toy binary.
  # The ordinary bound program returns 0x060c for input 01. Replace core
  # bias +2 with +9 and RO bias 3 with 5, then compare to a strong-only control.
  weak_dir="$w/weak-fixtures"
  mkdir "$weak_dir"
  for f in spark helper constants return; do cp "verification/four-object/$f.S" "$weak_dir/$f.orig"; done
  sed 's/^\.global cao_bias_core$/.weak cao_bias_core\n.type cao_bias_core,@function/' "$weak_dir/spark.orig" >"$weak_dir/spark.weak"
  sed 's/^\.global cao_ro_bias$/.weak cao_ro_bias\n.type cao_ro_bias,@object/' "$weak_dir/constants.orig" >"$weak_dir/constants.weak"
  # Force a real PLT32 reference even when the definition is in this object.
  sed 's/    jmp cao_bias_core/    .byte 0xe9\n    .long 0\n    .reloc .-4,R_X86_64_PLT32,cao_bias_core-4/' "$weak_dir/return.orig" >"$weak_dir/return.weak"
  cat >>"$weak_dir/return.weak" <<'ASM'
.weak cao_bias_core
.type cao_bias_core,@function
cao_bias_core:
    lea eax,[rax+rax*2+9]
    ret
.section .rodata,"a",@progbits
.p2align 4
.weak cao_ro_bias
.type cao_ro_bias,@object
cao_ro_bias:
    .long 5
ASM
  sed 's/^\.weak /.global /' "$weak_dir/return.weak" >"$weak_dir/return.strong"
  use_obj() { as --64 "$2" -o "$w/$1.o"; lock "$w/$1.o"; }
  check_weak() {
    local tag=$1 expected_hex=$2
    formal "$w/direct-$tag"
    manager "$w/managed-$tag"
    cmp "$w/direct-$tag" "$w/managed-$tag"
    python3 - "$expected_hex" >"$w/want-$tag" <<'PYWEAK'
import sys
sys.stdout.buffer.write(bytes.fromhex(sys.argv[1]))
PYWEAK
    printf '\001' | run "$w/direct-$tag" >"$w/actual-$tag"
    printf "%s: " "$tag"; od -An -tx1 "$w/actual-$tag"
    cmp "$w/actual-$tag" "$w/want-$tag"
    printf '\001' | run "$w/managed-$tag" | cmp "$w/want-$tag" -
  }
  use_obj spark "$weak_dir/spark.weak"
  use_obj constants "$weak_dir/constants.weak"
  use_obj return "$weak_dir/return.orig"
  check_weak fallback 0c06ffff
  use_obj return "$weak_dir/return.weak"
  # Verify the assembler really left the same-object weak jump relocatable.
  readelf -Wr "$w/return.o" | grep -Eq 'R_X86_64_PLT32.*cao_bias_core'
  check_weak first-weak 0c06ffff
  use_obj return "$weak_dir/return.strong"
  check_weak strong-over-weak 6306ffff
  # An independent unambiguous strong-only control must match the same output.
  sed 's/cao_bias_core/cao_unused_core/g' "$weak_dir/spark.orig" >"$weak_dir/spark.control"
  sed 's/cao_ro_bias/cao_unused_ro/g' "$weak_dir/constants.orig" >"$weak_dir/constants.control"
  use_obj spark "$weak_dir/spark.control"
  use_obj constants "$weak_dir/constants.control"
  check_weak strong-only-control 6306ffff
  use_obj spark "$weak_dir/spark.orig"
  use_obj constants "$weak_dir/constants.orig"
  use_obj return "$weak_dir/return.weak"
  check_weak strong-before-weak 0c06ffff
  # Duplicate strong candidates remain an error even in the weak-enabled path.
  use_obj spark "$weak_dir/spark.weak"
  use_obj constants "$weak_dir/constants.weak"
  use_obj return "$weak_dir/return.strong"
  cp "$weak_dir/helper.orig" "$weak_dir/helper.strong"
  printf '\n.global cao_bias_core\ncao_bias_core:\n    ret\n' >>"$weak_dir/helper.strong"
  use_obj helper "$weak_dir/helper.strong"
  reject formal "$w/duplicate-strong-after-weak"
  reject manager "$w/duplicate-strong-after-weak-managed"
  use_obj helper "$weak_dir/helper.orig"
  cp "$weak_dir/helper.orig" "$weak_dir/helper.common"
  printf '\n.comm cao_bias_core,4,4\n' >>"$weak_dir/helper.common"
  use_obj helper "$weak_dir/helper.common"
  use_obj return "$weak_dir/return.orig"
  reject formal "$w/common-shadow"
  reject manager "$w/common-shadow-managed"
  use_obj helper "$weak_dir/helper.orig"
  use_obj spark "$weak_dir/spark.weak"
  use_obj constants "$weak_dir/constants.weak"
  sed 's/jmp cao_bias_core/jmp cao_absent_weak/' "$weak_dir/return.orig" >"$weak_dir/return.missing"
  printf '\n.weak cao_absent_weak\n' >>"$weak_dir/return.missing"
  use_obj return "$weak_dir/return.missing"
  reject formal "$w/unresolved-weak"
  reject manager "$w/unresolved-weak-managed"
  use_obj return "$weak_dir/return.orig"
  cp "$weak_dir/spark.weak" "$weak_dir/spark.hidden"
  printf '\n.hidden cao_bias_core\n' >>"$weak_dir/spark.hidden"
  use_obj spark "$weak_dir/spark.hidden"
  reject formal "$w/hidden-weak"
  reject manager "$w/hidden-weak-managed"
  sed 's/^\.global cao_spark_provider$/.weak cao_spark_provider/' "$weak_dir/spark.weak" >"$weak_dir/entry.weak"
  use_obj spark "$weak_dir/entry.weak"
  reject formal "$w/weak-abi-entry"
  reject manager "$w/weak-abi-entry-managed"
  echo 'ELF default-visible defined weak functions/data: fallback, first weak, and strong precedence through SDK and caolib; duplicate strong, common shadow, unresolved weak, hidden weak, and weak ABI entry refused'
fi

if [[ ${CAO_TEST_WEAK_ZERO:-0} == 1 ]]; then
  reset_feature_objects
  # Real optional-data probes in a grass-language application plus its
  # independently locked four-object provider. No DSO participates.
  weak_zero="$w/weak-zero"
  mkdir "$weak_zero"
  sed '/^    add eax,dword ptr \[rip+cao_ro_bias\]/i\    movabs r11, OFFSET FLAT:optional_feature\n    test r11,r11\n    jnz bad_alignment\n    cmp qword ptr [rip+optional_ptr],0\n    jne bad_alignment\n    cmp qword ptr [rip+optional_addend],7\n    jne bad_alignment\n    cmp dword ptr [rip+optional_unsigned],-1\n    jne bad_alignment\n    cmp dword ptr [rip+optional_signed],-1\n    jne bad_alignment' verification/four-object/helper.S >"$weak_zero/helper.S"
  cat >>"$weak_zero/helper.S" <<'ASM'
.weak optional_feature
.section .rodata,"a",@progbits
.p2align 3
optional_ptr: .quad optional_feature
optional_addend: .quad optional_feature+7
optional_unsigned: .long optional_feature+0xffffffff
optional_signed: .long 0
.reloc optional_signed,R_X86_64_32S,optional_feature-1
ASM
  load_helper() { as --64 "$1" -o "$w/helper.o"; lock "$w/helper.o"; }
  load_helper "$weak_zero/helper.S"
  readelf -Wr "$w/helper.o" >"$weak_zero/relocations"
  for type in 64 32 32S; do grep -E "R_X86_64_$type[[:space:]].*optional_feature" "$weak_zero/relocations"; done
  for section in ro rw; do
    if [[ $section == rw ]]; then
      sed 's/^\.section \.rodata,"a",@progbits$/.data/' "$weak_zero/helper.S" >"$weak_zero/helper-rw.S"
      load_helper "$weak_zero/helper-rw.S"
    fi
    formal "$w/optional-$section"
    manager "$w/optional-mgr-$section"
    cmp "$w/optional-$section" "$w/optional-mgr-$section"
    printf '\001' | run "$w/optional-$section" | cmp "$w/expected" -
    printf '\001' | run "$w/optional-mgr-$section" | cmp "$w/expected" -
    echo "optional absent weak pointer ($section): $(sha256sum "$w/optional-$section" | cut -d' ' -f1); output 0c06ffff"
  done
  # Canonical GOT loads of absent weak symbol: preserve destination, flags,
  # and instruction extent in relocatable provider output.
  sed '/^    add eax,dword ptr/i\    mov rcx,-1\n    mov r11,-1\n    stc\n    mov rcx,[rip+optional_feature@GOTPCREL]\n    jnc bad_alignment\n    mov r11,[rip+optional_feature@GOTPCREL]\n    jnc bad_alignment\n    test rcx,rcx\n    jnz bad_alignment\n    test r11,r11\n    jnz bad_alignment' "$weak_zero/helper.S" >"$weak_zero/got.S"
  for form in relax plain; do
    if [[ $form == plain ]]; then
      as --64 -mrelax-relocations=no "$weak_zero/got.S" -o "$w/helper.o"
    else
      as --64 "$weak_zero/got.S" -o "$w/helper.o"
    fi
    lock "$w/helper.o"
    readelf -Wr "$w/helper.o" >"$weak_zero/got-$form.reloc"
    if [[ $form == plain ]]; then
      grep -w R_X86_64_GOTPCREL "$weak_zero/got-$form.reloc"
    else
      grep -w R_X86_64_REX_GOTPCRELX "$weak_zero/got-$form.reloc"
    fi
    formal "$w/got-$form"
    manager "$w/got-mgr-$form"
    cmp "$w/got-$form" "$w/got-mgr-$form"
    printf '\001' | run "$w/got-$form" | cmp "$w/expected" -
    printf '\001' | run "$w/got-mgr-$form" | cmp "$w/expected" -
  done
  for case in unsigned-overflow signed-overflow overlap strong-missing weak-pc weak-branch weak-got-addend weak-got-opcode weak-got-overlap; do
    case $case in
      unsigned-overflow) sed 's/optional_feature+0xffffffff/optional_feature+0x100000000/' "$weak_zero/helper.S" ;;
      signed-overflow) sed 's/optional_feature-1/optional_feature+0x80000000/' "$weak_zero/helper.S" ;;
      overlap) cat "$weak_zero/helper.S"; printf '\n.reloc optional_ptr+4,R_X86_64_32,optional_feature\n' ;;
      strong-missing) sed 's/^\.weak optional_feature$/.global optional_feature/' "$weak_zero/helper.S" ;;
      weak-pc) sed 's/optional_ptr: .quad optional_feature/optional_ptr: .quad optional_feature - ./' "$weak_zero/helper.S" ;;
      weak-branch) sed '/^    add eax,dword ptr/i\    call optional_feature' "$weak_zero/helper.S" ;;
      weak-got-addend) sed '/^    add eax,dword ptr/i\    mov r11,[rip+optional_feature@GOTPCREL+1]' "$weak_zero/helper.S" ;;
      weak-got-opcode) sed '/^    add eax,dword ptr/i\    add r11,[rip+optional_feature@GOTPCREL]' "$weak_zero/helper.S" ;;
      weak-got-overlap) sed '/^    add eax,dword ptr/i\got_start: mov r11,[rip+optional_feature@GOTPCREL]\n    .reloc got_start+2,R_X86_64_32,optional_feature' "$weak_zero/helper.S" ;;
    esac >"$weak_zero/$case.S"
    load_helper "$weak_zero/$case.S"
    reject formal "$w/optional-refuse-$case"
    reject manager "$w/optional-mgr-refuse-$case"
  done
  load_helper "$weak_zero/helper.S"
  # A resolved address must not accidentally be baked into an ET_REL
  # provider carrier. A real definition still requires a final-base link.
  cp verification/four-object/return.S "$weak_zero/defined.S"
  printf '\n.global optional_feature\noptional_feature:\n    ret\n' >>"$weak_zero/defined.S"
  as --64 "$weak_zero/defined.S" -o "$w/defined.o"; lock "$w/defined.o"
  reject formal "$w/optional-defined" "$w/defined.o" "$w/defined.o.lock"
  cp "$w/defined.o" "$w/return.o"; cp "$w/defined.o.lock" "$w/return.o.lock"
  reject manager "$w/optional-defined-mgr"
  # Dynamic mode must not prematurely fold an unresolved weak import to zero.
  as --64 verification/four-object/return.S -o "$w/return.o"; lock "$w/return.o"
  if run "$n/cao-bound-schedule" --native-bound-four "$r" "$w/optional-dynamic" "$s" "${inputs[@]}" "$w/return.o" "$w/return.o.lock" cao_spark_provider --dynamic liboptional.so optional_feature; then exit 1; fi
  test ! -e "$w/optional-dynamic"
  if run "$m" deps-exe "$w" "$w/workspace" "$w/workspace.lock" "$r" "$w/optional-dynamic-mgr" "${inputs[0]}" --provider-objects "${inputs[@]:1}" "$w/return.o" "$w/return.o.lock" cao_spark_provider --dynamic liboptional.so optional_feature; then exit 1; fi
  test ! -e "$w/optional-dynamic-mgr"
  # Isolate the GOT load: dynamic weak imports must still be refused
  # instead of being prematurely folded to zero by the static rule.
  sed '/^    add eax,dword ptr/i\    mov r11,[rip+optional_feature@GOTPCREL]' verification/four-object/helper.S >"$weak_zero/got-only.S"
  printf '\n.weak optional_feature\n' >>"$weak_zero/got-only.S"
  load_helper "$weak_zero/got-only.S"
  if run "$n/cao-bound-schedule" --native-bound-four "$r" "$w/optional-got-dynamic" "$s" "${inputs[@]}" "$w/return.o" "$w/return.o.lock" cao_spark_provider --dynamic liboptional.so optional_feature; then exit 1; fi
  test ! -e "$w/optional-got-dynamic"
  if run "$m" deps-exe "$w" "$w/workspace" "$w/workspace.lock" "$r" "$w/optional-got-dynamic-mgr" "${inputs[0]}" --provider-objects "${inputs[@]:1}" "$w/return.o" "$w/return.o.lock" cao_spark_provider --dynamic liboptional.so optional_feature; then exit 1; fi
  test ! -e "$w/optional-got-dynamic-mgr"
  echo 'static undefined weak absolute values and canonical PIC GOT zero: RO/RW, code immediate, low/high registers and flags ran through SDK and caolib; twelve refusals per entrance'
fi

if [[ ${CAO_TEST_COMMON:-0} == 1 ]]; then
  reset_feature_objects
  cdir="$w/common"
  mkdir "$cdir"
  # Two independently assembled tentative definitions with different size
  # and alignment; access from both objects must share zero-filled storage.
  sed '/^    add eax,dword ptr/i\    lea r11,[rip+shared_counter]\n    test r11b,15\n    jnz bad_alignment\n    cmp dword ptr [r11],0\n    jne bad_alignment\n    cmp qword ptr [r11+8],0\n    jne bad_alignment\n    mov dword ptr [r11],7\n    mov dword ptr [r11+12],9' verification/four-object/helper.S >"$cdir/helper.S"
  printf '\n.comm shared_counter,4,4\n' >>"$cdir/helper.S"
  sed '/^cao_post_bias:/a\    cmp dword ptr [rip+shared_counter],7\n    jne common_bad\n    cmp dword ptr [rip+shared_counter+12],9\n    jne common_bad\n    mov dword ptr [rip+shared_counter],0\n    mov dword ptr [rip+shared_counter+12],0\n    jmp common_ok\ncommon_bad:\n    ud2\ncommon_ok:' verification/four-object/constants.S >"$cdir/constants.S"
  printf '\n.comm shared_counter,16,16\n' >>"$cdir/constants.S"
  rebuild_common() { as --64 "$2" -o "$w/$1.o"; lock "$w/$1.o"; }
  test_common() {
    local tag=$1
    formal "$w/common-$tag"
    manager "$w/common-managed-$tag"
    cmp "$w/common-$tag" "$w/common-managed-$tag"
    for which in "$w/common-$tag" "$w/common-managed-$tag"; do
      printf '\001' | run "$which" | cmp "$w/expected" -
      printf '\001' | run "$which" | cmp "$w/expected" -
    done
    echo "COMMON $tag: independently locked SDK and manager outputs match and execute"
  }
  rebuild_common helper "$cdir/helper.S"
  rebuild_common constants "$cdir/constants.S"
  readelf -Ws "$w/helper.o" | grep 'COM.*shared_counter'
  readelf -Ws "$w/constants.o" | grep 'COM.*shared_counter'
  test_common merged
  # Strong initialized storage overrides both tentative definitions.
  cp verification/four-object/return.S "$cdir/strong.S"
  cat >>"$cdir/strong.S" <<'ASM'
.data
.p2align 4
.global shared_counter
.type shared_counter,@object
.size shared_counter,16
shared_counter: .long 5; .zero 12
ASM
  sed 's/cmp dword ptr \[r11\],0/cmp dword ptr [r11],5/' "$cdir/helper.S" >"$cdir/strong-helper.S"
  sed 's/mov dword ptr \[rip+shared_counter\],0/mov dword ptr [rip+shared_counter],5/' "$cdir/constants.S" >"$cdir/strong-constants.S"
  rebuild_common constants "$cdir/strong-constants.S"
  rebuild_common helper "$cdir/strong-helper.S"
  rebuild_common return "$cdir/strong.S"
  test_common strong
  rebuild_common constants "$cdir/constants.S"
  rebuild_common helper "$cdir/helper.S"
  # Weak storage cannot take precedence over common. Seed its value
  # nonzero so accidental weak selection triggers the runtime assertion.
  sed 's/^\.bss$/.data/;s/^\.global shared_counter$/.weak shared_counter/;s/shared_counter: .long 5/shared_counter: .long 99/' "$cdir/strong.S" >"$cdir/weak.S"
  rebuild_common return "$cdir/weak.S"
  test_common over-weak
  rebuild_common return verification/four-object/return.S
  # A real tentative allocation beyond the old per-symbol quota is legal.
  sed -e 's/shared_counter,4,4/shared_counter,32768,4/' \
      -e '/mov dword ptr \[r11+12\],9/a\    cmp dword ptr [r11+32764],0\n    jne bad_alignment\n    mov dword ptr [r11+32764],1\n    cmp dword ptr [r11+32764],1\n    jne bad_alignment\n    mov dword ptr [r11+32764],0' "$cdir/helper.S" >"$cdir/wide.S"
  rebuild_common helper "$cdir/wide.S"
  test_common wide
  for bad in huge hidden; do
    case "$bad" in
      huge) sed 's/shared_counter,4,4/shared_counter,4294967296,4/' "$cdir/helper.S";;
      hidden) cat "$cdir/helper.S"; printf '\n.hidden shared_counter\n';;
    esac >"$cdir/$bad.S"
    rebuild_common helper "$cdir/$bad.S"
    reject formal "$w/common-refuse-$bad"
    reject manager "$w/common-refuse-manager-$bad"
  done
  rebuild_common helper "$cdir/helper.S"
  # Corrupt the COMMON alignment field, then re-lock the resulting bytes.
  python3 - "$w/helper.o" <<'PYBAD'
import struct,sys
from pathlib import Path
p=Path(sys.argv[1]); b=bytearray(p.read_bytes())
shoff=struct.unpack_from('<Q',b,40)[0]; n=struct.unpack_from('<H',b,60)[0]
for i in range(n):
    sh=shoff+64*i
    if struct.unpack_from('<I',b,sh+4)[0]!=2: continue
    off,size=struct.unpack_from('<QQ',b,sh+24)
    for sym in range(off,off+size,24):
        if struct.unpack_from('<H',b,sym+6)[0]==0xfff2:
            struct.pack_into('<Q',b,sym+8,3); p.write_bytes(b); raise SystemExit(0)
raise SystemExit(1)
PYBAD
  lock "$w/helper.o"
  reject formal "$w/common-refuse-align"
  reject manager "$w/common-refuse-manager-align"
fi

if [[ ${CAO_TEST_SIZE:-0} == 1 ]]; then
  reset_feature_objects
  zdir="$w/size"
  mkdir "$zdir"
  # Explicit size relocations retain the symbol rows even for local symbols.
  sed '/^    add eax,dword ptr/i\    cmp dword ptr [rip+.Lsz32],5\n    jne bad_alignment\n    cmp qword ptr [rip+.Lsz64],2\n    jne bad_alignment\n    cmp qword ptr [rip+.Llocal],7\n    jne bad_alignment\n    cmp dword ptr [rip+.Lweak],3\n    jne bad_alignment\n    cmp dword ptr [rip+.Lcommon],16\n    jne bad_alignment\n    cmp dword ptr [rip+.Lzero],0\n    jne bad_alignment' verification/four-object/helper.S >"$zdir/helper.S"
  cat >>"$zdir/helper.S" <<'ASM'
.section .rodata,"a",@progbits
.p2align 3
.Lsz32: .long 0
.reloc .Lsz32,R_X86_64_SIZE32,cao_ro_bias+1
.Lsz64: .quad 0
.reloc .Lsz64,R_X86_64_SIZE64,cao_ro_bias-2
.Llocal: .quad 0
.reloc .Llocal,R_X86_64_SIZE64,local_sized+1
.Lweak: .long 0
.weak absent_size
.reloc .Lweak,R_X86_64_SIZE32,absent_size+3
.Lcommon:.long 0
.comm size_common,4,4
.reloc .Lcommon,R_X86_64_SIZE32,size_common
.Lzero: .long 0
.reloc .Lzero,R_X86_64_SIZE32,zero_size
.type local_sized,@object
local_sized: .zero 6
.size local_sized,6
ASM
  cp verification/four-object/constants.S "$zdir/constants.S"
  cat >>"$zdir/constants.S" <<'ASM'
.type cao_ro_bias,@object
.size cao_ro_bias,4
.global zero_size
zero_size: .byte 17
.size zero_size,0
.comm size_common,16,16
ASM
  size_obj() { as --64 "$2" -o "$w/$1.o"; lock "$w/$1.o"; }
  size_obj helper "$zdir/helper.S"
  size_obj constants "$zdir/constants.S"
  readelf -Wr "$w/helper.o" | grep -E 'R_X86_64_SIZE(32|64)'
  size_run() {
    local tag=$1
    formal "$w/size-$tag"
    manager "$w/size-managed-$tag"
    cmp "$w/size-$tag" "$w/size-managed-$tag"
    printf '\001' | run "$w/size-$tag" | cmp "$w/expected" -
    printf '\001' | run "$w/size-managed-$tag" | cmp "$w/expected" -
    echo "ELF SIZE $tag: both public entrances run"
  }
  size_run ro
  sed 's/^\.section \.rodata,"a",@progbits$/.data/' "$zdir/helper.S" >"$zdir/helper-rw.S"
  size_obj helper "$zdir/helper-rw.S"
  size_run rw
  for bad in overflow underflow overlap missing malformed; do
    case "$bad" in
      overflow) sed 's/cao_ro_bias+1/cao_ro_bias+0xffffffff/' "$zdir/helper.S" ;;
      underflow) sed 's/cao_ro_bias-2/cao_ro_bias-5/' "$zdir/helper.S" ;;
      overlap) cat "$zdir/helper.S"; printf '\n.reloc .Lsz64+4,R_X86_64_SIZE32,cao_ro_bias\n' ;;
      missing) sed 's/^\.weak absent_size$/.global absent_size/' "$zdir/helper.S" ;;
      malformed) sed 's/\.size local_sized,6/.size local_sized,9999/' "$zdir/helper.S" ;;
    esac >"$zdir/$bad.S"
    size_obj helper "$zdir/$bad.S"
    reject formal "$w/size-refuse-$bad"
    reject manager "$w/size-refuse-manager-$bad"
  done
  echo 'ELF SIZE overflow, underflow, overlap, missing strong and invalid declared extent refused by both public entrances'
fi

if [[ ${CAO_TEST_ABS_SYMBOL:-0} == 1 ]]; then
  reset_feature_objects
  zdir="$w/abs-symbol"; mkdir "$zdir"
  sed '/^    add eax,dword ptr/i\    cmp dword ptr [rip+.Labs32],42\n    jne bad_alignment\n    cmp qword ptr [rip+.Labs64],-1\n    jne bad_alignment\n    cmp dword ptr [rip+.Labs32s],-7\n    jne bad_alignment\n    cmp qword ptr [rip+.Labshigh],-2\n    jne bad_alignment\n    cmp dword ptr [rip+.Labssize],5\n    jne bad_alignment\n    cmp qword ptr [rip+.Labssize64],2\n    jne bad_alignment\n    cmp dword ptr [rip+.Labsweak],42\n    jne bad_alignment\n    cmp dword ptr [rip+.Labslocal],13\n    jne bad_alignment' verification/four-object/helper.S >"$zdir/helper.S"
  cat >>"$zdir/helper.S" <<'ASM'
.section .rodata,"a",@progbits
.p2align 3
.Labs32: .long 0
.reloc .Labs32,R_X86_64_32,constant_abs+2
.Labs64: .quad 0
.reloc .Labs64,R_X86_64_64,constant_high
.Labs32s: .long 0
.reloc .Labs32s,R_X86_64_32S,constant_signed
.Labshigh: .quad 0
.reloc .Labshigh,R_X86_64_64,constant_high-1
.Labssize: .long 0
.reloc .Labssize,R_X86_64_SIZE32,constant_abs+1
.Labssize64: .quad 0
.reloc .Labssize64,R_X86_64_SIZE64,constant_abs-2
.Labsweak: .long 0
.weak optional_abs
.reloc .Labsweak,R_X86_64_32,optional_abs
.Labslocal: .long 0
.reloc .Labslocal,R_X86_64_32,local_abs
ASM
  cp verification/four-object/constants.S "$zdir/constants.S"
  cat >>"$zdir/constants.S" <<'ASM'
.global constant_abs
.type constant_abs,@object
.set constant_abs,40
.size constant_abs,4
.global constant_high
.set constant_high,0xffffffffffffffff
.global constant_signed
.set constant_signed,-7
.weak optional_abs
.set optional_abs,42
ASM
  # GNU as normally folds local ABS references at assembly time. Keep a
  # real local row in the fixture by rewriting the single named undefined
  # row, leaving the relocation record and symbol index untouched.
  abs_obj() { as --64 "$2" -o "$w/$1.o"; lock "$w/$1.o"; }
  abs_helper() {
    as --64 "$1" -o "$w/helper.o"
    python3 - "$w/helper.o" <<'PY'
from pathlib import Path
import struct,sys
p=Path(sys.argv[1]);b=bytearray(p.read_bytes());sh=struct.unpack_from('<Q',b,40)[0];n=struct.unpack_from('<H',b,60)[0]
for i in range(n):
 s=sh+i*64
 if struct.unpack_from('<I',b,s+4)[0]!=2:continue
 off,size=struct.unpack_from('<QQ',b,s+24);st=struct.unpack_from('<I',b,s+40)[0];strings=struct.unpack_from('<Q',b,sh+st*64+24)[0]
 for r in range(off+24,off+size,24):
  name=strings+struct.unpack_from('<I',b,r)[0]
  if b[name:b.index(0,name)]==b'local_abs':
   struct.pack_into('<BBHQQ',b,r+4,0,0,0xfff1,13,0)
   rows=[bytes(b[j:j+24]) for j in range(off,off+size,24)]
   order=sorted(range(len(rows)),key=lambda k: bool(rows[k][4]>>4))
   remap={old:new for new,old in enumerate(order)}
   b[off:off+size]=b''.join(rows[k] for k in order)
   struct.pack_into('<I',b,s+44,sum(not (row[4]>>4) for row in rows))
   for k in range(n):
    sec=sh+k*64
    if struct.unpack_from('<I',b,sec+4)[0]!=4 or struct.unpack_from('<I',b,sec+40)[0]!=i:continue
    ro,rs=struct.unpack_from('<QQ',b,sec+24)
    for pos in range(ro,ro+rs,24):
     sym=struct.unpack_from('<I',b,pos+12)[0]
     struct.pack_into('<I',b,pos+12,remap[sym])
   p.write_bytes(b);sys.exit(0)
raise SystemExit('local absolute symbol not found')
PY
    lock "$w/helper.o"
  }
  abs_helper "$zdir/helper.S"
  abs_obj constants "$zdir/constants.S"
  readelf -Wr "$w/helper.o" | grep -E 'constant_(abs|high|signed)|optional_abs|local_abs'
  abs_run() {
    local tag=$1
    formal "$w/abs-symbol-$tag"
    manager "$w/abs-symbol-managed-$tag"
    cmp "$w/abs-symbol-$tag" "$w/abs-symbol-managed-$tag"
    printf '\001' | run "$w/abs-symbol-$tag" | cmp "$w/expected" -
    printf '\001' | run "$w/abs-symbol-managed-$tag" | cmp "$w/expected" -
    echo "ELF ABS symbol $tag: both public entrances run"
  }
  abs_run ro
  sed 's/^\.section \.rodata,"a",@progbits$/.data/' "$zdir/helper.S" >"$zdir/helper-rw.S"
  abs_helper "$zdir/helper-rw.S"
  abs_run rw
  for bad in overflow32 overflow64 underflow64 overlap pc missing; do
    case "$bad" in
      overflow32) sed 's/constant_abs+2/constant_abs+0x100000000/' "$zdir/helper.S" ;;
      overflow64) sed 's/R_X86_64_64,constant_high$/R_X86_64_64,constant_high+1/' "$zdir/helper.S" ;;
      underflow64) sed 's/constant_high-1/constant_abs-41/' "$zdir/helper.S" ;;
      overlap) cat "$zdir/helper.S"; printf '\n.reloc .Labs64+4,R_X86_64_32,constant_abs\n' ;;
      pc) sed 's/R_X86_64_64,constant_high$/R_X86_64_PC64,constant_high/' "$zdir/helper.S" ;;
      missing) sed 's/constant_abs+2/abs_unknown+2/' "$zdir/helper.S" ;;
    esac >"$zdir/$bad.S"
    abs_helper "$zdir/$bad.S"
    reject formal "$w/abs-symbol-refuse-$bad"
    reject manager "$w/abs-symbol-refuse-manager-$bad"
  done
  echo 'ELF ABS symbol overflow, underflow, overlap, PC-relative and missing definition refused by both entrances'
fi

if [[ ${CAO_TEST_ABS_NARROW:-0} == 1 ]]; then
  reset_feature_objects
  zdir="$w/abs-narrow"; mkdir "$zdir"
  sed '/^    add eax,dword ptr/i\    cmp byte ptr [rip+.Lu8],255\n    jne bad_alignment\n    cmp byte ptr [rip+.Ls8],-128\n    jne bad_alignment\n    cmp word ptr [rip+.Lu16],65535\n    jne bad_alignment\n    cmp word ptr [rip+.Ls16],-32768\n    jne bad_alignment\n    cmp byte ptr [rip+.Lw8],127\n    jne bad_alignment\n    cmp word ptr [rip+.Lw16],-1\n    jne bad_alignment\n    mov cl,0\n    .reloc .-1,R_X86_64_8,narrow_small\n    cmp cl,42\n    jne bad_alignment\n    mov cx,0\n    .reloc .-2,R_X86_64_16,narrow_wide\n    cmp cx,0x1234\n    jne bad_alignment' verification/four-object/helper.S >"$zdir/helper.S"
  cat >>"$zdir/helper.S" <<'ASM'
.section .rodata,"a",@progbits
.Lu8: .byte narrow_small+213
.Ls8: .byte narrow_negative-121
.Lu16: .word narrow_wide+60875
.Ls16: .word narrow_negative-32761
.weak narrow_absent
.Lw8: .byte narrow_absent+127
.Lw16: .word narrow_absent-1
ASM
  cp verification/four-object/constants.S "$zdir/constants.S"
  cat >>"$zdir/constants.S" <<'ASM'
.global narrow_small,narrow_wide,narrow_negative
.set narrow_small,42
.set narrow_wide,0x1234
.set narrow_negative,-7
ASM
  narrow_obj() { as --64 "$2" -o "$w/$1.o"; lock "$w/$1.o"; }
  narrow_obj constants "$zdir/constants.S"
  for section in ro rw; do
    if [[ $section == ro ]]; then cp "$zdir/helper.S" "$zdir/active.S"; else
      sed 's/^\.section \.rodata,"a",@progbits$/.data/' "$zdir/helper.S" >"$zdir/active.S"
    fi
    narrow_obj helper "$zdir/active.S"
    readelf -Wr "$w/helper.o" | grep -E 'R_X86_64_(8|16)[[:space:]]'
    formal "$w/narrow-$section"; manager "$w/narrow-managed-$section"
    cmp "$w/narrow-$section" "$w/narrow-managed-$section"
    printf '\001' | run "$w/narrow-$section" | cmp "$w/expected" -
    printf '\001' | run "$w/narrow-managed-$section" | cmp "$w/expected" -
    echo "ELF ABS8/ABS16 $section: both public entrances run"
  done
  for bad in positive8 negative8 positive16 negative16 weak8 weak16 overlap missing address extent; do
    case "$bad" in
      positive8) sed 's/narrow_small+213/narrow_small+214/' "$zdir/helper.S" ;;
      negative8) sed 's/narrow_negative-121/narrow_negative-122/' "$zdir/helper.S" ;;
      positive16) sed 's/narrow_wide+60875/narrow_wide+60876/' "$zdir/helper.S" ;;
      negative16) sed 's/narrow_negative-32761/narrow_negative-32762/' "$zdir/helper.S" ;;
      weak8) sed 's/narrow_absent+127/narrow_absent+256/' "$zdir/helper.S" ;;
      weak16) sed 's/narrow_absent-1/narrow_absent-32769/' "$zdir/helper.S" ;;
      overlap) cat "$zdir/helper.S"; printf '\n.reloc .Lu16+1,R_X86_64_8,narrow_small\n' ;;
      missing) sed 's/narrow_small+213/narrow_missing+213/' "$zdir/helper.S" ;;
      address) sed 's/narrow_small+213/cao_ro_bias/' "$zdir/helper.S" ;;
      extent) cat "$zdir/helper.S"; printf '\n.reloc .Lw16+1,R_X86_64_16,narrow_small\n' ;;
    esac >"$zdir/$bad.S"
    narrow_obj helper "$zdir/$bad.S"
    reject formal "$w/narrow-refuse-$bad"
    reject manager "$w/narrow-refuse-manager-$bad"
  done
  echo 'ELF ABS8/ABS16 signed/unsigned limits, weak zero, overlap, missing, image address and extent: 10 refusals per entrance'
fi

if [[ ${CAO_TEST_VISIBILITY:-0} == 1 ]]; then
  reset_feature_objects
  vdir="$w/visibility"; mkdir "$vdir"
  use_visibility() { as --64 "$2" -o "$w/$1.o"; lock "$w/$1.o"; }
  visibility_run() {
    local tag=$1
    formal "$w/vis-$tag"
    manager "$w/vis-managed-$tag"
    cmp "$w/vis-$tag" "$w/vis-managed-$tag"
    printf '\001' | run "$w/vis-$tag" | cmp "$w/expected" -
    printf '\001' | run "$w/vis-managed-$tag" | cmp "$w/expected" -
    echo "ELF visibility $tag: both public entrances run"
  }
  for vis in hidden protected; do
    reset_feature_objects
    for f in spark constants return; do cp "verification/four-object/$f.S" "$vdir/$f.S"; done
    printf '\n.%s cao_bias_core\n.type cao_bias_core,@function\n' "$vis" >>"$vdir/spark.S"
    printf '\n.%s cao_post_bias\n.%s cao_ro_bias\n.type cao_post_bias,@function\n.type cao_ro_bias,@object\n.size cao_ro_bias,4\n' "$vis" "$vis" >>"$vdir/constants.S"
    use_visibility spark "$vdir/spark.S"
    cat >>"$vdir/constants.S" <<ASM
.data
.p2align 2
.global cao_visible_counter
.$vis cao_visible_counter
.type cao_visible_counter,@object
cao_visible_counter: .long 17
.size cao_visible_counter,4
.bss
.p2align 2
.global cao_visible_zero
.$vis cao_visible_zero
.type cao_visible_zero,@object
cao_visible_zero: .zero 4
.size cao_visible_zero,4
ASM
    use_visibility constants "$vdir/constants.S"
    visibility_run "$vis-definition"
    # Non-default undefined declarations remain local to this static link.
    printf '\n.hidden cao_bias_core\n' >>"$vdir/return.S"
    use_visibility return "$vdir/return.S"
    sed '/^    add eax,dword ptr/i\    cmp dword ptr [rip+.Lvisibility_size],4\n    jne bad_alignment\n    mov r11d,dword ptr [rip+cao_visible_zero]\n    lea r10d,[r11+17]\n    cmp dword ptr [rip+cao_visible_counter],r10d\n    jne bad_alignment\n    inc dword ptr [rip+cao_visible_counter]\n    inc dword ptr [rip+cao_visible_zero]\n    inc r10d\n    inc r11d\n    cmp dword ptr [rip+cao_visible_counter],r10d\n    jne bad_alignment\n    cmp dword ptr [rip+cao_visible_zero],r11d\n    jne bad_alignment' verification/four-object/helper.S >"$vdir/helper.S"
    cat >>"$vdir/helper.S" <<'ASM'
.hidden cao_ro_bias
.hidden cao_post_bias
.hidden cao_visible_counter
.hidden cao_visible_zero
.section .rodata,"a",@progbits
.p2align 2
.Lvisibility_size: .long 0
.reloc .Lvisibility_size,R_X86_64_SIZE32,cao_ro_bias
ASM
    use_visibility helper "$vdir/helper.S"
    visibility_run "$vis-reference-size"
    readelf -Ws "$w/constants.o" | grep -E 'HIDDEN|PROTECTED'
    readelf -Wr "$w/helper.o" | grep R_X86_64_SIZE32
  done
  # Hidden undefined with a default-visible definition is also local.
  reset_feature_objects
  cp verification/four-object/return.S "$vdir/hidden-reference.S"
  printf '\n.hidden cao_bias_core\n' >>"$vdir/hidden-reference.S"
  use_visibility return "$vdir/hidden-reference.S"
  visibility_run hidden-reference-default-definition
  for bad in missing internal reserved entry duplicate; do
    reset_feature_objects
    case "$bad" in
      missing)
        sed 's/cao_bias_core/cao_missing_hidden/g' "$vdir/hidden-reference.S" >"$vdir/bad.S"
        use_visibility return "$vdir/bad.S";;
      internal)
        cp verification/four-object/spark.S "$vdir/bad.S"
        printf '\n.internal cao_bias_core\n' >>"$vdir/bad.S"
        use_visibility spark "$vdir/bad.S";;
      reserved)
        python3 - "$w/spark.o" <<'PYVIS'
from pathlib import Path
import struct,sys
p=Path(sys.argv[1]); b=bytearray(p.read_bytes()); sh=struct.unpack_from('<Q',b,40)[0]
for i in range(struct.unpack_from('<H',b,60)[0]):
 s=sh+64*i
 if struct.unpack_from('<I',b,s+4)[0]!=2: continue
 off,n=struct.unpack_from('<QQ',b,s+24); st=struct.unpack_from('<I',b,s+40)[0]; strings=struct.unpack_from('<Q',b,sh+64*st+24)[0]
 for r in range(off+24,off+n,24):
  name=strings+struct.unpack_from('<I',b,r)[0]
  if b[name:b.index(0,name)]==b'cao_bias_core':
   b[r+5]=0x82; p.write_bytes(b); sys.exit(0)
raise SystemExit('symbol missing')
PYVIS
        lock "$w/spark.o";;
      entry)
        cp verification/four-object/spark.S "$vdir/bad.S"
        printf '\n.hidden cao_spark_provider\n' >>"$vdir/bad.S"
        use_visibility spark "$vdir/bad.S";;
      duplicate)
        sed 's/    jmp cao_bias_core/    .byte 0xe9\n    .long 0\n    .reloc .-4,R_X86_64_PLT32,cao_bias_core-4/' verification/four-object/return.S >"$vdir/bad.S"
        printf '\n.global cao_bias_core\n.hidden cao_bias_core\ncao_bias_core: ret\n' >>"$vdir/bad.S"
        use_visibility return "$vdir/bad.S";;
    esac
    reject formal "$w/vis-refuse-$bad"
    reject manager "$w/vis-refuse-manager-$bad"
  done
  echo 'Static strong HIDDEN/PROTECTED definitions, hidden references and SIZE32 supported; missing, INTERNAL, reserved visibility bits, hidden ABI entry, and duplicate rejected'
fi
