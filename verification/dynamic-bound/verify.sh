#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")/../.." && pwd)
cd "$root"
compiler=${1:-"$root/bootstrap/linux-x64/cao"}
w=$(mktemp -d); trap 'rm -rf -- "$w"' EXIT
run() { env -i PATH=/nonexistent "$@"; }
n=$root/native-toolchain/experimental/linux-x64
t=$root/native-toolchain/linux-x64
s=$root/examples/native/static-provider.cao
cp examples/native/provider/spark.tsv "$w/abi"
cp examples/native/static-provider.caobind "$w/bind"
if [[ ${CAO_TEST_WIDE_APP:-0} == 1 ]]; then
  python3 - "$s" "$w/source.cao" "$w/bind" "${CAO_TEST_WIDE_COUNT:-215000}" "${CAO_TEST_WIDE_SPLIT:-0}" <<'PYWIDE'
import sys,hashlib
from pathlib import Path
src,dst,bind=map(Path,sys.argv[1:4])
n=int(sys.argv[4]);split=sys.argv[5]=='1'
blocks=([min(40000,n-i) for i in range(0,n,40000)] if split else [n])
raw=''.join('？草'+'·艹'*k+'？？\n' for k in blocks).encode()+src.read_bytes() if split else ('？草'+'·艹'*n+'？？').encode()+src.read_bytes()
dst.write_bytes(raw)
lines=bind.read_text().splitlines();lines[0]='CAO-SOURCE-BIND 1 '+hashlib.sha256(raw).hexdigest()
bind.write_text('\n'.join(lines)+'\n')
PYWIDE
  s=$w/source.cao
fi
run "$n/cao-abi-envelope" "$t" "$w/abi" "$w/id" >"$w/carrier"
run "$n/cao-sha256" "$t" "$w/abi" >"$w/digest"
run "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$w/id" >"$w/abi.lock"
if [[ ${CAO_TEST_DYNAMIC_WRITABLE:-0} == 1 ]]; then
  cat verification/two-object-ro/spark.S verification/linux-x64-bound-writable/storage.inc | as --64 -o "$w/spark.o"
  { sed '/cao_test_bias:/r verification/dynamic-bound/writable-check.inc' verification/dynamic-bound/thunk.S
    printf '\n.bad_data:\n    ud2\n'
  } | as --64 -o "$w/helper.o"
else
  as --64 verification/two-object-ro/spark.S -o "$w/spark.o"
  as --64 verification/dynamic-bound/thunk.S -o "$w/helper.o"
fi
for ob in spark helper; do
  run "$n/cao-sha256" "$t" "$w/$ob.o" --emit-object-lock "$w/id" "$w/digest" >"$w/$ob.lock"
done
run "$n/cao-bound-schedule" --native-bound-two "$root" "$w/static" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "$w/spark.o" "$w/spark.lock" "$w/helper.o" "$w/helper.lock" cao_spark_provider
run "$compiler" linux-x64 "$root/source/runtime/linux-x64-dynamic-bound.cao" "$w/emit"
run "$w/emit" >"$w/postlink"; chmod +x "$w/postlink"
cmp "$w/postlink" "$root/native-toolchain/dynamic/linux-x64/cao-dyn-bound"
run "$w/postlink" "$w/static" libcao_bound_demo.so candidate_bias >"$w/app"
run "$w/postlink" "$w/static" libcao_bound_demo.so candidate_bias >"$w/replay"; cmp "$w/app" "$w/replay"
chmod +x "$w/app"
readelf -lW "$w/app" >"$w/ph"; readelf -dW "$w/app" >"$w/dyn"
if [[ ${CAO_TEST_DYNAMIC_WRITABLE:-0} == 1 ]]; then
  readelf -lW "$w/static" >"$w/original-ph"
  test "$(grep -Ec '^  LOAD .* RW ' "$w/original-ph")" = 1
  test "$(grep -Ec '^  LOAD .* RW ' "$w/ph")" = 2
fi
grep -q INTERP "$w/ph"
grep -q DYNAMIC "$w/ph"
grep -Fq libcao_bound_demo.so "$w/dyn"
if grep -Eq 'RWE|RPATH|RUNPATH' "$w/ph" "$w/dyn"; then exit 1; fi
build(){
  printf '.globl %s\n.type %s,@function\n%s:\n lea %s(%%rax,%%rax,2),%%eax\n ret\n.section .note.GNU-stack,"",@progbits\n' "$2" "$2" "$2" "$1" >"$w/lib.S"
  cc -nostdlib -shared -fPIC -Wl,-soname,libcao_bound_demo.so "$w/lib.S" -o "$w/libcao_bound_demo.so"
}
invoke(){ printf '\001' | env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" "$w/app"; }
expect(){ printf "$1" >"$w/wanted"; invoke | tee "$w/actual" | cmp "$w/wanted" - || { od -An -tx1 "$w/actual"; return 1; }; }
build 11 candidate_bias
expect '\014\006\377\377'
build 12 candidate_bias
expect '\377\006\377\377'
cmp "$w/app" "$w/replay"
build 12 wrong_name
if invoke >"$w/failed" 2>"$w/error"; then exit 1; fi
test ! -s "$w/failed"; grep -q 'undefined symbol: candidate_bias' "$w/error"
rm "$w/libcao_bound_demo.so"
if invoke >"$w/failed" 2>"$w/error"; then exit 1; fi
test ! -s "$w/failed"; grep -q 'libcao_bound_demo.so.*cannot open shared object file' "$w/error"
for input in "$w/app" "$n/cao-image-compiler" "$w/spark.o"; do
  if run "$w/postlink" "$input" libcao_bound_demo.so candidate_bias >"$w/failed"; then exit 1; fi
  test ! -s "$w/failed"
done
bound_args=("$s" "$w/bind" "$w/abi" "$w/abi.lock" "$w/spark.o" "$w/spark.lock" "$w/helper.o" "$w/helper.lock" cao_spark_provider)
combined(){ run "$n/cao-bound-schedule" --native-bound-two "$root" "$1" "${bound_args[@]}" --dynamic "$2" candidate_bias; }
combined "$w/combined" libcao_bound_demo.so
combined "$w/combined-replay" libcao_bound_demo.so
cmp "$w/combined" "$w/combined-replay"
# The integrated prelink reserves import slots before provider layout; the
# explicit static postlink has an already laid-out image. They can differ
# in ELF bytes even for the old eight-object release. Test both semantics
# and each route's byte-identical repeat, not identity of different layouts.
readelf -lW "$w/combined" >"$w/combined-ph"
readelf -dW "$w/combined" >"$w/combined-dyn"
grep -q INTERP "$w/combined-ph"; grep -q DYNAMIC "$w/combined-ph"
grep -Fq libcao_bound_demo.so "$w/combined-dyn"
if grep -Eq 'RWE|RPATH|RUNPATH' "$w/combined-ph" "$w/combined-dyn"; then exit 1; fi
if [[ ${CAO_TEST_DYNAMIC_WRITABLE:-0} == 1 ]]; then
  test "$(grep -Ec '^  LOAD .* RW ' "$w/combined-ph")" = 2
fi
for bias in 11 12; do
  build "$bias" candidate_bias
  invoke >"$w/post-output"
  printf '\001' | env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" "$w/combined" | cmp "$w/post-output" -
done
build 12 wrong_name
if printf '\001' | env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" "$w/combined" >"$w/failed" 2>"$w/error"; then exit 1; fi
test ! -s "$w/failed"; grep -q 'undefined symbol: candidate_bias' "$w/error"
rm "$w/libcao_bound_demo.so"
if printf '\001' | env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" "$w/combined" >"$w/failed" 2>"$w/error"; then exit 1; fi
test ! -s "$w/failed"; grep -q 'libcao_bound_demo.so.*cannot open shared object file' "$w/error"
if combined "$w/combined" libcao_bound_demo.so; then exit 1; fi
if combined "$w/not-created" ../invalid.so; then exit 1; fi
test ! -e "$w/not-created"; cmp "$w/combined-replay" "$w/combined"
if [[ ${CAO_TEST_WIDE_APP:-0} == 1 ]]; then
  threshold=$((25 * ${CAO_TEST_WIDE_COUNT:-215000}))
  test "$(stat -c %s "$w/static")" -gt "$threshold"
  test "$(stat -c %s "$w/combined")" -gt "$threshold"
  stat -c "%s %n" "$w/static" "$w/combined"
  sha256sum "$w/static" "$w/combined"
  echo 'wide application: native locked multi-object build and dynamic loader executed at the requested dynamic image size'
  [[ ${CAO_TEST_WIDE_MANAGED:-0} == 1 ]] || exit 0
fi
m=$root/linux-x64/caolib
mkdir -p "$w/pkg/fragments"
cp stdlib/source/LICENSE "$w/pkg/"
if [[ ${CAO_TEST_WIDE_SPLIT:-0} == 1 ]]; then
  python3 - "$s" "$w/pkg/fragments" "$w/pkg/cao.index" "$w/workspace" "${CAO_TEST_WIDE_COUNT:-215000}" <<'PYSPLIT'
import sys
from pathlib import Path
src,folder,index,workspace=map(Path,sys.argv[1:5]);n=int(sys.argv[5])
raw=src.read_bytes()
cuts=[0]
for i in range(0,n,40000):
    cuts.append(cuts[-1]+len(('？草'+'·艹'*min(40000,n-i)+'？？\n').encode()))
cuts[-1]=len(raw)
names=[]
for i,(lo,hi) in enumerate(zip(cuts,cuts[1:])):
    name=f'part{i}';names.append(name)
    (folder/(name+'.cao')).write_bytes(raw[lo:hi])
index.write_text('CAO-INDEX\t1\npackage\tcao-check\t1.0.0\n'+''.join(f'file\tfragment\t{x}\n' for x in names))
workspace.write_text('CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\n'+''.join(f'use\tcao-check\tfragment\t{x}\n' for x in names))
PYSPLIT
else
  cp "$s" "$w/pkg/fragments/app.cao"
  printf 'CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n' >"$w/pkg/cao.index"
  printf 'CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n' >"$w/workspace"
fi
run "$m" pack "$w/pkg" "$w/pkg/cao.index" "$w/pkg/cao.package"
printf 'CAO-REGISTRY\t1\npackage\tcao-check\t1.0.0\tpkg\n' >"$w/cao.registry"
run "$m" deps-lock "$w" "$w/workspace" "$w/workspace.lock"
if [[ ${CAO_TEST_WIDE_SPLIT:-0} == 1 ]]; then
  run "$m" deps-build "$w" "$w/workspace" "$w/workspace.lock" "$w/composed.cao"
  python3 - "$w/composed.cao" "$w/bind" <<'PYBIND'
import sys,hashlib
from pathlib import Path
src,binding=map(Path,sys.argv[1:])
lines=binding.read_text().splitlines();lines[0]='CAO-SOURCE-BIND 1 '+hashlib.sha256(src.read_bytes()).hexdigest()
binding.write_text('\n'.join(lines)+'\n')
PYBIND
fi
managed(){
  run "$m" deps-exe "$w" "$w/workspace" "$w/workspace.lock" "$root" "$1" "$w/bind" --provider-objects      "$w/abi" "$w/abi.lock" "$w/spark.o" "$w/spark.lock" "$w/helper.o" "$w/helper.lock" cao_spark_provider --dynamic "$2" candidate_bias
}
managed "$w/managed" libcao_bound_demo.so
cmp "$w/combined" "$w/managed"
if managed "$w/bad-managed" ../invalid.so; then exit 1; fi
test ! -e "$w/bad-managed"
sha256sum "$w/app"
echo 'ordinary locked-bound Cao app now calls stdlib then shared provider; loader failures and invalid images refused'

# Exercise the other two public arities with extra independently locked
# providers that do not add imports. The call still reaches the same DSO.
if [[ ${CAO_TEST_DYNAMIC_ARITIES:-0} == 1 ]]; then
  build 11 candidate_bias
  printf '\014\006\377\377' >"$w/initial"
  extra=()
  for arity in three four; do
    printf '.text\n.globl filler_%s\nfiller_%s: ret\n' "$arity" "$arity" | as --64 -o "$w/$arity.o"
    run "$n/cao-sha256" "$t" "$w/$arity.o" --emit-object-lock "$w/id" "$w/digest" >"$w/$arity.lock"
    extra+=("$w/$arity.o" "$w/$arity.lock")
    run "$n/cao-bound-schedule" "--native-bound-$arity" "$root" "$w/$arity-direct" \
      "${bound_args[@]:0:8}" "${extra[@]}" cao_spark_provider --dynamic libcao_bound_demo.so candidate_bias
    run "$m" deps-exe "$w" "$w/workspace" "$w/workspace.lock" "$root" "$w/$arity-managed" "$w/bind" \
      --provider-objects "$w/abi" "$w/abi.lock" "$w/spark.o" "$w/spark.lock" "$w/helper.o" "$w/helper.lock" \
      "${extra[@]}" cao_spark_provider --dynamic libcao_bound_demo.so candidate_bias
    cmp "$w/$arity-direct" "$w/$arity-managed"
    printf '\001' | env -i PATH=/nonexistent LD_LIBRARY_PATH="$w" "$w/$arity-direct" | cmp "$w/initial" -
    echo "$arity: both public dynamic paths emitted and ran identical ELF"
  done
fi
