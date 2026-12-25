#!/bin/bash
# SPDX-License-Identifier: MIT
# GNU as/ar and Python only fabricate test inputs; the SDK runs in empty PATH.
set -euo pipefail
r=$(cd -- "${1:-.}" && pwd -P)
cd "$r"
w=$(mktemp -d)
trap 'rm -rf -- "$w"' EXIT
n=$r/native-toolchain/experimental/linux-x64
t=$r/native-toolchain/linux-x64
s=$r/examples/native/static-provider.cao
run(){ env -i PATH=/nonexistent "$@"; }
sed 's/cao-spark 1\.0\.0/cao-spark 1.0.12/' examples/native/static-provider.caobind >"$w/bind"
sed 's/1\.0\.0/1.0.12/g' examples/native/provider/spark.tsv >"$w/abi"
run "$n/cao-sha256" "$t" "$w/abi" >"$w/digest"
run "$n/cao-abi-envelope" "$t" "$w/abi" "$w/id" >"$w/carrier"
run "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$w/id" >"$w/abi.lock"
for f in spark helper constants return; do
 as --64 "verification/four-object/$f.S" -o "$w/$f.o"
 run "$n/cao-sha256" "$t" "$w/$f.o" --emit-object-lock "$w/id" "$w/digest" >"$w/$f.lock"
done
cp "$w/helper.o" "$w/long_independent_helper_member.o"
ar rcs "$w/lib.a" "$w/spark.o" "$w/long_independent_helper_member.o" "$w/constants.o" "$w/return.o"
formal(){
 local out=$1;shift
 run "$n/cao-bound-schedule" --native-bound-four "$r" "$out" "$s" "$w/bind" "$w/abi" "$w/abi.lock" \
  "$1" "$w/spark.lock" "$2" "$w/helper.lock" "$3" "$w/constants.lock" "$4" "$w/return.lock" cao_spark_provider
}
formal "$w/baseline" "$w/spark.o" "$w/helper.o" "$w/constants.o" "$w/return.o"
printf '\014\006\377\377' >"$w/expected"
check(){ cmp "$w/baseline" "$1"; printf '\001' | run "$1" | cmp "$w/expected" -; }
check "$w/baseline"
formal "$w/gnu-members" "ar:$w/lib.a:spark.o" "ar:$w/lib.a:long_independent_helper_member.o" "ar:$w/lib.a:constants.o" "ar:$w/lib.a:return.o"
check "$w/gnu-members"
formal "$w/gnu-symbols" "ar-symbol:$w/lib.a:cao_spark_provider" "ar-symbol:$w/lib.a:cao_test_bias" "ar-symbol:$w/lib.a:cao_ro_bias" "ar-symbol:$w/lib.a:cao_return_core"
check "$w/gnu-symbols"
# BSD inline names, a padded index record, and malformed input mutations.
python3 - "$w" <<'PY'
from pathlib import Path
import sys
w=Path(sys.argv[1])
def member(token,value):
    h=token.encode().ljust(16)+b'0'.ljust(12)+b'0'.ljust(6)+b'0'.ljust(6)+b'644'.ljust(8)+str(len(value)).encode().ljust(10)+b'`\n'
    assert len(h)==60
    return h+value+(b'\n' if len(value)%2 else b'')
def inline(name,bytes_):
    b=name.encode()+b'\0'*(4-len(name)%4)
    return member(f'#1/{len(b)}',b+bytes_)
names=['spark','long_independent_helper_member','constants','return']
bsd=b'!<arch>\n'+inline('__.SYMDEF SORTED',b'\0'*8)+b''.join(inline(n+'.o',(w/(n+'.o')).read_bytes()) for n in names)
(w/'bsd.a').write_bytes(bsd)
gnu=(w/'lib.a').read_bytes()
(w/'truncated.a').write_bytes(gnu[:-1])
(w/'bad-header.a').write_bytes(gnu[:66]+b'XX'+gnu[68:])
(w/'duplicate-member.a').write_bytes(b'!<arch>\n'+member('spark.o/',(w/'spark.o').read_bytes())*2)
(w/'duplicate-symbol.a').write_bytes(b'!<arch>\n'+member('spark.o/',(w/'spark.o').read_bytes())+member('copy.o/',(w/'spark.o').read_bytes()))
(w/'no-index.a').write_bytes(b'!<arch>\n'+b''.join(member(n+'.o/',(w/(n+'.o')).read_bytes()) for n in ['spark','helper','constants','return']))
(w/'thin.a').write_bytes(b'!<thin>\n')
(w/'wrong-member.a').write_bytes(b'!<arch>\n'+member('spark.o/',(w/'helper.o').read_bytes()))
# GNU long-name selector must address an entry start.
long_token=gnu.find(b'/0'+b' '*14)
assert long_token>=0
(w/'bad-name-offset.a').write_bytes(gnu[:long_token]+b'/1'+gnu[long_token+2:])
PY
formal "$w/bsd" "ar:$w/bsd.a:spark.o" "ar-symbol:$w/bsd.a:cao_test_bias" "ar:$w/bsd.a:constants.o" "ar-symbol:$w/bsd.a:cao_return_core"
check "$w/bsd"
formal "$w/no-index" "ar-symbol:$w/no-index.a:cao_spark_provider" "ar-symbol:$w/no-index.a:cao_test_bias" "ar-symbol:$w/no-index.a:cao_ro_bias" "ar-symbol:$w/no-index.a:cao_return_core"
check "$w/no-index"
reject(){
 local name=$1 selector=$2
 if formal "$w/$name" "$selector" "$w/helper.o" "$w/constants.o" "$w/return.o"; then
  echo "unexpected success: $name" >&2; exit 1
 fi
 test ! -e "$w/$name"
}
reject miss-member "ar:$w/lib.a:missing.o"
reject miss-symbol "ar-symbol:$w/lib.a:missing"
reject corrupt-header "ar:$w/bad-header.a:spark.o"
reject incomplete "ar:$w/truncated.a:spark.o"
reject duplicate-member "ar:$w/duplicate-member.a:spark.o"
reject duplicate-symbol "ar-symbol:$w/duplicate-symbol.a:cao_spark_provider"
reject thin "ar:$w/thin.a:spark.o"
reject wrong-lock "ar:$w/wrong-member.a:spark.o"
reject bad-name-offset "ar:$w/bad-name-offset.a:spark.o"
reject traversal "ar:$w/lib.a:../spark.o"
printf 'native archive: GNU member/symbol, BSD inline, absent index, baseline byte-exact and actual execution; 10 negative cases refused\n'

# Recursively select from a repacked, deliberately reversed archive. The
# caller grants individual object locks in dependency discovery order.
printf '.text\n.global unrelated\nunrelated: ret\n' >"$w/unrelated.S"
as --64 "$w/unrelated.S" -o "$w/unrelated.o"
ar rcs "$w/reversed.a" "$w/unrelated.o" "$w/return.o" "$w/constants.o" "$w/long_independent_helper_member.o" "$w/spark.o"
formal "$w/closure" "ar-closure:$w/reversed.a:cao_spark_provider" ar-next ar-next ar-next
check "$w/closure"
formal "$w/closure-bsd" "ar-closure:$w/bsd.a:cao_spark_provider" ar-next ar-next ar-next
check "$w/closure-bsd"
formal "$w/closure-no-index" "ar-closure:$w/no-index.a:cao_spark_provider" ar-next ar-next ar-next
check "$w/closure-no-index"
ar rcs "$w/incomplete-deps.a" "$w/spark.o" "$w/helper.o" "$w/constants.o"
cp "$w/helper.o" "$w/ambiguous.o"
ar rcs "$w/ambiguous-deps.a" "$w/spark.o" "$w/helper.o" "$w/ambiguous.o" "$w/constants.o" "$w/return.o"
closure_reject(){
 local name=$1;shift
 if formal "$w/$name" "$@"; then echo "unexpected closure success: $name" >&2; exit 1; fi
 test ! -e "$w/$name"
}
closure_reject closure-missing "ar-closure:$w/incomplete-deps.a:cao_spark_provider" ar-next ar-next ar-next
closure_reject closure-ambiguous "ar-closure:$w/ambiguous-deps.a:cao_spark_provider" ar-next ar-next ar-next
closure_reject closure-wrong-root "ar-closure:$w/reversed.a:unrelated" ar-next ar-next ar-next
closure_reject closure-placeholder "ar-closure:$w/reversed.a:cao_spark_provider" "$w/helper.o" ar-next ar-next
closure_reject closure-wrong-lock "ar-closure:$w/reversed.a:cao_test_bias" ar-next ar-next ar-next
# Exact count and O_EXCL behaviour are checked directly on the native helper.
mkdir "$w/slots"
if run "$n/cao-archive" --closure "ar-symbol:$w/reversed.a:cao_spark_provider" 3 "$w/slots"; then exit 1; fi
test -z "$(ls -A "$w/slots")"
printf 'keep' >"$w/slots/archive-1.o"
if run "$n/cao-archive" --closure "ar-symbol:$w/reversed.a:cao_spark_provider" 4 "$w/slots"; then exit 1; fi
test ! -e "$w/slots/archive-0.o"
test "$(cat "$w/slots/archive-1.o")" = keep
# Exercise shorter closures: fixture assembly only, no external runtime tools.
cat verification/four-object/spark.S verification/four-object/helper.S >"$w/merged-sh.S"
cat verification/four-object/constants.S verification/four-object/return.S >"$w/merged-cr.S"
as --64 "$w/merged-sh.S" -o "$w/merged-sh.o"
as --64 "$w/merged-cr.S" -o "$w/merged-cr.o"
for f in merged-sh merged-cr; do
 run "$n/cao-sha256" "$t" "$w/$f.o" --emit-object-lock "$w/id" "$w/digest" >"$w/$f.lock"
done
ar rcs "$w/pair.a" "$w/merged-cr.o" "$w/merged-sh.o"
ar rcs "$w/trio.a" "$w/return.o" "$w/constants.o" "$w/merged-sh.o"
for count in two three; do
 if [[ $count == two ]]; then a=$w/pair.a; objs=("$w/merged-sh.o" "$w/merged-sh.lock" "$w/merged-cr.o" "$w/merged-cr.lock"); placeholders=(ar-next "$w/merged-cr.lock")
 else a=$w/trio.a; objs=("$w/merged-sh.o" "$w/merged-sh.lock" "$w/constants.o" "$w/constants.lock" "$w/return.o" "$w/return.lock"); placeholders=(ar-next "$w/constants.lock" ar-next "$w/return.lock"); fi
 run "$n/cao-bound-schedule" --native-bound-"$count" "$r" "$w/raw-$count" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "${objs[@]}" cao_spark_provider
 run "$n/cao-bound-schedule" --native-bound-"$count" "$r" "$w/auto-$count" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "ar-closure:$a:cao_spark_provider" "$w/merged-sh.lock" "${placeholders[@]}" cao_spark_provider
 cmp "$w/raw-$count" "$w/auto-$count"
 printf '\001' | run "$w/auto-$count" | cmp "$w/expected" -
done
# Optional weak undefined symbol must not cause an otherwise unused member to be pulled.
cat verification/four-object/spark.S > "$w/weak-root.S"
cat >> "$w/weak-root.S" <<'ASM'
.weak unused_weak
.section .data,"aw",@progbits
.quad unused_weak
ASM
printf '.text\n.global unused_weak\nunused_weak: ret\n' > "$w/unused-weak.S"
as --64 "$w/weak-root.S" -o "$w/weak-root.o"
as --64 "$w/unused-weak.S" -o "$w/unused-weak.o"
ar rcs "$w/weak.a" "$w/unused-weak.o" "$w/return.o" "$w/constants.o" "$w/helper.o" "$w/weak-root.o"
mkdir "$w/weak-slots"
run "$n/cao-archive" --closure "ar-symbol:$w/weak.a:cao_spark_provider" 4 "$w/weak-slots"
cmp "$w/weak-root.o" "$w/weak-slots/archive-0.o"
cmp "$w/helper.o" "$w/weak-slots/archive-1.o"
cmp "$w/constants.o" "$w/weak-slots/archive-2.o"
cmp "$w/return.o" "$w/weak-slots/archive-3.o"
# A fifth required member (rather than a fifth unrelated member) must fail.
sed 's/jmp cao_bias_core/jmp fifth_required/' verification/four-object/return.S >"$w/five-return.S"
printf '.text\n.global fifth_required\nfifth_required: jmp cao_bias_core\n' >"$w/fifth.S"
as --64 "$w/five-return.S" -o "$w/five-return.o"
as --64 "$w/fifth.S" -o "$w/fifth.o"
ar rcs "$w/five.a" "$w/spark.o" "$w/helper.o" "$w/constants.o" "$w/five-return.o" "$w/fifth.o"
mkdir "$w/five-slots"
if run "$n/cao-archive" --closure "ar-symbol:$w/five.a:cao_spark_provider" 4 "$w/five-slots"; then exit 1; fi
test -z "$(ls -A "$w/five-slots")"
printf 'native recursive archive: 2/3/4 slots, repack, BSD and no index, cycle closure, weak non-extraction, 8 rejected cases; byte-exact real programs\n'

# Independently packaged archives, each with its own GNU symbol/name table.
ar rcs "$w/root.a" "$w/spark.o" "$w/unrelated.o"
ar rcs "$w/dep1.a" "$w/long_independent_helper_member.o"
ar rcs "$w/dep2.a" "$w/constants.o"
ar rcs "$w/dep3.a" "$w/return.o"
cross="$w/root.a|$w/dep1.a|$w/dep2.a|$w/dep3.a"
formal "$w/cross" "ar-closure:$cross:cao_spark_provider" ar-next ar-next ar-next
check "$w/cross"
formal "$w/cross-reordered" "ar-closure:$w/dep3.a|$w/dep2.a|$w/root.a|$w/dep1.a:cao_spark_provider" ar-next ar-next ar-next
check "$w/cross-reordered"
# Root can be in an index-free archive and dependencies in GNU/BSD formats.
python3 - "$w" <<'PY2'
from pathlib import Path
import sys
w=Path(sys.argv[1])
def member(token,value):
 h=token.encode().ljust(16)+b'0'.ljust(12)+b'0'.ljust(6)+b'0'.ljust(6)+b'644'.ljust(8)+str(len(value)).encode().ljust(10)+b'\x60\n'
 assert len(h)==60
 return h+value+(b'\n' if len(value)%2 else b'')
def inline(name,value):
 n=name.encode()+b'\0'*(4-len(name)%4)
 return member(f'#1/{len(n)}',n+value)
(w/'root-no-index.a').write_bytes(b'!<arch>\n'+member('spark.o/',(w/'spark.o').read_bytes()))
(w/'dep-bsd.a').write_bytes(b'!<arch>\n'+inline('__.SYMDEF SORTED',b'\0'*8)+inline('return.o',(w/'return.o').read_bytes()))
PY2
formal "$w/cross-mixed" "ar-closure:$w/root-no-index.a|$w/dep1.a|$w/dep2.a|$w/dep-bsd.a:cao_spark_provider" ar-next ar-next ar-next
check "$w/cross-mixed"
ar rcs "$w/copydep.a" "$w/helper.o"
ln "$w/dep1.a" "$w/alias.a"
closure_reject cross-missing "ar-closure:$w/root.a|$w/dep1.a|$w/dep2.a:cao_spark_provider" ar-next ar-next ar-next
closure_reject cross-ambiguous "ar-closure:$cross|$w/copydep.a:cao_spark_provider" ar-next ar-next ar-next
closure_reject cross-duplicate-inode "ar-closure:$cross|$w/alias.a:cao_spark_provider" ar-next ar-next ar-next
closure_reject cross-malformed "ar-closure:$cross|$w/truncated.a:cao_spark_provider" ar-next ar-next ar-next
closure_reject cross-trailing "ar-closure:$cross|:cao_spark_provider" ar-next ar-next ar-next
closure_reject cross-relative "ar-closure:$cross|relative.a:cao_spark_provider" ar-next ar-next ar-next
# Eight independent archives can be searched; the ninth fails even if unused.
for i in 1 2 3 4 5; do
 printf '.text\n.global unused_%s\n unused_%s: ret\n' "$i" "$i" >"$w/u$i.S"
 as --64 "$w/u$i.S" -o "$w/u$i.o"; ar rcs "$w/u$i.a" "$w/u$i.o"
done
eight="$cross|$w/u1.a|$w/u2.a|$w/u3.a|$w/u4.a"
formal "$w/cross-eight" "ar-closure:$eight:cao_spark_provider" ar-next ar-next ar-next
check "$w/cross-eight"
closure_reject cross-nine "ar-closure:$eight|$w/u5.a:cao_spark_provider" ar-next ar-next ar-next
# Aggregate byte allowance is not a per-archive allowance.
truncate -s 8388608 "$w/oversized.a"
closure_reject cross-over-budget "ar-closure:$cross|$w/oversized.a:cao_spark_provider" ar-next ar-next ar-next
printf 'cross archive: 4 independent GNU/mixed BSD/no-index and 8 archives, reordered byte-identical execution, 8 negative cases refused\n'

# Bound aggregate search work for hostile/huge symbol tables. The 256-reference
# boundary works; the 257th strong undefined symbol is rejected before writes.
for size in 256 257; do
 {
  printf '.text\n.global cap_root\ncap_root: ret\n.section .data,"aw",@progbits\n'
  for ((i=0;i<size;i++)); do printf '.quad cap_sym%s\n' "$i"; done
 } >"$w/cap-root-$size.S"
 {
  printf '.text\n'
  for ((i=0;i<size;i++)); do printf '.globl cap_sym%s\ncap_sym%s: ret\n' "$i" "$i"; done
 } >"$w/cap-dep-$size.S"
 as --64 "$w/cap-root-$size.S" -o "$w/cap-root-$size.o"
 as --64 "$w/cap-dep-$size.S" -o "$w/cap-dep-$size.o"
 ar rcs "$w/cap-root-$size.a" "$w/cap-root-$size.o"
 ar rcs "$w/cap-dep-$size.a" "$w/cap-dep-$size.o"
 mkdir "$w/cap-slots-$size"
 if [[ $size == 256 ]]; then
  run "$n/cao-archive" --closure "ar-symbol:$w/cap-root-$size.a|$w/cap-dep-$size.a:cap_root" 2 "$w/cap-slots-$size"
  cmp "$w/cap-root-$size.o" "$w/cap-slots-$size/archive-0.o"
  cmp "$w/cap-dep-$size.o" "$w/cap-slots-$size/archive-1.o"
 else
  if run "$n/cao-archive" --closure "ar-symbol:$w/cap-root-$size.a|$w/cap-dep-$size.a:cap_root" 2 "$w/cap-slots-$size"; then exit 1; fi
  test -z "$(ls -A "$w/cap-slots-$size")"
 fi
done
printf 'cross archive: 256 strong-reference boundary accepted, 257 refused before output\n'

# PIC closure with a weak optional address. No real reference targets the
# GNU synthetic GOT marker; do not demand an archive member for that marker.
sed '/^    add eax,dword ptr/i\    mov r11,-1\n    stc\n    mov r11,[rip+unused_weak@GOTPCREL]\n    jnc bad_alignment\n    test r11,r11\n    jnz bad_alignment' verification/four-object/helper.S >"$w/pic-helper.S"
printf '\n.weak unused_weak\n' >>"$w/pic-helper.S"
as --64 "$w/pic-helper.S" -o "$w/pic-helper.o"
readelf -Ws "$w/pic-helper.o" | grep -E 'UND _GLOBAL_OFFSET_TABLE_$'
run "$n/cao-sha256" "$t" "$w/pic-helper.o" --emit-object-lock "$w/id" "$w/digest" >"$w/pic-helper.lock"
raw=("$w/spark.o" "$w/spark.lock" "$w/pic-helper.o" "$w/pic-helper.lock" "$w/constants.o" "$w/constants.lock" "$w/return.o" "$w/return.lock")
run "$n/cao-bound-schedule" --native-bound-four "$r" "$w/pic-raw" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "${raw[@]}" cao_spark_provider
ar rcs "$w/pic-closure.a" "$w/unused-weak.o" "$w/return.o" "$w/constants.o" "$w/pic-helper.o" "$w/spark.o"
run "$n/cao-bound-schedule" --native-bound-four "$r" "$w/pic-closure" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "ar-closure:$w/pic-closure.a:cao_spark_provider" "$w/spark.lock" ar-next "$w/pic-helper.lock" ar-next "$w/constants.lock" ar-next "$w/return.lock" cao_spark_provider
cmp "$w/pic-raw" "$w/pic-closure"
printf '\001' | run "$w/pic-closure" | cmp "$w/expected" -
# A true GOT-base reference must not be silently ignored by the marker rule.
cp "$w/pic-helper.S" "$w/pic-marker.S"
printf '\n.data\n.quad _GLOBAL_OFFSET_TABLE_\n' >>"$w/pic-marker.S"
as --64 "$w/pic-marker.S" -o "$w/pic-marker.o"
readelf -Wr "$w/pic-marker.o" | grep -E "R_X86_64_.*_GLOBAL_OFFSET_TABLE_"
ar rcs "$w/pic-marker.a" "$w/pic-marker.o" "$w/constants.o" "$w/return.o" "$w/spark.o"
mkdir "$w/pic-marker-slots"
if run "$n/cao-archive" --closure "ar-symbol:$w/pic-marker.a:cao_spark_provider" 4 "$w/pic-marker-slots"; then exit 1; fi
test -z "$(ls -A "$w/pic-marker-slots")"
echo 'native PIC archive closure: weak optional GOT pointer zero, raw and recursive programs byte-identical; referenced GOT-base marker refused'

# Selection is now rank-based, not index/member order. A unique strong
# definition beats COMMON and weak; equal best ranks remain ambiguous.
for f in spark helper; do
 sed 's/^\.global /\.weak /' "verification/four-object/$f.S" >"$w/weak-$f.S"
 as --64 "$w/weak-$f.S" -o "$w/weak-$f.o"
done
cp "$w/weak-helper.o" "$w/weak-helper-copy.o"
ar rcs "$w/weak-alternatives.a" "$w/weak-spark.o" "$w/weak-helper.o" "$w/weak-helper-copy.o"
ar rcs "$w/strong-alternatives.a" "$w/spark.o" "$w/helper.o" "$w/constants.o" "$w/return.o"
# Two lower-rank definitions do not obscure a later unique strong definition.
ar rcs "$w/rank-mixed.a" "$w/weak-spark.o" "$w/weak-helper.o" "$w/weak-helper-copy.o" "$w/spark.o" "$w/helper.o" "$w/constants.o" "$w/return.o"
formal "$w/rank-symbol" "ar-symbol:$w/rank-mixed.a:cao_spark_provider" "ar-symbol:$w/rank-mixed.a:cao_test_bias" "ar-symbol:$w/rank-mixed.a:cao_ro_bias" "ar-symbol:$w/rank-mixed.a:cao_return_core"
check "$w/rank-symbol"
formal "$w/rank-closure" "ar-closure:$w/rank-mixed.a:cao_spark_provider" ar-next ar-next ar-next
check "$w/rank-closure"
for order in forward reverse; do
 paths="$w/weak-alternatives.a|$w/strong-alternatives.a"
 if [ "$order" = reverse ]; then paths="$w/strong-alternatives.a|$w/weak-alternatives.a"; fi
 formal "$w/rank-cross-$order" "ar-closure:$paths:cao_spark_provider" ar-next ar-next ar-next
 check "$w/rank-cross-$order"
done
# A sole weak definition is still a genuine dependency and the raw and
# archive paths agree, but the previous strong object lock does not approve it.
ar rcs "$w/rank-weak-only.a" "$w/spark.o" "$w/weak-helper.o" "$w/constants.o" "$w/return.o"
run "$n/cao-sha256" "$t" "$w/weak-helper.o" --emit-object-lock "$w/id" "$w/digest" >"$w/weak-helper.lock"
closure_reject rank-changed-lock "ar-closure:$w/rank-weak-only.a:cao_spark_provider" ar-next ar-next ar-next
run "$n/cao-bound-schedule" --native-bound-four "$r" "$w/rank-weak-image" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "ar-closure:$w/rank-weak-only.a:cao_spark_provider" "$w/spark.lock" ar-next "$w/weak-helper.lock" ar-next "$w/constants.lock" ar-next "$w/return.lock" cao_spark_provider
run "$n/cao-bound-schedule" --native-bound-four "$r" "$w/rank-weak-raw" "$s" "$w/bind" "$w/abi" "$w/abi.lock" "$w/spark.o" "$w/spark.lock" "$w/weak-helper.o" "$w/weak-helper.lock" "$w/constants.o" "$w/constants.lock" "$w/return.o" "$w/return.lock" cao_spark_provider
cmp "$w/rank-weak-image" "$w/rank-weak-raw"
printf '\001' | run "$w/rank-weak-image" | cmp "$w/expected" -
ar rcs "$w/rank-weak-tie.a" "$w/spark.o" "$w/weak-helper.o" "$w/weak-helper-copy.o" "$w/constants.o" "$w/return.o"
closure_reject rank-weak-tie "ar-closure:$w/rank-weak-tie.a:cao_spark_provider" ar-next ar-next ar-next
closure_reject rank-strong-tie "ar-closure:$w/rank-mixed.a|$w/strong-alternatives.a:cao_spark_provider" ar-next ar-next ar-next
# Exercise the exact COMMON versus initialized strong/weak definitions without
# pretending that selecting one COMMON implements general COMMON coalescing.
printf '.comm ranked_data,8,8\n' | as --64 -o "$w/common-data.o"
printf '.data\n.weak ranked_data\nranked_data: .quad 1\n' | as --64 -o "$w/weak-data.o"
printf '.data\n.globl ranked_data\nranked_data: .quad 2\n' | as --64 -o "$w/strong-data.o"
cp "$w/common-data.o" "$w/common-copy.o"
ar rcs "$w/rank-common.a" "$w/weak-data.o" "$w/common-data.o"
run "$n/cao-archive" "ar-symbol:$w/rank-common.a:ranked_data" "$w/selected-common.o"
cmp "$w/common-data.o" "$w/selected-common.o"
ar rcs "$w/rank-data.a" "$w/common-data.o" "$w/common-copy.o" "$w/weak-data.o" "$w/strong-data.o"
run "$n/cao-archive" "ar-symbol:$w/rank-data.a:ranked_data" "$w/selected-strong.o"
cmp "$w/strong-data.o" "$w/selected-strong.o"
ar rcs "$w/rank-common-tie.a" "$w/common-data.o" "$w/common-copy.o" "$w/weak-data.o"
if run "$n/cao-archive" "ar-symbol:$w/rank-common-tie.a:ranked_data" "$w/tied.o"; then exit 1; fi
test ! -e "$w/tied.o"
if run "$n/cao-archive" "ar-symbol:$w/rank-weak-tie.a:cao_test_bias" "$w/tied-weak.o"; then exit 1; fi
test ! -e "$w/tied-weak.o"
printf 'native archive ranked symbols: five actual bound builds, strong/COMMON/weak precedence, order independence, five tie/stale-lock refusals\n'
