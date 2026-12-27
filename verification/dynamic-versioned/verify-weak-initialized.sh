#!/bin/bash
# SPDX-License-Identifier: MIT
# Initialized weak RW pointer cells, mixed GOT, direct and indirect calls.
set -euo pipefail
[[ $# == 2 || $# == 4 ]]
L1=$(realpath "$1"); L2=$(realpath "$2")
G1= G2=;if [[ $# == 4 ]];then G1=$(realpath "$3"); G2=$(realpath "$4");fi
R=$(cd -- "$(dirname -- "$0")/../.." && pwd -P);cd "$R"
w=$(mktemp -d);trap 'rm -rf "$w"' EXIT
n=$L1/native-toolchain/experimental/linux-x64;t=$L1/native-toolchain/linux-x64
run(){ env -i PATH=/nonexistent "$@"; }
s=$R/examples/native/static-provider.cao
cp examples/native/static-provider.caobind "$w/bind"
cp examples/native/provider/spark.tsv "$w/abi"
run "$n/cao-sha256" "$t" "$w/abi" >"$w/digest"
run "$n/cao-abi-envelope" "$t" "$w/abi" "$w/id" >"$w/carrier"
run "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$w/id" >"$w/abi.lock"
lock(){ run "$n/cao-sha256" "$t" "$1" --emit-object-lock "$w/id" "$w/digest" >"$1.lock"; }
cat >"$w/helper.S" <<'ASM'
.text
.globl cao_external_bias
.type cao_external_bias,@function
.weak optional_data,optional_fn,tail_only
.type optional_data,@object
.type optional_fn,@function
.type tail_only,@function
cao_external_bias:
 push %rbx
 call first_cao
 mov %eax,%ebx
 mov data_ptr(%rip),%rax
 mov optional_data@GOTPCREL(%rip),%rcx
 cmp %rcx,%rax
 jne 9f
 test %rax,%rax
 jz 1f
 add (%rax),%ebx
1:
 mov fn_ptr(%rip),%rax
 mov optional_fn@GOTPCREL(%rip),%rcx
 cmp %rcx,%rax
 jne 9f
 test %rax,%rax
 jnz 3f
 cmpq $0,tail_ptr(%rip)
 jne 9f
 jmp 2f
3:
 call optional_fn
 add %eax,%ebx
 call *optional_fn@GOTPCREL(%rip)
 add %eax,%ebx
 call local_tail
 add %eax,%ebx
 call got_tail
 add %eax,%ebx
 # A pointer-only optional import: no GOT load or direct branch.
 mov tail_ptr(%rip),%rax
 test %rax,%rax
 jz 2f
 call *%rax
 add %eax,%ebx
2:
 mov %ebx,%eax
 pop %rbx
 ret
9:
 mov $1000,%eax
 pop %rbx
 ret
local_tail:
 jmp optional_fn
got_tail:
 jmp *optional_fn@GOTPCREL(%rip)
.data
.p2align 3
data_ptr: .quad optional_data
fn_ptr: .quad optional_fn
tail_ptr: .quad tail_only
ASM
cat >"$w/lib.c" <<'SRC'
int first_cao(int x){(void)x;return 4;}
int anchor=1;
#ifdef WITH_OPTIONAL
int optional_data=3;
int optional_fn(void){return 5;}
int tail_only(void){return 5;}
#endif
SRC
printf 'CAO_WEAK_1 { global: optional_fn; optional_data; tail_only; anchor; };\n' >"$w/version"
build_dso(){
 local flags=()
 if [[ ${CAO_WEAK_POINTER_VERSIONED:-0} == 1 ]];then flags=(-Wl,--version-script,"$w/version");fi
 cc -shared -nostdlib -fPIC -Wl,--hash-style=sysv,-soname,libcao_optional.so,-z,noseparate-code "${flags[@]}" "$@" "$w/lib.c" -o "$w/libcao_optional.so"
 python3 verification/dynamic-versioned/strip-sections.py "$w/libcao_optional.so"
}
if [[ ${CAO_WEAK_POINTER_VERSIONED:-0} == 1 ]];then
 sed -i '/^\.weak /a .symver optional_data,optional_data@CAO_WEAK_1\n.symver optional_fn,optional_fn@CAO_WEAK_1\n.symver tail_only,tail_only@CAO_WEAK_1' "$w/helper.S"
 build_dso -DWITH_OPTIONAL
else build_dso;fi
as --64 -mrelax-relocations=no "$w/helper.S" -o "$w/helper.o"
as --64 verification/dynamic-auto/bridge.S -o "$w/bridge.o"
as --64 verification/two-object-ro/spark.S -o "$w/spark.o"
for f in spark helper bridge;do lock "$w/$f.o";done
args=("$w/spark.o" "$w/spark.o.lock" "$w/helper.o" "$w/helper.o.lock" "$w/bridge.o" "$w/bridge.o.lock" cao_spark_provider)
pair=(--shared "$w/libcao_optional.so")
direct(){ local l=$1 output=$2;shift 2;run "$l/native-toolchain/experimental/linux-x64/cao-bound-schedule" --native-bound-many "$l" "$output" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "$@"; }
invoke(){ printf '\001' | env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" "$1"; }
expect(){ printf "$2" | cmp - <(invoke "$1"); }
direct "$L1" "$w/app" "${args[@]}" "${pair[@]}"
if [[ ${CAO_WEAK_POINTER_VERSIONED:-0} == 1 ]];then expect "$w/app" '\173\006\377\377';else expect "$w/app" '\227\006\377\377';fi
test "$(readelf -sDW "$w/app" | grep -cE 'FUNC.*WEAK.*UND.*(optional_fn|tail_only)')" = 2
test "$(readelf -rWD "$w/app" | grep -c GLOB_DAT)" = 4
readelf -rWD "$w/app" > "$w/rela"
test "$(grep -c 'R_X86_64_64 ' "$w/rela")" = 3
for symbol in optional_data optional_fn tail_only;do
 grep -E "R_X86_64_64 .* ${symbol}(@CAO_WEAK_1)? \+ 0$" "$w/rela"
done
build_dso -DWITH_OPTIONAL
expect "$w/app" '\173\006\377\377'
direct "$L2" "$w/again" "${args[@]}" "${pair[@]}"
cmp "$w/app" "$w/again"
# Default assembler relaxed GOTPCRELX branch encoding must behave identically.
as --64 "$w/helper.S" -o "$w/relax.o";lock "$w/relax.o"
relaxed=("${args[@]}");relaxed[2]=$w/relax.o;relaxed[3]=$w/relax.o.lock
direct "$L2" "$w/relaxed" "${relaxed[@]}" "${pair[@]}"
expect "$w/relaxed" '\173\006\377\377'
# PC32 and PLT32 are accepted for the same canonical call/jump opcode.
python3 - "$w/helper.o" "$w/pc32.o" <<'PYCODE'
import struct,sys
from pathlib import Path
b=bytearray(Path(sys.argv[1]).read_bytes())
sh=struct.unpack_from('<Q',b,40)[0];n=struct.unpack_from('<H',b,60)[0]
hits=0
for i in range(n):
    p=sh+64*i
    if struct.unpack_from('<I',b,p+4)[0]!=4:continue
    off,size=struct.unpack_from('<QQ',b,p+24)
    for k in range(off,off+size,24):
        if struct.unpack_from('<I',b,k+8)[0]==4:
            struct.pack_into('<I',b,k+8,2);hits+=1
assert hits>=3
Path(sys.argv[2]).write_bytes(b)
PYCODE
lock "$w/pc32.o"
pc=("${args[@]}");pc[2]=$w/pc32.o;pc[3]=$w/pc32.o.lock
direct "$L2" "$w/pc32" "${pc[@]}" "${pair[@]}"
expect "$w/pc32" '\173\006\377\377'

if [[ -n $G1 ]];then
 mkdir -p "$w/pkg/fragments";cp "$R/LICENSE" "$w/pkg/LICENSE";cp "$s" "$w/pkg/fragments/app.cao"
 printf 'CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n' >"$w/pkg/cao.index"
 run "$G1/cao-workspace-build" --sdk-pack "$G1" "$w/pkg" "$w/pkg/cao.index" "$w/pkg/cao.package"
 pin=$(run "$G1/cao-integrity" sha256 "$w/pkg/cao.package")
 run "$G1/cao-workspace-build" --sdk-registry "$G1" "$w/reg" "$w/pkg" "$pin" -
 printf 'CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n' >"$w/workspace"
 run "$G1/cao-workspace-range" "$G1/cao-workspace-replay" "$G1/cao-integrity" "$w/reg" "$w/workspace" "$w/res"
 pin=$(run "$G2/cao-integrity" sha256 "$w/libcao_optional.so")
 run "$G2/cao-workspace-build" --sdk-locked-bound-many "$G2" "$L2" "$w/reg" "$w/workspace" "$w/res/cao.resolved" "$w/managed" "$w/bind" "$w/abi" "$w/abi.lock" "${args[@]}" --shared-pin "$w/libcao_optional.so" "$pin"
 cmp "$w/managed/app" "$w/again";expect "$w/managed/app" '\173\006\377\377'
fi
build_dso
expect "$w/app" '\227\006\377\377';expect "$w/relaxed" '\227\006\377\377';expect "$w/pc32" '\227\006\377\377'
if [[ -n $G1 ]];then
 if run "$G2/cao-workspace-build" --sdk-locked-bound-many "$G2" "$L2" "$w/reg" "$w/workspace" "$w/res/cao.resolved" "$w/stale" "$w/bind" "$w/abi" "$w/abi.lock" "${args[@]}" --shared-pin "$w/libcao_optional.so" "$pin";then exit 1;fi
 test ! -e "$w/stale"
fi
if [[ ${CAO_WEAK_POINTER_VERSIONED:-0} == 1 ]];then
 if direct "$L2" "$w/bad-missing" "${args[@]}" "${pair[@]}";then exit 1;fi
 test ! -e "$w/bad-missing"
fi
build_dso -DWITH_OPTIONAL
# Wrong target type and noncanonical branch addends reject before publication.
for variant in data addend;do
 if [[ $variant == data ]];then sed 's/call optional_fn$/call optional_data/' "$w/helper.S" >"$w/bad.S"
 else sed 's/call optional_fn$/call optional_fn+1/' "$w/helper.S" >"$w/bad.S";fi
 as --64 "$w/bad.S" -o "$w/bad-$variant.o";lock "$w/bad-$variant.o"
 bad=("${args[@]}");bad[2]=$w/bad-$variant.o;bad[3]=$w/bad-$variant.o.lock
 if direct "$L2" "$w/rejected-$variant" "${bad[@]}" "${pair[@]}";then exit 1;fi
 test ! -e "$w/rejected-$variant"
done
# Address cells must be typed, aligned, initialized RW, nonoverlapping,
# zero-filled and zero-addend even when the optional export is present.
for variant in addend weak-notype ro unaligned;do
 case "$variant" in
 addend) sed 's/\.quad optional_data$/\.quad optional_data+1/' "$w/helper.S";;
 weak-notype) sed '/^\.type tail_only,@function/d' "$w/helper.S";;
 ro) sed 's/^\.data$/.section .rodata,"a"/' "$w/helper.S";;
 unaligned) sed '/^data_ptr:/i .byte 0' "$w/helper.S";;
 esac | as --64 -o "$w/invalid-$variant.o"
 lock "$w/invalid-$variant.o";bad=("${args[@]}");bad[2]=$w/invalid-$variant.o;bad[3]=$w/invalid-$variant.o.lock
 if direct "$L2" "$w/invalid-$variant" "${bad[@]}" "${pair[@]}";then exit 1;fi
 test ! -e "$w/invalid-$variant"
done
python3 - "$w/helper.o" "$w/nonzero.o" "$w/overlap.o" <<'PYFIX'
import struct,sys
from pathlib import Path
b=Path(sys.argv[1]).read_bytes();off=struct.unpack_from('<Q',b,40)[0];n,st=struct.unpack_from('<HH',b,60)
rows=[struct.unpack_from('<IIQQQQIIQQ',b,off+64*i) for i in range(n)]
names=b[rows[st][4]:rows[st][4]+rows[st][5]]
def pos(name):return next(r[4] for r in rows if names[r[0]:].split(b'\0',1)[0]==name)
x=bytearray(b);x[pos(b'.data')]=1;Path(sys.argv[2]).write_bytes(x)
x=bytearray(b);struct.pack_into('<Q',x,pos(b'.rela.data')+24,0);Path(sys.argv[3]).write_bytes(x)
PYFIX
for variant in nonzero overlap;do
 lock "$w/$variant.o";bad=("${args[@]}");bad[2]=$w/$variant.o;bad[3]=$w/$variant.o.lock
 if direct "$L2" "$w/invalid-$variant" "${bad[@]}" "${pair[@]}";then exit 1;fi
 test ! -e "$w/invalid-$variant"
done
echo "Weak initialized pointer profile versioned=${CAO_WEAK_POINTER_VERSIONED:-0}: three initialized RW R_X86_64_64, direct/GOT CALL/JMP, pointer-only function, four GLOB_DAT slots, 7b06ffff and 9706ffff, exact dual output, malformed targets refused."
