#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Development reference only, not part of native replay.
set -e
if [[ $# != 2 ]]; then echo "usage: $0 ZIG_DIST_DIR OUTPUT_DIR" >&2; exit 2; fi
sdk=$(realpath "$1"); out=$(realpath -m "$2"); mkdir -p "$out"
cd "$(dirname "$0")/../.."
export ZIG_GLOBAL_CACHE_DIR=$out/zgc ZIG_LOCAL_CACHE_DIR=$out/zlc
for t in arm64 riscv64; do
a=$t; [[ $t == arm64 ]] && a=aarch64
inc=riscv; [[ $t != arm64 ]] || inc=aarch64
for tool in replay range build integrity sdk-rebuild workspace-sdk package-pack; do
ref="source/runtime/linux-x64-workspace-$tool.reference.c"
gc=()
if [[ $tool != replay ]]; then
    gc=(-ffunction-sections -fdata-sections -Wl,--gc-sections)
    case $tool in build|integrity) ref="source/runtime/linux-armrv-workspace-$tool.reference.c";; sdk-rebuild) ref="source/runtime/linux-armrv-sdk-rebuild.reference.c";; workspace-sdk) ref="source/runtime/linux-armrv-workspace-sdk.reference.c";; package-pack) ref="source/runtime/linux-x64-package-pack.reference.c";; esac
fi
"$sdk"/zig cc "${gc[@]}" -target "$a-linux-musl" -Oz -Werror -Wall -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -isystem "$sdk"/lib/libc/include/$inc-linux-any -isystem "$sdk"/lib/libc/include/any-linux-any -isystem "$sdk"/lib/libc/include/$a-linux-musl -isystem "$sdk"/lib/libc/include/generic-musl -nostdlib -static -Wl,--build-id=none,-z,noexecstack,-z,max-page-size=65536 -s "$ref" -o "$out/$tool-$t"
ls -l "$out/$tool-$t"
done
done
