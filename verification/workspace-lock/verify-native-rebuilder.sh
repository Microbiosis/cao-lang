#!/bin/bash
# SPDX-License-Identifier: MIT
# Acceptance harness only; cao-workspace-rebuild performs native reconstruction.
set -euo pipefail
if [[ ( $# != 3 && $# != 5 ) || $1 != /* || $2 != /* || $3 != /* ]]; then
  echo 'usage: verify-native-rebuilder.sh ABS_BUNDLE ABS_NATIVE_RUNNER ABS_NEW_RESULTS [ABS_G1 ABS_G2]' >&2
  exit 2
fi
bundle=$1
tool=$2
result=$3
root=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
run() { env -i PATH=/nonexistent "$@"; }
mkdir -- "$result"
if [[ $# == 3 ]]; then
  g1="$result/G1"
  g2="$result/G2"
  run "$tool" "$root/bootstrap/linux-x64/cao" "$root" "$g1"
  run "$g1/cao-workspace-rebuild" "$g1/cao" "$root" "$g2"
else
  [[ $4 == /* && $5 == /* && -d $4 && -d $5 && ! $4 -ef $5 ]]
  g1=$4
  g2=$5
fi
diff -qr -- "$g1" "$g2"
cmp -- "$g2/cao" "$root/bootstrap/linux-x64/cao"
cmp -- "$g2/cao-workspace-rebuild" "$tool"
test "$(find "$g2" -maxdepth 1 -type f | wc -l)" -eq 24
(cd "$g2"; sha256sum *)
target="$result/local-sdk/native-workspace/linux-x64"
compiler="$result/local-sdk/bootstrap/linux-x64"
mkdir -p -- "$target" "$compiler"
cp -- "$g2/cao" "$compiler/cao"
for f in lock-write lock-compare deps-scan effects versions graph compose; do
  cmp -- "$g2/$f" "$bundle/workspace-sdk/native-workspace/linux-x64/$f"
  cp -- "$g2/$f" "$target/$f"
done
sdk="$result/local-sdk"
demo="$result/registry"
cp -R -- "$bundle/workspace-sdk/examples/locked-lib" "$demo"
manager="$bundle/bin/caolib-x64"
cmp -- "$g2/cao-workspace-solve" "$bundle/bin/cao-workspace-solve"
cmp -- "$g2/cao-workspace-registry" "$bundle/bin/cao-workspace-registry"
cmp -- "$g2/cao-workspace-replay" "$bundle/bin/cao-workspace-replay"
cmp -- "$g2/cao-workspace-build" "$bundle/bin/cao-workspace-build"
cmp -- "$g2/cao-workspace-range" "$bundle/bin/cao-workspace-range"
python3 "$root/verification/workspace-replay/verify-x64-sdk-entry.py" "$g2"
python3 "$root/verification/workspace-replay/verify-x64-native-pack.py" "$g1" "$g2"
python3 "$root/verification/workspace-replay/verify-x64-native-install.py" "$g1" "$g2"
python3 "$root/verification/workspace-replay/verify-x64-native-registry.py" "$g1" "$g2"
solver=(--native-solver "$g2/cao-workspace-solve" --native-registry "$g2/cao-workspace-registry")
run "$manager" deps-lock "$demo" "$demo/demo.workspace" "$result/fresh.resolved" --native-workspace "$sdk" "${solver[@]}"
cmp -- "$result/fresh.resolved" "$demo/demo.resolved"
run "$manager" deps-exe "$demo" "$demo/demo.workspace" "$result/fresh.resolved" "$sdk" "$result/app" --native-workspace "$sdk" "${solver[@]}"
test "$(run "$result/app")" = '*'
echo "Fresh G2 tools and compiler authored a matching lock and built/runs the mixed-library demo."
expect_failure() {
  if run "$@" > "$result/negative.stdout" 2> "$result/negative.stderr"; then
    echo 'negative test unexpectedly succeeded' >&2
    exit 1
  fi
}
provider="$demo/example-value"
printf '草·\n' >> "$provider/fragments/set.cao"
run "$manager" pack "$provider" "$provider/cao.index" "$provider/cao.package.new"
mv -- "$provider/cao.package.new" "$provider/cao.package"
expect_failure "$manager" deps-exe "$demo" "$demo/demo.workspace" "$result/fresh.resolved" "$sdk" "$result/stale-app" --native-workspace "$sdk" "${solver[@]}"
test ! -e "$result/stale-app"
grep -q LockedManifestMismatch "$result/negative.stderr"
run "$manager" deps-lock "$demo" "$demo/demo.workspace" "$result/updated.resolved" --native-workspace "$sdk" "${solver[@]}"
run "$manager" deps-exe "$demo" "$demo/demo.workspace" "$result/updated.resolved" "$sdk" "$result/updated-app" --native-workspace "$sdk" "${solver[@]}"
test "$(run "$result/updated-app")" = '+'
echo "Provider update rejected the old lock, then the new lock built an app that emitted '+'."
mkdir -- "$result/existing"
echo keep > "$result/existing/value"
expect_failure "$tool" "$g2/cao" "$root" "$result/existing"
test "$(cat "$result/existing/value")" = keep
ln -s -- "$result/absent-target" "$result/link"
expect_failure "$tool" "$g2/cao" "$root" "$result/link"
test -L "$result/link" && test ! -e "$result/absent-target"
expect_failure "$tool" /bin/true "$root" "$result/no-output"
test ! -e "$result/no-output"
mkdir -p -- "$result/incomplete/source/tools"
cp -- "$root/source/compiler.cao" "$result/incomplete/source/"
expect_failure "$tool" "$g2/cao" "$result/incomplete" "$result/missing-source"
test ! -e "$result/missing-source"
grep -q '/lock-write' "$result/negative.stderr"
if compgen -G "$result/*.cao-stage.*" >/dev/null; then
  echo 'staging was not cleaned' >&2
  exit 1
fi
echo "Occupied output, dangling symlink, fake successful compiler and missing source all rejected atomically."
