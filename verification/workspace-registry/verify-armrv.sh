#!/bin/bash
# SPDX-License-Identifier: MIT
# The host manager and QEMU are acceptance harness dependencies only.
set -euo pipefail
r=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
if [[ $# != 2 || $1 != /* || $2 != /* ]]; then
  echo 'usage: verify-armrv.sh ABS_WORKSPACE_BUNDLE ABS_QEMU_BIN_DIR' >&2
  exit 2
fi
bundle=$1
qemus=$2
w=$(mktemp -d)
trap 'rm -rf -- "$w"' EXIT
run(){ env -i PATH=/nonexistent "$@"; }
m=$bundle/bin/caolib-x64
sdk=$bundle/workspace-sdk
cp -R "$sdk/examples/locked-lib" "$w/reg"
reg=$w/reg
ws=$reg/demo.workspace
sed -i 's/example-value\t1.0.0/example-value\t^1.0.0/' "$ws"
sed -i 's/example-value\t1.0.0/example-value\t1.0.0+stage/' "$reg/cao.registry" "$reg/example-value/cao.package"
profile=(--native-workspace "$sdk" --native-solver "$bundle/bin/cao-workspace-solve")
run "$m" deps-lock "$reg" "$ws" "$w/host.lock" "${profile[@]}" --native-registry "$bundle/bin/cao-workspace-registry"
run "$m" deps-build "$reg" "$ws" "$w/host.lock" "$w/host.cao" "${profile[@]}" --native-registry "$bundle/bin/cao-workspace-registry"
for pair in arm64:aarch64 riscv64:riscv64; do (
  arch=${pair%:*}; isa=${pair#*:}; d="$w/$arch"; mkdir "$d"
  q="$qemus/qemu-$isa"; seed="$r/bootstrap/linux-$arch/cao"
  if [[ -n ${CAO_TEST_REBUILT_REGISTRY_DIR:-} ]]; then
    cp -- "$CAO_TEST_REBUILT_REGISTRY_DIR/$arch" "$d/registry"
  else
    run "$q" "$seed" "$r/source/runtime/linux-$arch-workspace-registry.cao" "$d/emit"
    run "$q" "$d/emit" >"$d/registry"
  fi
  chmod 755 "$d/registry"
  cmp "$d/registry" "$r/native-toolchain/experimental/linux-$arch/cao-workspace-registry"
  python3 "$r/verification/workspace-registry/verify.py" "$d/registry" "$q"
  printf 'CAC1\n^1.0.0\n1.0.0+stage\n' > "$d/constraints"
  for input in "$reg/cao.registry" "$d/constraints"; do
    run "$bundle/bin/cao-workspace-registry" <"$input" >"$d/host-receipt"
    run "$q" "$d/registry" <"$input" >"$d/target-receipt"
    cmp "$d/host-receipt" "$d/target-receipt"
  done
  grep -Fq '1.0.0+stage' "$w/host.lock"
  cp "$w/host.cao" "$d/app.cao"
  run "$q" "$seed" "$d/app.cao" "$d/app"
  test "$(run "$q" "$d/app")" = '*'
  printf '%s: target-rebuilt registry matches host receipts; tagged workspace source compiled and ran under QEMU, stdout *.\n' "$arch"
) & eval "pid_${pair%:*}=$!"; done
failed=0
wait "$pid_arm64" || failed=1
wait "$pid_riscv64" || failed=1
exit "$failed"
