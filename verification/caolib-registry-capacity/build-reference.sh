#!/bin/bash
# SPDX-License-Identifier: MIT
# Reference generation only; Cao source emitters are the runtime rebuild input.
set -euo pipefail
[[ $# == 2 ]]
zig=$(realpath "$1")
out=$(realpath -m "$2")
mkdir -p "$out"
cd "$(dirname "$0")/../.."
export ZIG_GLOBAL_CACHE_DIR="$out/cache-global" ZIG_LOCAL_CACHE_DIR="$out/cache-local"
for pair in x64:x86_64-linux-musl arm64:aarch64-linux-musl riscv64:riscv64-linux-musl; do
    t=${pair%:*}; target=${pair#*:}; page=4096
    [[ $t != arm64 ]] || page=65536
    "$zig" cc -target "$target" -Oz -Werror -Wall -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -nostdlib -static -Wl,--build-id=none,-z,noexecstack,-z,max-page-size="$page" -s source/runtime/linux-workspace-registry.reference.c -o "$out/$t"
done
