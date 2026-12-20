#!/bin/bash
# SPDX-License-Identifier: MIT
# The only QEMU-specific argument is the trusted workspace helper runner.
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
if [[ $# != 3 || $1 != /* || $2 != /* || $3 != /* ]]; then
  echo 'usage: verify-target-manager.sh ABS_BUNDLE ABS_MANAGER_BIN ABS_QEMU_DIR' >&2
  exit 2
fi
bundle=$1
managers=$2
qdir=$3
sdk=$bundle/workspace-sdk
w=$(mktemp -d)
trap 'rm -rf -- "$w"' EXIT
run(){ env -i PATH=/nonexistent "$@"; }
cp -R "$sdk/examples/locked-lib" "$w/base"
sed -i 's/example-value\t1.0.0/example-value\t^1.0.0/' "$w/base/demo.workspace"
sed -i 's/example-value\t1.0.0/example-value\t1.0.0+stage/' "$w/base/cao.registry" "$w/base/example-value/cao.package" "$w/base/example-value/cao.index"
sed -i '1a allow\twrite' "$w/base/demo.workspace"
sed -i '1s/1$/2/' "$w/base/demo.workspace"
printf 'CAO-DEPS\t2\neffect\tfragment\temit-cell\twrite\n' >"$w/base/cao-source/cao.deps"
sed -i '1s/1$/2/' "$w/base/example-value/cao.deps"
printf 'effect\tfragment\tset\tpure\n' >>"$w/base/example-value/cao.deps"
host_registry=$bundle/bin/cao-workspace-registry
host=(run "$managers/caolib-x64")
run "$bundle/bin/caolib-x64" deps-lock "$w/base" "$w/base/demo.workspace" "$w/oracle.lock" --native-workspace "$sdk" --native-registry "$host_registry"
"${host[@]}" deps-lock "$w/base" "$w/base/demo.workspace" "$w/x64.lock" --native-workspace "$sdk" --native-registry "$host_registry"
cmp "$w/oracle.lock" "$w/x64.lock"
for pair in arm64:aarch64 riscv64:riscv64; do
  arch=${pair%:*}; isa=${pair#*:}; q="$qdir/qemu-$isa"
  r="$w/$arch"; cp -R "$w/base" "$r"; ws="$r/demo.workspace"
  reg="$root/native-toolchain/experimental/linux-$arch/cao-workspace-registry"
  m=(run "$q" "$managers/caolib-$arch")
  profile=(--native-workspace "$sdk" --native-lock-runner "$q")
  gate=(--native-registry "$reg")
  "${m[@]}" deps-lock "$r" "$ws" "$r/fresh.lock" "${profile[@]}" "${gate[@]}"
  cmp "$r/fresh.lock" "$w/oracle.lock"
  "${m[@]}" deps-exe "$r" "$ws" "$r/fresh.lock" "$sdk" "$r/app" "${profile[@]}" "${gate[@]}"
  test "$(run "$q" "$r/app")" = '*'
  reject() {
    if "${m[@]}" "$@" >"$r/rejected.out" 2>"$r/rejected.err"; then
      echo "unexpected success: $*" >&2; exit 1
    fi
  }
  reject deps-lock "$r" "$ws" "$r/badlock" "${profile[@]}" --native-registry "$host_registry"
  grep -Fq WrongNativeTarget "$r/rejected.err"
  test ! -e "$r/badlock"
  cp "$r/cao.registry" "$r/registry.ok"
  sed -i 's/+stage/-01/' "$r/cao.registry"
  reject deps-lock "$r" "$ws" "$r/badlock" "${profile[@]}" "${gate[@]}"
  test ! -e "$r/badlock"
  mv "$r/registry.ok" "$r/cao.registry"
  reject deps-exe "$r" "$ws" "$r/fresh.lock" "$sdk" "$r/app" "${profile[@]}" "${gate[@]}"
  test "$(run "$q" "$r/app")" = '*'
  p="$r/example-value"
  printf '草·\n' >> "$p/fragments/set.cao"
  "${m[@]}" pack "$p" "$p/cao.index" "$p/repacked"
  mv "$p/repacked" "$p/cao.package"
  reject deps-exe "$r" "$ws" "$r/fresh.lock" "$sdk" "$r/stale" "${profile[@]}" "${gate[@]}"
  test ! -e "$r/stale"
  "${m[@]}" deps-lock "$r" "$ws" "$r/updated.lock" "${profile[@]}" "${gate[@]}"
  "${m[@]}" deps-exe "$r" "$ws" "$r/updated.lock" "$sdk" "$r/new-app" "${profile[@]}" "${gate[@]}"
  test "$(run "$q" "$r/new-app")" = '+'
  printf '%s: target caolib + same-architecture registry, lock matches x64, app * -> +, four refusals.\n' "$arch"
done
