#!/bin/bash
# SPDX-License-Identifier: MIT
# Count-independent direct ELF output; the compiler/assembler are only fixture tools.
set -euo pipefail
cd "$(dirname "$0")/../.."; R=$PWD
w=$(mktemp -d);trap 'rm -rf "$w"' EXIT
n=$R/native-toolchain/experimental/linux-x64
t=$R/native-toolchain/linux-x64
run(){ env -i PATH=/nonexistent "$@"; }
cp examples/native/static-provider.caobind "$w/bind"
cp examples/native/provider/spark.tsv "$w/abi"
s=$R/examples/native/static-provider.cao
run "$n/cao-abi-envelope" "$t" "$w/abi" "$w/id" >"$w/carrier"
run "$n/cao-sha256" "$t" "$w/abi" >"$w/digest"
run "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$w/id" >"$w/abi.lock"
lock(){ run "$n/cao-sha256" "$t" "$1" --emit-object-lock "$w/id" "$w/digest" >"$1.lock"; }
cat >"$w/0.S" <<'ASM'
.text
.global cao_spark_provider
.type cao_spark_provider,@function
cao_spark_provider:
    xor %eax,%eax
    call f1
    mov %eax,%edi
    mov $60,%eax
    syscall
ASM
for i in 1 2 3 4 5 6; do
 printf '.text\n.globl f%d\nf%d: add $5,%%eax\n jmp f%d\n' "$i" "$i" "$((i+1))" >"$w/$i.S"
done
cat >"$w/7.S" <<'ASM'
.text
.globl f7
f7:
    add count(%rip),%eax
    ret
.section .rodata,"a",@progbits
.p2align 3
count: .long 12
ASM
a=()
for i in {0..7};do as --64 "$w/$i.S" -o "$w/$i.o";lock "$w/$i.o"; a+=("$w/$i.o" "$w/$i.o.lock");done
emit(){ run "$n/cao-two-object" "$1" "$R" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "${a[@]}" cao_spark_provider >"$2"; }
emit --locked-exec-many "$w/exe"; emit --locked-exec-many "$w/exe2";cmp "$w/exe" "$w/exe2";chmod +x "$w/exe"
rc=0;run "$w/exe" || rc=$?;test "$rc" = 42
emit --locked-rel-many "$w/rel.o";emit --locked-rel-many "$w/rel2.o";cmp "$w/rel.o" "$w/rel2.o"
# Independent fixture oracle verifies native ET_REL can be linked and run.
ld -e cao_spark_provider "$w/rel.o" -o "$w/rel-exe";rc=0;run "$w/rel-exe"||rc=$?;test "$rc" = 42
# Actual writable storage and cross-object BSS, same exit 42 on fresh runs.
sed 's/.section .rodata,"a",@progbits/.data/;s/count: .long 12/count: .long 11/' "$w/7.S" >"$w/7rw.S"
sed -i '/f7:/a\    incl counter(%rip)\n    add counter(%rip),%eax' "$w/7rw.S"
printf '\n.bss\n.p2align 3\ncounter: .zero 8\n' >>"$w/7rw.S"
as --64 "$w/7rw.S" -o "$w/7.o";lock "$w/7.o"
emit --locked-exec-many "$w/rw";chmod +x "$w/rw"
for i in 1 2;do rc=0;run "$w/rw"||rc=$?;test "$rc" = 42;done
readelf -lW "$w/rw" |grep -E 'LOAD.* RW +0x1000'
if emit --locked-rel-many "$w/failed";then exit 1;fi
test ! -s "$w/failed"
echo '8-object ET_EXEC and ET_REL actual exit 42, deterministic replay; fixed writable/BSS exit 42, relocatable RW refused'
