#!/bin/bash
set -euo pipefail
R=$(pwd)
w=$(mktemp -d /tmp/cao-deps-two.XXXXXXXX)
trap 'rm -rf "$w"' EXIT
m="$R/linux-x64/caolib"
n="$R/native-toolchain/experimental/linux-x64"
t="$R/native-toolchain/linux-x64"
mkdir -p "$w/pkg/fragments"
cp stdlib/source/LICENSE "$w/pkg/"
cp examples/native/{static-provider,tensor-geometry}.cao "$w/pkg/fragments/"
printf 'CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tstatic-provider\nfile\tfragment\ttensor-geometry\n' > "$w/pkg/cao.index"
env -i PATH=/nonexistent "$m" pack "$w/pkg" "$w/pkg/cao.index" "$w/pkg/cao.package"
printf 'CAO-REGISTRY\t1\npackage\tcao-check\t1.0.0\tpkg\n' > "$w/cao.registry"
for item in static-provider tensor-geometry; do
  printf 'CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\t%s\n' "$item" > "$w/$item.workspace"
  env -i PATH=/nonexistent "$m" deps-lock "$w" "$w/$item.workspace" "$w/$item.resolved"
done
sed 's/1\.0\.0/1.0.9/g' examples/native/provider/spark.tsv > "$w/abi"
sed 's/cao-spark 1\.0\.0/cao-spark 1.0.9/' examples/native/static-provider.caobind > "$w/bind"
for f in spark helper; do as --64 "verification/two-object-fresh/$f.S" -o "$w/$f.o"; done
env -i PATH=/nonexistent "$n/cao-abi-envelope" "$t" "$w/abi" "$w/id" > "$w/carrier"
env -i PATH=/nonexistent "$n/cao-sha256" "$t" "$w/abi" > "$w/digest"
env -i PATH=/nonexistent "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$w/id" > "$w/abi.lock"
for f in spark helper; do
  env -i PATH=/nonexistent "$n/cao-sha256" "$t" "$w/$f.o" --emit-object-lock "$w/id" "$w/digest" > "$w/$f.lock"
done
run() { env -i PATH=/nonexistent "$m" deps-exe "$w" "$w/static-provider.workspace" "$1" "$R" "$2" "$w/bind" --provider-objects "$w/abi" "$w/abi.lock" "${3:-$w/spark.o}" "${4:-$w/spark.lock}" "${5:-$w/helper.o}" "${6:-$w/helper.lock}" "${7:-cao_spark_provider}"; }
reject() { local output="$2"; if run "$@"; then echo unexpected; exit 1; fi; test ! -e "$output"; }
run "$w/static-provider.resolved" "$w/app"
printf '\001' | env -i PATH=/nonexistent "$w/app" > "$w/actual"
printf '\201\006\377\377' > "$w/expected"
cmp "$w/expected" "$w/actual"
sha256sum "$w/app"
for f in spark helper; do
  as --64 "verification/two-object-ro/$f.S" -o "$w/$f-ro.o"
  env -i PATH=/nonexistent "$n/cao-sha256" "$t" "$w/$f-ro.o" --emit-object-lock "$w/id" "$w/digest" > "$w/$f-ro.lock"
done
run "$w/static-provider.resolved" "$w/app-ro" "$w/spark-ro.o" "$w/spark-ro.lock" "$w/helper-ro.o" "$w/helper-ro.lock"
printf '\001' | env -i PATH=/nonexistent "$w/app-ro" > "$w/actual-ro"
printf '\014\006\377\377' > "$w/expected-ro"
cmp "$w/expected-ro" "$w/actual-ro"
sha256sum "$w/app-ro"

reject "$w/static-provider.resolved" "$w/badswap" "$w/spark.o" "$w/helper.lock"
reject "$w/tensor-geometry.resolved" "$w/baddeps"
reject "$w/static-provider.resolved" "$w/badentry" '' '' '' '' absent_provider
cp "$w/helper.o" "$w/wrongtarget.o"
printf '\267\000' | dd of="$w/wrongtarget.o" bs=1 seek=18 conv=notrunc status=none
env -i PATH=/nonexistent "$n/cao-sha256" "$t" "$w/wrongtarget.o" --emit-object-lock "$w/id" "$w/digest" > "$w/wrongtarget.lock"
reject "$w/static-provider.resolved" "$w/badtarget" '' '' "$w/wrongtarget.o" "$w/wrongtarget.lock"
cp "$w/app" "$w/existing"
if run "$w/static-provider.resolved" "$w/existing"; then exit 1; fi
cmp "$w/app" "$w/existing"
env -i PATH=/nonexistent "$m" deps-exe "$R" stdlib/source/examples/emit-cell.workspace stdlib/source/examples/emit-cell.resolved "$R" "$w/plain"
printf '\000' > "$w/plain.expected"
env -i PATH=/nonexistent "$w/plain" | cmp "$w/plain.expected" -
env -i PATH=/nonexistent "$m" deps-exe "$w" "$w/tensor-geometry.workspace" "$w/tensor-geometry.resolved" "$R" "$w/tensor" "$R/examples/native/tensor-geometry.caobind"
env -i PATH=/nonexistent "$w/tensor" < "$R/examples/native/tensor-geometry.bin" | cmp "$R/examples/native/tensor-geometry.out" -
find "$w" -name '.caolib-build-*' | grep -q . && exit 1
echo "deps-exe: dual ELF and plain runtime pass, tensor matches golden, all five negatives refused"

# GNU full archives use the same locked multi-object entry. ar is a
# fixture factory only; the actual build runs with an empty lookup path.
mkdir "$w/ar fixtures"
cp "$w/spark.o" "$w/ar fixtures/spark.o"
long=provider_helper_with_a_long_archive_name.o
cp "$w/helper.o" "$w/ar fixtures/$long"
cp "$w/helper.o" "$w/ar fixtures/unused.o"
lib="$w/ar fixtures/libsample.a"
ar rcs "$lib" "$w/ar fixtures/spark.o" "$w/ar fixtures/$long" "$w/ar fixtures/unused.o"
archive_spark="ar:$lib:spark.o"
archive_helper="ar:$lib:$long"
run "$w/static-provider.resolved" "$w/archive-app" "$archive_spark" "$w/spark.lock" "$archive_helper" "$w/helper.lock"
cmp "$w/app" "$w/archive-app"
printf '\001' | env -i PATH=/nonexistent "$w/archive-app" | cmp "$w/expected" -
reject "$w/static-provider.resolved" "$w/archive-missing" "$archive_spark" "$w/spark.lock" "ar:$lib:missing.o" "$w/helper.lock"
reject "$w/static-provider.resolved" "$w/archive-swapped" "$archive_spark" "$w/helper.lock" "$archive_helper" "$w/spark.lock"
cp "$lib" "$w/duplicate.a"
ar q "$w/duplicate.a" "$w/ar fixtures/$long"
reject "$w/static-provider.resolved" "$w/archive-duplicate" "$archive_spark" "$w/spark.lock" "ar:$w/duplicate.a:$long" "$w/helper.lock"
head -c -1 "$lib" > "$w/truncated.a"
reject "$w/static-provider.resolved" "$w/archive-truncated" "$archive_spark" "$w/spark.lock" "ar:$w/truncated.a:$long" "$w/helper.lock"
python3 - "$lib" "$w/midname.a" <<'PYTEST'
from pathlib import Path
import sys
data = bytearray(Path(sys.argv[1]).read_bytes())
i = 8
while i < len(data):
    size = int(data[i+48:i+58])
    if data[i:i+16].rstrip() == b'/0':
        data[i+1] = ord('1')  # invalid: points inside the first long entry
        break
    i += 60 + size + size % 2
else:
    raise AssertionError('expected GNU long member reference')
Path(sys.argv[2]).write_bytes(data)
PYTEST
reject "$w/static-provider.resolved" "$w/archive-midname" "$archive_spark" "$w/spark.lock" "ar:$w/midname.a:$long" "$w/helper.lock"
ar rcT "$w/thin.a" "$w/ar fixtures/$long"
reject "$w/static-provider.resolved" "$w/archive-thin" "$archive_spark" "$w/spark.lock" "ar:$w/thin.a:$long" "$w/helper.lock"
cp "$w/helper-ro.o" "$w/ar fixtures/$long"
ar r "$lib" "$w/ar fixtures/$long"
reject "$w/static-provider.resolved" "$w/archive-stale" "$archive_spark" "$w/spark.lock" "$archive_helper" "$w/helper.lock"
if find "$w" -name '.caolib-build-*' | grep -q .; then exit 1; fi
echo 'GNU ar: short and long locked members linked and ran; seven bad archive selections rejected'

# LLVM BSD full archives store the names inline. The producer is only used
# for fixtures; runtime must still link using the object locks and empty PATH.
if [[ -n "${CAO_TEST_BSD_AR:-}" ]]; then
  bsd="$w/ar fixtures/bsd.a"
  cp "$w/helper.o" "$w/ar fixtures/$long"
  "$CAO_TEST_BSD_AR" ar --format=bsd rcs "$bsd" "$w/ar fixtures/spark.o" "$w/ar fixtures/$long" "$w/ar fixtures/unused.o"
  run "$w/static-provider.resolved" "$w/bsd-app" "ar:$bsd:spark.o" "$w/spark.lock" "ar:$bsd:$long" "$w/helper.lock"
  cmp "$w/app" "$w/bsd-app"
  printf '\001' | env -i PATH=/nonexistent "$w/bsd-app" | cmp "$w/expected" -
  reject "$w/static-provider.resolved" "$w/bsd-missing" "ar:$bsd:spark.o" "$w/spark.lock" "ar:$bsd:missing.o" "$w/helper.lock"
  reject "$w/static-provider.resolved" "$w/bsd-stalelock" "ar:$bsd:spark.o" "$w/helper.lock" "ar:$bsd:$long" "$w/helper.lock"
  python3 - "$bsd" "$w" "$long" <<'PY'
import pathlib, sys
src, out, wanted = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3].encode()
raw = src.read_bytes()
pos = 8
while pos < len(raw):
    size = int(raw[pos + 48:pos + 58])
    token = raw[pos:pos + 16].rstrip(b' ')
    end = pos + 60 + size + (size % 2)
    if token.startswith(b'#1/'):
        name_size = int(token[3:])
        name_pos = pos + 60
        name = raw[name_pos:name_pos + name_size]
        if name.rstrip(b'\0') == wanted:
            bad = bytearray(raw)
            bad[pos:pos + 16] = b'#1/9999999999999'
            (out / 'bsd-bad-length.a').write_bytes(bad)
            assert name_size - len(wanted) >= 2
            bad = bytearray(raw)
            bad[name_pos + len(wanted) + 1] = 88
            (out / 'bsd-bad-padding.a').write_bytes(bad)
            (out / 'bsd-duplicate.a').write_bytes(raw + raw[pos:end])
            break
    pos = end
else:
    raise SystemExit('fixture missing BSD inline long name')
PY
  for bad in bad-length bad-padding duplicate; do
    reject "$w/static-provider.resolved" "$w/bsd-reject-$bad" "ar:$bsd:spark.o" "$w/spark.lock" "ar:$w/bsd-$bad.a:$long" "$w/helper.lock"
  done
  bsd_idx="$w/ar fixtures/bsd-index.a"
  "$CAO_TEST_BSD_AR" ar --format=bsd rcs "$bsd_idx" "$w/ar fixtures/spark.o" "$w/ar fixtures/$long"
  bs1="ar-symbol:$bsd_idx:cao_spark_provider"
  bs2="ar-symbol:$bsd_idx:cao_test_bias"
  run "$w/static-provider.resolved" "$w/bsd-index-app" "$bs1" "$w/spark.lock" "$bs2" "$w/helper.lock"
  cmp "$w/app" "$w/bsd-index-app"
  printf '\001' | env -i PATH=/nonexistent "$w/bsd-index-app" | cmp "$w/expected" -
  reject "$w/static-provider.resolved" "$w/bsd-index-absent" "$bs1" "$w/spark.lock" "ar-symbol:$bsd_idx:absent" "$w/helper.lock"
  reject "$w/static-provider.resolved" "$w/bsd-index-old" "$bs1" "$w/spark.lock" "$bs2" "$w/spark.lock"
  python3 - "$bsd_idx" "$w" <<'PYBSD'
from pathlib import Path
import struct, sys
raw=Path(sys.argv[1]).read_bytes()
dst=Path(sys.argv[2])
u=lambda offset:struct.unpack_from('<I',raw,offset)[0]
base=68+int(raw[11:24])
size=u(base)
assert size%8==0
strings=base+8+size
def name(offset):
    return raw[strings+offset:raw.index(0,strings+offset)]
rows={name(u(x)):x for x in range(base+4,base+4+size,8)}
a,b=(rows[x] for x in (b'cao_spark_provider',b'cao_test_bias'))
doff=u(b+4)
def write(label, at, value):
    buf=bytearray(raw); struct.pack_into('<I',buf,at,value)
    (dst/f'bsd-index-{label}.a').write_bytes(buf)
write('wrong-member',b+4,u(a+4))
write('odd',b+4,doff+1)
write('interior',b+4,doff+2)
write('str-mid',b,u(b)+1)
write('row-size',base,size+1)
write('str-size',strings-4,len(raw))
write('duplicate',a,u(b))
PYBSD
  for bad in wrong-member odd interior str-mid row-size str-size duplicate; do
    reject "$w/static-provider.resolved" "$w/bsd-index-reject-$bad" "$bs1" "$w/spark.lock" "ar-symbol:$w/bsd-index-$bad.a:cao_test_bias" "$w/helper.lock"
  done
  echo 'LLVM BSD ranlib: selected by symbol and linked; nine bad selections rejected'
  echo 'LLVM BSD ar: short and inline long locked members linked and ran; five bad archive selections rejected'
fi

# Select both supplying objects by their own externally defined ELF symbols.
# Add a second copy of the helper to a distinct archive to exercise ambiguity.
idx="$w/ar fixtures/index.a"
cp "$w/helper.o" "$w/ar fixtures/$long"
ar rcs "$idx" "$w/ar fixtures/spark.o" "$w/ar fixtures/$long"
python3 - "$idx" "$w" <<'PYINDEX'
from pathlib import Path
import struct as s
import sys
p, out = map(Path, sys.argv[1:])
raw = p.read_bytes()
assert raw[8:24].rstrip() == b'/'
size = int(raw[56:66])
table = raw[68:68+size]
count, = s.unpack_from('>I', table)
offsets = list(s.unpack_from(f'>{count}I', table, 4))
names = table[4+4*count:]
rows = names.split(b'\0')[:count]
a, b = map(rows.index,(b'cao_spark_provider', b'cao_test_bias'))
delta = ((8 + 8*count + len(names) + 1) & ~1) - ((size + 1) & ~1)
wide = s.pack(f'>{count+1}Q', count, *(offset+delta for offset in offsets)) + names
hdr = b'/SYM64/'.ljust(16) + raw[24:56] + str(len(wide)).encode().ljust(10) + raw[66:68]
(out/'index64.a').write_bytes(raw[:8] + hdr + wide + (b'\n' if len(wide)%2 else b'') + raw[68+size+size%2:])
for name, value in [('wrong-member', offsets[a]), ('odd-offset', offsets[b]+1), ('body-offset', offsets[b]+60)]:
    bad = bytearray(raw)
    s.pack_into('>I', bad, 72+4*b, value)
    (out/f'index-{name}.a').write_bytes(bad)
bad = bytearray(raw)
s.pack_into('>I', bad, 68, 0xffffffff)
(out/'index-count.a').write_bytes(bad)
PYINDEX
for which in "$idx" "$w/index64.a"; do
  out="$w/$(basename "$which").exe"
  run "$w/static-provider.resolved" "$out" "ar-symbol:$which:cao_spark_provider" "$w/spark.lock" "ar-symbol:$which:cao_test_bias" "$w/helper.lock"
  cmp "$w/app" "$out"
  printf '\001' | env -i PATH=/nonexistent "$out" | cmp "$w/expected" -
done
first="ar-symbol:$idx:cao_spark_provider"
for bad in wrong-member odd-offset body-offset count; do
  reject "$w/static-provider.resolved" "$w/index-failed-$bad" "$first" "$w/spark.lock" "ar-symbol:$w/index-$bad.a:cao_test_bias" "$w/helper.lock"
done
reject "$w/static-provider.resolved" "$w/index-missing" "$first" "$w/spark.lock" "ar-symbol:$idx:absent" "$w/helper.lock"
reject "$w/static-provider.resolved" "$w/index-stale" "$first" "$w/spark.lock" "ar-symbol:$idx:cao_test_bias" "$w/spark.lock"
cp "$idx" "$w/index-duplicate.a"
ar q "$w/index-duplicate.a" "$w/ar fixtures/unused.o"
reject "$w/static-provider.resolved" "$w/index-duplicate" "$first" "$w/spark.lock" "ar-symbol:$w/index-duplicate.a:cao_test_bias" "$w/helper.lock"
if find "$w" -name '.caolib-build-*' | grep -q .; then exit 1; fi
echo 'GNU ar symbol selection: 32/64-bit index products match direct link; seven invalid selections refused'
