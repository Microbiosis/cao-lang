# Native linear algebra row staging (1.11.0)

Methods 10 and 47 share a row reduction. For products with at least 32
scalar multiply-add terms, the kernel decodes the right operand once into
contiguous columns and the current left row once, then uses exact signed
64-bit products and sums. Small products retain the direct wire traversal.
The input and output tags, bounds, return status, error priority, result
atomicity and symbol remain unchanged. No compiler opcode is added.
The bounded staging buffers trade a small increase in stack usage and text
size for fewer repeated conversions and index operations. A full 8×8
matrix product decodes 128 elements instead of 1024 (87.5% fewer),
while an 8×8 matrix-vector product decodes 72 instead of 128.

The independent oracle covers every 1–8 rectangular matrix shape and
matrix-vector shape, all three input types, 13 deterministic input
patterns (including extrema and signed cancellation), exact and inadequate
capacity and input/output aliasing. The separate full scalar-domain
matrix-vector oracle covers the old direct path. The production provider is
emitted from tracked Cao package source by two exact compiler generations,
not linked from the reference C in the tests. The ELF oracle uses a
developer linker and Win64 uses the native Cao COFF builder; the managed
SDK tests separately drive real package discovery, construction, and old
lock replay. ARM64/RISC-V64 use matching QEMU; Win64 Linux ABI is not
Windows OS acceptance.

The benchmark timing harness links actual emitted old and new x86-64
objects into two Linux native executables, alternates order and reports
all thread CPU and wall timings and CPU medians. It is not a full application speedup projection.

```sh
python3 -B verification/linalg-row-staging/verify.py G1_G2_DIR QEMU_BIN_DIR \
  --clang CLANG --ld LD_LLD --receipt shapes.json
python3 -B verification/linalg-row-staging/benchmark.py OLD_1_10_0_PACKAGE \
  G2_CAO --receipt benchmark.json
```

## Measured result

The native x86-64 CPU-time medians reduce elapsed compute time for 4×4
and 8×8 matrix products by 52.0–67.1%, and full 8×8 matrix-vector
products by 9.2–21.4%. The two tiny products are 7.0–7.6% slower: do not
claim a universal speedup. GCC reference stack usage rises from 336 to
568 bytes in the method body, and the actual x86-64 object text increases
from 2,208 to 2,356 bytes. The old/new reference .text is compared to the
emitted objects. [Raw CPU and wall samples](benchmark.json),
[all shapes](staged-shapes.json), [full scalar matrix-vector checks](exhaustive-matvec.json).

The optimized ARM64 and RV64 object emitters grow beyond 64 KiB. This
exposed a distinct native managed-workspace source read quota, rather
than a mathematical or object code size limit. The combined update
removes the quota for bundled CMS1 fragment descriptors without changing
the lock protocol; exact source hash and U32 source length are retained.
The unbundled raw CBL3 source, CMR1 aggregate object, and ABI limits remain
independent. See [the workspace SDK documentation](../workspace-replay/README-target.md#bundled-emitter-source-lengths).
