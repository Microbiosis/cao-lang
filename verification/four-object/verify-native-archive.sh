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
