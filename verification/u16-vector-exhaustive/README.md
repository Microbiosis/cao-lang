# u16 vector composition and previous-vector regression

cao-linalg 1.9.0 accepts tag 12 for the existing vector methods 4, 34,
35 and 36. Inputs are equal-tag vectors of equal length 1–8 (cross product
requires length 3). Add/subtract return exact i32 components; dot is checked
u16, and cross is checked i32. On overflow or insufficient capacity, the output buffer remains
unmodified and the returned result length is zero. Existing tag 11 and 13 valid
inputs retain their prior results.

The independent C oracle exercises every u16 scalar value at each vector
length, with mixed boundary operands, exact widened arithmetic, an
insufficient-capacity attempt, and output canaries. It also feeds the actual
two u8 addition outputs directly into all four u16 vector operations.
The legacy oracle covers every u8 and i16 bit pattern through the refactored
common vector path. Four emitted objects are rebuilt from each compiler
generation and compared; ELF tests use an independent developer linker,
while the Windows oracle uses the native raw COFF builder and Linux Win64
ABI harness. ARM64/RISC-V64 execute in QEMU-user, not physical hardware.

```sh
python3 -B verification/u16-vector-exhaustive/verify.py G1_G2_DIR QEMU_BIN_DIR \
  --clang CLANG --ld LD_LLD --receipt u16.json
python3 -B verification/u16-vector-exhaustive/verify.py G1_G2_DIR QEMU_BIN_DIR \
  --legacy --clang CLANG --ld LD_LLD --receipt legacy.json
```

The public managed suite additionally checks lock creation/replay, provider
upgrade and source integrity. No new compiler opcode or method number is
introduced. See [new cases](acceptance.json) and
[old vector-domain regression](legacy-regression.json).

Acceptance on the new four object emitters: 13,107,200 u16 checks plus
13,158,400 u8/i16 regression checks, 26,265,600 total. The six composition
calls execute independently on each target. Public managed suites cover
860 distinct cases: 3,440 Linux x64, 3,440 Windows ABI and 1,575 per
ARM64/RISC-V64 target, 10,030 comparisons in total, including 1.8.0
upgrade and old-lock rebuilding. Target-native ARM/RV source emissions
match the reference objects in both generations. The compiler remains
unchanged and freshly reconstructed x64 core and source plan match
both generations of the verified SDK.
