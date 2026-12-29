#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
set -euo pipefail
cd -- "$(dirname -- "$0")/../.."
s=$(mktemp -d)
trap 'rm -rf -- "$s"' EXIT
mode=${1:-}
case "$mode" in
  --reference) : "${CLANG:?Set path to Clang with LLD for developer-only regeneration}";;
  --replay) :;;
  *) echo 'usage: build.sh --replay | --reference' >&2; exit 2;;
esac
rebuild() {
    local arch=$1 isa=$2 tag=$3 stem="$s/$1"
    local src="source/runtime/linux-$arch-trio.cao"
    local dst="native-toolchain/experimental/linux-$arch/cao-prel-link-trio"
    if [[ $mode == --reference ]]; then
        local flags=()
        if [[ $arch == riscv64 ]]; then flags=(-march=rv64im -mabi=lp64); fi
        for role in app app-direct app-multi provider provider-ro provider-ro-pool provider-ro-named provider-rw provider-bss provider-sections provider-stdlib provider-repeat provider-multi-text app-multi-text stdlib-multi-text app-cross-symbol stdlib-cross-symbol provider-cross-symbol app-cross-data stdlib-cross-data provider-cross-data app-data-origin stdlib-data-origin provider-data-origin; do
            "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -c \
                "verification/armrv-trio/fixtures/$role.S" \
                -o "verification/armrv-trio/fixtures/$tag-$role.o"
        done
        "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_LOCAL_DATA_PTR -c \
            verification/armrv-trio/fixtures/stdlib-data-origin.S \
            -o "verification/armrv-trio/fixtures/$tag-stdlib-local-data-origin.o"
        for role in app stdlib; do
            "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_ABSOLUTE_PTR -DCAO_LOCAL_DATA_PTR -c \
                "verification/armrv-trio/fixtures/$role-data-origin.S" \
                -o "verification/armrv-trio/fixtures/$tag-$role-absolute-data.o"
        done
        for role in app provider; do
            "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_FUNCTION_PTR -DCAO_ABSOLUTE_PTR -c \
                "verification/armrv-trio/fixtures/$role-data-origin.S" \
                -o "verification/armrv-trio/fixtures/$tag-$role-function-pointer.o"
        done
        for bits in 32 64; do
            local ptr_flags=()
            [[ $bits != 32 ]] || ptr_flags=(-DCAO_ABSOLUTE32)
            "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_FUNCTION_PTR -DCAO_ABSOLUTE_PTR -DCAO_WEAK_PTR "${ptr_flags[@]}" -c \
                verification/armrv-trio/fixtures/app-data-origin.S -o "verification/armrv-trio/fixtures/$tag-app-weak-ptr$bits.o"
        done
        "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_OPTIONAL_DATA -c verification/armrv-trio/fixtures/optional-weak.S -o "verification/armrv-trio/fixtures/$tag-optional-data.o"
        "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -c verification/armrv-trio/fixtures/optional-weak.S -o "verification/armrv-trio/fixtures/$tag-optional-func.o"
        for count in 16 17 24 25 48 49; do
            "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_CALL_COUNT="$count" -c \
                verification/armrv-trio/fixtures/provider-limit.S \
                -o "verification/armrv-trio/fixtures/$tag-provider-limit-$count.o"
        done
        for count in 48 49; do
            for role in stdlib-wide provider-wide stdlib-wide-data provider-wide-pointer; do
                "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_WIDE_COUNT="$count" -c \
                    "verification/armrv-trio/fixtures/$role.S" \
                    -o "verification/armrv-trio/fixtures/$tag-$role-$count.o"
            done
        done
        for role in stdlib-wide stdlib-wide-data; do
            "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_WIDE_UPGRADE -c \
                "verification/armrv-trio/fixtures/$role.S" \
                -o "verification/armrv-trio/fixtures/$tag-$role-upgrade.o"
        done
        if [[ $arch == riscv64 ]]; then
            for role in app stdlib provider; do
                "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_MEMORY_ADDRESS -DCAO_LONG_CALL -DCAO_RELAX_HINTS -c \
                    "verification/armrv-trio/fixtures/$role-cross-data.S" -o "verification/armrv-trio/fixtures/$tag-$role-relax-hints.o"
                "$CLANG" --target="$isa-linux-gnu" -march=rv64imafd -mabi=lp64 -g0 -DCAO_MEMORY_ADDRESS -DCAO_RV_FP_ADDRESS -c \
                    "verification/armrv-trio/fixtures/$role-cross-data.S" -o "verification/armrv-trio/fixtures/$tag-$role-fp-address.o"
            done
            "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_LONG_CALL -c \
                verification/armrv-trio/fixtures/provider-stdlib.S \
                -o verification/armrv-trio/fixtures/rv-provider-long.o
        fi
        for role in app stdlib provider; do
            "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_PAGE_ADDRESS -c \
                "verification/armrv-trio/fixtures/$role-cross-data.S" \
                -o "verification/armrv-trio/fixtures/$tag-$role-page-address.o"
        done
        for role in app stdlib provider; do
            "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_PAGE_ADDRESS -DCAO_GOT_ADDRESS -c \
                "verification/armrv-trio/fixtures/$role-cross-data.S" \
                -o "verification/armrv-trio/fixtures/$tag-$role-got-address.o"
        done
        for role in app stdlib provider; do
            "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_MEMORY_ADDRESS -c \
                    "verification/armrv-trio/fixtures/$role-cross-data.S" \
                    -o "verification/armrv-trio/fixtures/$tag-$role-memory-address.o"
        done
        for role in app stdlib provider; do
            "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_MEMORY_ADDRESS -DCAO_INTERLEAVED_ADDRESS -c \
                    "verification/armrv-trio/fixtures/$role-cross-data.S" \
                    -o "verification/armrv-trio/fixtures/$tag-$role-interleaved-address.o"
        done
        for role in app stdlib provider; do
            "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_MEMORY_ADDRESS -DCAO_INTERLEAVED_ADDRESS -DCAO_SHARED_HIGH -c \
                    "verification/armrv-trio/fixtures/$role-cross-data.S" \
                    -o "verification/armrv-trio/fixtures/$tag-$role-shared-high.o"
        done
        for role in app stdlib provider; do
            "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_MEMORY_ADDRESS -DCAO_NARROW_ADDRESS -c \
                    "verification/armrv-trio/fixtures/$role-cross-data.S" \
                    -o "verification/armrv-trio/fixtures/$tag-$role-narrow-address.o"
        done
        "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_MEMORY_ADDRESS -DCAO_NARROW_ADDRESS -DCAO_BYTE_POINTER -c \
            verification/armrv-trio/fixtures/app-cross-data.S -o "verification/armrv-trio/fixtures/$tag-app-byte-pointer.o"
        for role in app stdlib provider; do
            "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_TAIL_BRANCH -c "verification/armrv-trio/fixtures/$role-cross-symbol.S" -o "verification/armrv-trio/fixtures/$tag-$role-tail.o"
            "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_CONDITIONAL_BRANCH -c "verification/armrv-trio/fixtures/$role-cross-symbol.S" -o "verification/armrv-trio/fixtures/$tag-$role-conditional.o"
            python3 verification/armrv-pair/emit.py "verification/armrv-trio/fixtures/$tag-$role-conditional.o" "verification/armrv-trio/fixtures/$tag-$role-conditional-object.cao"
        done
        if [[ "$arch" == arm64 ]]; then
            for role in app stdlib provider; do
                "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_ADR_ADDRESS -c "verification/armrv-trio/fixtures/$role-cross-data.S" -o "verification/armrv-trio/fixtures/$tag-$role-adr-address.o"
                "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_SIMD_ADDRESS -c "verification/armrv-trio/fixtures/$role-cross-data.S" -o "verification/armrv-trio/fixtures/$tag-$role-simd-address.o"
                "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -DCAO_LITERAL_ADDRESS -c "verification/armrv-trio/fixtures/$role-cross-data.S" -o "verification/armrv-trio/fixtures/$tag-$role-literal-address.o"
            done
            "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -g0 -c verification/armrv-trio/fixtures/arm-conditional-far.S -o verification/armrv-trio/fixtures/arm-conditional-far.o
        fi
        "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -c stdlib/native/armrv/number-uadd.S -o "verification/armrv-trio/fixtures/$tag-stdlib.o"
        "$CLANG" --target="$isa-linux-gnu" "${flags[@]}" -fuse-ld=lld \
            -Oz -ffreestanding -fno-builtin -fno-pic -fno-stack-protector \
            -nostdlib -static -ffunction-sections -fdata-sections -Wl,--gc-sections,-s,-T,source/runtime/linux-armrv-pair.reference.ld \
            source/runtime/linux-armrv-trio.reference.S source/runtime/linux-armrv-trio.reference.c -o "$stem.reference"
        python3 verification/armrv-pair/emit.py "$stem.reference" "$src"
    fi
    # Use the already-issued native Cao rebuilder; expanded canonical
    # linker sources can exceed the small compiler's source-size ceiling.
    env -i PATH=/nonexistent "${QEMU_BIN_DIR:-/usr/bin}/qemu-$isa" \
        "$PWD/native-toolchain/experimental/linux-$arch/cao-sdk-rebuild" \
        --emit-native "$PWD/$src" "$stem.rebuilt"
    if [[ $mode == --reference ]]; then
        cmp "$stem.reference" "$stem.rebuilt"
        install -m 755 "$stem.rebuilt" "$dst"
    else
        cmp "$dst" "$stem.rebuilt"
    fi
    local roles=(app app-direct app-multi stdlib provider provider-ro provider-ro-pool provider-ro-named provider-rw provider-bss provider-sections provider-stdlib provider-repeat provider-multi-text app-multi-text stdlib-multi-text app-cross-symbol stdlib-cross-symbol provider-cross-symbol app-cross-data stdlib-cross-data provider-cross-data app-data-origin stdlib-data-origin provider-data-origin stdlib-local-data-origin app-absolute-data stdlib-absolute-data app-function-pointer provider-function-pointer provider-limit-16 provider-limit-17 provider-limit-24 provider-limit-25 provider-limit-48 provider-limit-49)
    for count in 48 49; do
        roles+=(stdlib-wide-$count provider-wide-$count stdlib-wide-data-$count provider-wide-pointer-$count)
    done
    roles+=(stdlib-wide-upgrade stdlib-wide-data-upgrade)
    roles+=(app-tail stdlib-tail provider-tail)
    roles+=(app-page-address stdlib-page-address provider-page-address app-got-address stdlib-got-address provider-got-address)
    roles+=(app-memory-address stdlib-memory-address provider-memory-address)
    roles+=(app-interleaved-address stdlib-interleaved-address provider-interleaved-address)
    roles+=(app-shared-high stdlib-shared-high provider-shared-high)
    roles+=(app-narrow-address stdlib-narrow-address provider-narrow-address app-byte-pointer)
    if [[ $arch == riscv64 ]]; then roles+=(provider-long app-relax-hints stdlib-relax-hints provider-relax-hints app-fp-address stdlib-fp-address provider-fp-address); else roles+=(app-adr-address stdlib-adr-address provider-adr-address app-simd-address stdlib-simd-address provider-simd-address app-literal-address stdlib-literal-address provider-literal-address); fi
    for role in "${roles[@]}"; do
        local obj="verification/armrv-trio/fixtures/$tag-$role.o"
        local obj_src="verification/armrv-trio/fixtures/$tag-$role-object.cao"
        if [[ $mode == --reference ]]; then
            case "$role" in
                *-simd-address|*-fp-address) python3 verification/armrv-pair/emit.py --packed "$obj" "$obj_src" ;;
                *-wide-*|provider-limit-48|provider-limit-49)
                    python3 verification/armrv-pair/emit.py --dense "$obj" "$obj_src" ;;
                *) python3 verification/armrv-pair/emit.py "$obj" "$obj_src" ;;
            esac
        fi
        env -i PATH=/nonexistent ./bootstrap/linux-x64/cao "linux-$arch" "$obj_src" "$stem.$role.emit"
        env -i PATH=/nonexistent "${QEMU_BIN_DIR:-/usr/bin}/qemu-$isa" "$stem.$role.emit" >"$stem.$role.obj"
        cmp "$obj" "$stem.$role.obj"
    done
    sha256sum "$dst"
}
rebuild arm64 aarch64 arm & a=$!
rebuild riscv64 riscv64 rv & b=$!
rc=0
wait "$a" || rc=1
wait "$b" || rc=1
exit "$rc"
