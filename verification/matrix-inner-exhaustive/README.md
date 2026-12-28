# Exact matrix Frobenius inner product conformance

Method 46 takes equal-tag, equal-shaped matrices (dimensions 1–8), and produces
the exact signed 64-bit sum of corresponding scalar products. Identical input
matrices produce the squared Frobenius norm. Every scalar input value for u8,
u16 and i16 is exercised on eight rectangular shapes with mixed partner extrema;
the independent oracle uses 64-bit arithmetic and checks byte output, length,
status, and all trailing canaries, including insufficient capacity. The
common Python cases additionally cover all three tags, square and rectangular
matrices, transposed inputs, negative cancellation, wrong shape and malformed
records. The separate native SDK suites exercise library upgrades, actual locked
builds and library composition.

```sh
python3 -B verification/matrix-inner-exhaustive/verify.py G1_G2_DIR QEMU_BIN_DIR \
    --clang CLANG --ld LD_LLD --receipt receipt.json
```

The independent developer ELF linker is only used in this exhaustive oracle;
the public native managed build tests use the Cao SDK. Windows execution here
is Linux Win64 ABI harness, not Windows OS; ARM/RV use matching QEMU.

Verified on the same four emitted objects: 8,404,992 new comparisons,
8,912,896 [matrix add/sub](addsub-regression.json), 4,456,448
[Hadamard](hadamard-regression.json), and 8,404,992
[trace](trace-regression.json), totaling 30,179,328. The common managed
suites cover 687 cases: Linux x64 2,748 comparisons, Win64 ABI 2,748,
and ARM64/RISC-V64 1,282 per target, for 8,060 total reported comparisons.
Both target-native source emissions match the independent reference objects
with the identical [previously rebuilt SDK pairs](target-native-source-acceptance.json);
the [x64 pair](x64-sdk-reuse-acceptance.json) freshly rebuilt the compiler and
source plan and rechecked the unchanged archived SDK binaries.
