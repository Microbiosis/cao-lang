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
# Prebuilt inputs receive the same checks as fresh rebuilds. Do not accept
# symlinks or nested directories that the top-level hash catalogue cannot cover.
for generation in "$g1" "$g2"; do
  if [[ -n $(find "$generation" -mindepth 1 -maxdepth 1 ! -type f -print -quit) ]]; then
    printf 'SDK generation contains a non-regular product.\n' >&2
    exit 1
  fi
done
diff -qr -- "$g1" "$g2"
(cd "$g2"; find . -maxdepth 1 -type f -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum) > "$result/rebuilt.sha256"
catalogue=$root/verification/linux-x64-sdk-replay/linux-x64-g2.sha256
if ! diff -u -- "$catalogue" "$result/rebuilt.sha256"; then
  printf 'Rebuilt SDK does not match the release product catalogue.\n' >&2
  exit 1
fi
printf 'G1, G2 and release catalogue: %s file hashes match\n' "$(wc -l < "$result/rebuilt.sha256")"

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
    # The standalone registry writer belongs to the separate workspace
    # profile, not this 86-product linker catalogue.
    if [[ ${target##*/} == cao-workspace-registry ]]; then
      rm -- "$target"
      continue
    fi
    rebuilt=$g2/${target##*/}
    cmp -- "$target" "$rebuilt"
    install -m755 -- "$rebuilt" "$target"
  done
done
# These optional runtime writers are outside the core 86 products. Rebuild
# them with both generations and actually execute G2's bytes in the isolated SDK.
mkdir -p "$sdk/source/runtime" "$result/dynamic-g1" "$result/dynamic-g2"
for spec in 'dynamic-fixture:cao-dyn-call' 'dynamic-bound:cao-dyn-bound'; do
  source=$root/source/runtime/linux-x64-${spec%:*}.cao
  name=${spec#*:}
  cp -- "$source" "$sdk/source/runtime/"
  for generation in g1 g2; do
    dir=$result/dynamic-$generation
    run "${!generation}/cao" linux-x64 "$source" "$dir/$name.emit"
    run "$dir/$name.emit" > "$dir/$name"
  done
  cmp -- "$result/dynamic-g1/$name" "$result/dynamic-g2/$name"
  target=$sdk/native-toolchain/dynamic/linux-x64/$name
  cmp -- "$target" "$result/dynamic-g2/$name"
  install -m755 -- "$result/dynamic-g2/$name" "$target"
done
printf 'G1, G2 and distribution: both dynamic ELF writers match; using rebuilt G2 writers\n'

# Test fixtures are independently assembled by GNU as. Cao linking and the
# resulting processes run in empty PATH. caolib itself is not rebuilt here.
CAO_TEST_LARGE_PROVIDER=2097152 bash "$sdk/verification/four-object/verify-entrypoints.sh" "$sdk"
python3 "$sdk/verification/linux-x64-provider-transaction-capacity/verify.py" "$sdk"
python3 "$sdk/verification/linux-x64-provider-wide-fields/verify.py" "$sdk"
python3 "$sdk/verification/linux-x64-provider-section-count/verify.py" "$sdk" --receipt "$result/wide-provider-sections.json"
python3 "$sdk/verification/linux-x64-provider-row-count/verify.py" "$sdk" --receipt "$result/wide-provider-rows.json"
python3 "$sdk/verification/linux-x64-common-count/verify.py" "$sdk" --receipt "$result/wide-common-count.json"
python3 "$sdk/verification/linux-x64-elf-name-length/verify.py" "$sdk" --receipt "$result/wide-elf-name-length.json"
bash "$sdk/verification/four-object-large/verify.sh"
bash "$sdk/verification/four-object/verify-native-archive.sh" "$sdk"
bash "$sdk/verification/four-object/verify-many-small.sh"
bash "$sdk/verification/four-object/verify-many.sh" "$sdk"
bash "$sdk/verification/four-object/verify-many-fixed.sh"

bash "$sdk/verification/ro-relocations/verify.sh"
bash "$sdk/verification/linux-x64-writable/verify.sh"
CAO_TEST_ABS_NARROW=1 CAO_TEST_WEAK_ZERO=1 CAO_TEST_COMMON=1 bash "$sdk/verification/linux-x64-fixed-abs/verify.sh"
bash "$sdk/verification/dynamic-elf/verify.sh" "$g2/cao"
bash "$sdk/verification/linux-x64-bound-writable/verify.sh"
CAO_TEST_DATA_RELOC=1 bash "$sdk/verification/linux-x64-bound-writable/verify.sh"
CAO_TEST_LOADED_PAYLOAD=1 CAO_TEST_DATA_RELOC=1 bash "$sdk/verification/linux-x64-bound-writable/verify.sh"
CAO_TEST_STATIC_PIC=1 CAO_TEST_WEAK_GOT_C=1 bash "$sdk/verification/four-object/verify-entrypoints.sh" "$sdk"
CAO_TEST_CFI=1 bash "$sdk/verification/four-object/verify-entrypoints.sh" "$sdk"
CAO_TEST_PCNARROW=1 CAO_TEST_ABS_NARROW=1 bash "$sdk/verification/four-object/verify-entrypoints.sh" "$sdk"
CAO_TEST_DYNAMIC_WRITABLE=1 bash "$sdk/verification/dynamic-bound/verify.sh" "$g2/cao"
bash "$sdk/verification/dynamic-two/verify.sh" "$g2/cao"
bash "$sdk/verification/dynamic-auto/verify.sh" "$g2/cao"
bash "$sdk/verification/dynamic-versioned/verify.sh" "$g2/cao"
# Mandatory regressions that otherwise run only when explicitly selected.
CAO_TEST_VISIBILITY=1 CAO_TEST_ABS_SYMBOL=1 CAO_TEST_SIZE=1 CAO_TEST_COMMON=1 \
  CAO_TEST_WEAK_ZERO=1 CAO_TEST_WEAK=1 bash "$sdk/verification/four-object/verify-entrypoints.sh" "$sdk"
CAO_TEST_VISIBILITY=1 bash "$sdk/verification/dynamic-versioned/verify.sh" "$g2/cao"
CAO_TEST_PC64=1 bash "$sdk/verification/four-object/verify-entrypoints.sh" "$sdk"
CAO_TEST_DYNAMIC_NO_PLT=1 bash "$sdk/verification/dynamic-auto/verify.sh" "$g2/cao"
CAO_TEST_WIDE=1 CAO_TEST_BRANCH_GOT=1 CAO_TEST_SECTIONLESS=1 \
  bash "$sdk/verification/dynamic-versioned/verify.sh" "$g2/cao"
bash "$sdk/verification/dynamic-many/verify-writer.sh" "$sdk/native-toolchain/dynamic/linux-x64/cao-dyn-bound"
python3 "$sdk/verification/linux-x64-dynamic-import-count/verify-writer.py" "$sdk/native-toolchain/dynamic/linux-x64/cao-dyn-bound" --receipt "$result/wide-dynamic-writer.json"
python3 "$sdk/verification/linux-x64-dynamic-import-count/verify.py" "$sdk" --receipt "$result/wide-dynamic-import-count.json" --counts 8 9 257
python3 "$sdk/verification/linux-x64-auto-dso-count/verify.py" "$sdk" --receipt "$result/wide-auto-dso.json" --counts 8 9 257
python3 "$sdk/verification/linux-x64-dso-loader-count/verify.py" "$sdk" --receipt "$result/wide-dso-loader.json"
python3 "$sdk/verification/linux-x64-dso-segments/verify.py" "$sdk" --receipt "$result/wide-dso-segments.json"
python3 "$sdk/verification/linux-x64-elf-section-count/verify.py" "$sdk" --receipt "$result/wide-elf-sections.json"
