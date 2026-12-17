#!/bin/bash
set -eu
cd "${1:-.}"
w=$(mktemp -d)
trap 'rm -rf -- "$w"' EXIT
n=$PWD/native-toolchain/experimental/linux-x64
t=$PWD/native-toolchain/linux-x64
src=$PWD/examples/native/static-provider.cao
sed 's/1\.0\.0/1.0.11/g' examples/native/provider/spark.tsv >"$w/abi"
sed 's/1\.0\.0/1.0.11/g' examples/native/static-provider.caobind >"$w/bind"
run() { env -i PATH=/nonexistent "$@"; }
digest="$w/digest"
run "$n/cao-sha256" "$t" "$w/abi" >"$digest"
run "$n/cao-abi-envelope" "$t" "$w/abi" "$w/identity" >"$w/carrier"
id="$w/identity"
run "$n/cao-sha256" "$t" "$w/abi" --emit-lock "$id" >"$w/abi.lock"
lock() { run "$n/cao-sha256" "$t" "$1" --emit-object-lock "$id" "$digest" >"$1.lock"; }
for f in spark helper constants; do
    as --64 verification/three-object/"$f.S" -o "$w/$f.o"
    lock "$w/$f.o"
done
link() {
    run "$n/cao-two-object" --locked-three "$PWD" "$src" "$w/bind" "$w/abi" "$w/abi.lock" \
        "$w/spark.o" "$w/spark.o.lock" "$w/helper.o" "$w/helper.o.lock" "$1" "$2" cao_spark_provider
}
link "$w/constants.o" "$w/constants.o.lock" >"$w/merged.caohex"
run "$t/provider-hex" <"$w/merged.caohex" >"$w/frame"
run "$t/elf-object-pack" <"$w/frame" >"$w/merged.o"
lock "$w/merged.o"
run "$n/cao-bound-schedule" --native-bound --provider-object "$PWD" "$w/app" "$src" "$w/bind" "$w/abi" "$w/abi.lock" "$w/merged.o" "$w/merged.o.lock"
test "$(printf '\1' |run "$w/app"|od -An -tx1 |tr -d " \n")" = 0c06ffff
sha256sum "$w/app"
if link "$w/constants.o" "$w/helper.o.lock" >"$w/bad"; then exit 1; fi
test ! -s "$w/bad"
if link "$w/spark.o" "$w/spark.o.lock" >"$w/duplicate"; then exit 1; fi
test ! -s "$w/duplicate"
sed 's/cao_ro_bias/cao_missing_bias/g' verification/three-object/constants.S >"$w/missing.S"
as --64 "$w/missing.S" -o "$w/missing.o"
lock "$w/missing.o"
if link "$w/missing.o" "$w/missing.o.lock" >"$w/missing"; then exit 1; fi
test ! -s "$w/missing"
