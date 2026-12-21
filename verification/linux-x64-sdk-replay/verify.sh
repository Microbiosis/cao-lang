#!/bin/bash
# SPDX-License-Identifier: MIT
# Test harness only. Each generation uses the prior native Cao and empty PATH.
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
if [[ $# != 1 && $# != 3 ]] || [[ $1 != /* ]]; then
  printf 'usage: %s ABSOLUTE_NEW_RESULT_DIRECTORY [ABSOLUTE_G1 ABSOLUTE_G2]\n' "$0" >&2
  exit 2
fi
if [[ $# == 3 ]]; then
  if [[ $2 != /* || $3 != /* || ! -d $2 || ! -d $3 || $2 -ef $3 ]]; then
    printf 'expected two distinct absolute generation directories\n' >&2
    exit 2
  fi
fi
result=$1
[[ ! -e /nonexistent ]]
mkdir -- "$result"
run() { env -i PATH=/nonexistent "$@"; }
tool=$root/native-toolchain/experimental/linux-x64/cao-sdk-rebuild
if [[ $# == 1 ]]; then
  g1=$result/g1
  g2=$result/g2
  run "$tool" "$root/bootstrap/linux-x64/cao" "$root" "$g1"
  run "$g1/cao-sdk-rebuild" "$g1/cao" "$root" "$g2"
else
  g1=$2
  g2=$3
fi
diff -qr -- "$g1" "$g2"
(cd "$g2"; find . -maxdepth 1 -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum) > "$result/rebuilt.sha256"
printf 'G1 and G2: %s file hashes match\n' "$(wc -l < "$result/rebuilt.sha256")"

# Populate an isolated SDK with the newly rebuilt executables, never the
# shipped binaries. Nonexecutable interfaces, locks and fixture sources remain.
sdk=$result/sdk
mkdir -- "$sdk"
for item in native-toolchain stdlib linux-x64 examples verification; do
  cp -a -- "$root/$item" "$sdk/"
done
for dir in "$sdk/native-toolchain/linux-x64" "$sdk/native-toolchain/experimental/linux-x64"; do
  for target in "$dir"/*; do
    [[ -f $target && -x $target ]] || continue
    rebuilt=$g2/${target##*/}
    cmp -- "$target" "$rebuilt"
    install -m755 -- "$rebuilt" "$target"
  done
done
# Test fixtures are independently assembled by GNU as. Cao linking and the
# resulting processes run in empty PATH. caolib itself is not rebuilt here.
CAO_TEST_LARGE_PROVIDER=15868 bash "$sdk/verification/four-object/verify-entrypoints.sh" "$sdk"
bash "$sdk/verification/four-object-large/verify.sh"

bash "$sdk/verification/ro-relocations/verify.sh"
bash "$sdk/verification/linux-x64-writable/verify.sh"
bash "$sdk/verification/linux-x64-fixed-abs/verify.sh"
bash "$root/verification/dynamic-elf/verify.sh" "$g2/cao"
bash "$sdk/verification/linux-x64-bound-writable/verify.sh"
CAO_TEST_DATA_RELOC=1 bash "$sdk/verification/linux-x64-bound-writable/verify.sh"
CAO_TEST_CFI=1 bash "$sdk/verification/four-object/verify-entrypoints.sh" "$sdk"
CAO_TEST_PCNARROW=1 bash "$sdk/verification/four-object/verify-entrypoints.sh" "$sdk"
CAO_TEST_DYNAMIC_WRITABLE=1 bash "$root/verification/dynamic-bound/verify.sh" "$g2/cao"
bash "$root/verification/dynamic-two/verify.sh" "$g2/cao"
bash "$root/verification/dynamic-auto/verify.sh" "$g2/cao"
bash "$root/verification/dynamic-versioned/verify.sh" "$g2/cao"
