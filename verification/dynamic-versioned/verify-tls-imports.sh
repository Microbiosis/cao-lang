#!/bin/bash
# SPDX-License-Identifier: MIT
# Native initial-exec TLS import tests. External as/ld only create test fixtures.
set -euo pipefail
[[ $# == 4 ]]
L1=$(realpath "$1");L2=$(realpath "$2");G1=$(realpath "$3");G2=$(realpath "$4")
R=$(cd -- "$(dirname -- "$0")/../.." && pwd -P);cd "$R"
w=$(mktemp -d);trap 'rm -rf "$w"' EXIT
n=$L1/native-toolchain/experimental/linux-x64;t=$L1/native-toolchain/linux-x64
run(){ env -i PATH=/nonexistent "$@"; }
s=$R/examples/native/static-provider.cao
cp examples/native/static-provider.caobind "$w/bind";cp examples/native/provider/spark.tsv "$w/abi"
run "$n/cao-sha256" "$t" "$w/abi" >"$w/digest"
run "$n/cao-abi-envelope" "$t" "$w/abi" "$w/id" >"$w/carrier"
run "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$w/id" >"$w/abi.lock"
lock(){ run "$n/cao-sha256" "$t" "$1" --emit-object-lock "$w/id" "$w/digest" >"$1.lock"; }
cat >"$w/helper.S" <<'ASM'
.text
.globl cao_external_bias
.type cao_external_bias,@function
.type tls_data,@tls_object
.type tls_zero,@tls_object
.type tls_choice,@tls_object
.symver tls_choice,cao_tls_choice@CAO_1
cao_external_bias:
 push %rbx
 call first_cao
 mov %eax,%ebx
 call get_tls
 mov tls_data@gottpoff(%rip),%rcx
 cmp %rcx,%rax
 jne 1f
 mov %fs:(%rcx),%eax
 add %eax,%ebx
 # Cross-object TLS identity and real writes through the same module slot.
 addl $1,%fs:(%rcx)
 call get_tls_value
 mov tls_data@gottpoff(%rip),%rcx
 cmp %fs:(%rcx),%eax
 jne 1f
 subl $1,%fs:(%rcx)
 mov tls_zero@gottpoff(%rip),%rcx
 cmpl $0,%fs:(%rcx)
 jne 1f
 movl $7,%fs:(%rcx)
 cmpl $7,%fs:(%rcx)
 jne 1f
 movl $0,%fs:(%rcx)
 mov tls_choice@gottpoff(%rip),%rcx
 add %fs:(%rcx),%ebx
 mov %ebx,%eax
 pop %rbx
 ret
1:
 mov $1000,%eax
 pop %rbx
 ret
ASM
cat >"$w/get.S" <<'ASM'
.text
.globl get_tls
.type get_tls,@function
get_tls:
 mov tls_data@gottpoff(%rip),%rax
 ret
.globl get_tls_value
.type get_tls_value,@function
get_tls_value:
 mov tls_data@gottpoff(%rip),%rax
 mov %fs:(%rax),%eax
 ret
.type tls_data,@tls_object
ASM
as --64 "$w/helper.S" -o "$w/helper.o"
as --64 "$w/get.S" -o "$w/get.o"
as --64 verification/dynamic-auto/bridge.S -o "$w/bridge.o"
as --64 verification/two-object-ro/spark.S -o "$w/spark.o"
for f in spark helper get bridge;do lock "$w/$f.o";done
args=("$w/spark.o" "$w/spark.o.lock" "$w/helper.o" "$w/helper.o.lock" "$w/get.o" "$w/get.o.lock" "$w/bridge.o" "$w/bridge.o.lock" cao_spark_provider)
build_dso(){
 cat >"$w/a.S" <<ASM
.text
.globl first_cao
.type first_cao,@function
first_cao: mov \$$1,%eax; ret
.section .tdata,"awT",@progbits
.globl tls_data
.type tls_data,@tls_object
tls_data: .long 3
.size tls_data,4
.section .tbss,"awT",@nobits
.globl tls_zero
.type tls_zero,@tls_object
tls_zero: .zero 4
.size tls_zero,4
ASM
 cat >"$w/b.S" <<'ASM'
.section .tdata,"awT",@progbits
.globl old_tls
.type old_tls,@tls_object
old_tls: .long 5
.size old_tls,4
.symver old_tls,cao_tls_choice@CAO_1
.globl new_tls
.type new_tls,@tls_object
new_tls: .long 99
.size new_tls,4
.symver new_tls,cao_tls_choice@@CAO_2
ASM
 printf 'CAO_1 { global: cao_tls_choice; };\nCAO_2 { global: cao_tls_choice; local: old_tls; new_tls; } CAO_1;\n' >"$w/version"
 as --64 "$w/a.S" -o "$w/a.o";as --64 "$w/b.S" -o "$w/b.o"
 ld -shared --hash-style=gnu -soname libcao_tls_a.so -o "$w/libcao_tls_a.so" "$w/a.o"
 ld -shared --hash-style=sysv -soname libcao_tls_b.so --version-script "$w/version" -o "$w/libcao_tls_b.so" "$w/b.o"
 for f in a b;do python3 verification/dynamic-versioned/strip-sections.py "$w/libcao_tls_$f.so";done
}
build_dso 4
pair=(--shared "$w/libcao_tls_a.so" --shared "$w/libcao_tls_b.so")
direct(){ local l=$1 output=$2;shift 2;run "$l/native-toolchain/experimental/linux-x64/cao-bound-schedule" --native-bound-many "$l" "$output" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "$@"; }
invoke(){ printf '\001'|env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" "$1"; }
expect(){ printf "$2"|cmp - <(invoke "$1"); }
direct "$L1" "$w/g1" "${args[@]}" "${pair[@]}"
direct "$L2" "$w/g2" "${args[@]}" "${pair[@]}"
cmp "$w/g1" "$w/g2";expect "$w/g2" '\217\006\377\377'
readelf -rWD "$w/g2" >"$w/rel";cat "$w/rel"
test "$(grep -c R_X86_64_TPOFF64 "$w/rel")" = 3
test "$(grep -c R_X86_64_GLOB_DAT "$w/rel")" = 1
grep -E 'TPOFF64.*cao_tls_choice@CAO_1' "$w/rel"
readelf -sDW "$w/g2" | grep -E 'TLS.*GLOBAL.*UND'
readelf -dW "$w/g2" | grep STATIC_TLS
# Explicit lock/pin route uses the same native output.
mkdir -p "$w/pkg/fragments";cp LICENSE "$w/pkg/LICENSE";cp "$s" "$w/pkg/fragments/app.cao"
printf 'CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n' >"$w/pkg/cao.index"
run "$G1/cao-workspace-build" --sdk-pack "$G1" "$w/pkg" "$w/pkg/cao.index" "$w/pkg/cao.package"
pin=$(run "$G1/cao-integrity" sha256 "$w/pkg/cao.package")
run "$G1/cao-workspace-build" --sdk-registry "$G1" "$w/reg" "$w/pkg" "$pin" -
printf 'CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n' >"$w/workspace"
run "$G1/cao-workspace-range" "$G1/cao-workspace-replay" "$G1/cao-integrity" "$w/reg" "$w/workspace" "$w/res"
pins=();for f in a b;do path="$w/libcao_tls_$f.so";pins+=(--shared-pin "$path" "$(run "$G2/cao-integrity" sha256 "$path")");done
run "$G2/cao-workspace-build" --sdk-locked-bound-many "$G2" "$L2" "$w/reg" "$w/workspace" "$w/res/cao.resolved" "$w/managed" "$w/bind" "$w/abi" "$w/abi.lock" "${args[@]}" "${pins[@]}"
cmp "$w/managed/app" "$w/g2";expect "$w/managed/app" '\217\006\377\377'
build_dso 5;expect "$w/g2" '\216\006\377\377'
# Mutate ELF RELA/encoding directly to verify independent parser rejections.
python3 - "$w/helper.o" "$w" <<'PY'
import struct,sys
from pathlib import Path
src=Path(sys.argv[1]).read_bytes();out=Path(sys.argv[2])
sh=struct.unpack_from('<Q',src,40)[0];n,st=struct.unpack_from('<HH',src,60)
headers=[struct.unpack_from('<IIQQQQIIQQ',src,sh+64*i) for i in range(n)]
names=src[headers[st][4]:headers[st][4]+headers[st][5]]
def header(name):return next(h for h in headers if names[h[0]:].split(b'\0')[0]==name)
rel=header(b'.rela.text');text=header(b'.text');sym=header(b'.symtab')
slots=[i for i in range(rel[4],rel[4]+rel[5],24) if struct.unpack_from('<I',src,i+8)[0]==22]
r=slots[0];p=struct.unpack_from('<Q',src,r)[0];si=struct.unpack_from('<I',src,r+12)[0]
def put(name,fn):
 b=bytearray(src);fn(b);(out/(name+'.o')).write_bytes(b)
put('bad-addend',lambda b:struct.pack_into('<q',b,r+16,0))
put('bad-opcode',lambda b:b.__setitem__(text[4]+p-2,0x8d))
put('bad-placeholder',lambda b:b.__setitem__(text[4]+p,1))
put('bad-model',lambda b:struct.pack_into('<I',b,r+8,19)) # TLSGD
put('bad-type',lambda b:b.__setitem__(sym[4]+24*si+4,0x11))
put('weak-tls',lambda b:b.__setitem__(sym[4]+24*si+4,0x26))
put('mixed',lambda b:struct.pack_into('<I',b,r+8,9)) # normal GOT
PY
for mode in bad-addend bad-opcode bad-placeholder bad-model bad-type weak-tls mixed;do
 lock "$w/$mode.o";bad=("${args[@]}");bad[2]=$w/$mode.o;bad[3]=$w/$mode.o.lock
 if direct "$L2" "$w/out-$mode" "${bad[@]}" "${pair[@]}";then exit 1;fi
 test ! -e "$w/out-$mode"
done
if direct "$L2" "$w/out-missing" "${args[@]}" --shared "$w/libcao_tls_a.so";then exit 1;fi
test ! -e "$w/out-missing"
if direct "$L2" "$w/out-explicit" "${args[@]}" --dynamic libcao_tls_a.so '~tls_data';then exit 1;fi
test ! -e "$w/out-explicit"
# Tamper PT_TLS memory extent while leaving dynamic symbol tables unchanged.
python3 - "$w/libcao_tls_a.so" "$w/bad-tls.so" <<'PY'
import struct,sys
from pathlib import Path
b=bytearray(Path(sys.argv[1]).read_bytes());p=struct.unpack_from('<Q',b,32)[0];n=struct.unpack_from('<H',b,56)[0]
i=next(p+56*j for j in range(n) if struct.unpack_from('<I',b,p+56*j)[0]==7)
struct.pack_into('<Q',b,i+40,1);Path(sys.argv[2]).write_bytes(b)
PY
if direct "$L2" "$w/out-bad-tls" "${args[@]}" --shared "$w/bad-tls.so" --shared "$w/libcao_tls_b.so";then exit 1;fi
test ! -e "$w/out-bad-tls"
echo 'Initial-exec TLS: four objects, two sectionless DSOs, three TPOFF64, initialized and zero-fill data, versioned TLS, read/write and cross-object identity, native locked workspace parity, upgrade 8f06ffff->8e06ffff, ten refusals.'
