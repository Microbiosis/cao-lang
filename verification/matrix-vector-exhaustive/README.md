# Native matrix-vector product

`cao-linalg 1.10.0` adds method 47, `number.matvec`, without changing
the compiler, the ABI signature or the unified dispatch table. It shares the
row reduction with matrix multiplication: the right operand is a vector
rather than a column-matrix record, and the result is a vector record.

For each of the three element types (u8/u16/i16), the independent C oracle
checks every possible scalar bit pattern at eight rectangular shapes against
an exact scalar row sum, testing both sufficient and insufficient capacity.
It requires the whole output buffer to stay unchanged on failure. Actual
matrix-add and vector-add outputs feed matvec, and its result feeds dot
without rewriting tags or components.

The four objects are reconstructed by the two exact Cao compiler generations.
The ELF oracle uses an independent developer linker; the Windows COFF
oracle uses the native Cao builder and Linux Win64 ABI harness. The managed
workspaces separately exercise real source package authoring, native linking,
provider upgrades, old locked package replay, type/shape/length refusals and
source integrity. ARM64 and RV64 execute in QEMU-user; Windows ABI execution
is not native Windows OS acceptance.

```sh
python3 -B verification/matrix-vector-exhaustive/verify.py G1_G2_DIR QEMU_BIN_DIR \
  --clang CLANG --ld LD_LLD --receipt acceptance.json
python3 -B verification/linux-x64-linalg/verify.py SDK_G1 SDK_G2 \
  --suite matvec --previous-package OLD_1_9_0_PACKAGE --receipt x64.json
python3 -B verification/fixtures/win64-coff-provider/verify-linalg.py \
  --suite matvec --previous-package OLD_1_9_0_PACKAGE --receipt win.json
```

See [the full scalar-domain results](acceptance.json) and
[the managed-workspace regression results](managed-regression.json).
