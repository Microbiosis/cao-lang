#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")/../.." && pwd)
w=$(mktemp -d)
trap 'rm -rf -- "$w"' EXIT
manager=${1:-"$root/linux-x64/caolib"}
runner=()
if [[ $# == 2 ]]; then runner=("$2"); fi
run() { env -i PATH=/nonexistent "${runner[@]}" "$manager" "$@"; }
mkdir -p "$w/lib/fragments"
cp "$root/stdlib/source/LICENSE" "$w/lib"
printf '草·\n' > "$w/lib/fragments/one.cao"
cp "$root/stdlib/source/fragments/emit-cell.cao" "$w/lib/fragments/emit.cao"
printf 'CAO-INDEX\t1\npackage\teffect-example\t1.0.0\nfile\tfragment\tone\nfile\tfragment\temit\n' > "$w/lib/cao.index"
run pack "$w/lib" "$w/lib/cao.index" "$w/lib/cao.package"
printf 'CAO-DEPS\t2\neffect\tfragment\tone\tpure\neffect\tfragment\temit\twrite\n' > "$w/lib/cao.deps"
cp "$w/lib/cao.deps" "$w/original"
printf 'CAO-REGISTRY\t1\npackage\teffect-example\t1.0.0\tlib\n' > "$w/cao.registry"
ws() {
    printf 'CAO-WORKSPACE\t2\nallow\t%s\nrequire\teffect-example\t1.0.0\nuse\teffect-example\tfragment\tone\nuse\teffect-example\tfragment\temit\n' "$1"
}
reject(){
    local expected=$1 must_not_exist=$2; shift 2
    if run "$@" >"$w/stdout" 2>"$w/stderr"; then printf 'unexpected success: %s\n' "$*" >&2; return 1; fi
    grep -F "$expected" "$w/stderr"
    test ! -e "$must_not_exist"
}
ws write >"$w/ok"
run deps-lock "$w" "$w/ok" "$w/lock"
run deps-check "$w" "$w/ok" "$w/lock"
run deps-build "$w" "$w/ok" "$w/lock" "$w/out.cao"
cat "$w/lib/fragments/one.cao" "$w/lib/fragments/emit.cao" | cmp "$w/out.cao" -
run deps-vendor "$w" "$w/ok" "$w/lock" "$w/vendor"
run deps-check "$w/vendor" "$w/vendor/cao.workspace" "$w/vendor/cao.resolved"
cmp "$w/lib/cao.deps" "$w/vendor/effect-example/cao.deps"
if [[ $# == 0 ]]; then
    run deps-exe "$w" "$w/ok" "$w/lock" "$root" "$w/app"
    printf '\001' | env -i PATH=/nonexistent "$w/app" | cmp - <(printf '\001')
fi
ws pure >"$w/deny"
reject EffectNotAllowed "$w/deny.lock" deps-lock "$w" "$w/deny" "$w/deny.lock"
reject WorkspaceLockMismatch "$w/deny.cao" deps-build "$w" "$w/deny" "$w/lock" "$w/deny.cao"
reject UncheckedNativeEffects "$w/unchecked" deps-exe "$w" "$w/ok" "$w/lock" "$root" "$w/unchecked" "$w/binding"
ws write,write >"$w/repeated"
reject DuplicateEffect "$w/bad.lock" deps-lock "$w" "$w/repeated" "$w/bad.lock"
ws network >"$w/unknown"
reject UnknownEffect "$w/bad.lock" deps-lock "$w" "$w/unknown" "$w/bad.lock"
printf 'CAO-WORKSPACE\t2\nrequire\teffect-example\t1.0.0\n' >"$w/no-budget"
reject MissingEffectBudget "$w/bad.lock" deps-lock "$w" "$w/no-budget" "$w/bad.lock"
printf 'CAO-DEPS\t2\neffect\tfragment\tone\tpure\neffect\tfragment\temit\tread,write\n' >"$w/lib/cao.deps"
reject LockedDependencyMetadataMismatch "$w/tampered.cao" deps-build "$w" "$w/ok" "$w/lock" "$w/tampered.cao"
ws write,read >"$w/mixed"
run deps-lock "$w" "$w/mixed" "$w/mixed.lock"
run deps-check "$w" "$w/mixed" "$w/mixed.lock"
printf 'CAO-DEPS\t2\neffect\tfragment\tone\tpure\n' >"$w/lib/cao.deps"
reject MissingEffectDeclaration "$w/missing.lock" deps-lock "$w" "$w/ok" "$w/missing.lock"
printf 'effect\tfragment\tone\tread\n' >>"$w/lib/cao.deps"
reject DuplicateEffectEntry "$w/duplicate.lock" deps-lock "$w" "$w/ok" "$w/duplicate.lock"
printf 'CAO-DEPS\t2\neffect\tfragment\tabsent\twrite\n' >"$w/lib/cao.deps"
reject UnknownEffectEntry "$w/invalid.lock" deps-lock "$w" "$w/ok" "$w/invalid.lock"
printf 'CAO-DEPS\t2\neffect\tfragment\tone\tpure\neffect\tfragment\temit\twrite,spawn\n' >"$w/lib/cao.deps"
ws spawn,write >"$w/spawn"
run deps-lock "$w" "$w/spawn" "$w/spawn.lock"
run deps-check "$w" "$w/spawn" "$w/spawn.lock"
# An old workspace is explicitly outside this feature; its existing lock remains valid.
rm "$w/lib/cao.deps"
run deps-check "$root" "$root/stdlib/source/examples/emit-cell.workspace" "$root/stdlib/source/examples/emit-cell.resolved"
printf 'OK: strict library effect policy, locked declarations, vendored replay and legacy workspace\n'
