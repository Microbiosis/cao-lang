#!/bin/bash
# SPDX-License-Identifier: MIT
# Check both independently rebuilt profiles and run only staged rebuilt tools.
set -euo pipefail
[[ $# -eq 5 ]]
for p in "$@"; do [[ $p == /* ]]; done
[[ $2 != "$3" && ! $2 -ef $3 && $4 != "$5" && ! $4 -ef $5 && ! -e /nonexistent ]]
result=$1
link=("$2" "$3")
workspace=("$4" "$5")
root=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
mkdir -- "$result"
for dir in "${link[@]}" "${workspace[@]}"; do
  [[ -d "$dir" && ! -L "$dir" && -z $(find "$dir" -mindepth 1 -maxdepth 1 ! -type f -print -quit) ]]
done
diff -qr -- "${link[@]}"
diff -qr -- "${workspace[@]}"
(cd "${link[1]}"; find . -maxdepth 1 -type f -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum) >"$result/link.sha256"
cmp "$result/link.sha256" "$root/verification/linux-x64-sdk-replay/linux-x64-g2.sha256"
(cd "${workspace[1]}"; find . -maxdepth 1 -type f -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum) >"$result/workspace.sha256"
[[ $(wc -l <"$result/workspace.sha256") -eq 23 ]]
cmp "$result/workspace.sha256" "$root/verification/linux-x64-object-byte-capacity/workspace-g2.sha256"
# The same source compiler is rebuilt by both profiles.
cmp "${link[1]}/cao" "${workspace[1]}/cao"
cd "$root"
for g in 0 1; do
  out="$result/sdk-G$((g+1))"
  [[ ! -e "$out" ]]
  mkdir "$out"
  # Preserve distribution metadata and source inputs for integrity/front-data
  # checks; the tested native executable entries below are rebuilt products.
  for metadata in bootstrap linux-x64 stdlib examples source verification; do cp -a "$root/$metadata" "$out/"; done
  rm -f "$out/linux-x64/caolib"
  for name in cao cao-workspace-build cao-workspace-replay cao-workspace-range cao-integrity cao-package-pack; do
    install -m755 "${workspace[g]}/$name" "$out/$name"
  done
  for dir in native-toolchain/linux-x64 native-toolchain/experimental/linux-x64; do
    mkdir -p "$out/$dir"
    for p in "$dir"/*; do
      if [[ -x $p ]]; then
        case ${p##*/} in provider-hex|elf-object-pack) continue;; esac
        # Never populate an executable from the release tree.
        rebuilt="${link[g]}/${p##*/}"
        # Registry writer is sourced by the independent workspace profile.
        if [[ ${p##*/} == cao-workspace-registry ]]; then
          rebuilt="${workspace[g]}/cao-workspace-registry"
        fi
        cmp "$p" "$rebuilt"
        install -m755 "$rebuilt" "$out/$p"
      else
        [[ $p == *.lock && -f $p && ! -L $p ]]
        install -m644 "$p" "$out/$p"
      fi
    done
  done
  # Dynamic writers are outside the 86-file linker catalogue. Build them
  # from the corresponding native generation rather than using shipped bytes.
  mkdir -p "$out/native-toolchain/dynamic/linux-x64"
  for spec in dynamic-fixture:cao-dyn-call dynamic-bound:cao-dyn-bound; do
    src=source/runtime/linux-x64-${spec%:*}.cao
    name=${spec#*:}
    env -i PATH=/nonexistent "$out/cao" "$src" "$result/.g$g-$name.emit"
    env -i PATH=/nonexistent "$result/.g$g-$name.emit" >"$out/native-toolchain/dynamic/linux-x64/$name"
    chmod +x "$out/native-toolchain/dynamic/linux-x64/$name"
    cmp "$out/native-toolchain/dynamic/linux-x64/$name" "native-toolchain/dynamic/linux-x64/$name"
    rm "$result/.g$g-$name.emit"
  done
  mkdir -p "$out/stdlib/native"
  install -m644 stdlib/native/{abi.tsv,abi.lock} "$out/stdlib/native/"
done
a="$result/sdk-G1" b="$result/sdk-G2"
diff -qr "$a" "$b"
test ! -e "$b/linux-x64/caolib"
bash verification/workspace-replay/verify-x64-locked-bound-multi.sh "$a" "$b" "$a" "$b"
CAO_TEST_WEAK_GOT=1 bash verification/workspace-replay/verify-x64-cohort.sh "$a" "$b" "$a" "$b"
bash verification/workspace-replay/verify-x64-many-cohort.sh "$a" "$b" "$a" "$b"
CAO_TEST_DSO_PIN=1 bash verification/dynamic-versioned/verify-many.sh "$a" "$b" "$a" "$b"
python3 verification/linux-x64-dynamic-import-count/verify.py "$b" --workspace-sdk "$a" --receipt "$result/wide-dynamic-managed.json" --counts 9 1025
python3 verification/linux-x64-auto-dso-count/verify.py "$b" --workspace-sdk "$a" --receipt "$result/wide-auto-managed.json" --counts 9 4097
python3 verification/linux-x64-dso-loader-count/verify.py "$b" --workspace-sdk "$a" --receipt "$result/wide-dso-loader-managed.json"
python3 verification/linux-x64-dso-segments/verify.py "$b" --workspace-sdk "$a" --receipt "$result/wide-dso-segments-managed.json"
python3 verification/linux-x64-elf-section-count/verify.py "$b" --workspace-sdk "$a" --receipt "$result/wide-elf-sections-managed.json"
python3 verification/linux-x64-provider-section-count/verify.py "$b" --workspace-sdk "$a" --receipt "$result/wide-provider-sections-managed.json"
python3 verification/linux-x64-provider-row-count/verify.py "$b" --workspace-sdk "$a" --receipt "$result/wide-provider-rows-managed.json"
python3 verification/linux-x64-auto-dso-count/verify-declared.py "$a" "$b" "$a" "$b" --counts 9 --mixed --receipt "$result/wide-declared-dso.json"
CAO_TEST_DSO_BYTES=1 bash verification/dynamic-versioned/verify-many.sh "$a" "$b" "$a" "$b"
CAO_TEST_OBJECT_CAPACITY=1 CAO_TEST_CAPACITY_GATE=1 bash verification/dynamic-versioned/verify-many.sh "$a" "$b" "$a" "$b"
bash verification/dynamic-versioned/verify-weak-imports.sh "$a" "$b" "$a" "$b"
bash verification/dynamic-versioned/verify-versioned-weak.sh "$a" "$b" "$a" "$b"
bash verification/dynamic-versioned/verify-weak-calls.sh "$a" "$b" "$a" "$b"
CAO_WEAK_CALL_VERSIONED=1 bash verification/dynamic-versioned/verify-weak-calls.sh "$a" "$b" "$a" "$b"
bash verification/dynamic-versioned/verify-copy-imports.sh "$a" "$b" "$a" "$b"
bash verification/dynamic-versioned/verify-function-pointers.sh "$a" "$b" "$a" "$b"
bash verification/dynamic-versioned/verify-initialized-pointers.sh "$a" "$b" "$a" "$b"
bash verification/dynamic-versioned/verify-weak-initialized.sh "$a" "$b" "$a" "$b"
CAO_WEAK_POINTER_VERSIONED=1 bash verification/dynamic-versioned/verify-weak-initialized.sh "$a" "$b" "$a" "$b"
bash verification/dynamic-versioned/verify-tls-imports.sh "$a" "$b" "$a" "$b"
CAO_TEST_ABS_NARROW=1 python3 verification/workspace-replay/verify-x64-managed-objects.py "$a" "$b" "$a" "$b"
# Exercise the newly unbounded ordinary managed profile in every SDK gate.
CAO_TEST_POSITIVE_ONLY=1 python3 verification/linux-x64-managed-object-capacity/verify.py "$a" "$a" "$b" "$b" 17
CAO_TEST_OBJECT_BYTES=1 python3 verification/linux-x64-managed-object-capacity/verify.py "$a" "$a" "$b" "$b" 4
CAO_TEST_LOADED_PAYLOAD=1 python3 verification/linux-x64-managed-object-capacity/verify.py "$a" "$a" "$b" "$b" 4
CAO_ARCHIVE_GATE=1 python3 verification/linux-x64-static-archive-capacity/verify.py "$b" "$b" "$a" "$a" "$b"
CAO_MANAGED_ARCHIVE_GATE=1 python3 verification/linux-x64-managed-archive-capacity/verify.py "$a" "$a" "$b" "$b" "$b"
python3 verification/workspace-replay/verify-x64-managed-archive.py "$a" "$b" --receipt "$result/managed-archive.json"
python3 verification/workspace-replay/verify-x64-managed-dso.py "$a" "$b" "$a" "$b"
CAO_TEST_DSO_SOURCE_BYTES=1 python3 verification/workspace-replay/verify-x64-managed-dso.py "$a" "$b" "$a" "$b"
CAO_TEST_OBJECT_BYTES=1 CAO_TEST_MIXED_ARCHIVE=1 python3 verification/workspace-replay/verify-x64-managed-dso.py "$a" "$b" "$a" "$b"
CAO_TEST_LOADED_PAYLOAD=1 python3 verification/workspace-replay/verify-x64-managed-dso.py "$a" "$b" "$a" "$b"
CAO_TEST_LOADED_PAYLOAD=1 CAO_TEST_MIXED_ARCHIVE=1 python3 verification/workspace-replay/verify-x64-managed-dso.py "$a" "$b" "$a" "$b"
CAO_DSO_GATE=1 python3 verification/linux-x64-managed-dso-capacity/verify.py "$a" "$a" "$b" "$a" "$b" "$a"
CAO_TEST_INTERIOR_POINTERS=1 python3 verification/workspace-replay/verify-x64-managed-dso.py "$a" "$b" "$a" "$b"
CAO_TEST_TLS_IMPORTS=1 python3 verification/workspace-replay/verify-x64-managed-dso.py "$a" "$b" "$a" "$b"
CAO_TEST_VERSIONED_WEAK=1 python3 verification/workspace-replay/verify-x64-managed-dso.py "$a" "$b" "$a" "$b"
CAO_TEST_WEAK_CALLS=1 python3 verification/workspace-replay/verify-x64-managed-dso.py "$a" "$b" "$a" "$b"
CAO_TEST_WEAK_INITIALIZED=1 python3 verification/workspace-replay/verify-x64-managed-dso.py "$a" "$b" "$a" "$b"
CAO_TEST_COPY_IMPORTS=1 python3 verification/workspace-replay/verify-x64-managed-dso.py "$a" "$b" "$a" "$b"
python3 verification/workspace-replay/verify-x64-sdk-entry.py "$b"
python3 verification/workspace-replay/verify-source-lock-graph.py --target x64 --sdk "$b"
python3 verification/workspace-replay/verify-x64-native-pack.py "$a" "$b"
python3 verification/workspace-replay/verify-x64-native-install.py "$a" "$b"
python3 verification/workspace-replay/verify-x64-native-registry.py "$a" "$b"
python3 -B verification/linux-x64-integer/verify.py "$a" "$b" --receipt "$result/integer.json"
python3 -B verification/linux-x64-linalg/verify.py "$a" "$b" --suite legacy --receipt "$result/linalg-legacy.json"
python3 -B verification/linux-x64-linalg/verify.py "$a" "$b" --suite geometry --receipt "$result/linalg-geometry.json"
python3 -B verification/linux-x64-linalg/verify.py "$a" "$b" --suite composition --receipt "$result/linalg-composition.json"
python3 -B verification/linux-x64-linalg/verify.py "$a" "$b" --suite wide-det --receipt "$result/linalg-wide-det.json"
echo 'Both rebuilt static profiles combined: 86 linker SDK and 23 workspace files per generation; isolated exact/range/locked and two/three/four ELF cohort (including archive selectors) and three/four direct builds passed.'
