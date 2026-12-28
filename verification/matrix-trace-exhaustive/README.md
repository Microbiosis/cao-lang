# Exact square-matrix trace conformance

The checker calls method 45 on each possible u8/u16/i16 entry across all
supported square dimensions 1–8. It alternates complementary diagonal
entries and puts nonzero values off the diagonal. Each run also checks that a
one-byte-short output buffer is refused, and every byte stays unchanged.
The scalar-domain sweep covers 1,050,624 valid and 1,050,624 insufficient-
capacity calls per target; it is not an exhaustive enumeration of all matrix
entries simultaneously. The separate managed test suite includes random
diagonals, shape/tag/length errors and real library compositions.

Run with previously source-rebuilt byte-identical x86-64 Cao G1 and G2 and
a QEMU user binary directory, plus developer Clang/LLD for the independent
test-only checker:

```sh
python3 -B verification/matrix-trace-exhaustive/verify.py G1_G2_DIR QEMU_BIN_DIR \
  --clang CLANG --ld LD_LLD --receipt trace.json
```

The tested provider object comes from the checked-in Cao emitter, not from
compiling the C reference in this test. On Windows the normalized test object
and the Cao provider use the native COFF builder and run through the Linux
Win64 ABI harness; this is not a Windows OS test. Linux ARM64 and RISC-V64 run
under QEMU user, not physical hardware.

For each ARM64/RISC-V64 target, the previously verified native dual-generation
SDK release compiler and all eleven tools are still byte-identical. The
[target-local source replay](target-native-source-acceptance.json) runs the
unchanged verified compiler in matching QEMU twice on the new Cao source and
compares the object byte-for-byte with the independent developer reference.
No new compiler-core self-bootstrap is claimed for this library-only release.
