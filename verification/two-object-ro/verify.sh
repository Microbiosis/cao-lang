#!/bin/bash
set -eu
cd "${1:-.}"
w=$(mktemp -d)
trap 'rm -rf -- "$w"' EXIT
n=$PWD/native-toolchain/experimental/linux-x64
t=$PWD/native-toolchain/linux-x64
src=$PWD/examples/native/static-provider.cao
sed 's/1\.0\.0/1.0.10/g' examples/native/provider/spark.tsv >"$w/abi"
sed 's/1\.0\.0/1.0.10/g' examples/native/static-provider.caobind >"$w/bind"
run() { env -i PATH=/nonexistent "$@"; }
digest="$w/digest"
run "$n/cao-sha256" "$t" "$w/abi" >"$digest"
run "$n/cao-abi-envelope" "$t" "$w/abi" "$w/identity" >"$w/carrier"
id="$w/identity"
run "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$id" >"$w/abi.lock"
lock() { run "$n/cao-sha256" "$t" "$1" --emit-object-lock "$id" "$digest" >"$1.lock"; }
build() { run "$n/cao-bound-schedule" --native-bound-two "$PWD" "$w/$1" "$src" "$w/bind" "$w/abi" "$w/abi.lock" "$w/spark.o" "${3:-$w/spark.o.lock}" "$w/$2.o" "$w/$2.o.lock" cao_spark_provider; }
as --64 verification/two-object-ro/spark.S -o "$w/spark.o"; lock "$w/spark.o"
as --64 verification/two-object-ro/helper.S -o "$w/helper.o"; lock "$w/helper.o"
build app helper
sed "s/.p2align 4/.p2align 5/" verification/two-object-ro/helper.S >"$w/overalign.S"
as --64 "$w/overalign.S" -o "$w/overalign.o"; lock "$w/overalign.o"
if build rejected_align overalign; then exit 1; fi
test ! -e "$w/rejected_align"
cp verification/two-object-ro/helper.S "$w/duplicate.S"
printf '\n.section .rodata,"a",@progbits\n.global cao_ro_bias\ncao_ro_bias:\n.long 9\n' >>"$w/duplicate.S"
as --64 "$w/duplicate.S" -o "$w/duplicate.o"; lock "$w/duplicate.o"
if build rejected_duplicate duplicate; then exit 1; fi
test ! -e "$w/rejected_duplicate"
test "$(printf '\1' |run "$w/app"|od -An -tx1 | tr -d " \n")" = 0c06ffff
sed 's/.long 3/.long 0/' verification/two-object-ro/spark.S >"$w/zero.S"
as --64 "$w/zero.S" -o "$w/spark.o"; lock "$w/spark.o"
build zero helper
test "$(printf '\1' |run "$w/zero"|od -An -tx1 | tr -d " \n")" = 8106ffff
cat >"$w/plt.S" <<'ASM'
.intel_syntax noprefix
.text
.global cao_test_bias
cao_test_bias:
    .byte 0x03,0x05
displacement:
    .long 0
    .reloc displacement, R_X86_64_PLT32, cao_ro_bias-4
    jmp cao_post_bias
ASM
as --64 "$w/plt.S" -o "$w/plt.o"; lock "$w/plt.o"
if build plt_data plt; then exit 1; fi
test ! -e "$w/plt_data"
if build bad helper "$w/helper.o.lock"; then exit 1; fi
test ! -e "$w/bad"
sed 's/\.rodata,"a"/.rodata,"aw"/' verification/two-object-ro/spark.S >"$w/writable.S"
as --64 "$w/writable.S" -o "$w/spark.o"; lock "$w/spark.o"
if build writable helper; then exit 1; fi
test ! -e "$w/writable"
as --64 verification/two-object-fresh/spark.S -o "$w/spark.o"; lock "$w/spark.o"
if build missing helper; then exit 1; fi
test ! -e "$w/missing"
as --64 verification/two-object-fresh/helper.S -o "$w/old.o"; lock "$w/old.o"
build old old
test "$(printf '\1' |run "$w/old"|od -An -tx1 | tr -d " \n")" = 8106ffff
sha256sum "$w/app"
