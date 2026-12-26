#!/bin/bash
# SPDX-License-Identifier: MIT
# Fixtures assembled independently, all app construction runs native/empty PATH.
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
.weak optional_data,optional_fn
.symver optional_data,optional_data@CAO_WEAK_1
.symver optional_fn,optional_fn@CAO_WEAK_1
.type optional_data,@object
.type optional_fn,@function
cao_external_bias:
 push %rbx
 call first_cao
 mov %eax,%ebx
 mov optional_data@GOTPCREL(%rip),%rax
 test %rax,%rax
 jz 1f
 add (%rax),%ebx
1:
 mov optional_fn@GOTPCREL(%rip),%rax
 test %rax,%rax
 jz 2f
 call *%rax
 add %eax,%ebx
2:
 mov %ebx,%eax
 pop %rbx
 ret
ASM
as --64 -mrelax-relocations=no "$w/helper.S" -o "$w/helper.o"
as --64 verification/dynamic-auto/bridge.S -o "$w/bridge.o"
as --64 verification/two-object-ro/spark.S -o "$w/spark.o"
for f in spark helper bridge;do lock "$w/$f.o";done
args=("$w/spark.o" "$w/spark.o.lock" "$w/helper.o" "$w/helper.o.lock" "$w/bridge.o" "$w/bridge.o.lock" cao_spark_provider)
cat >"$w/lib.c" <<'SRC'
int first_cao(int x){(void)x;return 4;}
int anchor=1;
#ifdef WITH_OPTIONAL
int optional_data=3;
int optional_fn(void){return 5;}
#endif
SRC
printf 'CAO_WEAK_1 { global: optional_fn; optional_data; anchor; };\n' >"$w/version"
build_dso(){ cc -shared -nostdlib -fPIC -Wl,--hash-style=sysv,-soname,libcao_optional.so,-z,noseparate-code,--version-script,"$w/version" "$@" "$w/lib.c" -o "$w/libcao_optional.so";python3 verification/dynamic-versioned/strip-sections.py "$w/libcao_optional.so"; }
build_dso -DWITH_OPTIONAL
pair=(--shared "$w/libcao_optional.so")
direct(){ local l=$1 output=$2;shift 2;run "$l/native-toolchain/experimental/linux-x64/cao-bound-schedule" --native-bound-many "$l" "$output" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "$@"; }
invoke(){ printf '\001' | env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" "$1"; }
expect(){ printf "$2" | cmp - <(invoke "$1"); }
direct "$L1" "$w/absent" "${args[@]}" "${pair[@]}"
expect "$w/absent" '\217\006\377\377'
readelf -sDW "$w/absent" | grep -E 'WEAK.*UND.*optional_(data|fn)' >"$w/weak-syms"
test "$(wc -l <"$w/weak-syms")" = 2
test "$(grep -c "@CAO_WEAK_1" "$w/weak-syms")" = 2
test "$(readelf -rWD "$w/absent" | grep -c GLOB_DAT)" = 3
test "$(readelf -dW "$w/absent" | grep -c NEEDED)" = 1
build_dso -DWITH_OPTIONAL
expect "$w/absent" '\217\006\377\377'
direct "$L2" "$w/present" "${args[@]}" "${pair[@]}"
cmp "$w/absent" "$w/present"
expect "$w/present" '\217\006\377\377'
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
 cmp "$w/managed/app" "$w/present";expect "$w/managed/app" '\217\006\377\377'
 echo 'Native pinned workspace matches direct weak imports.'
fi
# Old executable must also work when optional exports disappear.
build_dso
expect "$w/present" '\227\006\377\377'
if [[ -n $G1 ]];then
 if run "$G2/cao-workspace-build" --sdk-locked-bound-many "$G2" "$L2" "$w/reg" "$w/workspace" "$w/res/cao.resolved" "$w/stale" "$w/bind" "$w/abi" "$w/abi.lock" "${args[@]}" --shared-pin "$w/libcao_optional.so" "$pin";then exit 1;fi
 test ! -e "$w/stale"
fi
# Runtime optional symbols may vanish but the requested version node persists.
# Build-time absence must fail closed; there is no unversioned fallback.
if direct "$L2" "$w/bad-missing" "${args[@]}" "${pair[@]}";then exit 1;fi
test ! -e "$w/bad-missing"
# Same base names with an unrelated version do not satisfy the request.
sed -i s/CAO_WEAK_1/CAO_WEAK_2/g "$w/version"
build_dso -DWITH_OPTIONAL
if direct "$L2" "$w/bad-version" "${args[@]}" "${pair[@]}";then exit 1;fi
test ! -e "$w/bad-version"
# The version node is a real dependency, not a weak version requirement.
if invoke "$w/present" >"$w/bad-runtime" 2>"$w/runtime-error";then exit 1;fi
test ! -s "$w/bad-runtime"
grep -q 'CAO_WEAK_1' "$w/runtime-error"
sed -i s/CAO_WEAK_2/CAO_WEAK_1/g "$w/version"
build_dso -DWITH_OPTIONAL
# A strong/weak mismatch on the exact version is refused.
printf '.text\n.globl force_strong\n.symver optional_fn,optional_fn@CAO_WEAK_1\nforce_strong: mov optional_fn@GOTPCREL(%%rip),%%rax; ret\n' | as --64 -mrelax-relocations=no -o "$w/mixed.o"
lock "$w/mixed.o"
if direct "$L2" "$w/bad-mixed" "${args[@]:0:6}" "$w/mixed.o" "$w/mixed.o.lock" cao_spark_provider "${pair[@]}";then exit 1;fi
test ! -e "$w/bad-mixed"
# Direct call of a versioned weak data symbol remains refused.
sed 's/mov optional_fn@GOTPCREL(%rip),%rax/call optional_data\n mov $0,%rax/' "$w/helper.S" | as --64 -o "$w/bad.o"
lock "$w/bad.o"
bad=("${args[@]}");bad[2]=$w/bad.o;bad[3]=$w/bad.o.lock
if direct "$L2" "$w/bad-call" "${bad[@]}" "${pair[@]}";then exit 1;fi
test ! -e "$w/bad-call"
printf 'int first_cao(int x){return 4;} int anchor=1; int optional_data(void){return 3;} int optional_fn(void){return 5;}\n' >"$w/wrong.c"
cc -shared -nostdlib -fPIC -Wl,--hash-style=sysv,-soname,libcao_optional.so,--version-script,"$w/version" "$w/wrong.c" -o "$w/libcao_optional.so"
if direct "$L2" "$w/bad-type" "${args[@]}" "${pair[@]}";then exit 1;fi
test ! -e "$w/bad-type"
# Select a hidden (non-default) version in the presence of a newer default.
cat >"$w/aliases.c" <<'SRC'
int first_cao(int x){return 4;}
int old_data=3,new_data=99;
int old_fn(void){return 5;} int new_fn(void){return 99;}
__asm__(".symver old_data,optional_data@CAO_WEAK_1");
__asm__(".symver new_data,optional_data@@CAO_WEAK_2");
__asm__(".symver old_fn,optional_fn@CAO_WEAK_1");
__asm__(".symver new_fn,optional_fn@@CAO_WEAK_2");
SRC
printf 'CAO_WEAK_1 {}; CAO_WEAK_2 {} CAO_WEAK_1;\n' >"$w/version"
cc -shared -nostdlib -fPIC -Wl,--hash-style=sysv,-soname,libcao_optional.so,--version-script,"$w/version" "$w/aliases.c" -o "$w/libcao_optional.so"
python3 verification/dynamic-versioned/strip-sections.py "$w/libcao_optional.so"
direct "$L2" "$w/nondefault" "${args[@]}" "${pair[@]}"
cmp "$w/present" "$w/nondefault"
expect "$w/nondefault" '\217\006\377\377'
cat "$w/weak-syms"
echo 'Explicit version weak GOT data/function: present and runtime absent (version retained); non-default version, strict pinned match, five build refusals and one loader refusal.'
