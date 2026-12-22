#!/bin/bash
# SPDX-License-Identifier: MIT
# Verify that prebuilt pairs fail closed before any staged binary can execute.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir "$tmp/g1" "$tmp/g2"
check() {
  local name=$1 diagnostic=$2
  if bash "$here/verify.sh" "$tmp/$name" "$tmp/g1" "$tmp/g2" >"$tmp/$name.log" 2>&1; then
    printf 'unexpected accepted case: %s\n' "$name" >&2
    exit 1
  fi
  test ! -e "$tmp/$name/sdk"
  grep -Fq -- "$diagnostic" "$tmp/$name.log"
  printf 'PASS %s: refused before staging SDK binaries\n' "$name"
}
check identical-empty 'does not match the release product catalogue'
for gen in g1 g2; do
  printf 'not an SDK product\n' >"$tmp/$gen/cao"
done
check identical-stale 'does not match the release product catalogue'
printf 'different\n' >>"$tmp/g2/cao"
check different 'differ'
cp "$tmp/g1/cao" "$tmp/g2/cao"
for gen in g1 g2; do
  ln -s cao "$tmp/$gen/extraneous"
done
check symbolic-link 'contains a non-regular product'
