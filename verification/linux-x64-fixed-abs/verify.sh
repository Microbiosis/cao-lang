#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
cd -- "$(dirname -- "$0")/../.."
r=$PWD; w=$(mktemp -d)
trap 'rm -rf -- "$w"' EXIT
n=$r/native-toolchain/experimental/linux-x64
t=$r/native-toolchain/linux-x64
s=$r/examples/native/static-provider.cao
run() { env -i PATH=/nonexistent "$@"; }
cp examples/native/static-provider.caobind "$w/bind"
cp examples/native/provider/spark.tsv "$w/abi"
run "$n/cao-sha256" "$t" "$w/abi" >"$w/digest"
run "$n/cao-abi-envelope" "$t" "$w/abi" "$w/id" >"$w/carrier"
run "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$w/id" >"$w/abi.lock"
lock() { run "$n/cao-sha256" "$t" "$1" --emit-object-lock "$w/id" "$w/digest" >"$1.lock"; }
cat >"$w/start.S" <<'ASM'
.text
.globl cao_spark_provider
.type cao_spark_provider,@function
cao_spark_provider:
    call read_unsigned
    cmp $42,%eax
    jne error
    call read_signed
    cmp $42,%eax
    jne error
    call read_absolute
    cmp $42,%eax
    jne error
    mov %eax,%edi
    jmp done
error:
    mov $3,%edi
done:
    mov $60,%eax
    syscall
ASM
cat >"$w/read.S" <<'ASM'
.text
.globl read_unsigned,read_signed,read_absolute
read_unsigned:
    mov $datum+4,%eax
    mov (%rax),%eax
    ret
read_signed:
    mov datum+4,%eax
    ret
read_absolute:
    movabs $ptr,%rax
    mov (%rax),%rax
    mov (%rax),%eax
    ret
ASM
cat >"$w/table.S" <<'ASM'
.text
ret
.section .rodata,"a",@progbits
.p2align 3
.globl ptr
ptr: .quad datum+4
ASM
cat >"$w/data.S" <<'ASM'
.text
ret
.data
.p2align 2
.globl datum
datum: .long 17,42
ASM
for item in start read table data; do as --64 "$w/$item.S" -o "$w/$item.o"; lock "$w/$item.o"; done
readelf -Wr "$w/read.o" > "$w/relocs"
for type in 32 32S 64; do grep -wq "R_X86_64_$type" "$w/relocs"; done
emit() {
  run "$n/cao-two-object" "$1" "$r" "$s" "$w/bind" "$w/abi" "$w/abi.lock" \
    "$w/start.o" "$w/start.o.lock" "$w/read.o" "$w/read.o.lock" \
    "$w/table.o" "$w/table.o.lock" "$w/data.o" "$w/data.o.lock" cao_spark_provider >"$2"
}
reject() {
  if emit "$1" "$w/bad"; then echo 'unexpected acceptance' >&2; exit 1; fi
  test ! -s "$w/bad"
}
emit --locked-exec-four "$w/app"
emit --locked-exec-four "$w/replayed"
cmp "$w/app" "$w/replayed"
chmod +x "$w/app"
status=0; run "$w/app" || status=$?
test "$status" = 42
# Repeat with an actual initialized writable pointer rather than a read-only
# table; the referenced datum still belongs to another independently locked object.
sed 's/^\.section \.rodata,"a",@progbits$/.data/' "$w/table.S" | as --64 -o "$w/table.o"
lock "$w/table.o"
emit --locked-exec-four "$w/writable-app"
chmod +x "$w/writable-app"
status=0; run "$w/writable-app" || status=$?
test "$status" = 42
as --64 "$w/table.S" -o "$w/table.o"; lock "$w/table.o"
# Strip writable storage from the fixture so the relocatable carrier must
# refuse because of the absolute relocation itself, not its RW policy.
sed 's/^\.data$/.section .rodata,"a",@progbits/' "$w/data.S" | as --64 -o "$w/data.o"
lock "$w/data.o"
reject --locked-rel-four
as --64 "$w/data.S" -o "$w/data.o"
lock "$w/data.o"
# Valid lock framing must not turn arithmetic overflow into a partial output.
sed 's/\$datum+4/\$datum+0x100000000/' "$w/read.S" | as --64 -o "$w/read.o"
lock "$w/read.o"; reject --locked-exec-four
sed 's/^    mov datum+4/    mov datum+0x80000000/' "$w/read.S" | as --64 -o "$w/read.o"
lock "$w/read.o"; reject --locked-exec-four
sed 's/\$ptr/\$ptr+0x7fffffffffffffff/' "$w/read.S" | as --64 -o "$w/read.o"
lock "$w/read.o"; reject --locked-exec-four
as --64 "$w/read.S" -o "$w/read.o"; lock "$w/read.o"
printf '\n.reloc ptr+4,R_X86_64_32,datum\n' >> "$w/table.S"
as --64 "$w/table.S" -o "$w/table.o"; lock "$w/table.o"
reject --locked-exec-four
echo 'fixed ET_EXEC: R_X86_64_32/32S/64 executed including .data pointer, deterministic bytes; overflows, overlap and ET_REL refused'

if [[ ${CAO_TEST_WEAK_ZERO:-0} == 1 ]]; then
  # All four inputs are re-locked. PC weak zero uses real fixed VM address.
  cat >"$w/start-optional.S" <<'ASM'
.text
.globl cao_spark_provider
.type cao_spark_provider,@function
cao_spark_provider:
    call check_optional
    mov %eax,%edi
    mov $60,%eax
    syscall
ASM
  cat >"$w/read-optional.S" <<'ASM'
.text
.globl check_optional
.weak optional_feature
check_optional:
    mov $-1,%r10
    stc
    mov optional_feature@GOTPCREL(%rip),%r10
    jnc error_optional
    test %r10,%r10
    jne error_optional
    movabs $optional_feature,%rax
    test %rax,%rax
    jne error_optional
    mov $optional_feature,%eax
    test %eax,%eax
    jne error_optional
    cmpq $0,optional_ptr(%rip)
    jne error_optional
    leaq optional_pc32(%rip),%rax
    movslq (%rax),%rdx
    add %rdx,%rax
    jne error_optional
    leaq optional_pc64(%rip),%rax
    mov (%rax),%rdx
    add %rdx,%rax
    jne error_optional
    mov $42,%eax
    ret
error_optional:
    mov $9,%eax
    ret
ASM
  cat >"$w/table-optional.S" <<'ASM'
.text
ret
.weak optional_feature
.section .rodata,"a",@progbits
.p2align 3
.globl optional_ptr,optional_pc32,optional_pc64
optional_ptr: .quad optional_feature
optional_pc32: .long optional_feature - .
.p2align 3
optional_pc64: .quad optional_feature - .
ASM
  for item in start read table; do as --64 "$w/$item-optional.S" -o "$w/$item.o"; lock "$w/$item.o"; done
  readelf -Wr "$w/table.o" >"$w/optional-relocs"
  readelf -Wr "$w/read.o" | grep -E 'R_X86_64_REX_GOTPCRELX[[:space:]].*optional_feature'
  grep -E 'R_X86_64_PC32[[:space:]].*optional_feature' "$w/optional-relocs"
  grep -E 'R_X86_64_PC64[[:space:]].*optional_feature' "$w/optional-relocs"
  for section in ro rw; do
    if [[ $section == rw ]]; then
      sed 's/^\.section \.rodata,"a",@progbits$/.data/' "$w/table-optional.S" | as --64 -o "$w/table.o"
      lock "$w/table.o"
    fi
    emit --locked-exec-four "$w/optional-$section"
    emit --locked-exec-four "$w/optional-$section-replay"
    cmp "$w/optional-$section" "$w/optional-$section-replay"
    chmod +x "$w/optional-$section"
    status=0; run "$w/optional-$section" || status=$?
    test "$status" = 42
    echo "fixed ET_EXEC weak-zero GOT/PC32/PC64 ($section) returned 42 and replay matched"
  done
  # A relative reference to zero is not load-address independent.
  as --64 "$w/table-optional.S" -o "$w/table.o"; lock "$w/table.o"
  sed 's/^\.data$/.section .rodata,"a",@progbits/' "$w/data.S" | as --64 -o "$w/data.o"; lock "$w/data.o"
  reject --locked-rel-four
  echo 'ET_REL rejects PC-relative weak zero (unknown final load address)'
fi

if [[ ${CAO_TEST_COMMON:-0} == 1 ]]; then
  sed '/^cao_spark_provider:/a\    movabs $datum,%rax\n    test $15,%al\n    jne error\n    cmpq $0,(%rax)\n    jne error\n    movl $42,4(%rax)' "$w/start.S" | as --64 -o "$w/start.o"
  lock "$w/start.o"
  as --64 "$w/read.S" -o "$w/read.o"; lock "$w/read.o"
  # Recreate the original pointer table (prior negative appended a relocation).
  printf '.text\nret\n.section .rodata,"a",@progbits\n.p2align 3\n.globl ptr\nptr: .quad datum+4\n.comm datum,4,4\n' | as --64 -o "$w/table.o"; lock "$w/table.o"
  printf '.text\nret\n.comm datum,16,16\n' | as --64 -o "$w/data.o"; lock "$w/data.o"
  emit --locked-exec-four "$w/common"
  emit --locked-exec-four "$w/common-replay"
  cmp "$w/common" "$w/common-replay"
  chmod +x "$w/common"
  for attempt in 1 2; do
    status=0; run "$w/common" || status=$?
    test "$status" = 42
  done
  reject --locked-rel-four
  echo 'fixed ET_EXEC COMMON: merged aligned BSS and absolute references run twice, ET_REL refused'
fi

if [[ ${CAO_TEST_SIZE:-0} == 1 ]]; then
  cat >"$w/start-size.S" <<'ASM'
.text
.globl cao_spark_provider
.type cao_spark_provider,@function
cao_spark_provider:
    call size_check
    mov %eax,%edi
    mov $60,%eax
    syscall
ASM
  cat >"$w/read-size.S" <<'ASM'
.text
.globl size_check
size_check:
    mov $0,%eax
    .reloc .-4,R_X86_64_SIZE32,recorded_data+38
    cmp $42,%eax
    jne bad
    movabs $0,%r10
    .reloc .-8,R_X86_64_SIZE64,recorded_data+0x7fffffffffffffff
    movabs $0x8000000000000003,%r11
    cmp %r10,%r11
    jne bad
    cmpl $4,table(%rip)
    jne bad
    ret
bad:
    mov $3,%eax
    ret
ASM
  cat >"$w/table-size.S" <<'ASM'
.text
ret
.section .rodata,"a",@progbits
.globl table
table: .long 0
.reloc table,R_X86_64_SIZE32,recorded_data
ASM
  cat >"$w/data-size.S" <<'ASM'
.text
ret
.section .rodata,"a",@progbits
.globl recorded_data
.type recorded_data,@object
recorded_data: .long 123
.size recorded_data,4
ASM
  for item in start read table data; do as --64 "$w/$item-size.S" -o "$w/$item.o"; lock "$w/$item.o"; done
  readelf -Wr "$w/read.o" | grep -E 'R_X86_64_SIZE(32|64)'
  emit --locked-exec-four "$w/size-app"
  emit --locked-exec-four "$w/size-replay"
  cmp "$w/size-app" "$w/size-replay"
  chmod +x "$w/size-app"
  status=0; run "$w/size-app" || status=$?
  test "$status" = 42
  # The resolved size is independent of load address, including ET_REL.
  emit --locked-rel-four "$w/size-rel.o"
  ld -e cao_spark_provider "$w/size-rel.o" -o "$w/size-rel-run"
  status=0; run "$w/size-rel-run" || status=$?
  test "$status" = 42
  echo 'ELF SIZE32/SIZE64 fixed ET_EXEC + independently linked ET_REL execute; full unsigned 64-bit result retained'
fi

if [[ ${CAO_TEST_ABS_SYMBOL:-0} == 1 ]]; then
  cat >"$w/start-abs.S" <<'ASM'
.text
.globl cao_spark_provider
.type cao_spark_provider,@function
cao_spark_provider:
    call absolute_check
    mov %eax,%edi
    mov $60,%eax
    syscall
.weak constant_weak
.set constant_weak,4
ASM
  cat >"$w/read-abs.S" <<'ASM'
.text
.globl absolute_check
absolute_check:
    mov $constant_abs+2,%eax
    cmp $42,%eax
    jne bad
    movabs $constant_high,%r10
    cmp $-1,%r10
    jne bad
    cmpq $-7,constant_table(%rip)
    jne bad
    cmpl $42,constant_table+8(%rip)
    jne bad
    ret
bad:
    mov $3,%eax
    ret
ASM
  cat >"$w/table-abs.S" <<'ASM'
.text
ret
.section .rodata,"a",@progbits
.globl constant_table
constant_table: .quad constant_signed
.long constant_weak
ASM
  # Reference separate weak and strong definitions; strong must win.
  cat >"$w/data-abs.S" <<'ASM'
.text
ret
.global constant_abs,constant_high,constant_signed,constant_weak
.set constant_abs,40
.set constant_high,-1
.set constant_signed,-7
.set constant_weak,42
ASM
  for item in start read table data; do as --64 "$w/$item-abs.S" -o "$w/$item.o"; lock "$w/$item.o"; done
  emit --locked-exec-four "$w/abs-symbol-app"
  emit --locked-exec-four "$w/abs-symbol-replay"
  cmp "$w/abs-symbol-app" "$w/abs-symbol-replay"
  chmod +x "$w/abs-symbol-app"
  status=0; run "$w/abs-symbol-app" || status=$?
  test "$status" = 42
  emit --locked-rel-four "$w/abs-symbol-rel.o"
  ld -e cao_spark_provider "$w/abs-symbol-rel.o" -o "$w/abs-symbol-rel-run"
  status=0; run "$w/abs-symbol-rel-run" || status=$?
  test "$status" = 42
  ld -e cao_spark_provider "$w/start.o" "$w/read.o" "$w/table.o" "$w/data.o" -o "$w/abs-symbol-gnu"
  status=0; run "$w/abs-symbol-gnu" || status=$?
  test "$status" = 42
  sed 's/^\.weak constant_weak$/.global constant_weak/' "$w/start-abs.S" | as --64 -o "$w/start.o"
  lock "$w/start.o"; reject --locked-exec-four
  # A constant cannot be the ABI code entry, even if its value is small.
  sed 's/^cao_spark_provider:$/\.set cao_spark_provider,0\nother_start:/' "$w/start-abs.S" | as --64 -o "$w/start.o"
  lock "$w/start.o"; reject --locked-exec-four
  echo 'SHN_ABS fixed ET_EXEC, independently linked ET_REL and GNU reference execute; absolute ABI entry refused'
fi

if [[ ${CAO_TEST_ABS_NARROW:-0} == 1 ]]; then
  cat >"$w/start-narrow.S" <<'ASM'
.text
.globl cao_spark_provider
.type cao_spark_provider,@function
cao_spark_provider:
    call narrow_check
    mov %eax,%edi
    mov $60,%eax
    syscall
ASM
  cat >"$w/read-narrow.S" <<'ASM'
.text
.globl narrow_check
narrow_check:
    mov $constant8,%al
    cmp $255,%al
    jne bad
    mov $constant16,%ax
    cmp $-32768,%ax
    jne bad
    cmpb $255,narrow_table(%rip)
    jne bad
    cmpw $-32768,narrow_table+1(%rip)
    jne bad
    cmpb $-128,narrow_table+3(%rip)
    jne bad
#ifdef IMAGE_ADDRESS
    lea narrow_address(%rip),%rax
    sub $0x400000,%rax
    movzwq narrow_table+4(%rip),%rdx
    cmp %rdx,%rax
    jne bad
#endif
    mov $42,%eax
    ret
bad:
    mov $3,%eax
    ret
ASM
  cat >"$w/table-narrow.S" <<'ASM'
.text
ret
.section .rodata,"a",@progbits
.globl narrow_table
.weak optional_narrow
narrow_table: .byte constant8
.word constant16
.byte optional_narrow-128
#ifdef IMAGE_ADDRESS
.word narrow_address-0x400000
#endif
ASM
  cat >"$w/data-narrow.S" <<'ASM'
.text
ret
.global constant8,constant16
.set constant8,255
.set constant16,-32768
.section .rodata,"a",@progbits
.global narrow_address
narrow_address: .byte 42
ASM
  for mode in image constant; do
    opts=(); [[ $mode == image ]] && opts=(-DIMAGE_ADDRESS)
    for item in start read table data; do
      cc -E -P -x assembler-with-cpp "${opts[@]}" "$w/$item-narrow.S" | as --64 -o "$w/$item.o"
      lock "$w/$item.o"
    done
    emit --locked-exec-four "$w/narrow-$mode"
    emit --locked-exec-four "$w/narrow-$mode-replay"
    cmp "$w/narrow-$mode" "$w/narrow-$mode-replay"
    chmod +x "$w/narrow-$mode"
    status=0; run "$w/narrow-$mode" || status=$?
    test "$status" = 42
    if [[ $mode == image ]]; then
      reject --locked-rel-four
    else
      emit --locked-rel-four "$w/narrow-rel.o"
      ld -e cao_spark_provider "$w/narrow-rel.o" -o "$w/narrow-rel-run"
      status=0; run "$w/narrow-rel-run" || status=$?
      test "$status" = 42
      ld -e cao_spark_provider "$w/start.o" "$w/read.o" "$w/table.o" "$w/data.o" -o "$w/narrow-gnu"
      status=0; run "$w/narrow-gnu" || status=$?
      test "$status" = 42
    fi
  done
  echo 'ABS8/ABS16 fixed image address + constants, ET_REL constants independently linked, GNU reference all return 42; prelink image address refused'
fi
