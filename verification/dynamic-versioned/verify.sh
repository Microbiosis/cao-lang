#!/bin/bash
# SPDX-License-Identifier: MIT
# GNU as only constructs independently locked ELF fixtures.
set -euo pipefail
cd -- "$(dirname -- "$0")/../.."
r=$PWD
compiler=${1:-"$r/bootstrap/linux-x64/cao"}
w=$(mktemp -d)
trap 'rm -rf -- "$w"' EXIT
sdk=$w/sdk
mkdir -p "$sdk/stdlib"
cp -a "$r/native-toolchain" "$sdk/"
run_cao() { env -i PATH=/nonexistent "$@"; }
run_cao "$compiler" linux-x64 "$r/source/runtime/linux-x64-dynamic-bound.cao" "$w/emit"
run_cao "$w/emit" > "$w/rebuilt"
cmp "$w/rebuilt" "$sdk/native-toolchain/dynamic/linux-x64/cao-dyn-bound"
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
version=1.0.0
requirement=1.0.0
if [[ -n ${CAO_TEST_NATIVE_WORKSPACE_TOOLS:-} ]]; then
  version=1.0.0+native
  requirement='^1.0.0'
fi
printf 'CAO-INDEX\t1\npackage\tcao-check\t%s\nfile\tfragment\tapp\n' "$version" >"$w/pkg/cao.index"
run "$m" pack "$w/pkg" "$w/pkg/cao.index" "$w/pkg/cao.package"
printf 'CAO-REGISTRY\t1\npackage\tcao-check\t%s\tpkg\n' "$version" >"$w/cao.registry"
printf 'CAO-WORKSPACE\t1\nrequire\tcao-check\t%s\nuse\tcao-check\tfragment\tapp\n' "$requirement" >"$w/workspace"
if [[ -n ${CAO_TEST_NATIVE_WORKSPACE_TOOLS:-} ]]; then
  tools=$(cd -- "$CAO_TEST_NATIVE_WORKSPACE_TOOLS" && pwd -P)
  run "$tools/cao-workspace-range" "$tools/cao-workspace-replay" "$tools/cao-integrity" "$w" "$w/workspace" "$w/native"
  cp -- "$w/native/cao.resolved" "$w/workspace.lock"
  run "$m" deps-lock "$w" "$w/workspace" "$w/oracle.lock"
  cmp -- "$w/workspace.lock" "$w/oracle.lock"
  printf 'Native tagged range lock matches caolib; native-authored lock enters deps-exe.\n'
else
  run "$m" deps-lock "$w" "$w/workspace" "$w/workspace.lock"
fi
reject() { local path=$1 action=$2; shift 2; if "$action" "$path" "$@"; then exit 1; fi; test ! -e "$path"; }

cat verification/two-object-ro/spark.S verification/linux-x64-bound-writable/storage.inc | as --64 -o "$w/spark.o"
branch_got=${CAO_TEST_BRANCH_GOT:-0}
if [[ $branch_got == 1 ]]; then
  sed 's/call cao_external_bias/call *cao_external_bias@GOTPCREL(%rip)/' verification/dynamic-auto/bridge.S |
    as --64 -mrelax-relocations=no -o "$w/bridge.o"
  readelf -Wr "$w/bridge.o" | grep -E 'R_X86_64_GOTPCREL[[:space:]].*cao_external_bias'
else
  as --64 verification/dynamic-auto/bridge.S -o "$w/bridge.o"
fi
wide=()
expected_records=4
if [[ ${CAO_TEST_WIDE:-0} == 1 ]]; then wide=(-DWIDE); expected_records=8; fi
default_version=${CAO_TEST_DEFAULT_VERSION:-0}
weak_export=${CAO_TEST_WEAK_EXPORT:-0}
plain_got=${CAO_TEST_PLAIN_GOT:-0}
got_flags=()
if [[ $plain_got == 1 || $branch_got == 1 ]]; then
  plain_got=1
  got_flags=(-Wa,-mrelax-relocations=no)
fi
transfer="PLT32"
if [[ $branch_got == 1 ]]; then
  got_flags+=(-fno-plt)
  transfer='R_X86_64_GOTPCREL[[:space:]]'
fi
if [[ $default_version == 1 ]]; then
  wide+=(-DTEST_DEFAULT)
  if [[ ${CAO_TEST_IFUNC:-0} == 1 ]]; then echo "use distinct default and IFUNC modes" >&2; exit 2; fi
fi
if [[ $weak_export == 1 && ${CAO_TEST_IFUNC:-0} == 1 ]]; then
  echo 'use distinct weak and IFUNC modes' >&2; exit 2
fi
compile_provider(){
  local output=$1; shift
  cc -c -O2 -fPIC -fno-asynchronous-unwind-tables -fno-unwind-tables -fcf-protection=none \
    -fno-stack-protector "${wide[@]}" "${got_flags[@]}" "$@" verification/dynamic-versioned/provider.c -o "$output"
}
compile_provider "$w/helper.o"
readelf -Wr "$w/helper.o" >"$w/relocations"
grep -E "${transfer}.*first_cao" "$w/relocations"
grep -E "${transfer}.*second_cao" "$w/relocations"
if [[ $default_version == 1 ]]; then
  grep -E "${transfer}.*cao_choice -" "$w/relocations"
else
  grep -E "${transfer}.*cao_choice@CAO_1" "$w/relocations"
fi
if [[ $plain_got == 1 ]]; then
  grep -E 'R_X86_64_GOTPCREL[[:space:]].*external_value' "$w/relocations"
else
  grep -E 'REX_GOTPCRELX.*external_value' "$w/relocations"
fi
for f in spark helper bridge; do lock "$w/$f.o"; done
mode=three
objects=("$w/spark.o" "$w/spark.o.lock" "$w/helper.o" "$w/helper.o.lock" "$w/bridge.o" "$w/bridge.o.lock")
formal(){
  local outfile=$1; shift
  run "$n/cao-bound-schedule" "--native-bound-$mode" "$sdk" "$outfile" "$s" "$bind" "$abi" "$abi_lock" "${objects[@]}" cao_spark_provider "$@"
}
managed(){
  local outfile=$1; shift
  run "$m" deps-exe "$w" "$w/workspace" "$w/workspace.lock" "$sdk" "$outfile" "$bind" --provider-objects "$abi" "$abi_lock" "${objects[@]}" cao_spark_provider "$@"
}
strip_sections(){
  if [[ ${CAO_TEST_SECTIONLESS:-0} == 1 ]]; then
    python3 verification/dynamic-versioned/strip-sections.py "$1"
    readelf -hW "$1" | grep -E 'Number of section headers:[[:space:]]+0$'
  fi
}
build_a(){
  local weak_prefix=''
  if [[ $weak_export == 1 ]]; then weak_prefix='__attribute__((weak))'; fi
  cat >"$w/a.c" <<SRC
${weak_prefix:-} int first_cao(int x) { (void)x; return 1; }
int second_cao(int x) { return x+2; }
${weak_prefix:-} volatile int external_value = $1;
int fourth_cao(int x) { return x; }
int fifth_cao(int x) { return x; }
int sixth_cao(int x) { return x; }
int seventh_cao(int x) { return x; }
int eighth_cao(int x) { return x; }
SRC
  local soname=(-Wl,-soname,libcao_a.so)
  if [[ ${CAO_TEST_NO_SONAME:-0} == 1 ]]; then soname=(); fi
  cc -shared -nostdlib -fPIC -Wl,--hash-style=sysv "${soname[@]}" "$w/a.c" -o "$w/libcao_a.so"
  if [[ $weak_export == 1 ]]; then
    readelf --dyn-syms -W "$w/libcao_a.so" >"$w/weak-a"
    grep -E 'FUNC[[:space:]]+WEAK.*first_cao$' "$w/weak-a"
    grep -E 'OBJECT[[:space:]]+WEAK.*external_value$' "$w/weak-a"
  fi
  strip_sections "$w/libcao_a.so"
}
cat >"$w/b.c" <<'SRC'
#ifndef OLD_BIAS
#define OLD_BIAS 3
#endif
#ifdef TEST_IFUNC
static int old_body(int x) { return x+OLD_BIAS; }
typedef int (*choice)(int);
static choice resolve_old(void) { return old_body; }
int old_impl(int) __attribute__((ifunc("resolve_old")));
#else
int old_impl(int x) { return x+OLD_BIAS; }
#endif
#ifdef TEST_WEAK
__attribute__((weak))
#endif
int default_impl(int x) { return x+100; }
__asm__(".symver old_impl,cao_choice@CAO_1");
__asm__(".symver default_impl,cao_choice@@CAO_2");
SRC
printf 'CAO_1 { global: cao_choice; };\nCAO_2 { global: cao_choice; local: *; } CAO_1;\n' > "$w/ver.map"
b_soname=(-Wl,-soname,libcao_b.so)
if [[ ${CAO_TEST_NO_SONAME:-0} == 1 ]]; then b_soname=(); fi
build_b(){
  local flags=()
  if [[ ${CAO_TEST_IFUNC:-0} == 1 ]]; then flags=(-DTEST_IFUNC); fi
  if [[ $weak_export == 1 ]]; then flags+=(-DTEST_WEAK); fi
  cc -shared -nostdlib -fPIC "${b_soname[@]}" -Wl,--hash-style=gnu,--version-script,"$w/ver.map" "${flags[@]}" -DOLD_BIAS="$1" "$w/b.c" -o "$w/libcao_b.so"
  if [[ ${CAO_TEST_IFUNC:-0} == 1 ]]; then
    readelf --dyn-syms -W "$w/libcao_b.so" > "$w/ifunc-symbols"
    grep -E '(IFUNC|<OS specific>: 10).*cao_choice@CAO_1' "$w/ifunc-symbols"
  fi
  if [[ $weak_export == 1 ]]; then
    readelf --dyn-syms -W "$w/libcao_b.so" >"$w/weak-b"
    grep -E 'FUNC[[:space:]]+WEAK.*cao_choice@@CAO_2$' "$w/weak-b"
  fi
  strip_sections "$w/libcao_b.so"
}
build_b 3
build_a 6
pair=(--shared "$w/libcao_a.so" --shared "$w/libcao_b.so")
if [[ ${CAO_TEST_NO_SONAME:-0} == 1 ]]; then
  mkdir "$w/build-only" "$w/duplicate"
  cp "$w/libcao_a.so" "$w/build-only/libcao_a.so"
  cp "$w/libcao_a.so" "$w/duplicate/libcao_a.so"
  if readelf -dW "$w/build-only/libcao_a.so" | grep SONAME; then exit 1; fi
  pair[1]="$w/build-only/libcao_a.so"
  reject "$w/duplicate-fallback" formal "${pair[@]}" --shared "$w/duplicate/libcao_a.so"
fi
formal "$w/direct" "${pair[@]}"
managed "$w/managed" "${pair[@]}"
cmp "$w/direct" "$w/managed"
if [[ $branch_got == 1 ]]; then
  # Keep the otherwise valid GCC object and change only the canonical addend
  # of a control-transfer relocation. The old lock and a fresh lock must
  # both refuse it, for different reasons.
  python3 - "$w/helper.o" "$w/wrong-branch-addend.o" <<'PYBADBRANCH'
from pathlib import Path
import struct
import sys
src,out=map(Path,sys.argv[1:])
data=bytearray(src.read_bytes())
sh,=struct.unpack_from('<Q',data,40)
count,=struct.unpack_from('<H',data,60)
found=False
for i in range(count):
    s=struct.unpack_from('<IIQQQQIIQQ',data,sh+64*i)
    if s[1]!=4:continue
    target=struct.unpack_from('<IIQQQQIIQQ',data,sh+64*s[7])
    for at in range(s[4],s[4]+s[5],24):
        where,info,addend=struct.unpack_from('<QQq',data,at)
        if info&0xffffffff==9 and addend==-4 and where>=2 and data[target[4]+where-2:target[4]+where] in (b'\xff\x15',b'\xff\x25'):
            struct.pack_into('<q',data,at+16,-3)
            found=True
            break
    if found:break
assert found
out.write_bytes(data)
PYBADBRANCH
  keep=( "${objects[@]}" )
  objects[2]=$w/wrong-branch-addend.o
  reject "$w/plain-indirect-stale-lock" formal "${pair[@]}"
  lock "$w/wrong-branch-addend.o"
  objects[3]=$w/wrong-branch-addend.o.lock
  reject "$w/plain-indirect-unsupported-addend" formal "${pair[@]}"
  objects=( "${keep[@]}" )
fi
if [[ $weak_export == 1 ]]; then
  printf 'int first_cao(int x) { return x; }\n' >"$w/strong.c"
  cc -shared -nostdlib -fPIC -Wl,-soname,libcao_strong.so "$w/strong.c" -o "$w/libcao_strong.so"
  strip_sections "$w/libcao_strong.so"
  reject "$w/weak-strong-ambiguous" formal "${pair[@]}" --shared "$w/libcao_strong.so"
  reject "$w/weak-strong-ambiguous-managed" managed "${pair[@]}" --shared "$w/libcao_strong.so"
  reject "$w/strong-weak-ambiguous" formal --shared "$w/libcao_strong.so" "${pair[@]}"
  compile_provider "$w/undefined-weak.o" -DTEST_WEAK_UNDEFINED
  lock "$w/undefined-weak.o"
  keep=( "${objects[@]}" )
  objects[2]=$w/undefined-weak.o; objects[3]=$w/undefined-weak.o.lock
  reject "$w/undefined-weak" formal "${pair[@]}"
  reject "$w/undefined-weak-managed" managed "${pair[@]}"
  objects=( "${keep[@]}" )
fi
readelf -dW "$w/direct" >"$w/dynamic"
grep -E 'VERNEED|VERSYM' "$w/dynamic"
if [[ ${CAO_TEST_NO_SONAME:-0} == 1 ]]; then
  grep -F 'Shared library: [libcao_a.so]' "$w/dynamic"
  if grep -F "$w/build-only" "$w/dynamic"; then exit 1; fi
  mv "$w/build-only/libcao_a.so" "$w/build-only/libcao_a.saved"
fi
test "$(readelf -rWD "$w/direct" | grep -c GLOB_DAT)" = "$expected_records"
invoke(){ printf '\001' | env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" "$1"; }
expect(){ printf "$2" >"$w/expected"; invoke "$1" | tee "$w/actual" | cmp "$w/expected" - || { od -An -tx1 "$w/actual"; return 1; }; }
if [[ $default_version == 1 ]]; then
  expect "$w/direct" '\056\006\377\377'
  expect "$w/managed" '\056\006\377\377'
  readelf -rWD "$w/direct" >"$w/linked-versions"
  grep -E 'GLOB_DAT.*cao_choice@CAO_2' "$w/linked-versions"
else
  expect "$w/direct" '\217\006\377\377'
  expect "$w/managed" '\217\006\377\377'
fi
if [[ ${CAO_TEST_IFUNC:-0} == 1 ]]; then
  sha256sum "$w/direct" "$w/managed" > "$w/ifunc-apps"
  build_b 4
  expect "$w/direct" '\216\006\377\377'
  expect "$w/managed" '\216\006\377\377'
  sha256sum -c "$w/ifunc-apps"
  build_b 3
  printf 'Versioned GNU IFUNC resolved by the runtime loader; replacement changed only the runtime result.\n'
fi
build_a 7
if [[ $default_version == 1 ]]; then
  expect "$w/direct" '\055\006\377\377'
else
  expect "$w/direct" '\216\006\377\377'
fi
if [[ ${CAO_TEST_NO_SONAME:-0} == 1 ]]; then
  mv "$w/build-only/libcao_a.saved" "$w/build-only/libcao_a.so"
  printf 'No SONAME: basename dependency found a replacement outside the build directory.\n'
fi
if [[ ${CAO_TEST_WIDE:-0} == 1 ]]; then
  compile_provider "$w/too-many.o" -DTOO_WIDE
  lock "$w/too-many.o"
  keep=( "${objects[@]}" )
  objects[2]=$w/too-many.o; objects[3]=$w/too-many.o.lock
  # The former ninth-import refusal was an artificial capacity guard.
  # Keep the real ninth versioned/ordinary call live and verify both paths.
  formal "$w/ninth-import" "${pair[@]}"
  managed "$w/ninth-managed" "${pair[@]}"
  cmp "$w/ninth-import" "$w/ninth-managed"
  test "$(readelf -rWD "$w/ninth-import" | grep -c GLOB_DAT)" = 9
  if [[ $default_version == 1 ]]; then
    expect "$w/ninth-import" '\055\006\377\377'
  else
    expect "$w/ninth-import" '\216\006\377\377'
  fi
  objects=( "${keep[@]}" )
fi
if [[ ${CAO_TEST_SECTIONLESS:-0} == 1 ]]; then
  cp "$w/libcao_a.so" "$w/bad-phdr.so"
  python3 - "$w/bad-phdr.so" <<'PYBAD'
from pathlib import Path
import struct
import sys
p = Path(sys.argv[1])
b = bytearray(p.read_bytes())
ph = struct.unpack_from('<Q', b, 32)[0]
num = struct.unpack_from('<H', b, 56)[0]
for i in range(num):
    at = ph + i * 56
    if struct.unpack_from('<I', b, at)[0] == 2:
        dyn, = struct.unpack_from('<Q', b, at + 8)
        while struct.unpack_from('<q', b, dyn)[0] not in (0, 5):
            dyn += 16
        if struct.unpack_from('<q', b, dyn)[0] != 5:
            raise ValueError('no DT_STRTAB')
        struct.pack_into('<Q', b, dyn + 8, 0x100000000)
        break
else:
    raise ValueError('no PT_DYNAMIC')
p.write_bytes(b)
PYBAD
  reject "$w/unmapped-dynamic-pointer" formal --shared "$w/bad-phdr.so" --shared "$w/libcao_b.so"
fi
# A static-only non-default visibility declaration must not be satisfied
# by a dynamic import even when the shared object provides that name.
if [[ ${CAO_TEST_VISIBILITY:-0} == 1 ]]; then
  for vis in 2 3; do
    python3 - "$w/helper.o" "$w/nondefault-$vis.o" "$vis" <<'PYVIS'
from pathlib import Path
import sys,struct
b=bytearray(Path(sys.argv[1]).read_bytes()); sh=struct.unpack_from('<Q',b,40)[0]
for i in range(struct.unpack_from('<H',b,60)[0]):
 s=sh+64*i
 if struct.unpack_from('<I',b,s+4)[0]!=2:continue
 off,n=struct.unpack_from('<QQ',b,s+24); st=struct.unpack_from('<I',b,s+40)[0]; strings=struct.unpack_from('<Q',b,sh+64*st+24)[0]
 for r in range(off+24,off+n,24):
  name=strings+struct.unpack_from('<I',b,r)[0]
  if b[name:b.index(0,name)]==b'first_cao':
   assert struct.unpack_from('<H',b,r+6)[0]==0
   b[r+5]=int(sys.argv[3]);Path(sys.argv[2]).write_bytes(b);sys.exit(0)
raise SystemExit('symbol missing')
PYVIS
    lock "$w/nondefault-$vis.o"
    keep=( "${objects[@]}" )
    objects[2]=$w/nondefault-$vis.o; objects[3]=$w/nondefault-$vis.o.lock
    reject "$w/nondefault-$vis" formal "${pair[@]}"
    reject "$w/nondefault-managed-$vis" managed "${pair[@]}"
    objects=( "${keep[@]}" )
  done
  echo 'Hidden and protected undefined references refused in dynamic builds'
fi
# Wrong version is rejected both for a fresh link and by the system loader.
if [[ $default_version == 1 ]]; then
  cat > "$w/wrong.c" <<'SRC'
int nondflt(int x) { return x+100; }
__asm__(".symver nondflt,cao_choice@CAO_1");
SRC
  printf 'CAO_1 { global: cao_choice; local: *; };\n' > "$w/wrong.map"
else
cat > "$w/wrong.c" <<'SRC'
int default_impl(int x) { return x+100; }
__asm__(".symver default_impl,cao_choice@@CAO_2");
SRC
printf 'CAO_2 { global: cao_choice; local: *; };\n' > "$w/wrong.map"
fi
cc -shared -nostdlib -fPIC "${b_soname[@]}" -Wl,--hash-style=gnu,--version-script,"$w/wrong.map" "$w/wrong.c" -o "$w/libcao_b.so"
strip_sections "$w/libcao_b.so"
reject "$w/version-missing" formal "${pair[@]}"
if invoke "$w/direct" >"$w/failed" 2>"$w/error"; then exit 1; fi
test ! -s "$w/failed"; grep -F "CAO_$((default_version+1))" "$w/error"
printf '%s imports: direct read/write exported data and functions, GNU version CAO_%s.\n' "$expected_records" "$((default_version+1))"
