#!/bin/bash
# SPDX-License-Identifier: MIT
# Object fixture construction uses as/ar and caolib is a development oracle.
# Manifest authoring, resolution and cohort author/replay use the selected native SDK.
set -euo pipefail
[[ ( $# == 2 || $# == 4 ) && $1 == /* && $2 == /* ]]
R=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
G1=$1 G2=$2 L1=${3:-$R} L2=${4:-$R}
w=$(mktemp -d '/tmp/cao cohort.XXXXXXXX')
trap 'rm -rf "$w"' EXIT
m="$R/linux-x64/caolib"
n="$R/native-toolchain/experimental/linux-x64"
t="$R/native-toolchain/linux-x64"
empty() { env -i PATH=/nonexistent "$@"; }
mkdir -p "$w/author-pkg/fragments"
cp "$R/stdlib/source/LICENSE" "$w/author-pkg/"
cp "$R/examples/native/static-provider.cao" "$w/author-pkg/fragments/"
printf 'CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tstatic-provider\n' >"$w/author-pkg/cao.index"
empty "$G1/cao-workspace-build" --sdk-pack "$G1" "$w/author-pkg" "$w/author-pkg/cao.index" "$w/author-pkg/cao.package"
basepin=$(empty "$G1/cao-integrity" sha256 "$w/author-pkg/cao.package")
empty "$G1/cao-workspace-build" --sdk-registry "$G1" "$w/reg" "$w/author-pkg" "$basepin" -
printf 'CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tstatic-provider\n' >"$w/app.workspace"
empty "$G1/cao-workspace-range" "$G1/cao-workspace-replay" "$G1/cao-integrity" "$w/reg" "$w/app.workspace" "$w/native-resolve"
cp "$w/native-resolve/cao.resolved" "$w/approved"
empty "$m" deps-lock "$w/reg" "$w/app.workspace" "$w/oracle.approved"
cmp "$w/approved" "$w/oracle.approved"
for count in two three four; do
  d="$w/$count"; mkdir "$d"
  sed 's/1\.0\.0/1.0.13/g' "$R/examples/native/provider/spark.tsv" >"$d/abi"
  sed 's/cao-spark 1\.0\.0/cao-spark 1.0.13/' "$R/examples/native/static-provider.caobind" >"$d/bind"
  empty "$n/cao-abi-envelope" "$t" "$d/abi" "$d/id" >"$d/carrier"
  empty "$n/cao-sha256" "$t" "$d/abi" >"$d/digest"
  empty "$n/cao-sha256" "$t" "$d/abi" --emit-lock "$d/id" >"$d/abi.lock"
  objects=(spark helper); fixture="$count-object"
  if [[ $count == two ]]; then fixture=two-object-fresh; else objects+=(constants); fi
  if [[ $count == four ]]; then objects+=(return); fi
  lock() { empty "$n/cao-sha256" "$t" "$1" --emit-object-lock "$d/id" "$d/digest" >"$1.lock"; }
  pairs=()
  helper="$R/verification/$fixture/helper.S"
  if [[ $count == four ]]; then
    helper="$R/verification/$fixture/helper-pcnarrow.S"
    if [[ ${CAO_TEST_WEAK_GOT:-0} == 1 ]]; then
      sed '/^    lea r11,\[rip+.Lro\]/i\    mov r11,-1\n    stc\n    mov r11,[rip+optional_feature@GOTPCREL]\n    jnc .Lbad\n    test r11,r11\n    jnz .Lbad' "$helper" >"$d/helper-weak-got.S"
      printf '\n.weak optional_feature\n' >>"$d/helper-weak-got.S"
      helper="$d/helper-weak-got.S"
    fi
  fi
  for x in "${objects[@]}"; do
    src="$R/verification/$fixture/$x.S"
    if [[ $x == helper ]]; then src="$helper"; fi
    as --64 "$src" -o "$d/$x.o"
    lock "$d/$x.o"
    pairs+=("$d/$x.o" "$d/$x.o.lock")
  done
  cmd() {
    local sdk=$1 mode=$2 out=$3 link=$L2; shift 3
    if [[ $sdk == "$G1" ]]; then link=$L1; fi
    empty "$sdk/cao-workspace-build" "--sdk-cohort-$mode-$count" "$sdk" "$link" "${COHORT_REGISTRY:-$w/reg}" "${COHORT_WORKSPACE:-$w/app.workspace}" "${COHORT_WORKSPACE_LOCK:-$w/approved}" "$out" "$d/bind" "$d/abi" "$d/abi.lock" "$@"
  }
  cmd "$G1" author "$d/G1" "${pairs[@]}" cao_spark_provider
  cmd "$G2" replay "$d/G2" "${pairs[@]}" cao_spark_provider "$d/G1/cao.cohort"
  diff -qr "$d/G1" "$d/G2"
  cmp "$w/approved" "$d/G2/cao.resolved"
  python3 - "$d/G2/cao.cohort" "${#objects[@]}" "$w/app.workspace" "$w/approved" "$d/bind" "$d/abi" "$d/abi.lock" "${pairs[@]}" <<'PY'
import hashlib,sys
from pathlib import Path
want=f"CAO-COHORT\t1\tx86-64\t{sys.argv[2]}\ncao_spark_provider\n"
want+=''.join(hashlib.sha256(Path(p).read_bytes()).hexdigest()+'\n' for p in sys.argv[3:])
assert Path(sys.argv[1]).read_bytes()==want.encode()
PY
  printf '\001' | empty "$d/G2/app" >"$d/initial"
  if [[ $count == two ]]; then cmp "$d/initial" <(printf '\201\006\377\377'); else cmp "$d/initial" <(printf '\014\006\377\377'); fi
  empty "$m" deps-exe "$w/reg" "$w/app.workspace" "$w/approved" "$R" "$d/oracle" "$d/bind" --provider-objects "$d/abi" "$d/abi.lock" "${pairs[@]}" cao_spark_provider
  cmp "$d/oracle" "$d/G2/app"

  reject() {
    if cmd "$G2" replay "$d/absent" "$@"; then exit 1; fi
    test ! -e "$d/absent"
  }
  approval="$d/G1/cao.cohort"
  # Object bytes, not the external archive location or its index, determine
  # cohort identity. The selected private objects are used by the linker.
  cp "$d/helper.o" "$d/long_independent_helper_member.o"
  members=("$d/spark.o" "$d/long_independent_helper_member.o")
  archive_pairs=("ar:$d/objects.a:spark.o" "$d/spark.o.lock"
                 "ar-symbol:$d/objects.a:cao_test_bias" "$d/helper.o.lock")
  if [[ $count != two ]]; then
    members+=("$d/constants.o")
    archive_pairs+=("ar:$d/objects.a:constants.o" "$d/constants.o.lock")
  fi
  if [[ $count == four ]]; then
    members+=("$d/return.o")
    archive_pairs+=("ar-symbol:$d/objects.a:cao_return_core" "$d/return.o.lock")
  fi
  ar rcs "$d/objects.a" "${members[@]}"
  cmd "$G1" author "$d/archive-author" "${archive_pairs[@]}" cao_spark_provider
  diff -qr "$d/G1" "$d/archive-author"
  cmd "$G2" replay "$d/archive-replay" "${archive_pairs[@]}" cao_spark_provider "$approval"
  diff -qr "$d/G2" "$d/archive-replay"
  empty "$G2/cao-workspace-build" "--sdk-locked-bound-$count" "$G2" "$L2" "$w/reg" "$w/app.workspace" "$w/approved" "$d/archive-direct" "$d/bind" "$d/abi" "$d/abi.lock" "${archive_pairs[@]}" cao_spark_provider
  cmp "$d/G2/app" "$d/archive-direct/app"
  cmp "$w/approved" "$d/archive-direct/cao.resolved"
  printf '\001' | empty "$d/archive-direct/app" | cmp "$d/initial" -
  reversed=();for ((i=${#members[@]}-1;i>=0;i--)); do reversed+=("${members[i]}");done
  ar rcs "$d/repacked.a" "${reversed[@]}"
  repacked=("${archive_pairs[@]}")
  for ((i=0;i<${#repacked[@]};i+=2)); do repacked[i]=${repacked[i]/objects.a/repacked.a};done
  cmd "$G2" replay "$d/archive-repacked" "${repacked[@]}" cao_spark_provider "$approval"
  diff -qr "$d/G2" "$d/archive-repacked"
  # Only root export and approved lock slots are supplied, not member names.
  closure=("ar-closure:$d/repacked.a:cao_spark_provider" "$d/spark.o.lock")
  for ((i=2;i<${#pairs[@]};i+=2)); do closure+=(ar-next "${pairs[i+1]}"); done
  cmd "$G1" author "$d/closure-author" "${closure[@]}" cao_spark_provider
  diff -qr "$d/G1" "$d/closure-author"
  cmd "$G2" replay "$d/closure-replay" "${closure[@]}" cao_spark_provider "$approval"
  diff -qr "$d/G2" "$d/closure-replay"
  empty "$G2/cao-workspace-build" "--sdk-locked-bound-$count" "$G2" "$L2" "$w/reg" "$w/app.workspace" "$w/approved" "$d/closure-direct" "$d/bind" "$d/abi" "$d/abi.lock" "${closure[@]}" cao_spark_provider
  cmp "$d/G2/app" "$d/closure-direct/app"
  printf '\001' | empty "$d/closure-direct/app" | cmp "$d/initial" -
  bad_closure=("${closure[@]}");bad_closure[2]="$d/helper.o"
  reject "${bad_closure[@]}" cao_spark_provider "$approval"
  bad_closure=("${closure[@]}");bad_closure[0]="ar-closure:$d/repacked.a:unknown_export"
  reject "${bad_closure[@]}" cao_spark_provider "$approval"
  # A single root may now resolve across separately supplied archives.
  split_paths=()
  for f in "${members[@]}"; do
    name="${f##*/}"; lib="$d/split-${name%.o}.a"
    ar rcs "$lib" "$f"; split_paths+=("$lib")
  done
  split_list=$(IFS='|'; echo "${split_paths[*]}")
  split_closure=("${closure[@]}");split_closure[0]="ar-closure:$split_list:cao_spark_provider"
  cmd "$G1" author "$d/split-author" "${split_closure[@]}" cao_spark_provider
  diff -qr "$d/G1" "$d/split-author"
  cmd "$G2" replay "$d/split-replay" "${split_closure[@]}" cao_spark_provider "$approval"
  diff -qr "$d/G2" "$d/split-replay"
  empty "$G2/cao-workspace-build" "--sdk-locked-bound-$count" "$G2" "$L2" "$w/reg" "$w/app.workspace" "$w/approved" "$d/split-direct" "$d/bind" "$d/abi" "$d/abi.lock" "${split_closure[@]}" cao_spark_provider
  cmp "$d/G2/app" "$d/split-direct/app"
  printf '\001' | empty "$d/split-direct/app" | cmp "$d/initial" -
  reverse_split=();for ((i=${#split_paths[@]}-1;i>=0;i--));do reverse_split+=("${split_paths[i]}");done
  reverse_list=$(IFS='|'; echo "${reverse_split[*]}")
  split_closure[0]="ar-closure:$reverse_list:cao_spark_provider"
  cmd "$G2" replay "$d/split-reordered" "${split_closure[@]}" cao_spark_provider "$approval"
  diff -qr "$d/G2" "$d/split-reordered"
  # The native cohort must retain its exact approved objects even when
  # another archive offers a weak fallback with different machine code.
  printf '.text\n.weak cao_test_bias\ncao_test_bias: ud2\n' | as --64 -o "$d/rank-fallback.o"
  ar rcs "$d/rank-fallback.a" "$d/rank-fallback.o"
  ranked=("${closure[@]}")
  ranked[0]="ar-closure:$d/rank-fallback.a|$split_list:cao_spark_provider"
  cmd "$G1" author "$d/rank-author" "${ranked[@]}" cao_spark_provider
  diff -qr "$d/G1" "$d/rank-author"
  ranked[0]="ar-closure:$reverse_list|$d/rank-fallback.a:cao_spark_provider"
  cmd "$G2" replay "$d/rank-replay" "${ranked[@]}" cao_spark_provider "$approval"
  diff -qr "$d/G2" "$d/rank-replay"
  printf '\001' | empty "$d/rank-replay/app" | cmp "$d/initial" -
  echo "$count archive ranking: strong overrides weak fallback in both orders; exact cohort replay."
  bad_split=("${split_closure[@]}");bad_split[0]="ar-closure:$split_list|${split_paths[1]}:cao_spark_provider"
  reject "${bad_split[@]}" cao_spark_provider "$approval"
  bad_archive=("${archive_pairs[@]}");bad_archive[2]="ar-symbol:$d/objects.a:unknown_export"
  reject "${bad_archive[@]}" cao_spark_provider "$approval"
  cp "$d/helper.o" "$d/duplicate.o"
  ar rcs "$d/ambiguous.a" "${members[@]}" "$d/duplicate.o"
  bad_archive[2]="ar-symbol:$d/ambiguous.a:cao_test_bias"
  reject "${bad_archive[@]}" cao_spark_provider "$approval"
  # Archive selectors are not permitted in a lock, ABI or other metadata slot.
  bad_archive=("${archive_pairs[@]}");bad_archive[3]="ar:$d/objects.a:spark.o"
  reject "${bad_archive[@]}" cao_spark_provider "$approval"
  reject "${pairs[@]}" not_exported "$approval"
  reject "${pairs[@]}" cao_spark_provider "$d/missing"
  cp "$approval" "$d/altered"; printf X >>"$d/altered"
  reject "${pairs[@]}" cao_spark_provider "$d/altered"
  reject "${pairs[@]:2:2}" "${pairs[@]:0:2}" "${pairs[@]:4}" cao_spark_provider "$approval"
  ln -s "$d/helper.o" "$d/symlink.o"
  altered=("${pairs[@]}"); altered[2]="$d/symlink.o"
  reject "${altered[@]}" cao_spark_provider "$approval"
  # A fully valid new object and lock, agreed ABI, and unchanged workspace
  # must still be refused by the OLD cohort. An explicitly authored new
  # cohort authorizes the new combination, including its changed behavior.
  sed 's/    jmp cao_post_bias/    add eax,1\n    jmp cao_post_bias/' "$helper" >"$d/new.S"
  as --64 "$d/new.S" -o "$d/new.o"
  lock "$d/new.o"
  altered[2]="$d/new.o"; altered[3]="$d/new.o.lock"
  reject "${altered[@]}" cao_spark_provider "$approval"
  cmd "$G2" author "$d/new" "${altered[@]}" cao_spark_provider
  if cmp -s "$d/new/cao.cohort" "$approval"; then exit 1; fi
  printf '\001' | empty "$d/new/app" >"$d/updated"
  if cmp -s "$d/initial" "$d/updated"; then exit 1; fi
  cmd "$G1" replay "$d/newreplay" "${altered[@]}" cao_spark_provider "$d/new/cao.cohort"
  diff -qr "$d/new" "$d/newreplay"
  # Replace just one archived object: old object/cohort locks must reject;
  # explicitly author the updated lock with an archive and replay raw bytes.
  updated_members=("${members[@]}")
  updated_members[1]="$d/new.o"
  ar rcs "$d/updated.a" "${updated_members[@]}"
  updated_archive=("${archive_pairs[@]}")
  for ((i=0;i<${#updated_archive[@]};i+=2)); do updated_archive[i]=${updated_archive[i]/objects.a/updated.a};done
  reject "${updated_archive[@]}" cao_spark_provider "$approval"
  updated_archive[3]="$d/new.o.lock"
  reject "${updated_archive[@]}" cao_spark_provider "$approval"
  updated_closure=("${closure[@]}");updated_closure[0]="ar-closure:$d/updated.a:cao_spark_provider"
  reject "${updated_closure[@]}" cao_spark_provider "$approval"
  updated_closure[3]="$d/new.o.lock"
  reject "${updated_closure[@]}" cao_spark_provider "$approval"
  cmd "$G1" author "$d/closure-new" "${updated_closure[@]}" cao_spark_provider
  diff -qr "$d/new" "$d/closure-new"
  cmd "$G2" replay "$d/closure-new-replay" "${updated_closure[@]}" cao_spark_provider "$d/new/cao.cohort"
  diff -qr "$d/new" "$d/closure-new-replay"
  ar rcs "$d/split-new.a" "$d/new.o"
  split_paths[1]="$d/split-new.a"
  new_split_list=$(IFS='|'; echo "${split_paths[*]}")
  updated_split=("${closure[@]}");updated_split[0]="ar-closure:$new_split_list:cao_spark_provider"
  reject "${updated_split[@]}" cao_spark_provider "$approval"
  updated_split[3]="$d/new.o.lock"
  reject "${updated_split[@]}" cao_spark_provider "$approval"
  cmd "$G2" author "$d/split-new" "${updated_split[@]}" cao_spark_provider
  diff -qr "$d/new" "$d/split-new"
  cmd "$G1" replay "$d/split-new-replay" "${updated_split[@]}" cao_spark_provider "$d/new/cao.cohort"
  diff -qr "$d/new" "$d/split-new-replay"
  echo "$count cross-archive closure: separate packages, author/replay/direct, reordered, old lock and old cohort refused, upgraded exact replay."
  echo "$count recursive closure: author/replay/direct byte-equivalent; old lock and old cohort rejected; new closure approved."
  cmd "$G1" author "$d/archive-new" "${updated_archive[@]}" cao_spark_provider
  diff -qr "$d/new" "$d/archive-new"
  cmd "$G2" replay "$d/archive-new-replay" "${altered[@]}" cao_spark_provider "$d/archive-new/cao.cohort"
  diff -qr "$d/new" "$d/archive-new-replay"
  echo "$count archive: identical raw/selected/repacked cohort and direct build; changed object, wrong metadata and ambiguous/absent symbols refused; upgraded archive replayed."
  # Repacking the unchanged source at a higher package version and resolving
  # a valid new workspace lock also requires a new cohort approval.
  if [[ $count == four ]]; then
    cp -R "$w/author-pkg" "$w/author-next"
    sed -i 's/1\.0\.0/1.0.1/g' "$w/author-next/cao.index"
    rm "$w/author-next/cao.package"
    empty "$G2/cao-workspace-build" --sdk-pack "$G2" "$w/author-next" "$w/author-next/cao.index" "$w/author-next/cao.package"
    pin=$(empty "$G2/cao-integrity" sha256 "$w/author-next/cao.package")
    empty "$G2/cao-workspace-build" --sdk-registry "$G2" "$w/reg-next" "$w/author-pkg" "$basepin" - "$w/author-next" "$pin" -
    sed 's/1\.0\.0/1.0.1/g' "$w/app.workspace" >"$w/next.workspace"
    empty "$G2/cao-workspace-range" "$G2/cao-workspace-replay" "$G2/cao-integrity" "$w/reg-next" "$w/next.workspace" "$w/next-resolve"
    cp "$w/next-resolve/cao.resolved" "$w/next.approved"
    COHORT_REGISTRY="$w/reg-next" COHORT_WORKSPACE="$w/next.workspace" COHORT_WORKSPACE_LOCK="$w/next.approved" reject "${pairs[@]}" cao_spark_provider "$approval"
    COHORT_REGISTRY="$w/reg-next" COHORT_WORKSPACE="$w/next.workspace" COHORT_WORKSPACE_LOCK="$w/next.approved" cmd "$G2" author "$d/new-workspace" "${pairs[@]}" cao_spark_provider
    cmp "$w/next.approved" "$d/new-workspace/cao.resolved"
    cmp "$d/G2/app" "$d/new-workspace/app"
    if cmp -s "$d/new-workspace/cao.cohort" "$approval"; then exit 1; fi
    echo 'Fresh valid workspace lock refused by old cohort; new cohort author succeeded.'
  fi
  # Filename changes do not affect the content-based record.
  cp "$d/helper.o" "$d/renamed.o"; cp "$d/helper.o.lock" "$d/renamed.lock"
  renamed=("${pairs[@]}"); renamed[2]="$d/renamed.o"; renamed[3]="$d/renamed.lock"
  cmd "$G2" replay "$d/renamed" "${renamed[@]}" cao_spark_provider "$approval"
  diff -qr "$d/G2" "$d/renamed"
  if cmd "$G2" replay "$d/G2" "${pairs[@]}" cao_spark_provider "$approval"; then exit 1; fi
  diff -qr "$d/G1" "$d/G2"
  if [[ $count == two ]]; then
    truncate -s 4194305 "$d/oversize.o"
    oversized=("${pairs[@]}"); oversized[2]="$d/oversize.o"
    reject "${oversized[@]}" cao_spark_provider "$approval"
    echo 'Snapshot size limit refused before linking.'
    cmd "$G1" replay "$d/race" "${pairs[@]}" cao_spark_provider "$approval" & p1=$!
    cmd "$G2" replay "$d/race" "${pairs[@]}" cao_spark_provider "$approval" & p2=$!
    successes=0
    if wait "$p1"; then successes=$((successes+1)); fi
    if wait "$p2"; then successes=$((successes+1)); fi
    [[ $successes == 1 ]]
    diff -qr "$d/G2" "$d/race"
    echo 'Concurrent same-directory cohort replay: exactly one complete result.'
  fi
  test -z "$(find "$d" -type d -name '*.cao-replay.*')"
  printf '%s cohort: original and update replayed, renamed input accepted, seven refusals. ' "$count"
  od -An -tx1 "$d/initial" "$d/updated"
done
