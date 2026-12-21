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
