#!/bin/bash
# SPDX-License-Identifier: MIT
# Development tools only create fixtures and oracle locks; the tested
# build independently verifies every lock under an empty PATH.
set -euo pipefail
[[ ( $# -eq 2 || $# -eq 4 ) && $1 == /* && $2 == /* ]]
R=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
G1=$1 G2=$2
L1=${3:-$R} L2=${4:-$R}
[[ $L1 == /* && $L2 == /* ]]
w=$(mktemp -d '/tmp/cao multi workspace.XXXXXXXX')
trap 'rm -rf "$w"' EXIT
m="$R/linux-x64/caolib"
n="$R/native-toolchain/experimental/linux-x64"
t="$R/native-toolchain/linux-x64"
empty() { env -i PATH=/nonexistent "$@"; }
mkdir -p "$w/pkg/fragments"
cp "$R/stdlib/source/LICENSE" "$w/pkg/"
cp "$R/examples/native/static-provider.cao" "$w/pkg/fragments/"
if [[ ${CAO_TEST_WIDE_PACKAGE:-0} == 1 ]]; then
  python3 - "$w/pkg/fragments/static-provider.cao" <<'PYWIDE'
from pathlib import Path
import sys
p=Path(sys.argv[1]);p.write_bytes(b' '*(4*1024*1024)+('？草'+'·艹'*215000+'？？').encode()+p.read_bytes())
PYWIDE
fi
printf 'CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tstatic-provider\n' >"$w/pkg/cao.index"
empty "$m" pack "$w/pkg" "$w/pkg/cao.index" "$w/pkg/cao.package"
printf 'CAO-REGISTRY\t1\npackage\tcao-check\t1.0.0\tpkg\n' >"$w/cao.registry"
printf 'CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tstatic-provider\n' >"$w/app.workspace"
empty "$m" deps-lock "$w" "$w/app.workspace" "$w/approved"

for count in three four; do
  mkdir "$w/$count"
  d="$w/$count"
  sed 's/1\.0\.0/1.0.13/g' "$R/examples/native/provider/spark.tsv" >"$d/abi"
  sed 's/cao-spark 1\.0\.0/cao-spark 1.0.13/' "$R/examples/native/static-provider.caobind" >"$d/bind"
  if [[ ${CAO_TEST_WIDE_PACKAGE:-0} == 1 ]]; then
    python3 - "$w/pkg/fragments/static-provider.cao" "$d/bind" <<'PYHASH'
from pathlib import Path
import sys,hashlib
src,b=map(Path,sys.argv[1:]);lines=b.read_text().splitlines()
lines[0]='CAO-SOURCE-BIND 1 '+hashlib.sha256(src.read_bytes()).hexdigest()
b.write_text('\n'.join(lines)+'\n')
PYHASH
  fi
  empty "$n/cao-abi-envelope" "$t" "$d/abi" "$d/id" >"$d/carrier"
  empty "$n/cao-sha256" "$t" "$d/abi" >"$d/digest"
  empty "$n/cao-sha256" "$t" "$d/abi" --emit-lock "$d/id" >"$d/abi.lock"
  objects=(spark helper constants)
  if [[ $count == four ]]; then objects+=(return); fi
  pairs=()
  lock() { empty "$n/cao-sha256" "$t" "$1" --emit-object-lock "$d/id" "$d/digest" >"$1.lock"; }
  for x in "${objects[@]}"; do
    src="$R/verification/$count-object/$x.S"
    if [[ "$count/$x" == four/helper ]]; then src="$R/verification/four-object/helper-pcnarrow.S"; fi
    as --64 "$src" -o "$d/$x.o"
    lock "$d/$x.o"
    pairs+=("$d/$x.o" "$d/$x.o.lock")
  done
  cmd() {
    local sdk=$1 out=$2 link=$L2; shift 2
    if [[ $sdk == "$G1" ]]; then link=$L1; fi
    empty "$sdk/cao-workspace-build" "--sdk-locked-bound-$count" "$sdk" "$link" "$w" "$w/app.workspace" "$w/approved" "$out" "$d/bind" "$d/abi" "$d/abi.lock" "$@" cao_spark_provider
  }
  cmd "$G1" "$d/G1" "${pairs[@]}"
  cmd "$G2" "$d/G2" "${pairs[@]}"
  cmp "$w/approved" "$d/G2/cao.resolved"
  diff -qr "$d/G1" "$d/G2"
  printf '\001' | empty "$d/G2/app" | cmp <(printf '\014\006\377\377') -
  empty "$m" deps-exe "$w" "$w/app.workspace" "$w/approved" "$R" "$d/oracle" "$d/bind" --provider-objects "$d/abi" "$d/abi.lock" "${pairs[@]}" cao_spark_provider
  cmp "$d/oracle" "$d/G2/app"
  if [[ ${CAO_TEST_WIDE_PACKAGE:-0} == 1 ]]; then
    test "$(stat -c %s "$d/G2/app")" -gt 5000000
    stat -c 'wide bound image bytes %s' "$d/G2/app"
  fi
  reject() {
    if cmd "$G2" "$d/absent" "$@"; then exit 1; fi
    test ! -e "$d/absent"
  }
  reject "${pairs[@]:0:${#pairs[@]}-2}"
  reject "${pairs[@]:0:${#pairs[@]}-1}" "$d/spark.o.lock"
  reject "${pairs[@]:0:${#pairs[@]}-2}" "$d/spark.o" "$d/spark.o.lock"
  cmp "$d/oracle" "$d/G2/app"
  test -z "$(find "$d" -type d -name '*.cao-replay.*')"
  printf '%s result 0c06ffff, native generations and caolib oracle identical; arity, wrong lock and duplicate refused. \n' "$count"
  sha256sum "$d/G2/app" | cut -d ' ' -f1
done
