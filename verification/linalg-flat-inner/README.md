# Native matrix-inner kernel (cao-linalg 1.12.0)

Method 46 computes the exact Frobenius inner product of two equal-shape matrices. After the existing validation of both tags, shapes, and complete byte lengths, the implementation selects a single contiguous reduction for u8, u16 or i16. It no longer carries matrix-product indexes, repeatedly checks both operand tags, or prepares an unused matrix result. The largest absolute sum is bounded by 64 × 65535², well within signed 64-bit arithmetic. Signed values are decoded explicitly; input alignment, output/input overlap, output capacity, error ordering, and exact little-endian i64 result are preserved. The common provider symbol and thirteen methods do not change.

The four production library objects are emitted from tracked Cao source, with two actual previous-generation compilers on each target, and independently compared to reviewed development references. The C reference is not linked during the managed build. ELF oracle linking uses independent developer tools, Win64 uses the native COFF builder; separate managed tests check the published package interface. ARM64/RISC-V64 are QEMU-user, Win64 is Linux ABI harness, not physical hardware or native Windows OS.

The all-shape oracle checks every 1–8 rectangular shape, the three types, 16 deterministic patterns including full extrema and signed cancellation, five success/capacity/alias modes and four invalid input cases. The scalar-domain oracle tests every u8/u16/i16 value against extrema in eight shapes, exact and inadequate capacity. Existing product/matvec oracles are also rerun to guard the unchanged reduction paths.

Measurements on actual emitted x86-64 library objects, seven fixed-CPU alternating pairs (300,000 calls each): method 46 CPU time decreases 16.3–22.1% for 1×1 and 56.7–87.3% for 4×4/8×8. The transpose control samples, whose source algorithm is unchanged, show variations including a 17.4% slowdown in the tiny u8 1×1 sample; larger cases range between −5.7% and +2.9% speedup. No claim of universal end-to-end build speedup. GCC method stack usage 568 → 560 bytes (excluding caller and eight-byte helper), native text 2,356 → 2,454 bytes. See [paired CPU/wall receipt](benchmark.json).

```sh
python3 -B verification/linalg-flat-inner/verify.py G1_G2_DIR QEMU_BIN_DIR --clang CLANG --ld LD_LLD --receipt inner-shapes.json
python3 -B verification/linalg-flat-inner-scalar/verify.py G1_G2_DIR QEMU_BIN_DIR --clang CLANG --ld LD_LLD --receipt inner-scalar.json
python3 -B verification/linalg-flat-inner/benchmark.py OLD_1_11_0_PACKAGE G2_CAO --receipt benchmark.json
```

The existing products are a separate paired control: matrix multiply samples change from a 1.8% slowdown to a 17.1% improvement, and 8×8 matvec samples improve 3.3–16.7% in local CPU medians. These differences can reflect code layout, not a deliberate second reduction change. [Product control receipt](product-benchmark.json).

The full scalar-domain checks cover 8,404,992 method 46 comparisons across four targets, plus another 8,404,992 existing matrix-vector comparisons. The all-shape checks add 110,592 inner and 269,568 product cases. [Scalar inner receipt](../linalg-flat-inner-scalar/acceptance.json), [matvec scalar regression](matvec-scalar-regression.json), [true target-local dual generation](target-native.json).

[正式管理构建回归](managed-regression.json)：四目标新旧版本选取、1.11.0→1.12.0 升级、提供者升级、旧锁重放及错误拒绝全部通过，至少 35,036 次管理应用数值对照；Linux x86-64 25 个直接链接配置及 41 个工作区/附加配置通过。SDK 未变的组件采用已源码重建双代的逐字节复验记录，见 [SDK 复用回执](sdk-reuse.json)。
